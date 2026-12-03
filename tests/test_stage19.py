from __future__ import annotations

import asyncio
from pathlib import Path
import shutil
import subprocess

from fastapi import FastAPI
import httpx
import pytest

from services.core.hustler.api.routes.channels import router as channels_router
from services.core.hustler.api.routes.pipeline import router as pipeline_router
from services.core.hustler.db import Database
from services.core.hustler.infrastructure.audio_cache import AudioCache
from services.core.hustler.infrastructure.elevenlabs_voices import fetch_elevenlabs_voices
from services.core.hustler.infrastructure.tts_port import ElevenLabsAdapter
from services.core.hustler.services.caption_band_detector import detect_burned_caption_band
from services.core.hustler.services.template_audio_extractor import extract_template_audio_stems
from services.core.hustler.services.template_vision_dna import _default_vision_dna, _merge_vision_payload
from services.core.hustler.storage.channels import ChannelRepository

TOKEN = "test-token-stage19"
FFMPEG = shutil.which("ffmpeg")


@pytest.mark.skipif(FFMPEG is None, reason="ffmpeg kurulu değil")
def test_stage19_extract_template_audio_stems_stereo_and_mono(tmp_path: Path) -> None:
    assert FFMPEG is not None
    stereo_mp4 = tmp_path / "stereo_sample.mp4"
    mono_mp4 = tmp_path / "mono_sample.mp4"

    # Farklı L/R kanalları -> c0 - c1 yan kanalı güçlü BGM üretir
    cmd_st = [
        FFMPEG, "-y", "-nostdin",
        "-f", "lavfi", "-i", "color=c=navy:s=180x320:d=2.0",
        "-f", "lavfi", "-i", "sine=frequency=240:d=2.0",
        "-f", "lavfi", "-i", "sine=frequency=520:d=2.0",
        "-filter_complex", "[1:a][2:a]amerge=inputs=2[aout]",
        "-map", "0:v", "-map", "[aout]", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(stereo_mp4),
    ]
    assert subprocess.run(cmd_st, capture_output=True, check=False).returncode == 0

    stems = extract_template_audio_stems(stereo_mp4, tmp_path / "stems")
    assert stems["has_audio"] is True
    assert Path(str(stems["audio_path"])).is_file()
    assert str(stems["audio_path"]).endswith("_source.wav")
    assert Path(str(stems["bgm_path"])).is_file()
    assert str(stems["bgm_path"]).endswith("_bgm.wav")
    prof = stems["audio_profile"]
    assert isinstance(prof, dict)
    assert prof["source_audio_kind"] == "source_extracted"
    assert float(str(prof["duration_sec"])) >= 1.5
    assert float(str(prof["rms_db"])) > -40.0
    assert prof["estimated_pitch_band"] in {"deep", "mid", "bright"}
    assert prof["recommended_voice_style"] in {"documentary_deep", "shorts_energetic", "story_calm"}

    # Mono-in-stereo (L == R) -> c0 - c1 sıfırlanır, sahte boş BGM tutulmaz
    cmd_mo = [
        FFMPEG, "-y", "-nostdin",
        "-f", "lavfi", "-i", "color=c=black:s=180x320:d=1.5",
        "-f", "lavfi", "-i", "sine=frequency=330:d=1.5",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac", "2", "-shortest", str(mono_mp4),
    ]
    assert subprocess.run(cmd_mo, capture_output=True, check=False).returncode == 0
    mono_stems = extract_template_audio_stems(mono_mp4, tmp_path / "stems_mono")
    assert mono_stems["has_audio"] is True
    assert Path(str(mono_stems["audio_path"])).is_file()
    assert mono_stems["bgm_path"] == ""


