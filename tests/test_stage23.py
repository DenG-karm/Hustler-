from __future__ import annotations

from collections.abc import AsyncIterator
import json
from pathlib import Path
import shutil
import subprocess
import wave

from fastapi import FastAPI
import httpx
import pytest
import pytest_asyncio

from services.core.hustler.api.routes.channels import router as channels_router
from services.core.hustler.api.routes.pipeline import router as pipeline_router
from services.core.hustler.db import Database
from services.core.hustler.infrastructure.event_broker import EventBroker
from services.core.hustler.infrastructure.llm_port import LLMResponse
from services.core.hustler.infrastructure.win_proc import win_popen_kwargs
from services.core.hustler.services.data_card_renderer import _is_redundant_subline, extract_metric_callout, render_data_card_png, render_scene_card_png
from services.core.hustler.services.pexels_client import fetch_pexels_vertical_video
from services.core.hustler.services.visual_asset_resolver import resolve_slots_visuals
from services.core.hustler.services.web_researcher import ResearchPack
from services.core.hustler.storage.channels import ChannelMediaAsset, ChannelRepository

TOKEN = "test-token-stage23"
pytestmark = pytest.mark.usefixtures("offline_channel_stats")


def test_stage23_real_ffmpeg_data_card_1080x1920(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    assert extract_metric_callout("Sıradan bir giriş cümlesi", []) is None
    callout = extract_metric_callout("Hata oranı yeni mimariyle %40 azaldı.", [])
    assert callout is not None and "%40" in callout[0]

    out = render_data_card_png("ch_card", "slot_2", callout[0], callout[1], "Doğrulanmış laboratuvar ölçümü")
    card_path = Path(out)
    assert card_path.is_file()
    raw = card_path.read_bytes()
    assert raw.startswith(b"\x89PNG\r\n\x1a\n")

    ffprobe = shutil.which("ffprobe")
    assert ffprobe is not None
    probe = subprocess.run(
        [ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "json", str(card_path)],
        capture_output=True, text=True, check=True, **win_popen_kwargs(),
    )
    streams = json.loads(probe.stdout)["streams"]
    assert streams[0]["width"] == 1080 and streams[0]["height"] == 1920


class _MockPexelsResp:
    def __init__(self, json_body: dict[str, object] | None = None, content: bytes = b"") -> None:
        self._json = json_body
        self.content = content

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, object]:
        assert self._json is not None
        return self._json


class _MockPexelsClient:
    def __init__(self, **_kw: object) -> None:
        pass

    async def __aenter__(self) -> "_MockPexelsClient":
        return self

    async def __aexit__(self, *_a: object) -> None:
        return None

    async def get(self, url: str, **_kw: object) -> _MockPexelsResp:
        if "api.pexels.com/videos/search" in url:
            return _MockPexelsResp(json_body={
                "videos": [{
                    "video_files": [
                        {"file_type": "video/mp4", "width": 1920, "height": 1080, "link": "https://cdn.example/wide.mp4"},
                        {"file_type": "video/mp4", "width": 1080, "height": 1920, "link": "https://cdn.example/vertical.mp4"},
                    ]
                }]
            })
        return _MockPexelsResp(content=b"ftypmp42" * 32)


