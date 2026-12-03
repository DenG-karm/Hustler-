from __future__ import annotations

import base64
from collections.abc import AsyncIterator
from pathlib import Path
from types import TracebackType

from fastapi import FastAPI
import httpx
from httpx import ASGITransport, AsyncClient
import pytest

from services.core.hustler.api.routes import pipeline as pipeline_routes
from services.core.hustler.api.routes.channels import router as channels_router
from services.core.hustler.db import Database
from services.core.hustler.infrastructure.audio_cache import AudioCache
from services.core.hustler.infrastructure.edge_tts_adapter import (
    EdgeTTSAdapter,
    resolve_edge_voice,
)
from services.core.hustler.infrastructure.timestamp_normalizer import WordTiming
from services.core.hustler.infrastructure.tts_port import TTSPort
from services.core.hustler.main import SESSION_TOKEN, app
from services.core.hustler.services import slot_image_generator as img_gen
from services.core.hustler.storage.channels import ChannelRepository


def test_resolve_edge_voice_mapping() -> None:
    assert resolve_edge_voice("edge:tr-TR-AhmetNeural") == "tr-TR-AhmetNeural"
    assert resolve_edge_voice("edge:") == "tr-TR-EmelNeural"
    assert resolve_edge_voice("pNInz6obpgDQGcFmaJgB") == "tr-TR-AhmetNeural"
    assert resolve_edge_voice("21m00Tcm4TlvDq8ikWAM") == "tr-TR-EmelNeural"
    assert resolve_edge_voice("en-US-AriaNeural") == "en-US-AriaNeural"
    assert resolve_edge_voice("unknown-id") == "tr-TR-EmelNeural"


@pytest.mark.asyncio
async def test_edge_tts_adapter_writes_mp3_and_parses_word_boundaries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen_calls: list[tuple[str, str, str, str, str]] = []
    chunks_to_emit: list[dict[str, object]] = [
        {"type": "WordBoundary", "offset": 0, "duration": 5_000_000, "text": "Merhaba"},
        {"type": "WordBoundary", "offset": 6_000_000, "duration": 200_000, "text": "kısa"},
        {"type": "audio", "data": b"ID3-MP3-BYTES"},
    ]

    class _FakeCommunicate:
        def __init__(
            self,
            text: str,
            voice: str = "",
            *,
            rate: str = "+0%",
            pitch: str = "+0Hz",
            boundary: str = "SentenceBoundary",
        ) -> None:
            seen_calls.append((text, voice, rate, pitch, boundary))

        async def stream(self) -> AsyncIterator[dict[str, object]]:
            for c in chunks_to_emit:
                yield c

    monkeypatch.setattr("services.core.hustler.infrastructure.edge_tts_adapter.edge_tts.Communicate", _FakeCommunicate)

    adapter = EdgeTTSAdapter()
    out_mp3 = tmp_path / "voice.mp3"
    timings = await adapter.generate_audio_with_timing("Merhaba kısa", str(out_mp3), "edge:tr-TR-EmelNeural@shorts_energetic")
    assert seen_calls == [("Merhaba kısa", "tr-TR-EmelNeural", "+14%", "+2Hz", "WordBoundary")]
    assert out_mp3.read_bytes() == b"ID3-MP3-BYTES"
    assert timings == [
        WordTiming(word="Merhaba", start_ms=0, end_ms=500),
        WordTiming(word="kısa", start_ms=600, end_ms=640),
    ]
    assert adapter.get_total_chars_processed() == len("Merhaba kısa")

    chunks_to_emit = [{"type": "WordBoundary", "offset": 0, "duration": 1_000_000, "text": "Boş"}]
    empty_mp3 = tmp_path / "empty.mp3"
    with pytest.raises(ValueError, match="boş ses"):
        await adapter.generate_audio_with_timing("Boş", str(empty_mp3), "edge:tr-TR-AhmetNeural")
    assert not empty_mp3.exists()