@pytest.mark.skipif(FFMPEG is None, reason="ffmpeg kurulu değil")
def test_stage19_caption_band_typography_and_alignment(tmp_path: Path) -> None:
    assert FFMPEG is not None
    frame = tmp_path / "orange_sub.jpg"
    glyphs = ",".join(
        f"drawbox=x={24 + i * 24}:y=224:w=16:h=28:color=#000000@1.0:t=2,"
        f"drawbox=x={26 + i * 24}:y=226:w=12:h=24:color=#FF7A00@1.0:t=fill"
        for i in range(6)
    )
    proc = subprocess.run(
        [FFMPEG, "-y", "-nostdin", "-f", "lavfi", "-i", "color=c=#1E293B:s=180x320:d=0.1", "-vf", glyphs, "-frames:v", "1", str(frame)],
        capture_output=True, check=False,
    )
    assert proc.returncode == 0
    band = detect_burned_caption_band([frame.read_bytes()])
    assert band["has_burned_captions"] is True
    assert band["caption_color"] == "#FF7A00"
    assert band["caption_size"] in {"lg", "xl"}
    assert band["caption_font"] in {"impact", "pop", "sans"}
    assert 4 <= int(str(band["caption_outline_px"])) <= 10
    assert band["mask_y_pct"] == band["detected_caption_y_pct"]

    base = _default_vision_dna(True, True, 1080, 1920, 30.0, 2, frames=[frame.read_bytes()])
    assert base["caption_uppercase"] is True
    merged = _merge_vision_payload(
        '{"detected_caption_y_pct": 55, "has_burned_captions": true, "mask_y_pct": 76}',
        base,
        3,
    )
    assert merged["mask_y_pct"] == 76
    assert merged["detected_caption_y_pct"] == 76


@pytest.mark.asyncio
async def test_stage19_elevenlabs_live_voices_and_adapter_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured_payloads: list[dict[str, object]] = []

    class _MockResp:
        def __init__(self, status_code: int, body: dict[str, object]) -> None:
            self.status_code = status_code
            self._body = body
            self.text = ""

        def json(self) -> dict[str, object]:
            return self._body

    class _MockClient:
        def __init__(self, timeout: float = 8.0) -> None:
            _ = timeout

        async def __aenter__(self) -> "_MockClient":
            return self

        async def __aexit__(self, *_a: object) -> None:
            return None

        async def get(self, _u: str, headers: dict[str, str], **_kw: object) -> _MockResp:
            assert headers["xi-api-key"] == "el_live_key_123"
            return _MockResp(200, {
                "voices": [
                    {"voice_id": "pre_1", "name": "Liam", "category": "premade"},
                    {"voice_id": "cln_1", "name": "Benim Sesim", "category": "cloned"},
                ]
            })

        async def post(self, _u: str, json: dict[str, object], **_kw: object) -> _MockResp:
            captured_payloads.append(json)
            import base64
            return _MockResp(200, {
                "audio_base64": base64.b64encode(b"ID3" + b"\x00" * 32).decode("ascii"),
                "alignment": {
                    "characters": ["O", "K"],
                    "character_start_times_seconds": [0.0, 0.1],
                    "character_end_times_seconds": [0.1, 0.2],
                },
            })

    monkeypatch.setattr(httpx, "AsyncClient", _MockClient)
    voices = await fetch_elevenlabs_voices("el_live_key_123", force_refresh=True)
    assert voices[0]["voice_id"] == "cln_1" and "Klonlu" in voices[0]["name"]
    assert voices[1]["voice_id"] == "pre_1"

    adapter = ElevenLabsAdapter("el_live_key_123")
    out_mp3 = tmp_path / "el_custom.mp3"
    timings = await adapter.generate_audio_with_timing(
        "OK", str(out_mp3), "cln_1",
        model_id="eleven_flash_v2_5",
        voice_settings={"stability": 0.35, "similarity_boost": 0.9, "style": 0.4, "speed": 1.15, "use_speaker_boost": False},
    )
    assert len(timings) == 1 and out_mp3.is_file()
    assert captured_payloads[-1]["model_id"] == "eleven_flash_v2_5"
    assert captured_payloads[-1]["voice_settings"] == {
        "stability": 0.35, "similarity_boost": 0.9, "style": 0.4, "speed": 1.15, "use_speaker_boost": False,
    }