@pytest.mark.asyncio
async def test_stage23_resolver_4_tiers_offset_slicing_pexels_and_ai(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PEXELS_API_KEY", "")
    assert await fetch_pexels_vertical_video("quantum physics lab", "ch23", "s1", api_key="") is None

    monkeypatch.setattr("services.core.hustler.services.pexels_client.httpx.AsyncClient", _MockPexelsClient)
    monkeypatch.setenv("PEXELS_API_KEY", "pexels_test_23")
    monkeypatch.setenv("GEMINI_API_KEY", "gem_test_23")

    async def _fake_ai(channel_id: str, slot_id: str, _prompt: str) -> tuple[str, str]:
        p = tmp_path / f"ai_{channel_id}_{slot_id}.png"
        p.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 120)
        return p.as_posix(), "gemini-test"

    monkeypatch.setattr("services.core.hustler.services.visual_asset_resolver.generate_slot_image_gemini", _fake_ai)

    long_clip = tmp_path / "broll_long.mp4"
    long_clip.write_bytes(b"mp4" * 20)
    assets = [
        ChannelMediaAsset(
            id="ast_1", channel_id="ch23", asset_kind="broll_video", label="Uzun Havuz Klibi",
            file_path=long_clip.as_posix(), tags=["kuantum", "laboratuvar"], duration_sec=20.0, has_audio=True,
        )
    ]
    slots: list[dict[str, object]] = [
        {"slot_id": "s1", "label": "Kanca", "beat_role": "hook", "start_sec": 0.0, "end_sec": 4.0, "subtitle": "Kuantum çipi başlıyor", "prompt": "quantum lab macro"},
        {"slot_id": "s2", "label": "Bağlam", "beat_role": "context", "start_sec": 4.0, "end_sec": 8.0, "subtitle": "Laboratuvar içinden ikinci kesit", "prompt": "laboratory close up"},
        {"slot_id": "s3", "label": "Kanıt", "beat_role": "proof", "start_sec": 8.0, "end_sec": 12.0, "subtitle": "Hata oranı %40 azaldı.", "prompt": "quantum data visualization"},
        {"slot_id": "s4", "label": "Kırılma", "beat_role": "twist", "start_sec": 12.0, "end_sec": 16.0, "subtitle": "Neon şehir gecesi görünümü", "prompt": "neon city vertical timelapse --ar 9:16"},
    ]
    resolved, summary = await resolve_slots_visuals("ch23", slots, assets, facts=[], mode="balanced", allow_ai_images=True)
    assert resolved[0]["visual_source"] == "pool" and resolved[0]["mediaOffsetSec"] == 0.0
    assert resolved[1]["visual_source"] == "pool" and resolved[1]["mediaOffsetSec"] == 4.0
    assert resolved[2]["visual_source"] == "data_card" and Path(str(resolved[2]["media_path"])).is_file()
    assert resolved[3]["visual_source"] == "pexels" and Path(str(resolved[3]["media_path"])).is_file()
    assert summary["pool"] == 2 and summary["data_card"] == 1 and summary["pexels"] == 1

    # Havuz ve Pexels yokken fast mode yalnız kancada AI görsel üretir
    monkeypatch.setenv("PEXELS_API_KEY", "")
    no_pool_slots: list[dict[str, object]] = [
        {"slot_id": "a1", "label": "Kanca", "beat_role": "hook", "start_sec": 0.0, "end_sec": 4.0, "subtitle": "İlk kanca", "prompt": "dramatic hook visual"},
        {"slot_id": "a2", "label": "Kapanış", "beat_role": "payoff_loop", "start_sec": 4.0, "end_sec": 8.0, "subtitle": "Sonuç cümlesi", "prompt": "closing shot"},
    ]
    fast_res, fast_sum = await resolve_slots_visuals(
        "ch23", no_pool_slots, [], facts=[], mode="fast", allow_ai_images=True, allow_scene_card_fallback=False
    )
    assert fast_res[0]["visual_source"] == "ai_image"
    assert not str(fast_res[1].get("media_path") or "")
    assert fast_sum["ai_image"] == 1


@pytest.mark.asyncio
async def test_stage23_short_pool_video_offset_stays_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PEXELS_API_KEY", "")
    short_clip = tmp_path / "broll_short.mp4"
    short_clip.write_bytes(b"mp4" * 20)
    assets = [
        ChannelMediaAsset(
            id="ast_short", channel_id="ch23s", asset_kind="broll_video", label="Kısa Havuz Klibi",
            file_path=short_clip.as_posix(), tags=["kuantum", "kısa"], duration_sec=3.0, has_audio=True,
        )
    ]
    slots: list[dict[str, object]] = [
        {"slot_id": "k1", "label": "Kanca", "beat_role": "hook", "start_sec": 0.0, "end_sec": 4.0, "subtitle": "Kuantum kısa sahne bir", "prompt": "quantum one"},
        {"slot_id": "k2", "label": "Kapanış", "beat_role": "payoff_loop", "start_sec": 4.0, "end_sec": 8.0, "subtitle": "Kuantum kısa sahne iki", "prompt": "quantum two"},
    ]
    resolved, summary = await resolve_slots_visuals("ch23s", slots, assets, facts=[], mode="balanced", allow_ai_images=False)
    assert resolved[0]["visual_source"] == "pool" and resolved[0]["mediaOffsetSec"] == 0.0
    assert resolved[1]["visual_source"] == "pool" and resolved[1]["mediaOffsetSec"] == 0.0
    assert summary["pool"] == 2


