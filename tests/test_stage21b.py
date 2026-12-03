from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
import shutil
import subprocess

from fastapi import FastAPI
import httpx
import pytest
import pytest_asyncio

from services.core.hustler.api.routes.channels import router as channels_router
from services.core.hustler.api.routes.pipeline import router as pipeline_router
from services.core.hustler.api.routes.channel_schemas import TemplateCreateRequest, TemplateFromUrlRequest, TemplateTtsRequest, TemplateUpdateRequest
from services.core.hustler.db import Database
from services.core.hustler.domain.models.profile import RenderProfile
from services.core.hustler.generators.subtitle_generator import AssDocument, SubtitleStyle
from services.core.hustler.generators.timeline_compiler import AudioMixSpec, SlotClip, TimelineCompiler
from services.core.hustler.infrastructure.timestamp_normalizer import WordTiming
from services.core.hustler.storage.channels import ChannelRepository

TOKEN = "test-token-stage21b"
FFMPEG = shutil.which("ffmpeg")
pytestmark = pytest.mark.usefixtures("offline_channel_stats")


def _ffmpeg_make_stereo_cut_video(path: Path) -> None:
    assert FFMPEG is not None
    cmd = [
        FFMPEG, "-y", "-nostdin",
        "-f", "lavfi", "-i", "color=c=navy:s=360x640:d=2.0",
        "-f", "lavfi", "-i", "color=c=crimson:s=360x640:d=2.0",
        "-f", "lavfi", "-i", "sine=frequency=220:d=4.0",
        "-f", "lavfi", "-i", "sine=frequency=550:d=4.0",
        "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v];[2:a][3:a]amerge=inputs=2[a]",
        "-map", "[v]", "-map", "[a]", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-c:a", "aac", "-shortest", str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, check=False, timeout=60)
    assert res.returncode == 0, res.stderr.decode("utf-8", errors="replace")[-1000:]


@pytest_asyncio.fixture
async def env21b(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[tuple[FastAPI, Database, ChannelRepository]]:
    monkeypatch.chdir(tmp_path)
    db = Database(tmp_path / "s21b.db")
    await db.init()
    repo = ChannelRepository(db)
    await repo.init_table()
    app = FastAPI()
    app.state.session_token = TOKEN
    app.state.db = db
    app.state.channel_repo = repo
    app.include_router(channels_router, prefix="/api/v1")
    app.include_router(pipeline_router, prefix="/api/v1")
    try:
        yield app, db, repo
    finally:
        await db.close()


@pytest.mark.skipif(FFMPEG is None, reason="ffmpeg kurulu değil")
def test_stage21b_compiler_never_includes_base_video_and_preserves_broll_audio(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    assert FFMPEG is not None
    base_mp4 = tmp_path / "source_base.mp4"
    _ffmpeg_make_stereo_cut_video(base_mp4)
    broll_mp4 = tmp_path / "user_broll.mp4"
    subprocess.run(
        [FFMPEG, "-y", "-f", "lavfi", "-i", "testsrc=s=320x568:d=2:r=30", "-f", "lavfi", "-i", "sine=frequency=330:d=2",
         "-pix_fmt", "yuv420p", "-shortest", str(broll_mp4)],
        capture_output=True, check=True,
    )
    voice_wav = tmp_path / "voice.wav"
    subprocess.run([FFMPEG, "-y", "-f", "lavfi", "-i", "sine=frequency=440:d=2", str(voice_wav)], capture_output=True, check=True)
    ass = tmp_path / "sub.ass"
    ass.write_text(AssDocument.generate([WordTiming(word="kanca", start_ms=0, end_ms=800)], SubtitleStyle()), encoding="utf-8")

    out_mp4 = tmp_path / "out.mp4"
    cmd = TimelineCompiler(RenderProfile.DRAFT).build(
        [SlotClip(0.0, 2.0, media=(str(broll_mp4),))],
        str(voice_wav), str(ass), str(out_mp4), 2.0,
        mode="broll", base_video=str(base_mp4),
        mix=AudioMixSpec(template_volume=0.5, voice_volume=1.0, template_available=True),
    )
    assert str(base_mp4) not in cmd
    assert str(broll_mp4) in cmd
    proc = subprocess.run(cmd, capture_output=True, check=False, timeout=60)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", errors="replace")[-1000:]
    assert out_mp4.is_file() and out_mp4.stat().st_size > 1000


@pytest.mark.skipif(FFMPEG is None, reason="ffmpeg kurulu değil")
@pytest.mark.asyncio
async def test_stage21b_real_deconstruct_recipe_instantiate_and_no_source_audio_bind(
    env21b: tuple[FastAPI, Database, ChannelRepository], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _db, repo = env21b
    src_mp4 = tmp_path / "src_viral.mp4"
    _ffmpeg_make_stereo_cut_video(src_mp4)
    chan = await repo.create("Reçete Kanalı", "https://youtube.com/@recipe", "Bilim")

    async def _fake_dl(*_a: object, **_kw: object) -> str:
        return str(src_mp4)

    monkeypatch.setattr("services.core.hustler.api.routes.channel_media._download_template_video", _fake_dl)

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        c_res = await client.post(
            f"/api/v1/channels/{chan.id}/templates",
            headers={"Authorization": f"Bearer {TOKEN}"},
            json={"title": "Kaynak Şablon", "base_video_path": str(src_mp4), "duration_sec": 4.0, "narration_script": "İlk cümle %50 hızlı mı? Ama son kapanış."},
        )
        assert c_res.status_code == 201, c_res.text
        tpl = c_res.json()["template"]
        assert tpl["mode"] == "broll"
        assert tpl["audio_path"] == ""
        assert tpl["bgm_path"] == ""

        dna = tpl["template_dna"]
        assert isinstance(dna.get("audio_profile"), dict) and dna["audio_profile"].get("rms_db") is not None
        assert isinstance(dna.get("waveform_peaks"), list) and len(dna["waveform_peaks"]) == 64
        recipe = dna.get("recipe")
        assert isinstance(recipe, dict)
        assert {"rhythm", "beats", "visual_language", "caption_dna", "audio_profile", "pace"}.issubset(recipe.keys())
        assert recipe["rhythm"]["scene_count"] == len(tpl["slots"]) >= 2

        d_res = await client.post(f"/api/v1/channels/{chan.id}/templates/{tpl['id']}/deconstruct", headers={"Authorization": f"Bearer {TOKEN}"})
        assert d_res.status_code == 200
        d_tpl = d_res.json()["template"]
        assert d_tpl["audio_path"] == "" and d_tpl["bgm_path"] == ""
        assert isinstance(d_tpl["template_dna"].get("recipe"), dict)

        u_res = await client.post(
            f"/api/v1/channels/{chan.id}/templates/from-url",
            headers={"Authorization": f"Bearer {TOKEN}"},
            json={"url": "https://youtube.com/shorts/abcdefghijk", "title": "URL Reçete", "mode": "blueprint"},
        )
        assert u_res.status_code == 201
        u_tpl = u_res.json()["template"]
        assert u_tpl["mode"] == "broll" and u_tpl["audio_path"] == "" and u_tpl["bgm_path"] == ""
        assert isinstance(u_tpl["template_dna"].get("recipe"), dict)

        unauth = await client.post(f"/api/v1/channels/{chan.id}/templates/{tpl['id']}/instantiate", json={"target_duration_sec": 20.0})
        assert unauth.status_code == 401

        inst = await client.post(
            f"/api/v1/channels/{chan.id}/templates/{tpl['id']}/instantiate",
            headers={"Authorization": f"Bearer {TOKEN}"},
            json={"title": "Temiz Reçete Projesi", "target_duration_sec": 20.0},
        )
        assert inst.status_code == 200, inst.text
        body = inst.json()
        new_tpl = body["template"]
        assert new_tpl["base_video_path"] == ""
        assert new_tpl["mode"] == "broll"
        assert new_tpl["audio_path"] == ""
        assert new_tpl["bgm_path"] == ""
        assert abs(float(new_tpl["duration_sec"]) - 20.0) <= 0.2
        assert all(not s["media_path"] and not s["media_path_b"] and not s["reference_frame"] for s in new_tpl["slots"])
        assert abs(float(new_tpl["slots"][-1]["end_sec"]) - 20.0) <= 0.2
        assert new_tpl["subtitle_style"]["font"] == recipe["caption_dna"]["font"]
        assert new_tpl["subtitle_style"]["color"] == recipe["caption_dna"]["color"]
        assert new_tpl["subtitle_style"]["mask_source_caption"] is False


@pytest.mark.asyncio
async def test_stage21b_db_migration_and_schema_mode_normalization(env21b: tuple[FastAPI, Database, ChannelRepository]) -> None:
    _app, db, repo = env21b
    chan = await repo.create("Göç Kanalı", "https://youtube.com/@mig", "Test")
    await db.execute_write(
        """
        INSERT INTO channel_templates (
            id, channel_id, title, base_video_path, duration_sec, slots_json, created_at, updated_at, mode
        ) VALUES ('tpl_legacy_bp', ?, 'Eski Blueprint', 'ref.mp4', 12.0, '[]', 1.0, 1.0, 'blueprint');
        """,
        (chan.id,),
    )
    await repo.init_table()
    migrated = await repo.get_template(chan.id, "tpl_legacy_bp")
    assert migrated is not None and migrated.mode == "broll"

    assert TemplateCreateRequest(title="A", mode="blueprint").mode == "broll"  # type: ignore[arg-type]
    assert TemplateUpdateRequest(mode="blueprint").mode == "broll"  # type: ignore[arg-type]
    assert TemplateTtsRequest(mode="blueprint").mode == "broll"  # type: ignore[arg-type]
    assert TemplateFromUrlRequest(url="https://youtube.com/shorts/12345678901", mode="blueprint").mode == "broll"  # type: ignore[arg-type]


def test_stage21b_instantiate_14_scenes_scales_to_5s_without_invalid_slots() -> None:
    from services.core.hustler.services.format_recipe import instantiate_recipe

    ratios = [round(1.0 / 14.0, 4)] * 14
    beats = [{"role": "hook" if i == 0 else ("payoff_loop" if i == 13 else "context"), "ratio": ratios[i]} for i in range(14)]
    visuals = [{"shot_type": "dynamic_clip", "motion": "zoom_in", "transition": "cut", "layout": "fullscreen"} for _ in range(14)]
    recipe: dict[str, object] = {
        "rhythm": {"total_sec": 28.0, "scene_count": 14, "avg_cut_sec": 2.0, "first_cut_sec": 2.0, "cut_ratios": ratios},
        "beats": beats,
        "visual_language": visuals,
        "caption_dna": {"font": "impact", "color": "#FFE600", "yPct": 80, "bgMode": "box"},
    }
    slots, _ = instantiate_recipe(recipe, target_duration_sec=5.0)
    assert len(slots) == 10
    assert slots[0]["beat_role"] == "hook"
    assert slots[-1]["beat_role"] == "payoff_loop"
    assert slots[-1]["end_sec"] == 5.0
    prev_end = 0.0
    for s in slots:
        st = float(str(s["start_sec"]))
        en = float(str(s["end_sec"]))
        assert 0.0 <= st < en <= 5.0
        assert round(en - st, 2) >= 0.5
        assert st == prev_end
        prev_end = en