@pytest.mark.asyncio
async def test_stage19_routes_elevenlabs_voices_and_tts_settings_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    db = Database(tmp_path / "s19.db")
    await db.init()
    repo = ChannelRepository(db)
    await repo.init_table()
    app = FastAPI()
    app.state.session_token = TOKEN
    app.state.db = db
    app.state.channel_repo = repo
    app.state.audio_cache = AudioCache(str(tmp_path / "acache"))
    app.include_router(channels_router, prefix="/api/v1")
    app.include_router(pipeline_router, prefix="/api/v1")

    class _DummyResp:
        status_code = 200
        text = ""

        def json(self) -> dict[str, object]:
            return {"voices": [{"voice_id": "cln_api", "name": "Studio Clone", "category": "cloned"}]}

    class _DummyClient:
        def __init__(self, timeout: float = 8.0) -> None:
            _ = timeout

        async def __aenter__(self) -> "_DummyClient":
            return self

        async def __aexit__(self, *_a: object) -> None:
            return None

        async def get(self, *_a: object, **_kw: object) -> _DummyResp:
            return _DummyResp()

    monkeypatch.setenv("ELEVENLABS_API_KEY", "el_route_key")
    real_client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
    monkeypatch.setattr("services.core.hustler.infrastructure.elevenlabs_voices.httpx.AsyncClient", _DummyClient)

    seen_calls: list[tuple[str, dict[str, float | bool] | None]] = []

    from services.core.hustler.infrastructure.timestamp_normalizer import WordTiming

    async def _fake_el_timing(
        text: str,
        output_path: str,
        voice_id: str,
        model_id: str = "eleven_multilingual_v2",
        voice_settings: dict[str, float | bool] | None = None,
    ) -> list[WordTiming]:
        _ = (text, voice_id)
        seen_calls.append((model_id, voice_settings))
        Path(output_path).write_bytes(b"ID3" + b"\x00" * 64)
        return [WordTiming(word="Test", start_ms=0, end_ms=500)]

    fake_adapter = ElevenLabsAdapter("el_route_key")
    monkeypatch.setattr(fake_adapter, "generate_audio_with_timing", _fake_el_timing)
    app.state.tts_port = fake_adapter

    try:
        async with real_client as client:
            unauth = await client.get("/api/v1/channels/elevenlabs/voices")
            assert unauth.status_code == 401

            auth_res = await client.get(
                "/api/v1/channels/elevenlabs/voices?refresh=true",
                headers={"Authorization": f"Bearer {TOKEN}"},
            )
            assert auth_res.status_code == 200
            assert auth_res.json()["configured"] is True
            assert auth_res.json()["voices"][0]["voice_id"] == "cln_api"

            chan = await repo.create("El Kanal", "https://youtube.com/@el", "Test")
            tpl = await repo.create_template(chan.id, "El Tpl", "", 6.0, slots=[{"slot_id": "s1", "label": "S1", "start_sec": 0.0, "end_sec": 6.0}], narration_script="Test")

            r1 = await client.post(
                f"/api/v1/channels/{chan.id}/templates/{tpl.id}/tts",
                headers={"Authorization": f"Bearer {TOKEN}"},
                json={"voice_id": "cln_api", "narration_script": "Test", "voice_settings": {"model_id": "eleven_multilingual_v2", "stability": 0.5, "similarity_boost": 0.75, "style": 0.0, "speed": 1.0, "use_speaker_boost": True}},
            )
            r2 = await client.post(
                f"/api/v1/channels/{chan.id}/templates/{tpl.id}/tts",
                headers={"Authorization": f"Bearer {TOKEN}"},
                json={"voice_id": "cln_api", "narration_script": "Test", "voice_settings": {"model_id": "eleven_flash_v2_5", "stability": 0.25, "similarity_boost": 0.9, "style": 0.5, "speed": 1.15, "use_speaker_boost": False}},
            )
            assert r1.status_code == 200 and r2.status_code == 200
            assert len(seen_calls) == 2
            assert seen_calls[0][0] == "eleven_multilingual_v2"
            assert seen_calls[1][0] == "eleven_flash_v2_5"
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_stage19_ready_audio_reuse_with_same_and_changed_voice_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import wave
    from services.core.hustler.api.routes import channel_render as cr_routes

    monkeypatch.chdir(tmp_path)
    db = Database(tmp_path / "s19_reuse.db")
    await db.init()
    repo = ChannelRepository(db)
    await repo.init_table()
    app = FastAPI()
    app.state.session_token = TOKEN
    app.state.db = db
    app.state.channel_repo = repo
    app.include_router(channels_router, prefix="/api/v1")

    wav_file = tmp_path / "cache_audio" / "reuse_el.wav"
    wav_file.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(wav_file), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * 32000)

    gen_calls = 0

    async def _fake_generate_audio(payload: object, _req: object) -> dict[str, object]:
        nonlocal gen_calls
        gen_calls += 1
        _ = payload
        ass_p = tmp_path / "cache_audio" / "reuse_el.ass"
        ass_p.write_text("[Events]\n", encoding="utf-8")
        return {
            "audio_path": str(wav_file),
            "ass_path": str(ass_p),
            "duration_seconds": 2.0,
            "has_real_alignment": False,
            "tts_mode": "elevenlabs",
        }

    class _FakeProc:
        returncode = 0

        def __init__(self, out_p: str) -> None:
            self._out_p = out_p

        async def communicate(self) -> tuple[bytes, bytes]:
            Path(self._out_p).write_bytes(b"\x00" * 128)
            return b"", b""

    async def _fake_exec(*cmd: str, **_kw: object) -> _FakeProc:
        return _FakeProc(cmd[-1])

    monkeypatch.setattr(cr_routes, "generate_audio", _fake_generate_audio)
    monkeypatch.setattr(shutil, "which", lambda _n: "ffmpeg")
    monkeypatch.setattr(asyncio, "create_subprocess_exec", _fake_exec)

    base_mp4 = tmp_path / "base.mp4"
    base_mp4.write_bytes(b"\x00" * 64)
    same_vs = {"model_id": "eleven_multilingual_v2", "stability": 0.4, "similarity_boost": 0.8, "style": 0.2, "speed": 1.05, "use_speaker_boost": True}
    diff_vs = {**same_vs, "stability": 0.85}

    try:
        chan = await repo.create("Reuse Kanal", "https://youtube.com/@reuse", "Test")
        tpl = await repo.create_template(
            chan.id, "Reuse Tpl", str(base_mp4), 4.0,
            slots=[{"slot_id": "s1", "label": "S1", "media_type": "image", "media_path": str(base_mp4), "start_sec": 0.0, "end_sec": 4.0}],
            narration_script="Hazır ses testi",
        )
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            r_tts = await client.post(
                f"/api/v1/channels/{chan.id}/templates/{tpl.id}/tts",
                headers={"Authorization": f"Bearer {TOKEN}"},
                json={"voice_id": "21m00Tcm4TlvDq8ikWAM", "narration_script": "Hazır ses testi", "voice_settings": same_vs},
            )
            assert r_tts.status_code == 200 and gen_calls == 1
            assert r_tts.json()["template"]["template_dna"]["voice_settings"]["stability"] == 0.4

            r_same = await client.post(
                f"/api/v1/channels/{chan.id}/templates/{tpl.id}/render",
                headers={"Authorization": f"Bearer {TOKEN}"},
                json={"voice_id": "21m00Tcm4TlvDq8ikWAM", "narration_script": "Hazır ses testi", "mode": "broll", "profile": "DRAFT", "voice_settings": same_vs},
            )
            assert r_same.status_code == 200 and gen_calls == 1

            r_diff = await client.post(
                f"/api/v1/channels/{chan.id}/templates/{tpl.id}/render",
                headers={"Authorization": f"Bearer {TOKEN}"},
                json={"voice_id": "21m00Tcm4TlvDq8ikWAM", "narration_script": "Hazır ses testi", "mode": "broll", "profile": "DRAFT", "voice_settings": diff_vs},
            )
            assert r_diff.status_code == 200 and gen_calls == 2
    finally:
        await db.close()