@pytest_asyncio.fixture
async def env23(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[tuple[FastAPI, Database, ChannelRepository]]:
    monkeypatch.chdir(tmp_path)
    db = Database(tmp_path / "s23.db")
    await db.init()
    repo = ChannelRepository(db)
    await repo.init_table()
    app = FastAPI()
    app.state.session_token = TOKEN
    app.state.db = db
    app.state.channel_repo = repo
    app.state.event_broker = EventBroker()
    app.state.running_jobs = {}
    app.include_router(channels_router, prefix="/api/v1")
    app.include_router(pipeline_router, prefix="/api/v1")
    try:
        yield app, db, repo
    finally:
        await db.close()


class _FakeProduce23Llm:
    api_key = "fake_23"

    async def generate_text(self, _prompt: str) -> LLMResponse:
        return LLMResponse(
            text=json.dumps({
                "scenes": [
                    {"subtitle": "Batarya verimi %60 arttı.", "visual_prompt": "battery lab macro --ar 9:16", "motionEffect": "zoom_in", "transition": "zoom"},
                    {"subtitle": "Şarj süresi yarıya indi.", "visual_prompt": "fast charger neon --ar 9:16", "motionEffect": "push_in", "transition": "cut"},
                ]
            }, ensure_ascii=False),
            prompt_tokens=10, completion_tokens=20, total_tokens=30,
        )


@pytest.mark.asyncio
async def test_stage23_auto_fill_produce_and_pexels_config(
    env23: tuple[FastAPI, Database, ChannelRepository], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _db, repo = env23
    monkeypatch.setattr("services.core.hustler.api.routes.channels._resolve_persist_env_path", lambda: tmp_path / ".env")
    chan = await repo.create("Tekno 23", "https://youtube.com/@tekno23", "Teknoloji")
    tpl = await repo.create_template(
        chan.id,
        "Taslak 23",
        "",
        duration_sec=10.0,
        slots=[
            {"slot_id": "s1", "label": "Kanıt", "beat_role": "proof", "start_sec": 0.0, "end_sec": 3.0, "subtitle": "Verimlilik %45 arttı.", "prompt": "efficiency graph"},
            {"slot_id": "s2", "label": "Bağlam", "beat_role": "context", "start_sec": 3.0, "end_sec": 7.0, "subtitle": "Laboratuvar sonuçları", "prompt": "battery lab"},
            {"slot_id": "s3", "label": "Kapanış", "beat_role": "payoff_loop", "start_sec": 7.0, "end_sec": 10.0, "subtitle": "Döngü sonu", "prompt": "tech horizon"},
        ],
    )

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        unauth = await client.post(f"/api/v1/channels/{chan.id}/templates/{tpl.id}/auto-fill-media", json={"mode": "fast"})
        assert unauth.status_code == 401

        fill = await client.post(
            f"/api/v1/channels/{chan.id}/templates/{tpl.id}/auto-fill-media",
            headers={"Authorization": f"Bearer {TOKEN}"},
            json={"mode": "fast", "allow_ai_images": False},
        )
        assert fill.status_code == 200
        f_body = fill.json()
        assert f_body["visual_summary"]["data_card"] >= 1
        assert all(s.get("media_path") for s in f_body["template"]["slots"])

        cfg_set = await client.post(
            "/api/v1/channels/system-config",
            headers={"Authorization": f"Bearer {TOKEN}"},
            json={"pexels_api_key": "aaaa_0000_1111"},
        )
        assert cfg_set.status_code == 200
        assert cfg_set.json()["pexels_configured"] is True
        assert cfg_set.json()["pexels_masked"] == "aaaa...1111"

    # produce adımı visual_summary doldurur
    app.state.chat_llm_port = _FakeProduce23Llm()
    monkeypatch.setenv("PEXELS_API_KEY", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")

    async def _fake_res(*_a: object, **_kw: object) -> ResearchPack:
        return ResearchPack(summary="Özet", facts=["Verim %60 arttı."], sources=[], provider="gemini_grounding")

    wav = tmp_path / "cache_audio" / "p23.wav"
    wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x01\x00" * 16000)

    async def _fake_aud(*_a: object, **_kw: object) -> dict[str, object]:
        ass = tmp_path / "cache_audio" / "p23.ass"
        ass.write_text("[Events]\n", encoding="utf-8")
        return {"audio_path": str(wav), "ass_path": str(ass), "duration_seconds": 10.0, "has_real_alignment": False, "subtitle_cues": [{"index": 1, "start_sec": 0.0, "end_sec": 5.0, "text": "Batarya verimi"}]}

    monkeypatch.setattr("services.core.hustler.services.autonomous_producer.run_web_research", _fake_res)
    monkeypatch.setattr("services.core.hustler.services.autonomous_producer.generate_audio", _fake_aud)

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        res = await client.post(
            f"/api/v1/channels/{chan.id}/produce",
            headers={"Authorization": f"Bearer {TOKEN}"},
            json={"prompt": "Batarya verimi nasıl arttı?", "duration_sec": 10.0, "mode": "balanced", "generate_audio": True},
        )
        assert res.status_code == 200
        job_id = str(res.json()["job_id"])
        if job_id in app.state.running_jobs:
            await app.state.running_jobs[job_id]
        poll = await client.get(f"/api/v1/channels/{chan.id}/produce/{job_id}", headers={"Authorization": f"Bearer {TOKEN}"})
        p_tpl = poll.json()["template"]
        assert p_tpl["template_dna"]["visual_summary"]["data_card"] >= 1
        assert any(s.get("media_path") for s in p_tpl["slots"])

        free_fill = await client.post(
            f"/api/v1/channels/{chan.id}/templates/free_draft_23/auto-fill-media",
            headers={"Authorization": f"Bearer {TOKEN}"},
            json={"mode": "fast", "allow_ai_images": False},
        )
        assert free_fill.status_code == 200
        assert free_fill.json()["template"]["id"] == "free_draft_23"


@pytest.mark.asyncio
async def test_stage23_scene_card_fallback_on_ai_429_fills_all_slots_with_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PEXELS_API_KEY", "")
    monkeypatch.setenv("GEMINI_API_KEY", "gem_429_test")

    ai_calls = 0

    async def _boom_ai(*_a: object) -> tuple[str, str]:
        nonlocal ai_calls
        ai_calls += 1
        raise RuntimeError("429 Too Many Requests RESOURCE_EXHAUSTED quota limit")

    monkeypatch.setattr("services.core.hustler.services.visual_asset_resolver.generate_slot_image_gemini", _boom_ai)

    async def _no_stock(*_a: object, **_kw: object) -> dict[int, tuple[str, float]]:
        return {}

    monkeypatch.setattr("services.core.hustler.services.visual_asset_resolver.fetch_yt_broll_clips", _no_stock)
    slots: list[dict[str, object]] = [
        {"slot_id": "s1", "label": "Kanca", "beat_role": "hook", "start_sec": 0.0, "end_sec": 3.0, "subtitle": "Neden herkes bunu atlıyor?", "prompt": "hook visual"},
        {"slot_id": "s2", "label": "Gerilim", "beat_role": "tension", "start_sec": 3.0, "end_sec": 6.0, "subtitle": "Asıl kırılma tam burada gizli", "prompt": "tension visual"},
        {"slot_id": "s3", "label": "Döngü", "beat_role": "payoff_loop", "start_sec": 6.0, "end_sec": 9.0, "subtitle": "Kısacası her şey bu detaya bağlı", "prompt": "loop visual"},
    ]
    warnings: list[str] = []
    resolved, summary = await resolve_slots_visuals("ch23_429", slots, [], facts=[], mode="balanced", allow_ai_images=True, warnings_out=warnings)
    assert ai_calls == 1
    assert len(resolved) == 3
    assert summary["data_card"] == 3
    for s in resolved:
        assert s["visual_source"] == "data_card"
        p = Path(str(s["media_path"]))
        assert p.is_file() and p.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    assert len(warnings) == 1
    assert "AI görsel kotası dolduğu için yedek sahne kartı kullanıldı" in warnings[0]
    assert "https://" not in warnings[0] and "429" not in warnings[0]


def test_stage23_scene_card_long_turkish_and_redundant_subline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    long_head = "Karanlık psikoloji manipülasyonlarının günlük hayatımızda neden hiç fark edilmediğini kanıtlıyoruz"
    assert _is_redundant_subline(long_head, "Karanlık psikoloji manipülasyonlarının günlük hayatımızda...") is True
    assert _is_redundant_subline(long_head, "Klinik deney bulgusu") is False

    out = render_scene_card_png("ch23_typo", "slot_long", "hook", long_head, subline=long_head[:30], scene_num=1)
    card_path = Path(out)
    assert card_path.is_file() and card_path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    ffprobe = shutil.which("ffprobe")
    assert ffprobe is not None
    probe = subprocess.run(
        [ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "json", str(card_path)],
        capture_output=True, text=True, check=True, **win_popen_kwargs(),
    )
    streams = json.loads(probe.stdout)["streams"]
    assert streams[0]["width"] == 1080 and streams[0]["height"] == 1920


@pytest.mark.asyncio
async def test_stage23_yt_broll_fills_slots_and_suppresses_ai_429_warning(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from services.core.hustler.services.yt_broll_client import _build_broll_query, _search_candidates_sync, fetch_yt_broll_clips
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PEXELS_API_KEY", "")
    monkeypatch.setenv("GEMINI_API_KEY", "gem_429_broll")
    assert _build_broll_query("video fikri") == ""
    assert _build_broll_query("Dramatic close-up vertical 9:16 key visual --ar 9:16", topic_hint="Silent Hill Townfall") == "Silent Hill Townfall cinematic trailer cutscene"
    assert _build_broll_query("Elden Ring boss savaşı --ar 9:16").endswith("cinematic trailer cutscene")
    assert _build_broll_query("Minecraft speedrun parkour --ar 9:16").endswith("no commentary gameplay")
    assert _build_broll_query("Kuantum çip laboratuvarı --ar 9:16").endswith("cinematic b-roll")

    class _FakeYdl:
        def __init__(self, opts: dict[str, object]) -> None:
            self.opts = opts

        def __enter__(self) -> "_FakeYdl":
            return self

        def __exit__(self, *_a: object) -> None:
            return None

        def prepare_filename(self, _info: object) -> str:
            return str(self.opts.get("outtmpl") or "")

        def extract_info(self, query_or_url: str, download: bool = False) -> dict[str, object]:
            if not download:
                return {"entries": [
                    {"id": "live1", "title": "Live Stream", "duration": 100, "is_live": True},
                    {"id": "badFps", "title": "RTX 5090 4K FPS Benchmark League of Legends", "duration": 120.0},
                    {"id": "vidA", "title": "Elden Ring Random Clip", "duration": 25.0, "url": "https://www.youtube.com/watch?v=vidA"},
                    {"id": "vidB", "title": "Garen Demacia Official Cinematic Trailer", "duration": 120.0, "url": "https://www.youtube.com/watch?v=vidB"},
                ]}
            dest = Path(str(self.opts["outtmpl"]))
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(b"MP4DATA" * 300)
            return {"requested_downloads": [{"filepath": str(dest)}]}

    monkeypatch.setattr("services.core.hustler.services.yt_broll_client.yt_dlp.YoutubeDL", _FakeYdl)
    ranked = _search_candidates_sync("Garen Demacia cinematic trailer cutscene")
    assert all(c[0] != "badFps" for c in ranked) and ranked[0][0] == "vidB"
    direct = await fetch_yt_broll_clips("ch23_yt", [(0, "Elden Ring boss fight", 3.0), (1, "Quantum processor chip", 3.0), (2, "Laser beam mirror", 3.0)], max_videos=2)
    assert len(direct) == 3 and Path(direct[0][0]).is_file() and Path(direct[0][0]).suffix == ".mp4"
    assert direct[2][1] > direct[0][1] or direct[2][0] != direct[0][0]

    async def _boom_ai(*_a: object) -> tuple[str, str]: raise RuntimeError("429 Too Many Requests https://generativelanguage.googleapis.com/v1beta/quota")
    monkeypatch.setattr("services.core.hustler.services.visual_asset_resolver.generate_slot_image_gemini", _boom_ai)
    slots: list[dict[str, object]] = [
        {"slot_id": "st1", "label": "Kanca", "beat_role": "hook", "start_sec": 0.0, "end_sec": 3.0, "subtitle": "İlk kare", "prompt": "quantum lab macro"},
        {"slot_id": "st2", "label": "Gelişme", "beat_role": "tension", "start_sec": 3.0, "end_sec": 6.0, "subtitle": "İkinci kare", "prompt": "gaming speedrun action"},
        {"slot_id": "st3", "label": "Döngü", "beat_role": "payoff_loop", "start_sec": 6.0, "end_sec": 9.0, "subtitle": "Son kare", "prompt": "silicon chip clean"},
    ]
    warnings: list[str] = []
    resolved, summary = await resolve_slots_visuals("ch23_yt", slots, [], facts=[], mode="balanced", allow_ai_images=True, warnings_out=warnings)
    assert summary["stock"] == 3 and warnings == [] and any(float(str(s["mediaOffsetSec"])) > 0.0 for s in resolved)
    assert all(s["media_type"] == "video" and s["visual_source"] == "stock" and s["keepTemplateAudio"] is False for s in resolved)


@pytest.mark.asyncio
async def test_stage23_replace_fallback_cards_and_single_slot_replace_api(env23: tuple[FastAPI, Database, ChannelRepository], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from services.core.hustler.services.yt_broll_client import _build_broll_query
    app, _db, repo = env23
    media_dir = tmp_path / "media"
    media_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("PEXELS_API_KEY", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    q = _build_broll_query("Garen'in kılıcı ve Demacia'nın gururu", topic_hint="League of Legends Garen hikayesi")
    assert "Garen" in q and "Demacia" in q and q.endswith("cinematic trailer cutscene") and "'" not in q and "’" not in q

    async def _fake_broll(_ch: str, queries: list[tuple[int, str, float]], **_kw: object) -> dict[int, tuple[str, float]]:
        p = media_dir / "garen.mp4"
        p.write_bytes(b"MP4" * 200)
        return {idx: (p.as_posix(), float(idx)) for idx, _q, _dur in queries}

    monkeypatch.setattr("services.core.hustler.services.visual_asset_resolver.fetch_yt_broll_clips", _fake_broll)
    card_path = media_dir / "scene_card_s1.png"
    card_path.write_bytes(b"\x89PNG\r\n\x1a\nCARD")
    slots: list[dict[str, object]] = [
        {"slot_id": "s1", "label": "Kanca", "beat_role": "hook", "media_type": "image", "visual_source": "data_card", "media_path": card_path.as_posix(), "start_sec": 0.0, "end_sec": 3.0, "subtitle": "Garen neden durdurulamaz?"},
        {"slot_id": "s2", "label": "Bağlam", "beat_role": "context", "media_type": "image", "visual_source": "data_card", "media_path": "media/channels/c1/scene_card_s2.png", "start_sec": 3.0, "end_sec": 6.0, "subtitle": "Demacia kalkanı kırılmaz"},
    ]
    _, sum_kept = await resolve_slots_visuals("ch23_garen", slots, [], replace_fallback_cards=False, topic_hint="League of Legends Garen")
    replaced, sum_rep = await resolve_slots_visuals("ch23_garen", slots, [], replace_fallback_cards=True, topic_hint="League of Legends Garen")
    assert sum_kept["data_card"] == 2 and sum_rep["stock"] == 2 and all(s["media_type"] == "video" for s in replaced)

    ch = await repo.create("LoL Kanalı", "https://youtube.com/@lol", "Oyun")
    tpl = await repo.create_template(ch.id, "Garen Klibi", "", duration_sec=6.0, slots=[
        {"slot_id": "r1", "label": "Kanca", "media_type": "video", "visual_source": "stock", "media_path": "media/channels/c/broll/yt_vidA_0.mp4", "start_sec": 0.0, "end_sec": 3.0, "prompt": "garen sword"},
        {"slot_id": "r2", "label": "Gelişme", "media_type": "video", "visual_source": "stock", "media_path": "media/channels/c/broll/yt_vidB_1.mp4", "start_sec": 3.0, "end_sec": 6.0, "prompt": "demacia wall"},
    ])
    seen_excl: list[set[str]] = []

    async def _fake_single(_ch: str, idx: int, q_txt: str, _dur: float, **_kw: object) -> tuple[str, float] | None:
        raw_ex = _kw.get("exclude_ids")
        seen_excl.append(set(raw_ex) if isinstance(raw_ex, (set, list, tuple)) else set())
        if "fail" in q_txt:
            return None
        p = media_dir / f"yt_vidC_{idx}.mp4"
        p.write_bytes(b"MP4" * 200)
        return p.as_posix(), 0.0
    monkeypatch.setattr("services.core.hustler.api.routes.channel_produce.fetch_single_yt_broll_clip", _fake_single)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        ok_res = await client.post(f"/api/v1/channels/{ch.id}/templates/{tpl.id}/slots/0/replace-media", json={"query": "Garen ultimate blade"}, headers={"Authorization": f"Bearer {TOKEN}"})
        err_res = await client.post(f"/api/v1/channels/{ch.id}/templates/{tpl.id}/slots/0/replace-media", json={"query": "fail query"}, headers={"Authorization": f"Bearer {TOKEN}"})
    assert ok_res.status_code == 200 and err_res.status_code == 503 and seen_excl[0] == {"vidA", "vidB"}
    res_slots = ok_res.json()["template"]["slots"]
    assert "yt_vidC_0.mp4" in res_slots[0]["media_path"] and res_slots[0]["prompt"] == "Garen ultimate blade" and res_slots[1]["media_path"] == "media/channels/c/broll/yt_vidB_1.mp4"