@pytest.mark.asyncio
async def test_three_layer_tts_chain_and_preview_route(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    monkeypatch.setattr(pipeline_routes, "_resolve_env_key", lambda _k: "")

    edge_calls = 0

    class _MockEdgePort(TTSPort):
        async def generate_audio_stream(self, text: str, output_path: str, voice_id: str) -> None:
            _ = await self.generate_audio_with_timing(text, output_path, voice_id)

        async def generate_audio_with_timing(self, text: str, output_path: str, voice_id: str) -> list[WordTiming]:
            nonlocal edge_calls
            edge_calls += 1
            _ = (text, voice_id)
            Path(output_path).write_bytes(b"ID3" + b"\x11" * 40)
            return [WordTiming(word="Türkçe", start_ms=0, end_ms=1100)]

        def get_total_chars_processed(self) -> int:
            return edge_calls

    monkeypatch.setattr(pipeline_routes, "_build_edge_tts_port", lambda: _MockEdgePort())

    cache = AudioCache(str(tmp_path / "audio_cache"))
    old_cache = getattr(app.state, "audio_cache", None)
    old_tts = getattr(app.state, "tts_port", None)
    app.state.audio_cache = cache
    app.state.tts_port = None
    headers = {"Authorization": f"Bearer {SESSION_TOKEN}"}
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            r1 = await client.post(
                "/api/v1/pipeline/audio",
                headers=headers,
                json={"script_id": "e1", "voice_id": "21m00Tcm4TlvDq8ikWAM", "text": "Türkçe test"},
            )
            assert r1.status_code == 200
            d1 = r1.json()
            assert d1["tts_mode"] == "edge_tts"
            assert d1["has_real_alignment"] is True
            assert edge_calls == 1

            r2 = await client.post(
                "/api/v1/pipeline/audio",
                headers=headers,
                json={"script_id": "e2", "voice_id": "21m00Tcm4TlvDq8ikWAM", "text": "Türkçe test"},
            )
            assert r2.status_code == 200
            assert r2.json()["tts_mode"] == "edge_tts"
            assert edge_calls == 1  # AudioCache hit

            r_prev = await client.post(
                "/api/v1/channels/tts-preview",
                headers=headers,
                json={"voice_id": "edge:tr-TR-EmelNeural", "text": "Önizleme sesi"},
            )
            assert r_prev.status_code == 200
            assert r_prev.json()["tts_mode"] == "edge_tts"
            assert str(r_prev.json()["audio_path"]).endswith(".mp3")

            class _BrokenEdge(TTSPort):
                async def generate_audio_stream(self, text: str, output_path: str, voice_id: str) -> None:
                    raise OSError("down")

                async def generate_audio_with_timing(self, text: str, output_path: str, voice_id: str) -> list[WordTiming]:
                    raise OSError("down")

                def get_total_chars_processed(self) -> int:
                    return 0

            monkeypatch.setattr(pipeline_routes, "_build_edge_tts_port", lambda: _BrokenEdge())
            r_fb = await client.post(
                "/api/v1/pipeline/audio",
                headers=headers,
                json={"script_id": "fb_edge", "voice_id": "edge:tr-TR-AhmetNeural", "text": "Ağ kesik"},
            )
            assert r_fb.status_code == 200
            assert r_fb.json()["tts_mode"] == "fallback"
            assert str(r_fb.json()["audio_path"]).endswith("_fallback.wav")
            for p_val in (str(d1["audio_path"]), str(r_prev.json()["audio_path"]), str(r_fb.json()["audio_path"])):
                assert p_val.startswith("cache_audio/")
                assert ".cache" not in p_val and ".." not in p_val
    finally:
        app.state.audio_cache = old_cache
        app.state.tts_port = old_tts


@pytest.mark.asyncio
async def test_channel_media_and_slot_image_block_dotdot_traversal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from services.core.hustler.api.routes.channel_media import _channel_media_dir

    monkeypatch.chdir(tmp_path)
    media_root = (tmp_path / "assets" / "channel_media").resolve()

    d_esc = _channel_media_dir("../escape").resolve()
    assert d_esc.is_relative_to(media_root)
    assert ".." not in d_esc.parts

    monkeypatch.setattr(img_gen, "_resolve_env_key", lambda _k: "fake-gemini-key")
    valid_png = b"\x89PNG\r\n\x1a\n" + (b"\x01" * 120)

    class _FakeResp:
        status_code = 200

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            b64 = base64.b64encode(valid_png).decode("ascii")
            return {"candidates": [{"content": {"parts": [{"inlineData": {"data": b64}}]}}]}

    class _FakeClient:
        def __init__(self, timeout: float = 60.0) -> None:
            self.timeout = timeout

        async def __aenter__(self) -> _FakeClient:
            return self

        async def __aexit__(
            self,
            exc_type: type[BaseException] | None,
            exc: BaseException | None,
            tb: TracebackType | None,
        ) -> None:
            return None

        async def post(self, _url: str, **_kwargs: object) -> _FakeResp:
            return _FakeResp()

    monkeypatch.setattr(httpx, "AsyncClient", _FakeClient)
    rel_path, _model = await img_gen.generate_slot_image_gemini("../escape", "../../s1.evil", "cyber city")
    assert ".." not in rel_path
    resolved = Path(rel_path).resolve()
    assert resolved.is_relative_to(media_root)
    assert resolved.is_file()


def test_clean_visual_prompt_and_detect_ext() -> None:
    cleaned = img_gen._clean_visual_prompt("Neon city skyline, cyber aesthetic --ar 9:16 --style raw --v 6.0 --no text, watermark")
    assert "--ar" not in cleaned and "--v" not in cleaned and "--style" not in cleaned
    assert "Avoid: text, watermark" in cleaned
    with pytest.raises(ValueError):
        img_gen._clean_visual_prompt("--ar 9:16 --v 6.0")
    with pytest.raises(ValueError, match="magic bytes"):
        img_gen._detect_image_ext(b"NOT_AN_IMAGE" * 20)


@pytest.mark.asyncio
async def test_generate_slot_image_gemini_fallback_and_magic_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(img_gen, "_resolve_env_key", lambda _k: "")
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        await img_gen.generate_slot_image_gemini("ch1", "s1", "cyber city")
    assert not (tmp_path / "assets").exists()

    monkeypatch.setattr(img_gen, "_resolve_env_key", lambda _k: "fake-gemini-key")
    valid_png = b"\x89PNG\r\n\x1a\n" + (b"\x01" * 120)
    bad_bytes = b"BADPNG" * 30
    scenario = [bad_bytes]

    class _FakeResp:
        def __init__(self, url: str, status_code: int, payload: dict[str, object]) -> None:
            self._url = url
            self.status_code = status_code
            self._payload = payload
            self.request = httpx.Request("POST", url)

        def raise_for_status(self) -> None:
            if self.status_code >= 400:
                raise httpx.HTTPStatusError("err", request=self.request, response=httpx.Response(self.status_code))

        def json(self) -> dict[str, object]:
            return self._payload

    class _FakeClient:
        def __init__(self, timeout: float = 60.0) -> None:
            self.timeout = timeout

        async def __aenter__(self) -> _FakeClient:
            return self

        async def __aexit__(
            self,
            exc_type: type[BaseException] | None,
            exc: BaseException | None,
            tb: TracebackType | None,
        ) -> None:
            return None

        async def post(self, url: str, **_kwargs: object) -> _FakeResp:
            cur = scenario[0]
            if cur is bad_bytes:
                b64 = base64.b64encode(bad_bytes).decode("ascii")
                return _FakeResp(url, 200, {"candidates": [{"content": {"parts": [{"inlineData": {"data": b64}}]}}]})
            if "gemini-3.1-flash-image-preview" in url:
                return _FakeResp(url, 404, {})
            b64 = base64.b64encode(valid_png).decode("ascii")
            return _FakeResp(url, 200, {"candidates": [{"content": {"parts": [{"inlineData": {"data": b64}}]}}]})

    monkeypatch.setattr(httpx, "AsyncClient", _FakeClient)

    with pytest.raises(ValueError, match="magic bytes"):
        await img_gen.generate_slot_image_gemini("ch1", "s1", "city")

    scenario[0] = valid_png
    rel_path, used_model = await img_gen.generate_slot_image_gemini("ch1", "s1", "city --ar 9:16")
    assert used_model == "gemini-2.5-flash-image"
    assert rel_path.endswith(".png")
    assert Path(rel_path).read_bytes() == valid_png


@pytest.mark.asyncio
async def test_generate_slot_image_route_errors_and_pool_persistence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    db = Database(tmp_path / "slot_img.db")
    await db.init()
    repo = ChannelRepository(db)
    await repo.init_table()

    test_app = FastAPI()
    test_app.state.session_token = "tok_img"
    test_app.state.db = db
    test_app.state.channel_repo = repo
    test_app.include_router(channels_router, prefix="/api/v1")
    headers = {"Authorization": "Bearer tok_img"}

    try:
        chan = await repo.create("Görsel Kanal", "https://youtube.com/@vis", "Test")
        tpl = await repo.create_template(
            chan.id,
            "Şablon",
            "",
            8.0,
            slots=[{"slot_id": "s1", "label": "#1 Kanca", "layout": "split_vertical", "start_sec": 0.0, "end_sec": 4.0, "prompt": "Futuristic lab --ar 9:16"}],
        )

        monkeypatch.setattr(img_gen, "_resolve_env_key", lambda _k: "")
        async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
            r_503 = await client.post(
                f"/api/v1/channels/{chan.id}/templates/{tpl.id}/generate-slot-image",
                json={"slot_index": 0},
                headers=headers,
            )
            assert r_503.status_code == 503

            r_400 = await client.post(
                f"/api/v1/channels/{chan.id}/templates/{tpl.id}/generate-slot-image",
                json={"slot_index": 9},
                headers=headers,
            )
            assert r_400.status_code == 400

            out_img = Path("assets/channel_media") / chan.id / "ai_s1_1.png"
            out_img.parent.mkdir(parents=True, exist_ok=True)
            out_img.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 120)

            async def _fake_gen(channel_id: str, slot_id: str, prompt: str) -> tuple[str, str]:
                _ = (channel_id, slot_id, prompt)
                return out_img.as_posix(), "gemini-3.1-flash-image-preview"

            monkeypatch.setattr("services.core.hustler.api.routes.channel_storyboard.generate_slot_image_gemini", _fake_gen)
            r_ok = await client.post(
                f"/api/v1/channels/{chan.id}/templates/{tpl.id}/generate-slot-image",
                json={"slot_index": 0, "zone": "b", "save_to_pool": True},
                headers=headers,
            )
            assert r_ok.status_code == 200
            body = r_ok.json()
            assert body["image_path"] == out_img.as_posix()
            assert body["model"] == "gemini-3.1-flash-image-preview"
            assert body["template"]["slots"][0]["media_path_b"] == out_img.as_posix()
            assets = await repo.list_media_assets(chan.id)
            assert len(assets) == 1
            assert assets[0].asset_kind == "broll_image"
            assert assets[0].file_path == out_img.as_posix()
    finally:
        await db.close()


