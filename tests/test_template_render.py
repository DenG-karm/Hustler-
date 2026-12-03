from __future__ import annotations

from collections.abc import AsyncGenerator, AsyncIterator
from pathlib import Path
import asyncio
import shutil

from fastapi import FastAPI
import httpx
import pytest
import pytest_asyncio

from services.core.hustler.api.routes.channels import router as channels_router
from services.core.hustler.api.routes.pipeline import router as pipeline_router
from services.core.hustler.db import Database
from services.core.hustler.storage.channels import ChannelRepository

TOKEN = "test-token-render"
pytestmark = pytest.mark.usefixtures("offline_channel_stats")


class _FakeFfmpegProc:
    def __init__(self, output_path: str, returncode: int) -> None:
        self._output_path = output_path
        self.returncode = returncode

    async def communicate(self) -> tuple[bytes, bytes]:
        if self.returncode == 0:
            Path(self._output_path).write_bytes(b"\x00" * 64)
        return b"", b"fake ffmpeg diagnostics"


def _patch_ffmpeg(monkeypatch: pytest.MonkeyPatch, returncode: int, seen: list[list[str]]) -> None:
    async def fake_exec(*cmd: str, **kwargs: object) -> _FakeFfmpegProc:
        seen.append(list(cmd))
        return _FakeFfmpegProc(cmd[-1], returncode)

    monkeypatch.setattr(shutil, "which", lambda _name: "ffmpeg")
    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)


@pytest_asyncio.fixture
async def render_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[FastAPI, ChannelRepository, Path]]:
    monkeypatch.chdir(tmp_path)
    db = Database(tmp_path / "render.db")
    await db.init()
    repo = ChannelRepository(db)
    await repo.init_table()
    app = FastAPI()
    app.state.session_token = TOKEN
    app.state.db = db
    app.state.channel_repo = repo
    app.include_router(channels_router, prefix="/api/v1")
    app.include_router(pipeline_router, prefix="/api/v1")
    base = tmp_path / "base.mp4"
    base.write_bytes(b"\x00" * 64)
    try:
        yield app, repo, base
    finally:
        await db.close()


async def _create_template(
    client: httpx.AsyncClient, repo: ChannelRepository, base: Path, slots: list[dict[str, object]] | None = None
) -> tuple[str, str]:
    chan = await repo.create("Render Kanalı", "https://youtube.com/@render", "Teknoloji")
    res = await client.post(
        f"/api/v1/channels/{chan.id}/templates",
        json={
            "title": "Render Şablonu",
            "base_video_path": str(base),
            "duration_sec": 15.0,
            "slots": slots or [],
        },
        headers={"Authorization": f"Bearer {TOKEN}"},
    )
    assert res.status_code == 201
    return chan.id, str(res.json()["template"]["id"])


def _split_slot(media_a: Path, media_b: Path) -> dict[str, object]:
    return {
        "slot_id": "slot_1",
        "label": "#1 Zıtlık A",
        "layout": "split_vertical",
        "media_type": "image",
        "media_path": str(media_a),
        "media_type_b": "video",
        "media_path_b": str(media_b),
        "start_sec": 0.0,
        "end_sec": 5.0,
    }


def _slot_img(base: Path) -> list[dict[str, object]]:
    img = base.parent / "slot_media.png"
    if not img.is_file():
        img.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)
    return [{"slot_id": "s1", "label": "#1 Kanca", "media_type": "image", "media_path": str(img), "start_sec": 0.0, "end_sec": 15.0, "layout": "fullscreen"}]