def test_voice_mastering_presets_timings_and_ffmpeg_chain(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import shutil
    import subprocess
    from services.core.hustler.services import voice_mastering as vm

    assert set(vm.VOICE_STYLE_PRESETS) >= {"shorts_energetic", "documentary_deep", "news_fast", "story_calm"}
    assert vm.resolve_voice_preset("documentary_deep").edge_pitch == "-3Hz"
    assert vm.resolve_voice_preset("missing").key == "shorts_energetic"

    timings = vm.estimate_word_timings_for_duration("Kısa test! İkinci, üç.", 2.4)
    assert len(timings) == 4 and timings[-1].end_ms == 2400
    assert timings[1].start_ms >= timings[0].end_ms

    src = tmp_path / "raw.wav"
    dst = tmp_path / "out.wav"
    src.write_bytes(b"RIFF" + b"\x00" * 200)

    monkeypatch.setattr(shutil, "which", lambda _n: None)
    assert vm.master_voice_file(src, dst, trim_silence=True) is False
    assert not dst.exists()

    seen_cmds: list[list[str]] = []

    def _fake_run(cmd: list[str], **_kw: object) -> subprocess.CompletedProcess[bytes]:
        seen_cmds.append(cmd)
        Path(cmd[-1]).write_bytes(b"RIFF" + b"\x01" * 220)
        return subprocess.CompletedProcess(cmd, 0, b"", b"")

    monkeypatch.setattr(shutil, "which", lambda _n: "ffmpeg")
    monkeypatch.setattr(subprocess, "run", _fake_run)
    assert vm.master_voice_file(src, dst, trim_silence=True) is True
    assert vm.master_voice_file(src, dst, trim_silence=False) is True
    af_trim = seen_cmds[0][seen_cmds[0].index("-af") + 1]
    af_keep = seen_cmds[1][seen_cmds[1].index("-af") + 1]
    assert "highpass=f=85" in af_trim and "loudnorm=I=-14" in af_trim and "silenceremove=" in af_trim
    assert "highpass=f=85" in af_keep and "silenceremove=" not in af_keep


@pytest.mark.asyncio
async def test_gemini_tts_adapter_pcm_wav_and_pipeline_fallback_to_edge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import wave
    from services.core.hustler.infrastructure.gemini_tts_adapter import GeminiTTSAdapter, parse_gemini_voice

    monkeypatch.chdir(tmp_path)
    assert parse_gemini_voice("gemini:Charon:documentary_deep") == ("Charon", "documentary_deep")
    assert parse_gemini_voice("gemini:InvalidName:bad") == ("Kore", "shorts_energetic")

    pcm_payload = b"\x01\x00" * 12000  # 0.5s @ 24kHz mono 16-bit

    class _FakeResp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            b64 = base64.b64encode(pcm_payload).decode("ascii")
            return {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/L16;codec=pcm;rate=24000", "data": b64}}]}}]}

    class _FakeClient:
        def __init__(self, timeout: float = 60.0) -> None:
            self.timeout = timeout

        async def __aenter__(self) -> _FakeClient:
            return self

        async def __aexit__(
            self,
            exc_type: type[BaseException] | None,
            exc: BaseException | None,
            tb: TracebackType | None,
        ) -> None:
            return None

        async def post(self, _url: str, **_kwargs: object) -> _FakeResp:
            return _FakeResp()

    monkeypatch.setattr(httpx, "AsyncClient", _FakeClient)
    monkeypatch.setattr("services.core.hustler.infrastructure.gemini_tts_adapter.master_voice_file", lambda _i, _o, trim_silence=True: False)

    adapter = GeminiTTSAdapter(api_key="gm_tts_test")
    out_wav = tmp_path / "gem.wav"
    words = await adapter.generate_audio_with_timing("Merhaba stüdyo testi.", str(out_wav), "gemini:Kore:shorts_energetic")
    assert out_wav.read_bytes()[:4] == b"RIFF"
    with wave.open(str(out_wav), "rb") as wf:
        assert wf.getframerate() == 24000 and wf.getnchannels() == 1
    assert len(words) == 3 and words[-1].end_ms == 500

    class _MockEdgePort(TTSPort):
        async def generate_audio_stream(self, text: str, output_path: str, voice_id: str) -> None:
            _ = await self.generate_audio_with_timing(text, output_path, voice_id)

        async def generate_audio_with_timing(self, text: str, output_path: str, voice_id: str) -> list[WordTiming]:
            _ = (text, voice_id)
            Path(output_path).write_bytes(b"ID3" + b"\x12" * 64)
            return [WordTiming(word="Edge", start_ms=0, end_ms=900)]

        def get_total_chars_processed(self) -> int:
            return 1

    cache = AudioCache(str(tmp_path / "acache"))
    old_cache = getattr(app.state, "audio_cache", None)
    old_tts = getattr(app.state, "tts_port", None)
    app.state.audio_cache = cache
    app.state.tts_port = None
    headers = {"Authorization": f"Bearer {SESSION_TOKEN}"}
    try:
        monkeypatch.setattr(pipeline_routes, "_resolve_env_key", lambda k: "gm_key" if k == "GEMINI_API_KEY" else "")
        monkeypatch.setattr(pipeline_routes, "_build_gemini_tts_port", lambda k: GeminiTTSAdapter(api_key=k))
        monkeypatch.setattr(pipeline_routes, "_build_edge_tts_port", lambda: _MockEdgePort())
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            r_gem = await client.post(
                "/api/v1/pipeline/audio", headers=headers,
                json={"script_id": "g1", "voice_id": "gemini:Kore:shorts_energetic", "text": "Merhaba stüdyo"},
            )
            assert r_gem.status_code == 200
            assert r_gem.json()["tts_mode"] == "gemini_tts"
            assert str(r_gem.json()["audio_path"]).endswith(".wav")

            monkeypatch.setattr(pipeline_routes, "_resolve_env_key", lambda _k: "")
            r_edge = await client.post(
                "/api/v1/pipeline/audio", headers=headers,
                json={"script_id": "g2", "voice_id": "gemini:Charon:documentary_deep", "text": "Yedek ses"},
            )
            assert r_edge.status_code == 200
            assert r_edge.json()["tts_mode"] == "edge_tts"
            assert str(r_edge.json()["audio_path"]).endswith(".mp3")
    finally:
        app.state.audio_cache = old_cache
        app.state.tts_port = old_tts