@pytest.mark.asyncio
async def test_render_success_returns_real_output(
    render_env: tuple[FastAPI, ChannelRepository, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    app, repo, base = render_env
    seen: list[list[str]] = []
    _patch_ffmpeg(monkeypatch, 0, seen)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        chan_id, tpl_id = await _create_template(client, repo, base, _slot_img(base))
        res = await client.post(
            f"/api/v1/channels/{chan_id}/templates/{tpl_id}/render",
            json={"voice_id": "21m00Tcm4TlvDq8ikWAM", "profile": "DRAFT", "mode": "blueprint"},
            headers={"Authorization": f"Bearer {TOKEN}"},
        )
    assert res.status_code == 200
    body = res.json()
    assert body["template"]["mode"] == "broll"
    assert str(base) not in seen[0]
    assert body["rendered_output_path"].endswith("_reels.mp4")
    assert [cmd[-1] for cmd in seen] == [body["rendered_output_path"]]
    assert Path(body["rendered_output_path"]).stat().st_size > 0


@pytest.mark.asyncio
async def test_render_ffmpeg_failure_is_reported_without_fake_file(
    render_env: tuple[FastAPI, ChannelRepository, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    app, repo, base = render_env
    _patch_ffmpeg(monkeypatch, 1, [])
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        chan_id, tpl_id = await _create_template(client, repo, base, _slot_img(base))
        res = await client.post(
            f"/api/v1/channels/{chan_id}/templates/{tpl_id}/render",
            json={"voice_id": "21m00Tcm4TlvDq8ikWAM", "profile": "DRAFT", "mode": "broll"},
            headers={"Authorization": f"Bearer {TOKEN}"},
        )
    assert res.status_code == 500
    assert "FFmpeg render başarısız" in res.json()["detail"]
    assert not list(Path("renders").glob("*.mp4"))


@pytest.mark.asyncio
async def test_render_without_ffmpeg_returns_503(
    render_env: tuple[FastAPI, ChannelRepository, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    app, repo, base = render_env
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        chan_id, tpl_id = await _create_template(client, repo, base, _slot_img(base))
        res = await client.post(
            f"/api/v1/channels/{chan_id}/templates/{tpl_id}/render",
            json={"voice_id": "21m00Tcm4TlvDq8ikWAM", "profile": "DRAFT", "mode": "broll"},
            headers={"Authorization": f"Bearer {TOKEN}"},
        )
    assert res.status_code == 503
    assert "FFmpeg bulunamadı" in res.json()["detail"]


@pytest.mark.asyncio
async def test_split_slot_persists_second_media(
    render_env: tuple[FastAPI, ChannelRepository, Path]
) -> None:
    app, repo, base = render_env
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        chan_id, _ = await _create_template(client, repo, base, [_split_slot(base, base)])
        res = await client.get(
            f"/api/v1/channels/{chan_id}/templates", headers={"Authorization": f"Bearer {TOKEN}"}
        )
    slot = res.json()["templates"][0]["slots"][0]
    assert slot["layout"] == "split_vertical"
    assert slot["media_path_b"] == str(base)
    assert slot["media_type_b"] == "video"


@pytest.mark.asyncio
async def test_broll_mode_uses_only_slot_media_including_zone_b(
    render_env: tuple[FastAPI, ChannelRepository, Path], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app, repo, base = render_env
    media_a, media_b = tmp_path / "a.png", tmp_path / "b.mp4"
    media_a.write_bytes(b"\x00" * 64)
    media_b.write_bytes(b"\x00" * 64)
    seen: list[list[str]] = []
    _patch_ffmpeg(monkeypatch, 0, seen)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        chan_id, tpl_id = await _create_template(client, repo, base, [_split_slot(media_a, media_b)])
        res = await client.post(
            f"/api/v1/channels/{chan_id}/templates/{tpl_id}/render",
            json={"voice_id": "21m00Tcm4TlvDq8ikWAM", "profile": "DRAFT", "mode": "broll"},
            headers={"Authorization": f"Bearer {TOKEN}"},
        )
    assert res.status_code == 200
    cmd = seen[0]
    assert str(media_a) in cmd and str(media_b) in cmd
    assert str(base) not in cmd


@pytest.mark.asyncio
async def test_broll_mode_without_slot_media_returns_422(
    render_env: tuple[FastAPI, ChannelRepository, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    app, repo, base = render_env
    _patch_ffmpeg(monkeypatch, 0, [])
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        chan_id, tpl_id = await _create_template(client, repo, base)
        res = await client.post(
            f"/api/v1/channels/{chan_id}/templates/{tpl_id}/render",
            json={"voice_id": "21m00Tcm4TlvDq8ikWAM", "profile": "DRAFT", "mode": "broll"},
            headers={"Authorization": f"Bearer {TOKEN}"},
        )
    assert res.status_code == 422
    assert "sahne medyası" in res.json()["detail"]


@pytest.mark.asyncio
async def test_render_writes_ass_with_studio_subtitle_style(
    render_env: tuple[FastAPI, ChannelRepository, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    app, repo, base = render_env
    _patch_ffmpeg(monkeypatch, 0, [])
    style = {"font": "impact", "size": "xl", "color": "#FFE600", "yPct": 80, "bgMode": "box"}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        chan_id, tpl_id = await _create_template(client, repo, base, _slot_img(base))
        res = await client.post(
            f"/api/v1/channels/{chan_id}/templates/{tpl_id}/render",
            json={"voice_id": "21m00Tcm4TlvDq8ikWAM", "profile": "DRAFT", "mode": "broll", "subtitle_style": style},
            headers={"Authorization": f"Bearer {TOKEN}"},
        )
        bad = await client.post(
            f"/api/v1/channels/{chan_id}/templates/{tpl_id}/render",
            json={"profile": "DRAFT", "subtitle_style": {**style, "color": "red"}},
            headers={"Authorization": f"Bearer {TOKEN}"},
        )
    assert res.status_code == 200
    ass = Path(res.json()["ass_path"]).read_text(encoding="utf-8")
    assert "Impact,112,&H0000E6FF&" in ass
    assert "\\an5\\pos(540,1536)" in ass
    assert bad.status_code == 422


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg kurulu değil")
@pytest.mark.asyncio
async def test_render_endpoint_produces_real_video_with_real_ffmpeg(
    render_env: tuple[FastAPI, ChannelRepository, Path], tmp_path: Path
) -> None:
    import subprocess

    app, repo, base = render_env
    ffmpeg = str(shutil.which("ffmpeg"))
    a, c = tmp_path / "a.png", tmp_path / "c.mp4"
    subprocess.run([ffmpeg, "-y", "-f", "lavfi", "-i", "color=c=red:s=320x568:d=1", "-frames:v", "1", str(a)], capture_output=True, check=True)
    subprocess.run([ffmpeg, "-y", "-f", "lavfi", "-i", "testsrc=s=320x568:d=2:r=30", "-pix_fmt", "yuv420p", str(c)], capture_output=True, check=True)
    slots: list[dict[str, object]] = [
        {"slot_id": "s1", "label": "#1 Kanca", "media_type": "image", "media_path": str(a), "start_sec": 0.0, "end_sec": 3.0,
         "layout": "fullscreen", "motionEffect": "zoom_in", "transition": "cut"},
        {"slot_id": "s2", "label": "#2 Zıtlık", "media_type": "image", "media_path": str(a), "media_type_b": "video",
         "media_path_b": str(c), "start_sec": 3.0, "end_sec": 6.0, "layout": "split_vertical", "transition": "whip_left"},
    ]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        chan_id, tpl_id = await _create_template(client, repo, base, slots)
        res = await client.post(
            f"/api/v1/channels/{chan_id}/templates/{tpl_id}/render",
            json={"voice_id": "21m00Tcm4TlvDq8ikWAM", "profile": "DRAFT", "mode": "broll",
                  "subtitle_style": {"font": "sans", "size": "md", "color": "#FFFFFF", "yPct": 80, "bgMode": "outline"}},
            headers={"Authorization": f"Bearer {TOKEN}"},
        )
    assert res.status_code == 200, res.text
    out = Path(res.json()["rendered_output_path"])
    assert out.is_file() and out.stat().st_size > 1000


@pytest.mark.asyncio
async def test_render_final_hardware_encoder_falls_back_to_libx264(
    render_env: tuple[FastAPI, ChannelRepository, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    import services.core.hustler.api.routes.channels as ch_routes

    app, repo, base = render_env
    seen: list[list[str]] = []

    async def fake_resolve_encoder(_profile: str, _request: object = None) -> str:
        return "h264_nvenc"

    async def fake_exec(*cmd: str, **kwargs: object) -> _FakeFfmpegProc:
        args = list(cmd)
        seen.append(args)
        rc = 1 if "h264_nvenc" in args else 0
        return _FakeFfmpegProc(cmd[-1], rc)

    monkeypatch.setattr(ch_routes, "_resolve_active_encoder", fake_resolve_encoder)
    monkeypatch.setattr(shutil, "which", lambda _name: "ffmpeg")
    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        chan_id, tpl_id = await _create_template(client, repo, base, _slot_img(base))
        res = await client.post(
            f"/api/v1/channels/{chan_id}/templates/{tpl_id}/render",
            json={"voice_id": "21m00Tcm4TlvDq8ikWAM", "profile": "FINAL", "mode": "broll"},
            headers={"Authorization": f"Bearer {TOKEN}"},
        )
    assert res.status_code == 200, res.text
    assert len(seen) == 2
    assert "h264_nvenc" in seen[0]
    assert "libx264" in seen[1]


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg kurulu değil")
@pytest.mark.asyncio
async def test_async_render_job_emits_completed_and_persists_output(
    render_env: tuple[FastAPI, ChannelRepository, Path], tmp_path: Path
) -> None:
    import json
    import subprocess
    from services.core.hustler.infrastructure.event_broker import EventBroker

    app, repo, base = render_env
    broker = EventBroker()
    app.state.event_broker = broker
    app.state.running_jobs = {}

    ffmpeg = str(shutil.which("ffmpeg"))
    a, c = tmp_path / "slot_a.png", tmp_path / "slot_c.mp4"
    subprocess.run([ffmpeg, "-y", "-f", "lavfi", "-i", "color=c=blue:s=320x568:d=1", "-frames:v", "1", str(a)], capture_output=True, check=True)
    subprocess.run([ffmpeg, "-y", "-f", "lavfi", "-i", "testsrc=s=320x568:d=1:r=30", "-pix_fmt", "yuv420p", str(c)], capture_output=True, check=True)
    slots: list[dict[str, object]] = [
        {"slot_id": "s1", "label": "#1 Kanca", "media_type": "image", "media_path": str(a), "start_sec": 0.0, "end_sec": 1.0,
         "layout": "fullscreen", "motionEffect": "zoom_in", "transition": "cut"},
        {"slot_id": "s2", "label": "#2 Zıtlık", "media_type": "video", "media_path": str(c), "start_sec": 1.0, "end_sec": 2.0,
         "layout": "fullscreen", "transition": "cut"},
    ]

    sub = broker.subscribe()
    handshake = await anext(sub)
    assert "connected" in handshake

    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            chan_id, tpl_id = await _create_template(client, repo, base, slots)
            res = await client.post(
                f"/api/v1/channels/{chan_id}/templates/{tpl_id}/render-job",
                json={"voice_id": "21m00Tcm4TlvDq8ikWAM", "profile": "DRAFT", "mode": "broll"},
                headers={"Authorization": f"Bearer {TOKEN}"},
            )
            assert res.status_code == 202, res.text
            body = res.json()
            job_id = str(body["job_id"])
            assert job_id

            task = app.state.running_jobs.get(job_id)
            if task is not None:
                await task

            completed_payload: dict[str, object] | None = None
            for _ in range(50):
                raw_evt = await asyncio.wait_for(anext(sub), timeout=5.0)
                if raw_evt.startswith("data: "):
                    parsed = json.loads(raw_evt[6:])
                    if parsed.get("event") == "job_completed":
                        completed_payload = parsed
                        break

            assert completed_payload is not None
            assert completed_payload["job_id"] == job_id
            out_path = Path(str(body["output_path"]))
            assert out_path.is_file() and out_path.stat().st_size > 1000

            tpl_res = await client.get(
                f"/api/v1/channels/{chan_id}/templates",
                headers={"Authorization": f"Bearer {TOKEN}"},
            )
            assert tpl_res.status_code == 200
            matched = [t for t in tpl_res.json()["templates"] if t["id"] == tpl_id]
            assert matched and matched[0]["rendered_output_path"] == body["output_path"]
    finally:
        if isinstance(sub, AsyncGenerator):
            await sub.aclose()


@pytest.mark.asyncio
async def test_sync_ass_preserves_real_alignment_and_tts_scales_slots(
    render_env: tuple[FastAPI, ChannelRepository, Path], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from services.core.hustler.api.routes.channel_render import _sync_slot_subtitles_to_ass
    from services.core.hustler.api.routes.channel_schemas import TemplateTtsRequest

    ass_target = tmp_path / "real_el.ass"
    real_content = "[Events]\nDialogue: 0,0:00:00.00,0:00:01.00,Default,,0,0,0,,GERÇEK\n"
    ass_target.write_text(real_content, encoding="utf-8")
    _sync_slot_subtitles_to_ass(
        [{"slot_id": "s1", "start_sec": 0.0, "end_sec": 4.0, "subtitle": "Eski slot metni"}],
        str(ass_target),
        4.0,
        TemplateTtsRequest(),
        has_real_alignment=True,
    )
    assert ass_target.read_text(encoding="utf-8") == real_content

    # ElevenLabs key set olsa bile fallback (has_real_alignment=False) modunda slot altyazısı yazılabilmeli
    monkeypatch.setenv("ELEVENLABS_API_KEY", "el_key_fallback_case")
    ass_fallback = tmp_path / "fallback.ass"
    _sync_slot_subtitles_to_ass(
        [{"slot_id": "s1", "start_sec": 0.0, "end_sec": 4.0, "subtitle": "Yedek WAV metni"}],
        str(ass_fallback),
        4.0,
        TemplateTtsRequest(),
        has_real_alignment=False,
    )
    assert "Dialogue:" in ass_fallback.read_text(encoding="utf-8")
    assert "Yedek" in ass_fallback.read_text(encoding="utf-8")

    app, repo, base = render_env
    async def _fake_gen_audio(_payload: object, _req: object) -> dict[str, object]:
        wav = tmp_path / "cache_audio" / "tts_scaled.wav"
        wav.parent.mkdir(parents=True, exist_ok=True)
        wav.write_bytes(b"RIFF" + b"\x00" * 64)
        return {"audio_path": str(wav), "ass_path": str(ass_target), "duration_seconds": 24.0, "has_real_alignment": True}

    monkeypatch.setattr("services.core.hustler.api.routes.channel_render.generate_audio", _fake_gen_audio)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        chan_id, tpl_id = await _create_template(
            client,
            repo,
            base,
            slots=[
                {"slot_id": "s1", "label": "S1", "start_sec": 0.0, "end_sec": 6.0},
                {"slot_id": "s2", "label": "S2", "start_sec": 6.0, "end_sec": 12.0},
            ],
        )
        res = await client.post(
            f"/api/v1/channels/{chan_id}/templates/{tpl_id}/tts",
            json={"narration_script": "Yeni uzun seslendirme metni.", "voice_id": "21m00Tcm4TlvDq8ikWAM"},
            headers={"Authorization": f"Bearer {TOKEN}"},
        )
    assert res.status_code == 200
    body = res.json()
    assert body["duration_seconds"] == 24.0
    assert body["template"]["duration_sec"] == 24.0
    assert body["template"]["slots"][-1]["end_sec"] == 24.0
    assert body["template"]["slots"][0]["end_sec"] == 12.0


def test_versioned_reels_output_replaces_previous_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import time
    from services.core.hustler.api.routes.channel_render import _next_reels_output_path

    monkeypatch.chdir(tmp_path)
    p1 = _next_reels_output_path("tpl_v1")
    Path(p1).parent.mkdir(parents=True, exist_ok=True)
    Path(p1).write_bytes(b"old")
    time.sleep(0.01)
    p2 = _next_reels_output_path("tpl_v1")
    assert p1.endswith("_reels.mp4") and p2.endswith("_reels.mp4")
    assert p1 != p2
    assert not Path(p1).exists()


@pytest.mark.asyncio
async def test_stage18_reuses_ready_audio_preserves_slots_and_syncs_cues_and_win_proc(
    render_env: tuple[FastAPI, ChannelRepository, Path], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import subprocess
    import sys
    import wave
    from services.core.hustler.infrastructure.win_proc import WIN_NO_WINDOW, win_popen_kwargs

    app, repo, base = render_env
    seen: list[list[str]] = []
    _patch_ffmpeg(monkeypatch, 0, seen)

    ready_wav = tmp_path / "cache_audio" / "ready_6s.wav"
    ready_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(ready_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * (16000 * 6))

    gen_calls = 0

    async def _fail_if_called(*_args: object, **_kwargs: object) -> dict[str, object]:
        nonlocal gen_calls
        gen_calls += 1
        return {}

    monkeypatch.setattr("services.core.hustler.services.template_render_prep.generate_audio", _fail_if_called)

    slots: list[dict[str, object]] = [
        {"slot_id": "s1", "label": "#1 Kanca", "media_type": "image", "media_path": str(base), "start_sec": 0.0, "end_sec": 7.5},
        {"slot_id": "s2", "label": "#2 Final", "media_type": "image", "media_path": str(base), "start_sec": 7.5, "end_sec": 15.0},
    ]
    cues: list[dict[str, object]] = [
        {
            "index": 1,
            "start_sec": 1.0,
            "end_sec": 4.0,
            "text": "Özel sahne",
            "words": [
                {"w": "Özel", "s": 1.0, "e": 2.2},
                {"w": "sahne", "s": 2.2, "e": 4.0},
            ],
        },
    ]
    chan = await repo.create("Stage18", "https://youtube.com/@stage18", "Teknoloji")
    tpl = await repo.create_template(
        channel_id=chan.id,
        title="Master Kurgu",
        base_video_path=str(base),
        duration_sec=15.0,
        slots=slots,
        narration_script="Özel sahne",
    )
    await repo.update_template(
        chan.id,
        tpl.id,
        voice_id="21m00Tcm4TlvDq8ikWAM",
        audio_path=str(ready_wav),
        ass_path=str(tmp_path / "cache_audio" / "edited.ass"),
        subtitle_cues=cues,
    )

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        res = await client.post(
            f"/api/v1/channels/{chan.id}/templates/{tpl.id}/render-job",
            json={"voice_id": "21m00Tcm4TlvDq8ikWAM", "narration_script": "Özel sahne", "profile": "DRAFT", "mode": "broll"},
            headers={"Authorization": f"Bearer {TOKEN}"},
        )
    assert res.status_code == 202, res.text
    task = app.state.running_jobs.get(str(res.json()["job_id"]))
    if task is not None:
        await task

    assert gen_calls == 0
    assert seen
    last_t_idx = len(seen[0]) - 1 - seen[0][::-1].index("-t")
    assert seen[0][last_t_idx + 1] == "15.000"
    saved = await repo.get_template(chan.id, tpl.id)
    assert saved is not None and saved.duration_sec == 15.0 and saved.slots[-1]["end_sec"] == 15.0

    ass_txt = Path(str(res.json()["ass_path"])).read_text(encoding="utf-8")
    assert "Özel" in ass_txt and "sahne" in ass_txt and "0:00:04.00" in ass_txt

    if sys.platform == "win32":
        assert WIN_NO_WINDOW == subprocess.CREATE_NO_WINDOW
        assert win_popen_kwargs() == {"creationflags": subprocess.CREATE_NO_WINDOW}


