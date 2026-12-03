import pytest
import pytest_asyncio
from collections.abc import AsyncIterator
from pathlib import Path
from fastapi import FastAPI
import httpx

from services.core.hustler.api.routes.channels import router as channels_router
from services.core.hustler.api.routes.discovery import router as discovery_router
from services.core.hustler.api.routes.pipeline import router as pipeline_router
from services.core.hustler.db import Database
from services.core.hustler.storage.cache import YouTubeCache
from services.core.hustler.storage.channels import ChannelRepository
from services.core.hustler.storage.scripts import ScriptRepository

TOKEN = "test-token-channels"
pytestmark = pytest.mark.usefixtures("offline_channel_stats")


@pytest_asyncio.fixture
async def temp_db(tmp_path: Path) -> AsyncIterator[Database]:
    db_file = tmp_path / "test_channels.db"
    db = Database(db_file)
    await db.init()
    try:
        yield db
    finally:
        await db.close()


@pytest_asyncio.fixture
async def channel_repo(temp_db: Database) -> ChannelRepository:
    repo = ChannelRepository(temp_db)
    await repo.init_table()
    return repo


@pytest.mark.asyncio
async def test_channel_repository_crud(channel_repo: ChannelRepository) -> None:
    # 1. Create channel
    chan = await channel_repo.create(
        name="Tarih & Gizem Shorts",
        channel_url="https://youtube.com/@tarihgizem",
        description="Kadim sırlar ve belgesel kurguları",
    )
    assert chan.id.startswith("chn_")
    assert chan.name == "Tarih & Gizem Shorts"
    assert chan.channel_url == "https://youtube.com/@tarihgizem"
    assert chan.created_at > 0

    # 2. Get by ID
    fetched = await channel_repo.get_by_id(chan.id)
    assert fetched is not None
    assert fetched.id == chan.id
    assert fetched.name == "Tarih & Gizem Shorts"

    # 3. List all
    chan2 = await channel_repo.create(
        name="Finans Analiz",
        channel_url="https://youtube.com/@finansanaliz",
        description="Günlük borsa ve makroekonomi",
    )
    all_channels = await channel_repo.list_all()
    assert len(all_channels) == 2
    assert all_channels[0].id == chan2.id  # Ordered by created_at DESC

    # 4. Delete
    deleted = await channel_repo.delete(chan.id)
    assert deleted is True

    # 5. Verify deleted
    assert await channel_repo.get_by_id(chan.id) is None
    assert await channel_repo.delete(chan.id) is False
    remaining = await channel_repo.list_all()
    assert len(remaining) == 1
    assert remaining[0].id == chan2.id


@pytest.mark.asyncio
async def test_channel_api_routes(temp_db: Database, channel_repo: ChannelRepository) -> None:
    app = FastAPI()
    app.state.session_token = TOKEN
    app.state.db = temp_db
    app.state.channel_repo = channel_repo
    app.include_router(channels_router, prefix="/api/v1")

    headers = {"Authorization": f"Bearer {TOKEN}"}

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        # 1. Unauthorized access (no token) -> 401
        res = await client.get("/api/v1/channels")
        assert res.status_code == 401

        # 2. List empty channels
        res = await client.get("/api/v1/channels", headers=headers)
        assert res.status_code == 200
        assert res.json() == []

        # 3. Create channel -> 201
        payload = {
            "name": "Bilim & Teknoloji",
            "channel_url": "https://youtube.com/@bilimtek",
            "description": "Yapay zeka ve kuantum fiziği",
        }
        res = await client.post("/api/v1/channels", json=payload, headers=headers)
        assert res.status_code == 201
        created = res.json()
        assert created["id"].startswith("chn_")
        assert created["name"] == "Bilim & Teknoloji"
        assert created["metrics"]["total_scripts"] == 0

        chan_id = created["id"]

        # 4. Get channel detail -> 200
        res = await client.get(f"/api/v1/channels/{chan_id}", headers=headers)
        assert res.status_code == 200
        assert res.json()["id"] == chan_id

        # 5. Get non-existent channel -> 404
        res = await client.get("/api/v1/channels/non_existent_id", headers=headers)
        assert res.status_code == 404

        # 6. Delete channel -> 200
        res = await client.delete(f"/api/v1/channels/{chan_id}", headers=headers)
        assert res.status_code == 200
        assert res.json()["status"] == "deleted"

        # 7. Delete again -> 404
        res = await client.delete(f"/api/v1/channels/{chan_id}", headers=headers)
        assert res.status_code == 404


# ---------------------------------------------------------------------------
# Faz 2/2: Gerçek Metrikler, Güvenli Göç ve Akış Köprüsü
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_channel_real_metrics_from_sqlite(
    temp_db: Database, channel_repo: ChannelRepository
) -> None:
    chan = await channel_repo.create("Uzay Bilimi", "https://youtube.com/@uzay", "Astrofizik")
    other = await channel_repo.create("Finans", "https://youtube.com/@finans", "Makro")

    linked = await channel_repo.record_research(
        chan.id,
        "kara delik",
        [
            {"video_id": "v1", "title": "A", "score": 90.0},
            {"video_id": "v2", "title": "B", "score": 80.0},
            {"id": "v3", "title": "C", "score": 70},
            {"title": "kimliksiz — atlanır"},
        ],
    )
    assert linked == 3

    scripts = ScriptRepository(temp_db)
    await scripts.save("scr_a", "Senaryo A", "Metin A uzun içerik", channel_id=chan.id)
    await scripts.save("scr_b", "Senaryo B", "Metin B uzun içerik", channel_id=chan.id)
    await scripts.save("scr_free", "Kanalsız", "Bağımsız senaryo")
    # Kanal belirtilmeden yeniden kaydetme mevcut kanal bağını korumalı (COALESCE)
    await scripts.save("scr_a", "Senaryo A v2", "Metin A güncellendi")

    metrics = await channel_repo.get_metrics(chan.id)
    assert metrics["total_scripts"] == 2
    assert metrics["total_research"] == 3
    assert metrics["avg_viral_score"] == pytest.approx(80.0)

    other_metrics = await channel_repo.get_metrics(other.id)
    assert other_metrics == {"total_scripts": 0, "total_research": 0, "avg_viral_score": 0.0}

    listed = {c.id: m for c, m in await channel_repo.list_all_with_metrics()}
    assert listed[chan.id]["total_scripts"] == 2
    assert listed[other.id]["total_research"] == 0

    # Kanal silinince bağlı kayıtlar korunur, yalnızca bağ çözülür
    assert await channel_repo.delete(chan.id) is True
    assert await scripts.get("scr_a") is not None
    assert (await channel_repo.get_metrics(chan.id))["total_scripts"] == 0


@pytest.mark.asyncio
async def test_channel_column_safe_migration_on_legacy_schema(tmp_path: Path) -> None:
    db = Database(tmp_path / "legacy.db")
    await db.init()
    try:
        # Eski şema: channel_id kolonu olmayan tablolar
        await db.execute_write(
            "CREATE TABLE scripts (script_id TEXT PRIMARY KEY, title TEXT NOT NULL, "
            "full_text TEXT NOT NULL, scenes_json TEXT NOT NULL DEFAULT '[]', "
            "claims_json TEXT NOT NULL DEFAULT '[]', is_approved INTEGER NOT NULL DEFAULT 0, "
            "content_hash TEXT NOT NULL, updated_at REAL NOT NULL)"
        )
        await db.execute_write(
            "CREATE TABLE discovery_videos (video_id TEXT PRIMARY KEY, title TEXT, "
            "topic TEXT, score REAL, discovered_at REAL)"
        )
        repo = ChannelRepository(db)
        await repo.init_table()
        await repo.init_table()  # idempotent: ikinci çalıştırma hata vermemeli

        for table in ("scripts", "discovery_videos"):
            cols = await repo._table_columns(table)
            assert cols is not None and "channel_id" in cols
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_discovery_and_script_routes_link_channel(
    temp_db: Database, channel_repo: ChannelRepository, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    cache = YouTubeCache(temp_db, ttl_seconds=3600)
    await cache.init_tables()

    app = FastAPI()
    app.state.session_token = TOKEN
    app.state.db = temp_db
    app.state.cache = cache
    app.state.channel_repo = channel_repo
    app.include_router(channels_router, prefix="/api/v1")
    app.include_router(discovery_router, prefix="/api/v1")
    app.include_router(pipeline_router, prefix="/api/v1")
    headers = {"Authorization": f"Bearer {TOKEN}"}

    chan = await channel_repo.create("Tarih", "https://youtube.com/@tarih", "Antik")

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        res = await client.post(
            "/api/v1/discovery/run",
            json={"topic": "Göbeklitepe", "channel_id": chan.id},
            headers=headers,
        )
        assert res.status_code == 200
        body = res.json()
        assert body["channel_id"] == chan.id
        assert body["linked_to_channel"] == len(body["results"]) > 0

        first = body["results"][0]
        res = await client.post(
            "/api/v1/pipeline/script",
            json={
                "idea_id": first["video_id"],
                "topic": "Göbeklitepe",
                "title": first["title"],
                "channel_id": chan.id,
            },
            headers=headers,
        )
        assert res.status_code == 200
        assert res.json()["channel_id"] == chan.id

        res = await client.get(f"/api/v1/channels/{chan.id}", headers=headers)
        metrics = res.json()["metrics"]
        assert metrics["total_research"] == len(body["results"])
        assert metrics["total_scripts"] == 1
        assert metrics["avg_viral_score"] > 0

        # Kanal belirtilmeyen keşif hâlâ API anahtarı ister (geriye dönük sözleşme)
        res = await client.post(
            "/api/v1/discovery/run", json={"topic": "Göbeklitepe"}, headers=headers
        )
        assert res.status_code == 500


@pytest.mark.asyncio
async def test_channel_live_stats_endpoint(
    temp_db: Database, channel_repo: ChannelRepository, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = FastAPI()
    app.state.session_token = TOKEN
    app.state.db = temp_db
    app.state.channel_repo = channel_repo
    app.include_router(channels_router, prefix="/api/v1")
    headers = {"Authorization": f"Bearer {TOKEN}"}

    chan = await channel_repo.create("Test Kanal", "https://youtube.com/@test", "Açıklama")

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        async def mock_extract(url: str, force_refresh: bool = False) -> dict[str, object]:
            return {
                "channel_name": "Test Kanal",
                "subscribers": 100000,
                "subscribers_formatted": "100.0K",
                "videos": [{"id": "v1", "title": "Vid 1", "view_count": 5000}],
                "shorts": [{"id": "s1", "title": "Short 1", "view_count": 12000}],
                "is_live": True,
            }
        monkeypatch.setattr("services.core.hustler.api.routes.channels.fetch_channel_live_stats", mock_extract)

        res = await client.get(f"/api/v1/channels/{chan.id}/live-stats", headers=headers)
        assert res.status_code == 200
        data = res.json()
        assert data["channel_id"] == chan.id
        assert data["live_data"]["subscribers"] == 100000
        assert len(data["live_data"]["videos"]) == 1
        assert len(data["live_data"]["shorts"]) == 1


def test_channel_analytics_pandas_numpy() -> None:
    from services.core.hustler.services.channel_analytics import compute_channel_analytics

    sample_videos = [
        {"id": "v1", "title": "Büyük Piramit Gizemi", "view_count": 50000, "duration": 120},
        {"id": "v2", "title": "Mars Kolonisi", "view_count": 80000, "duration": 300},
        {"id": "v3", "title": "Kuantum Fiziği 101", "view_count": 120000, "duration": 450},
    ]
    sample_shorts = [
        {"id": "s1", "title": "Hızlı Bilgi #1", "view_count": 25000, "duration": 45},
        {"id": "s2", "title": "Hızlı Bilgi #2", "view_count": 45000, "duration": 50},
    ]

    analytics = compute_channel_analytics(sample_videos, sample_shorts)
    assert analytics["has_data"] is True

    # 1. Çizgi Grafiği (Line Chart) kontrolleri
    line = analytics["line_chart"]
    assert isinstance(line, dict)
    pts = line["points"]
    assert isinstance(pts, list)
    assert len(pts) == 5
    assert line["max_val"] == 120000
    assert line["min_val"] == 25000
    assert line["trend_direction"] in ("up", "down", "stable")
    pt0 = pts[0]
    assert isinstance(pt0, dict)
    assert pt0["view_count"] == 50000
    assert "rolling_avg" in pt0

    # 2. Daire Grafiği (Pie Chart) kontrolleri
    pie = analytics["pie_chart"]
    assert isinstance(pie, dict)
    assert pie["total_views"] == 50000 + 80000 + 120000 + 25000 + 45000
    slices = pie["slices"]
    assert isinstance(slices, list)
    assert len(slices) == 2  # Video & Short
    total_pct = sum(float(str(s["percentage"])) for s in slices if isinstance(s, dict))
    assert 99.0 <= total_pct <= 101.0  # Yuvarlama payı

    # 4. Ayrı Uzun Video ve Shorts Çizgi Grafiği Kontrolleri
    vid_line = analytics["videos_line_chart"]
    assert isinstance(vid_line, dict)
    vid_pts = vid_line["points"]
    assert isinstance(vid_pts, list)
    assert len(vid_pts) == 3
    assert vid_line["max_val"] == 120000
    assert vid_line["min_val"] == 50000
    assert vid_line["trend_direction"] in ("up", "down", "stable")

    short_line = analytics["shorts_line_chart"]
    assert isinstance(short_line, dict)
    short_pts = short_line["points"]
    assert isinstance(short_pts, list)
    assert len(short_pts) == 2
    assert short_line["max_val"] == 45000
    assert short_line["min_val"] == 25000
    assert short_line["trend_direction"] in ("up", "down", "stable")

    # 5. Viral Çarpan (Outliers) ve İzlenme Kademesi (View Tiers) Kontrolleri
    outliers = analytics["outliers"]
    assert isinstance(outliers, list)
    assert len(outliers) == 5
    assert outliers[0]["title"] == "Kuantum Fiziği 101"
    assert float(str(outliers[0]["multiplier"])) > 1.5

    tiers = analytics["view_tiers"]
    assert isinstance(tiers, list)
    assert len(tiers) == 4
    assert sum(int(str(t["count"])) for t in tiers if isinstance(t, dict)) == 5


def test_parse_channel_totals_and_real_dates() -> None:
    from services.core.hustler.services.channel_stats import (
        _extract_channel_totals_from_initial_data,
        _format_days_ago_text,
    )

    sample_initial_data = {
        "header": {
            "pageHeaderRenderer": {
                "metadata": {
                    "items": [
                        {"content": "1.250 video"},
                        {"content": "45,2 Mn görüntüleme"},
                    ]
                }
            }
        }
    }
    totals = _extract_channel_totals_from_initial_data(sample_initial_data)
    assert totals["total_videos"] == 1250
    assert totals["total_views"] == 45_200_000

    # Tarih bilgisi olmadığında sahte gün üretilmemeli (None dönmeli)
    txt, period = _format_days_ago_text(None)
    assert txt is None
    assert period == "all_time"



def test_infer_channel_niche_query_from_real_videos() -> None:
    from services.core.hustler.services.channel_stats import infer_channel_niche_query

    videos: list[dict[str, object]] = [
        {"title": "Kuantum Bilgisayarlar ve Yapay Zeka Geleceği", "view_count": 500000},
        {"title": "Kuantum Fiziği Neden Her Şeyi Değiştiriyor?", "view_count": 320000},
    ]
    shorts: list[dict[str, object]] = [
        {"title": "Yapay Zeka ve Kuantum Çipleri", "view_count": 850000},
    ]
    q = infer_channel_niche_query("Bilim Kanalı", "Kuantum ve yapay zeka", videos, shorts)
    assert "kuantum" in q
    assert "yapay" in q or "zeka" in q
    assert "bilim" not in q

    q_brand = infer_channel_niche_query(
        "Evrim Ağacı",
        "Evrim Ağacı ile uzay ve astrofizik videoları",
        [{"title": "Kara Deliklerin Evrimi ve Uzay Zaman", "view_count": 900000}],
        [{"title": "Evrim Ağacı: Astrofizik Kısa Not", "view_count": 400000}],
        channel_url="https://youtube.com/@evrimagaci",
    )
    assert "evrim" not in q_brand and "evrimagaci" not in q_brand


def test_external_shorts_reference_filters_own_channel_and_long_videos(monkeypatch: pytest.MonkeyPatch) -> None:
    """Görev 13.2: Harici Shorts arama motoru <=65s veya /shorts/ filtreler, _is_same_channel kendi kanalı eler."""
    import yt_dlp
    from services.core.hustler.discovery.service import _search_youtube_shorts_sync
    from services.core.hustler.services.channel_stats import _collect_external_benchmarks

    class _FakeYdl:
        def __init__(self, _opts: object) -> None:
            pass

        def __enter__(self) -> "_FakeYdl":
            return self

        def __exit__(self, *_a: object) -> None:
            pass

        def extract_info(self, _q: str, download: bool = False) -> dict[str, object]:
            _ = download
            return {
                "entries": [
                    {"id": "sh_own", "title": "Kendi Short", "duration": 38, "view_count": 90000, "channel": "Benim Kanalım", "channel_id": "UC_SELF"},
                    {"id": "vid_long", "title": "Uzun Belgesel", "duration": 620, "view_count": 500000, "channel": "Rakip", "url": "https://www.youtube.com/watch?v=vid_long"},
                    {"id": "sh_ext1", "title": "Harici Viral Short", "duration": 42, "view_count": 210000, "channel": "Global Bilim", "channel_id": "UC_OTHER"},
                    {"id": "sh_ext2", "title": "Handle Çakışan Short", "duration": 50, "view_count": 150000, "channel": "@hedefhandle", "url": "https://www.youtube.com/shorts/sh_ext2"},
                    {"id": "sh_ext3", "title": "URL Short", "duration": 0, "view_count": 120000, "channel": "Rakip İki", "url": "https://www.youtube.com/shorts/sh_ext3"},
                ]
            }

    monkeypatch.setattr(yt_dlp, "YoutubeDL", _FakeYdl)
    raw_shorts = _search_youtube_shorts_sync("astrofizik", max_results=6)
    ids = {str(it["video_id"]) for it in raw_shorts}
    assert "vid_long" not in ids
    assert {"sh_ext1", "sh_ext3"}.issubset(ids)
    assert all(it["format"] == "short" and str(it["url"]).startswith("https://www.youtube.com/shorts/") for it in raw_shorts)

    filtered = _collect_external_benchmarks(
        "astrofizik",
        channel_id="UC_SELF",
        channel_name="Benim Kanalım",
        base_url="https://youtube.com/@hedefhandle",
        own_videos=[{"id": "sh_own"}],
    )
    filtered_ids = [str(it["video_id"]) for it in filtered]
    assert "sh_own" not in filtered_ids
    assert "sh_ext2" not in filtered_ids
    assert "sh_ext1" in filtered_ids
    assert "sh_ext3" in filtered_ids


@pytest.mark.asyncio
async def test_channel_templates_crud_analyze_and_render(
    temp_db: Database, channel_repo: ChannelRepository, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    app = FastAPI()
    app.state.session_token = TOKEN
    app.state.db = temp_db
    app.state.channel_repo = channel_repo
    app.include_router(channels_router, prefix="/api/v1")
    app.include_router(pipeline_router, prefix="/api/v1")
    headers = {"Authorization": f"Bearer {TOKEN}"}

    chan = await channel_repo.create("Kurgu Stüdyosu", "https://youtube.com/@kurgu", "Bilim ve Teknoloji")

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        # 1. Şablon oluşturma
        res = await client.post(
            f"/api/v1/channels/{chan.id}/templates",
            json={
                "title": "Hızlı Kanca Şablonu",
                "base_video_path": "assets/video/hook.mp4",
                "duration_sec": 18.0,
            },
            headers=headers,
        )
        assert res.status_code == 201
        created = res.json()["template"]
        tpl_id = created["id"]
        assert created["title"] == "Hızlı Kanca Şablonu"
        assert len(created["slots"]) >= 3

        # 2. Şablon üzerine fotoğraf / video slotu ekleme (update)
        res = await client.post(
            f"/api/v1/channels/{chan.id}/templates/{tpl_id}/update",
            json={
                "slots": [
                    {
                        "slot_id": "slot_1",
                        "label": "Kanca Görseli",
                        "media_type": "image",
                        "media_path": "assets/img/scene1.png",
                        "start_sec": 0.0,
                        "end_sec": 4.0,
                        "layout": "overlay_center",
                    },
                    {
                        "slot_id": "slot_2",
                        "label": "B-Roll Video",
                        "media_type": "video",
                        "media_path": "assets/video/hook.mp4",
                        "start_sec": 4.0,
                        "end_sec": 18.0,
                        "layout": "fullscreen",
                    },
                ],
            },
            headers=headers,
        )
        assert res.status_code == 200
        assert len(res.json()["template"]["slots"]) == 2

        # 3. Şablona özgü matematiksel storyboard analizi (10 slot, görsel prompt ve direktifler)
        res = await client.post(
            f"/api/v1/channels/{chan.id}/templates/{tpl_id}/analyze",
            json={"topic": "Yapay Zeka Çipleri", "tone": "energetic", "slot_count": 10},
            headers=headers,
        )
        assert res.status_code == 200
        analyzed = res.json()
        assert len(analyzed["narration_script"]) > 15
        assert len(analyzed["subtitle_cues"]) == 10
        assert len(analyzed["template"]["slots"]) == 10
        slots_list = analyzed["template"]["slots"]
        first_slot = slots_list[0]
        assert "prompt" in first_slot and len(str(first_slot["prompt"])) > 20
        assert "--ar 9:16" in str(first_slot["prompt"])
        assert len({str(s["prompt"]) for s in slots_list}) > 1
        assert "directive" in first_slot and len(str(first_slot["directive"])) > 10
        assert "target_audience" in analyzed
        assert "viral_formula" in analyzed

        # 3b. Tekil sahne AI yenileme (/regenerate-slot)
        res_regen = await client.post(
            f"/api/v1/channels/{chan.id}/templates/{tpl_id}/regenerate-slot",
            json={
                "slot_index": 1,
                "topic": "Yapay Zeka Çipleri",
                "instruction": "Somut hız verisi ekle",
            },
            headers=headers,
        )
        assert res_regen.status_code == 200
        regen_body = res_regen.json()
        assert regen_body["slot_index"] == 1
        assert "Somut hız verisi ekle" in str(regen_body["slot"]["subtitle"])
        assert "--ar 9:16" in str(regen_body["slot"]["prompt"])

        # 4. Yalnızca ElevenLabs TTS seslendirme endpoint'i testi (/tts)
        res = await client.post(
            f"/api/v1/channels/{chan.id}/templates/{tpl_id}/tts",
            json={"voice_id": "21m00Tcm4TlvDq8ikWAM"},
            headers=headers,
        )
        assert res.status_code == 200
        tts_res = res.json()
        assert tts_res["audio_path"].endswith((".wav", ".mp3"))
        assert tts_res["duration_seconds"] > 0

        # 5. Render davranışı (başarı, ffmpeg hatası, ffmpeg yok) tests/test_template_render.py'de test edilir

        # 6. Listeleme, hazır NLE kalıpları (presets), kalıcı medya yükleme ve URL'den şablon klonlama
        res = await client.get(f"/api/v1/channels/{chan.id}/templates", headers=headers)
        assert res.status_code == 200
        list_body = res.json()
        assert len(list_body["templates"]) == 1
        assert len(list_body["presets"]) >= 1
        assert list_body["presets"][0]["id"] == "preset_tech_breakdown"

        res_upload = await client.post(
            f"/api/v1/channels/{chan.id}/media-upload",
            json={
                "filename": "custom clip.mp4",
                "content_base64": "data:video/mp4;base64,AAAAIGZ0eXBpc29tAAACAGlzb21pc28yYXZjMW1wNDE=",
            },
            headers=headers,
        )
        assert res_upload.status_code == 200
        up_body = res_upload.json()
        assert up_body["stored_path"].startswith(f"assets/channel_media/{chan.id}/")
        assert Path(up_body["stored_path"]).is_file()

        res_empty = await client.post(
            f"/api/v1/channels/{chan.id}/media-upload",
            json={"filename": "empty.mp4", "content_base64": ""},
            headers=headers,
        )
        assert res_empty.status_code == 422

        from services.core.hustler.infrastructure.youtube_downloader import YouTubeDownloader

        async def fail_dl(self: YouTubeDownloader, url: str, kind: str = "video") -> str:
            raise RuntimeError("offline")

        monkeypatch.setattr(YouTubeDownloader, "download", fail_dl)
        res_fail_url = await client.post(
            f"/api/v1/channels/{chan.id}/templates/from-url",
            json={"url": "https://youtube.com/shorts/dQw4w9WgXcQ", "title": "URL Klon Hata"},
            headers=headers,
        )
        assert res_fail_url.status_code == 503

        dl_sample = tmp_path / "klon_sample.mp4"
        dl_sample.write_bytes(b"real-video-bytes-for-clone-test")

        async def ok_dl(self: YouTubeDownloader, url: str, kind: str = "video") -> str:
            return str(dl_sample)

        monkeypatch.setattr(YouTubeDownloader, "download", ok_dl)
        res_from_url = await client.post(
            f"/api/v1/channels/{chan.id}/templates/from-url",
            json={"url": "https://youtube.com/shorts/dQw4w9WgXcQ", "title": "URL Klon Testi"},
            headers=headers,
        )
        assert res_from_url.status_code == 201
        url_body = res_from_url.json()
        assert url_body["template"]["title"] == "URL Klon Testi"
        assert url_body["extracted_cuts"] >= 2
        cloned_id = url_body["template"]["id"]

        res = await client.delete(f"/api/v1/channels/{chan.id}/templates/{tpl_id}", headers=headers)
        assert res.status_code == 200
        res = await client.delete(f"/api/v1/channels/{chan.id}/templates/{cloned_id}", headers=headers)
        assert res.status_code == 200
        res = await client.get(f"/api/v1/channels/{chan.id}/templates", headers=headers)
        assert len(res.json()["templates"]) == 0


@pytest.mark.asyncio
async def test_channel_system_config_routes(
    temp_db: Database, channel_repo: ChannelRepository, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = FastAPI()
    app.state.session_token = TOKEN
    app.state.db = temp_db
    app.state.channel_repo = channel_repo
    app.include_router(channels_router, prefix="/api/v1")
    headers = {"Authorization": f"Bearer {TOKEN}"}

    saved_updates: dict[str, str] = {}

    def fake_persist(updates: dict[str, str]) -> None:
        for k, v in updates.items():
            saved_updates[k] = v
            monkeypatch.setenv(k, v)

    monkeypatch.setattr("services.core.hustler.api.routes.channels._persist_env_updates", fake_persist)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        res_get = await client.get("/api/v1/channels/system-config", headers=headers)
        assert res_get.status_code == 200
        cfg = res_get.json()
        assert "gemini_configured" in cfg
        assert "ffmpeg_ready" in cfg

        res_post = await client.post(
            "/api/v1/channels/system-config",
            json={"gemini_api_key": "AIzaSyTestKey1234567890X9A"},  # gitleaks:allow
            headers=headers,
        )
        assert res_post.status_code == 200
        updated_cfg = res_post.json()
        assert updated_cfg["gemini_configured"] is True
        assert updated_cfg["gemini_masked"] == "AIza...0X9A"
        assert saved_updates.get("GEMINI_API_KEY") == "AIzaSyTestKey1234567890X9A"


@pytest.mark.asyncio
async def test_upload_channel_media_security_validation(
    temp_db: Database, channel_repo: ChannelRepository
) -> None:
    app = FastAPI()
    app.state.session_token = TOKEN
    app.state.db = temp_db
    app.state.channel_repo = channel_repo
    app.include_router(channels_router, prefix="/api/v1")
    headers = {"Authorization": f"Bearer {TOKEN}"}

    chan = await channel_repo.create("Test Kanal", "https://youtube.com/@test", "Açıklama")

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        res_py = await client.post(
            f"/api/v1/channels/{chan.id}/media-upload",
            json={"filename": "exploit.py", "content_base64": "cHJpbnQoMSk="},
            headers=headers,
        )
        assert res_py.status_code == 400

        res_env = await client.post(
            f"/api/v1/channels/{chan.id}/media-upload",
            json={"filename": ".env", "content_base64": "RkFLRT0x"},
            headers=headers,
        )
        assert res_env.status_code == 400

        res_trav = await client.post(
            f"/api/v1/channels/{chan.id}/media-upload",
            json={"filename": "test.mp4", "source_path": "../../../etc/passwd"},
            headers=headers,
        )
        assert res_trav.status_code == 400


@pytest.mark.asyncio
async def test_invalid_free_template_id_rejection(
    temp_db: Database, channel_repo: ChannelRepository
) -> None:
    from services.core.hustler.api.routes.channels import _ensure_template
    from fastapi import HTTPException

    app = FastAPI()
    app.state.session_token = TOKEN
    app.state.db = temp_db
    app.state.channel_repo = channel_repo
    app.include_router(channels_router, prefix="/api/v1")
    headers = {"Authorization": f"Bearer {TOKEN}"}

    chan = await channel_repo.create("Test Kanal", "https://youtube.com/@test", "Açıklama")

    with pytest.raises(HTTPException) as exc_info:
        await _ensure_template(channel_repo, chan.id, "free_../../evil")
    assert exc_info.value.status_code == 400
    assert "Geçersiz şablon kimliği" in str(exc_info.value.detail)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        res = await client.post(
            f"/api/v1/channels/{chan.id}/templates/free_.._evil/update",
            json={"title": "Hacked"},
            headers=headers,
        )
        assert res.status_code == 400
        assert "Geçersiz şablon kimliği" in res.json().get("detail", "")


def test_escape_ass_path_sanitization_and_rejection() -> None:
    from services.core.hustler.generators.timeline_compiler import escape_ass_path

    escaped = escape_ass_path("cache_audio/a'b;[out].ass")
    assert r"\'" in escaped
    assert r"\;" in escaped
    assert r"\[" in escaped
    assert r"\]" in escaped
    assert escaped == r"cache_audio/a\'b\;\[out\].ass"

    with pytest.raises(ValueError, match="Geçersiz altyazı dosya yolu"):
        escape_ass_path("cache_audio/sub\nname.ass")


@pytest.mark.asyncio
async def test_template_studio_settings_persist_in_sqlite_and_migrate_legacy_db(
    temp_db: Database, channel_repo: ChannelRepository, tmp_path: Path
) -> None:
    app = FastAPI()
    app.state.session_token = TOKEN
    app.state.db = temp_db
    app.state.channel_repo = channel_repo
    app.include_router(channels_router, prefix="/api/v1")
    headers = {"Authorization": f"Bearer {TOKEN}"}

    chan = await channel_repo.create("Stüdyo Kalıcılık", "https://youtube.com/@studio", "Test")
    tpl = await channel_repo.create_template(
        channel_id=chan.id,
        title="Kalıcılık Şablonu",
        base_video_path="assets/video/sample.mp4",
        duration_sec=18.0,
    )

    studio_patch = {
        "mode": "broll",
        "audio_mix": {"template": 35, "voice": 92, "speed": 1.25},
        "subtitle_style": {
            "font": "serif",
            "size": "xl",
            "color": "#00F0FF",
            "yPct": 50,
            "bgMode": "outline",
        },
        "has_original_audio": False,
        "auto_ducking": False,
    }

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        res_patch = await client.patch(
            f"/api/v1/channels/{chan.id}/templates/{tpl.id}",
            json=studio_patch,
            headers=headers,
        )
        assert res_patch.status_code == 200
        patched_tpl = res_patch.json()["template"]
        assert patched_tpl["mode"] == "broll"
        assert patched_tpl["audio_mix"]["template"] == 35
        assert patched_tpl["audio_mix"]["voice"] == 92
        assert patched_tpl["audio_mix"]["speed"] == 1.25
        assert patched_tpl["audio_mix"]["bgm"] == 35
        assert patched_tpl["subtitle_style"]["font"] == "serif"
        assert patched_tpl["subtitle_style"]["bgMode"] == "outline"
        assert patched_tpl["has_original_audio"] is False
        assert patched_tpl["auto_ducking"] is False

        res_get = await client.get(
            f"/api/v1/channels/{chan.id}/templates/{tpl.id}",
            headers=headers,
        )
        assert res_get.status_code == 200
        fetched = res_get.json()["template"]
        assert fetched["mode"] == "broll"
        assert fetched["audio_mix"]["template"] == 35
        assert fetched["audio_mix"]["voice"] == 92
        assert fetched["audio_mix"]["speed"] == 1.25
        assert fetched["subtitle_style"]["font"] == "serif"
        assert fetched["has_original_audio"] is False
        assert fetched["auto_ducking"] is False

    # Eski şema üzerinde idempotent ALTER TABLE göçünü doğrula
    import aiosqlite

    legacy_path = tmp_path / "legacy.db"
    async with aiosqlite.connect(legacy_path) as conn:
        await conn.execute(
            "CREATE TABLE channels (id TEXT PRIMARY KEY, name TEXT NOT NULL, channel_url TEXT NOT NULL, description TEXT NOT NULL, created_at REAL NOT NULL);"
        )
        await conn.execute(
            "INSERT INTO channels VALUES ('ch_old', 'Eski Kanal', 'https://youtube.com/@old', 'Desc', 1.0);"
        )
        await conn.execute(
            "CREATE TABLE channel_templates (id TEXT PRIMARY KEY, channel_id TEXT NOT NULL, title TEXT NOT NULL, base_video_path TEXT NOT NULL, duration_sec REAL NOT NULL DEFAULT 15.0, slots_json TEXT NOT NULL DEFAULT '[]', narration_script TEXT NOT NULL DEFAULT '', subtitle_cues_json TEXT NOT NULL DEFAULT '[]', voice_id TEXT NOT NULL DEFAULT 'v1', audio_path TEXT NOT NULL DEFAULT '', ass_path TEXT NOT NULL DEFAULT '', rendered_output_path TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL, updated_at REAL NOT NULL);"
        )
        await conn.execute(
            "INSERT INTO channel_templates (id, channel_id, title, base_video_path, created_at, updated_at) VALUES ('tpl_old', 'ch_old', 'Eski', 'v.mp4', 1.0, 1.0);"
        )
        await conn.commit()

    legacy_db = Database(legacy_path)
    await legacy_db.init()
    try:
        migrated_repo = ChannelRepository(legacy_db)
        await migrated_repo.init_table()
        await migrated_repo.init_table()  # Idempotent tekrar çağrısı
        old_ch = await migrated_repo.get_by_id("ch_old")
        assert old_ch is not None
        assert old_ch.ai_summary == ""
        assert old_ch.ai_chat_json == "[]"
        old_tpl = await migrated_repo.get_template("ch_old", "tpl_old")
        assert old_tpl is not None
        assert old_tpl.audio_mix["template"] == 80
        assert old_tpl.audio_mix["voice"] == 100
        assert old_tpl.audio_mix["speed"] == 1.0
        assert old_tpl.audio_mix["bgm"] == 35
        assert old_tpl.bgm_path == ""
        assert old_tpl.template_dna == {}
        assert old_tpl.has_original_audio is True
        assert old_tpl.auto_ducking is True
    finally:
        await legacy_db.close()


@pytest.mark.asyncio
async def test_channel_ai_summary_and_chat_persist_in_sqlite(
    temp_db: Database, channel_repo: ChannelRepository
) -> None:
    app = FastAPI()
    app.state.session_token = TOKEN
    app.state.db = temp_db
    app.state.channel_repo = channel_repo
    app.include_router(channels_router, prefix="/api/v1")
    headers = {"Authorization": f"Bearer {TOKEN}"}

    chan = await channel_repo.create("AI Hafıza Kanalı", "https://youtube.com/@ai_mem", "Teknoloji")

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        res_patch = await client.patch(
            f"/api/v1/channels/{chan.id}",
            json={"ai_summary": "Güncel teknoloji Shorts kanalı özeti"},
            headers=headers,
        )
        assert res_patch.status_code == 200
        assert res_patch.json()["ai_summary"] == "Güncel teknoloji Shorts kanalı özeti"

        chat_payload = '[{"id":"thr_1","title":"Soru 1","updatedAt":1,"messages":[{"sender":"user","text":"Analiz"}]}]'
        res_chat = await client.patch(
            "/api/v1/channels/ai-chat",
            json={"channel_id": chan.id, "chat_json": chat_payload},
            headers=headers,
        )
        assert res_chat.status_code == 200
        assert res_chat.json()["chat_json"] == chat_payload

        res_get_chat = await client.get(
            f"/api/v1/channels/ai-chat?channel_id={chan.id}",
            headers=headers,
        )
        assert res_get_chat.status_code == 200
        assert res_get_chat.json()["chat_json"] == chat_payload

        global_payload = '[{"id":"thr_g","title":"Genel","updatedAt":2,"messages":[{"sender":"ai","text":"Hazır"}]}]'
        res_global_save = await client.patch(
            "/api/v1/channels/ai-chat",
            json={"channel_id": None, "chat_json": global_payload},
            headers=headers,
        )
        assert res_global_save.status_code == 200

        res_global_get = await client.get("/api/v1/channels/ai-chat", headers=headers)
        assert res_global_get.status_code == 200
        assert res_global_get.json()["chat_json"] == global_payload

        res_ch = await client.get(f"/api/v1/channels/{chan.id}", headers=headers)
        assert res_ch.status_code == 200
        assert res_ch.json()["ai_summary"] == "Güncel teknoloji Shorts kanalı özeti"
        assert res_ch.json()["ai_chat_json"] == chat_payload


def test_shorts_tab_entries_and_discovery_include_channel_name(monkeypatch: pytest.MonkeyPatch) -> None:
    """Görev 9.3: _extract_channel_sync / _extract_tab_entries ve ytsearch gerçek channel_name taşır."""
    from services.core.hustler.discovery.service import _search_youtube_ytdlp_sync
    from services.core.hustler.services import channel_stats as cs

    class _FakeYdl:
        def __init__(self, _opts: dict[str, object]) -> None:
            pass

        def __enter__(self) -> "_FakeYdl":
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def extract_info(self, url: str, download: bool = False) -> dict[str, object]:
            _ = download
            if url.startswith("ytsearch"):
                return {
                    "entries": [
                        {
                            "id": "vid_search_1",
                            "title": "Niş Arama Shorts",
                            "view_count": 50000,
                            "duration": 38,
                            "channel_url": "https://www.youtube.com/@nis_kanali",
                        }
                    ]
                }
            if url.endswith("/shorts"):
                return {
                    "entries": [
                        {"id": "sh_abc", "title": "Shorts Örnek", "view_count": 12000, "duration": 44}
                    ]
                }
            if url.endswith("/videos"):
                return {"entries": []}
            return {"title": "Kod Evreni - YouTube", "channel_id": "UC123"}

    monkeypatch.setattr("services.core.hustler.services.channel_stats.yt_dlp.YoutubeDL", _FakeYdl)
    monkeypatch.setattr(cs, "_get_channel_tab_time_map_and_totals", lambda _u: ({}, {}))
    monkeypatch.setattr(cs, "_get_channel_tab_time_map", lambda _u: {})
    monkeypatch.setattr(cs, "infer_channel_niche_query", lambda *_: "")

    result = cs._extract_channel_sync("https://www.youtube.com/@kodevreni")
    assert result["channel_name"] == "Kod Evreni"
    shorts_list = result["shorts"]
    assert isinstance(shorts_list, list) and len(shorts_list) == 1
    assert shorts_list[0]["channel_name"] == "Kod Evreni"

    monkeypatch.setattr("services.core.hustler.discovery.service.yt_dlp.YoutubeDL", _FakeYdl)
    search_items = _search_youtube_ytdlp_sync("kuantum", max_results=1)
    assert len(search_items) == 1
    assert search_items[0]["channel_name"] == "@nis_kanali"

    import time as py_time
    days_recent = cs._resolve_entry_days_ago({"timestamp": py_time.time() - 5 * 86400}, None, py_time.time())
    assert days_recent == 5
    days_upload = cs._resolve_entry_days_ago({"upload_date": "20240101"}, None, py_time.time())
    assert days_upload is not None and days_upload > 365


@pytest.mark.asyncio
async def test_studio_v2_bgm_dna_media_assets_and_sfx_pack(
    temp_db: Database, channel_repo: ChannelRepository, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Görev 10.1 & 10.2: bgm_path, template_dna, genişletilmiş audio_mix/subtitle_style, channel_media_assets CRUD ve sfx-pack."""
    monkeypatch.chdir(tmp_path)
    app = FastAPI()
    app.state.session_token = TOKEN
    app.state.db = temp_db
    app.state.channel_repo = channel_repo
    app.include_router(channels_router, prefix="/api/v1")
    headers = {"Authorization": f"Bearer {TOKEN}"}

    chan = await channel_repo.create("Stüdyo v2 Kanal", "https://youtube.com/@sv2", "DNA Test")
    tpl = await channel_repo.create_template(
        channel_id=chan.id,
        title="DNA Şablon",
        base_video_path="",
        duration_sec=12.0,
        bgm_path="assets/bgm/beat.wav",
        template_dna={"avg_cut_sec": 2.4, "wpm": 145, "words_per_cue": 2},
    )
    assert tpl.bgm_path == "assets/bgm/beat.wav"
    assert tpl.template_dna["wpm"] == 145

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        res_patch = await client.patch(
            f"/api/v1/channels/{chan.id}/templates/{tpl.id}",
            json={
                "bgm_path": "assets/bgm/synth.mp3",
                "template_dna": {"avg_cut_sec": 1.8, "wpm": 160, "has_burned_captions": True},
                "audio_mix": {
                    "template": 40,
                    "voice": 95,
                    "speed": 1.1,
                    "bgm": 28,
                    "sfx": 75,
                    "duck_level": 0.25,
                    "suppress_vocals": True,
                    "bgm_offset_sec": 2.5,
                    "bgm_fade_in": 0.5,
                    "bgm_fade_out": 1.0,
                },
                "subtitle_style": {
                    "font": "impact",
                    "size": "lg",
                    "color": "#FFFFFF",
                    "yPct": 78,
                    "bgMode": "box",
                    "words_per_cue": 3,
                    "active_color": "#00F0FF",
                    "uppercase": True,
                    "outline_px": 4,
                    "bg_alpha": 70,
                    "mask_source_caption": True,
                },
            },
            headers=headers,
        )
        assert res_patch.status_code == 200
        body = res_patch.json()["template"]
        assert body["bgm_path"] == "assets/bgm/synth.mp3"
        assert body["template_dna"]["has_burned_captions"] is True
        assert body["audio_mix"]["bgm"] == 28
        assert body["audio_mix"]["suppress_vocals"] is True
        assert body["subtitle_style"]["words_per_cue"] == 3
        assert body["subtitle_style"]["mask_source_caption"] is True

        res_sfx = await client.get("/api/v1/channels/sfx-pack", headers=headers)
        assert res_sfx.status_code == 200
        sfx_ids = [item["id"] for item in res_sfx.json()["sfx"]]
        assert sfx_ids == ["whoosh", "pop", "impact", "glitch", "riser"]
        for item in res_sfx.json()["sfx"]:
            assert Path(item["path"]).is_file()

    asset = await channel_repo.add_media_asset(
        channel_id=chan.id,
        asset_kind="bgm_music",
        label="Karanlık Synth",
        file_path="assets/bgm/synth.mp3",
        tags=["synth", "dark"],
        duration_sec=32.5,
        has_audio=True,
    )
    listed = await channel_repo.list_media_assets(chan.id, asset_kind="bgm_music")
    assert len(listed) == 1 and listed[0].id == asset.id and listed[0].tags == ["synth", "dark"]
    assert await channel_repo.delete_media_asset(chan.id, asset.id) is True
    assert await channel_repo.list_media_assets(chan.id) == []


@pytest.mark.asyncio
async def test_hafta11_dna_v2_and_assets_api(
    temp_db: Database, channel_repo: ChannelRepository, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Görev 11.1 & 11.2: DNA v2 kalıcılığı ve /assets CRUD güvenlik kalkanı."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)

    app = FastAPI()
    app.state.session_token = TOKEN
    app.state.db = temp_db
    app.state.channel_repo = channel_repo
    app.include_router(channels_router, prefix="/api/v1")
    headers = {"Authorization": f"Bearer {TOKEN}"}
    chan = await channel_repo.create("Kanal Havuz", "https://youtube.com/@pool", "Uzay ve bilim shorts")

    sample_png = tmp_path / "src_card.png"
    sample_png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
    sample_bgm = tmp_path / "bg_theme.wav"
    sample_bgm.write_bytes(b"RIFF" + b"\x00" * 64)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        # 1. DNA v2 + suggested subtitle_style + sfx cuts persisted on template creation
        res_tpl = await client.post(
            f"/api/v1/channels/{chan.id}/templates",
            json={"title": "Referans Ritim", "base_video_path": "missing_ref.mp4", "duration_sec": 12.0},
            headers=headers,
        )
        assert res_tpl.status_code == 201
        ref_tpl = res_tpl.json()["template"]
        assert ref_tpl["template_dna"]["cuts_count"] == len(ref_tpl["slots"])
        assert ref_tpl["subtitle_style"]["words_per_cue"] in {1, 2, 3}
        assert all(s.get("sfx") == "none" for s in ref_tpl["slots"])

        # 2. Asset pool path traversal rejection + valid upload/list/delete
        bad_res = await client.post(
            f"/api/v1/channels/{chan.id}/assets",
            json={"asset_kind": "broll_image", "file_path": "../evil.png"},
            headers=headers,
        )
        assert bad_res.status_code == 400

        res_img = await client.post(
            f"/api/v1/channels/{chan.id}/assets",
            json={"asset_kind": "broll_image", "file_path": str(sample_png), "label": "Uzay Kartı"},
            headers=headers,
        )
        assert res_img.status_code == 201
        img_asset_id = res_img.json()["asset"]["id"]

        res_bgm = await client.post(
            f"/api/v1/channels/{chan.id}/assets",
            json={"asset_kind": "bgm", "file_path": str(sample_bgm), "label": "Lo-Fi Ritim"},
            headers=headers,
        )
        assert res_bgm.status_code == 201
        assert res_bgm.json()["asset"]["file_path"]

        listed = (await client.get(f"/api/v1/channels/{chan.id}/assets", headers=headers)).json()["assets"]
        assert len(listed) == 2

        del_res = await client.delete(f"/api/v1/channels/{chan.id}/assets/{img_asset_id}", headers=headers)
        assert del_res.status_code == 200


def test_publish_date_extraction_enrichment_and_time_boundaries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Görev 14.1: YYYY-MM-DD gerçek yayın tarihi çıkarımı, birim sınırları ve fallback marka filtresi."""
    from services.core.hustler.services import channel_stats as cs

    # 1. infer_channel_niche_query fallback strips brand words even when titles lack valid tokens
    q_desc = cs.infer_channel_niche_query(
        "TechPulse",
        "TechPulse astrofizik rehberi",
        [{"title": "123"}],
        [],
        channel_url="https://youtube.com/@techpulse",
    )
    assert "techpulse" not in q_desc.lower()
    assert "astrofizik" in q_desc.lower()

    # 2. _parse_time_text_to_days word-boundary & special phrases
    assert cs._parse_time_text_to_days("yayında") == 1
    assert cs._parse_time_text_to_days("streamed") == 1
    assert cs._parse_time_text_to_days("az önce") == 1
    assert cs._parse_time_text_to_days("just now") == 1
    assert cs._parse_time_text_to_days("dün") == 1
    assert cs._parse_time_text_to_days("yesterday") == 1
    assert cs._parse_time_text_to_days("3 ay önce") == 90
    assert cs._parse_time_text_to_days("2 hf. önce") == 14
    assert cs._parse_time_text_to_days("4 years ago") == 1460

    # 3. Invalid IDs must never trigger HTTP requests
    calls: list[str] = []

    class _FakeResp:
        def __init__(self, html: str) -> None:
            self._html = html

        def __enter__(self) -> "_FakeResp":
            return self

        def __exit__(self, *_a: object) -> None:
            return None

        def read(self) -> bytes:
            return self._html.encode("utf-8")

    def _fake_urlopen(req: object, timeout: int = 4) -> _FakeResp:
        _ = timeout
        url = str(getattr(req, "full_url", ""))
        calls.append(url)
        if "VID_JSON01" in url:
            return _FakeResp('{"publishDate":"2026-11-10"}')
        if "VID_META02" in url:
            return _FakeResp('<meta itemprop="uploadDate" content="2026-08-01">')
        raise OSError("network offline")

    import urllib.request
    cs._PUBLISH_DATE_CACHE.clear()
    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)

    assert cs._fetch_video_publish_date_sync("../evil", False) is None
    assert cs._fetch_video_publish_date_sync("bad id", True) is None
    assert calls == []

    now_ts = 1794960000.0  # 2026-11-18T00:00:00Z
    items: list[dict[str, object]] = [
        {"id": "VID_JSON01", "type": "short", "publish_date": None, "published_text": None, "days_ago": None, "time_period": "all_time"},
        {"id": "VID_META02", "type": "video", "publish_date": None, "published_text": None, "days_ago": None, "time_period": "all_time"},
        {"id": "VID_OFFLINE", "type": "video", "publish_date": None, "published_text": None, "days_ago": None, "time_period": "all_time"},
    ]
    cs._enrich_missing_dates(items, now_ts, limit=30)

    assert items[0]["publish_date"] == "2026-11-10"
    assert items[0]["days_ago"] == 8
    assert items[0]["time_period"] == "month"
    assert items[1]["publish_date"] == "2026-08-01"
    assert items[1]["time_period"] == "year"
    assert items[2]["publish_date"] is None
    assert items[2]["days_ago"] is None
    assert cs._fetch_video_publish_date_sync("VID_JSON01", True) == "2026-11-10"
    assert len(calls) == 3  # cache hit avoids repeat network request


@pytest.mark.asyncio
async def test_fetch_channel_live_stats_dedupes_concurrent_calls_for_same_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio
    import time
    from services.core.hustler.services import channel_stats as cs

    cs._STATS_CACHE.clear()
    cs._INFLIGHT_STATS.clear()
    calls: list[str] = []

    def _slow_extract(url: str) -> dict[str, object]:
        calls.append(url)
        time.sleep(0.05)
        return {"channel_name": "Tek Çekim", "subscribers": 4200, "videos": [], "shorts": [], "is_live": True}

    monkeypatch.setattr(cs, "_extract_channel_sync", _slow_extract)

    res1, res2 = await asyncio.gather(
        cs.fetch_channel_live_stats("https://youtube.com/@tekcekim"),
        cs.fetch_channel_live_stats("HTTPS://YouTube.com/@tekcekim "),
    )
    assert len(calls) == 1
    assert res1["channel_name"] == "Tek Çekim"
    assert res2["subscribers"] == 4200
    assert cs._INFLIGHT_STATS == {}


@pytest.mark.asyncio
async def test_analyze_preserves_slot_media_on_slot_count_change(
    temp_db: Database, channel_repo: ChannelRepository, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    app = FastAPI()
    app.state.session_token = TOKEN
    app.state.db = temp_db
    app.state.channel_repo = channel_repo
    app.include_router(channels_router, prefix="/api/v1")
    headers = {"Authorization": f"Bearer {TOKEN}"}

    chan = await channel_repo.create("Kurgu", "https://youtube.com/@kurgu", "Test")
    tpl = await channel_repo.create_template(
        chan.id,
        "Ana Şablon",
        "",
        15.0,
        slots=[
            {"slot_id": "s1", "label": "#1 Kanca", "media_type": "video", "media_path": "assets/kanca.mp4", "start_sec": 0.0, "end_sec": 5.0},
            {"slot_id": "s2", "label": "#2 Orta", "media_type": "image", "media_path": "assets/orta.png", "start_sec": 5.0, "end_sec": 10.0},
        ],
    )
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        res = await client.post(
            f"/api/v1/channels/{chan.id}/templates/{tpl.id}/analyze",
            json={"topic": "Yeni Konu", "slot_count": 8},
            headers=headers,
        )
    assert res.status_code == 200
    new_slots = res.json()["template"]["slots"]
    assert len(new_slots) == 8
    assert new_slots[0]["media_path"] == "assets/kanca.mp4"
    assert new_slots[0]["media_type"] == "video"
    assert new_slots[1]["media_path"] == "assets/orta.png"


@pytest.mark.asyncio
async def test_template_slot_payload_crop_x_clamping_and_persistence(
    temp_db: Database, channel_repo: ChannelRepository
) -> None:
    from pydantic import TypeAdapter
    from services.core.hustler.api.routes.channel_schemas import TemplateSlotPayload

    assert TemplateSlotPayload(slot_id="s1", label="A", cropX=85.6).cropX == 86
    assert TemplateSlotPayload(slot_id="s1", label="A", cropX=150).cropX == 100
    assert TemplateSlotPayload(slot_id="s1", label="A", cropX=-12).cropX == 0
    assert TemplateSlotPayload(slot_id="s1", label="A", cropX=None).cropX == 50
    for bad_num in (float("nan"), float("inf"), float("-inf"), True):
        assert TemplateSlotPayload(slot_id="s1", label="A", cropX=bad_num).cropX == 50
    assert TypeAdapter(TemplateSlotPayload).validate_python({"slot_id": "s1", "label": "A", "cropX": "inf"}).cropX == 50

    app = FastAPI()
    app.state.session_token = TOKEN
    app.state.db = temp_db
    app.state.channel_repo = channel_repo
    app.include_router(channels_router, prefix="/api/v1")
    headers = {"Authorization": f"Bearer {TOKEN}"}

    chan = await channel_repo.create("Kadraj", "https://youtube.com/@kadraj", "Test")
    tpl = await channel_repo.create_template(
        chan.id,
        "Odak Şablonu",
        "",
        6.0,
        slots=[{"slot_id": "s1", "label": "#1 Sahne", "media_type": "image", "media_path": "a.png", "start_sec": 0.0, "end_sec": 6.0}],
    )
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        upd = await client.post(
            f"/api/v1/channels/{chan.id}/templates/{tpl.id}/update",
            json={"slots": [{"slot_id": "s1", "label": "#1 Sahne", "media_type": "image", "media_path": "a.png", "start_sec": 0.0, "end_sec": 6.0, "cropX": 84.7}]},
            headers=headers,
        )
        assert upd.status_code == 200
        assert upd.json()["template"]["slots"][0]["cropX"] == 85
        listed = await client.get(f"/api/v1/channels/{chan.id}/templates", headers=headers)
        assert listed.status_code == 200
        assert listed.json()["templates"][0]["slots"][0]["cropX"] == 85


def test_generate_mathematical_storyboard_preserves_crop_x() -> None:
    from services.core.hustler.api.routes.channel_storyboard import _generate_mathematical_storyboard
    from services.core.hustler.services.channel_profile import ChannelProfile

    profile = ChannelProfile(
        niche_label="Teknoloji",
        niche_keywords=["ai"],
        audience="Meraklılar",
        tone="energetic",
        content_style="analiz",
        visual_subject_en="microchip",
        top_titles=["AI Çipleri"],
        avg_short_duration_sec=12.0,
        confidence=0.9,
        source="test",
    )
    existing: list[dict[str, object]] = [
        {"slot_id": "s1", "label": "#1 Kanca", "start_sec": 0.0, "end_sec": 4.0, "cropX": 85},
        {"slot_id": "s2", "label": "#2 Sonuç", "start_sec": 4.0, "end_sec": 8.0, "cropX": 15},
    ]
    same_slots, _, _, _, _, _ = _generate_mathematical_storyboard(profile, "Yeni Konu", 8.0, slot_count=None, existing_slots=existing)
    assert same_slots[0]["cropX"] == 85
    assert same_slots[1]["cropX"] == 15

    resized_slots, _, _, _, _, _ = _generate_mathematical_storyboard(profile, "Yeni Konu", 12.0, slot_count=6, existing_slots=existing)
    assert len(resized_slots) == 6
    assert resized_slots[0]["cropX"] == 85
    assert resized_slots[1]["cropX"] == 15
    assert resized_slots[2]["cropX"] == 50


@pytest.mark.asyncio
async def test_stage71_discovery_normalization_fallback_and_llm_error_transparency(
    temp_db: Database, channel_repo: ChannelRepository, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Aşama 7.1: Sorgu normalizasyonu, shorts->ytdlp yedeği, canary 5s, 16-slot <=3.0 kel/sn ve LLM hata nedeni."""
    import yt_dlp
    from services.core.hustler.api.routes import discovery as discovery_route
    from services.core.hustler.api.routes.channel_storyboard import (
        _clean_topic_for_script,
        _generate_mathematical_storyboard,
        _summarize_llm_error,
    )
    from services.core.hustler.discovery.canary import CanaryReport, CanaryStatus
    from services.core.hustler.discovery.service import _normalize_search_query, run_ytdlp_topic_discovery
    from services.core.hustler.services.channel_profile import ChannelProfile

    noisy_title = (
        "10 Dark Psychology Tricks People Use On You Every Single Day Without Knowing "
        "(Full 2026 Breakdown) https://youtu.be/abc123 #shorts #psychology #viral"
    )
    norm_q = _normalize_search_query(noisy_title)
    assert len(norm_q) <= 60
    assert len(norm_q.split()) <= 6
    assert "#" not in norm_q and "http" not in norm_q and "(" not in norm_q

    recorded_queries: list[str] = []

    class _FallbackGeneralYdl:
        def __init__(self, _opts: object) -> None:
            pass

        def __enter__(self) -> "_FallbackGeneralYdl":
            return self

        def __exit__(self, *_a: object) -> None:
            pass

        def extract_info(self, q: str, download: bool = False) -> dict[str, object]:
            _ = download
            recorded_queries.append(q)
            if "#shorts" in q or "search_query=" in q:
                return {"entries": []}
            return {
                "entries": [
                    {"id": "gen_1", "title": "Genel Arama Sonucu", "duration": 240, "view_count": 80000, "channel": "Kanal"}
                ]
            }

    monkeypatch.setattr(yt_dlp, "YoutubeDL", _FallbackGeneralYdl)
    res_general = await run_ytdlp_topic_discovery(temp_db, f"{noisy_title} #shorts", max_results=6)
    assert res_general["degraded"] is False
    results_general = res_general["results"]
    assert isinstance(results_general, list) and results_general[0]["video_id"] == "gen_1"
    assert any(not ("#shorts" in q or "search_query=" in q) for q in recorded_queries)

    class _CrashingYdl:
        def __init__(self, _opts: object) -> None:
            pass

        def __enter__(self) -> "_CrashingYdl":
            return self

        def __exit__(self, *_a: object) -> None:
            pass

        def extract_info(self, _q: str, download: bool = False) -> dict[str, object]:
            _ = download
            raise RuntimeError("Network unreachable")

    monkeypatch.setattr(yt_dlp, "YoutubeDL", _CrashingYdl)
    res_degraded = await run_ytdlp_topic_discovery(temp_db, "Kuantum Bilgisayar", max_results=6)
    assert res_degraded["degraded"] is True

    captured_timeouts: list[float] = []

    async def _fake_canary(timeout_sec: float = 2.0) -> CanaryReport:
        captured_timeouts.append(timeout_sec)
        return CanaryReport(status=CanaryStatus.HEALTHY)

    monkeypatch.setattr(discovery_route, "run_ytdlp_canary_async", _fake_canary)
    assert await discovery_route._canary_requires_fallback() is False
    assert captured_timeouts == [5.0]

    clean_topic = _clean_topic_for_script(noisy_title)
    assert len(clean_topic) <= 65 and "#" not in clean_topic and "http" not in clean_topic
    profile = ChannelProfile(
        niche_label="Psikoloji", niche_keywords=["psikoloji"], audience="Genç",
        tone="energetic", content_style="analiz", visual_subject_en="human silhouette",
        top_titles=[], avg_short_duration_sec=45.0, confidence=0.9, source="test",
    )
    slots_16, narration_16, cues_16, _, _, _ = _generate_mathematical_storyboard(profile, noisy_title, 45.0, slot_count=16)
    assert len(slots_16) == 16 and len(cues_16) == 16
    assert "#shorts" not in narration_16.lower() and "#" not in narration_16
    words_per_sec = len(narration_16.split()) / 45.0
    assert words_per_sec <= 3.0

    assert _summarize_llm_error(RuntimeError("429 RESOURCE_EXHAUSTED quota")) == "Kota/429"
    assert _summarize_llm_error(RuntimeError("401 invalid api key")) == "API Anahtarı"
    assert _summarize_llm_error(TimeoutError("request timed out")) == "Zaman Aşımı"
    assert _summarize_llm_error(ConnectionError("network unreachable")) == "Bağlantı"

    class _QuotaFailLlm:
        async def generate_text(self, _prompt: str) -> object:
            raise RuntimeError("429 quota exceeded")

    import services.core.hustler.api.routes.channels as ch_routes

    app = FastAPI()
    app.state.session_token = TOKEN
    app.state.db = temp_db
    app.state.channel_repo = channel_repo
    app.include_router(channels_router, prefix="/api/v1")
    chan = await channel_repo.create("Psikoloji Kanalı", "https://youtube.com/@psikoloji", "Analiz")
    monkeypatch.setattr(ch_routes, "_resolve_chat_llm", lambda _req: _QuotaFailLlm())
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            f"/api/v1/channels/{chan.id}/templates/free_llm_fail/analyze",
            json={"topic": noisy_title, "slot_count": 16},
            headers={"Authorization": f"Bearer {TOKEN}"},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ai_mode"] == "llm_failed"
    assert "Kota/429" in body["ai_notice"]


def test_collect_external_benchmarks_preserves_shorts_and_long_vertical_shorts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Aşama 18.5: Uzun videolar Shorts kotasını ezemez ve 90s dikey /shorts/ videolar short olarak korunur."""
    import yt_dlp
    from services.core.hustler.services.channel_stats import _collect_external_benchmarks

    long_entries = [
        {
            "id": f"lng_{i:02d}",
            "title": f"Uzun Belgesel {i}",
            "duration": 900,
            "view_count": 5_000_000 - i * 100_000,
            "like_count": 120_000,
            "channel": f"Rakip Uzun {i}",
            "channel_id": f"UC_LONG_{i}",
            "url": f"https://www.youtube.com/watch?v=lng_{i:02d}",
        }
        for i in range(14)
    ]
    short_entries = [
        {
            "id": "sh_a1",
            "title": "Kısa Viral 1",
            "duration": 38,
            "view_count": 120_000,
            "like_count": 3_200,
            "channel": "Dış Shorts A",
            "channel_id": "UC_SH_A",
            "url": "https://www.youtube.com/shorts/sh_a1",
        },
        {
            "id": "sh_a2",
            "title": "Kısa Viral 2",
            "duration": 44,
            "view_count": 95_000,
            "like_count": 2_400,
            "channel": "Dış Shorts B",
            "channel_id": "UC_SH_B",
            "url": "https://www.youtube.com/shorts/sh_a2",
        },
        {
            "id": "sh_a3",
            "title": "Kısa Viral 3",
            "duration": 52,
            "view_count": 88_000,
            "like_count": 1_800,
            "channel": "Dış Shorts C",
            "channel_id": "UC_SH_C",
            "url": "https://www.youtube.com/shorts/sh_a3",
        },
        {
            "id": "sh_90s",
            "title": "90s Dikey Short",
            "duration": 90,
            "width": 1080,
            "height": 1920,
            "view_count": 76_000,
            "like_count": 1_500,
            "channel": "Dış Shorts D",
            "channel_id": "UC_SH_D",
            "url": "https://www.youtube.com/shorts/sh_90s",
        },
    ]

    class _FakeYdl:
        def __init__(self, _opts: object) -> None:
            pass

        def __enter__(self) -> "_FakeYdl":
            return self

        def __exit__(self, *_a: object) -> None:
            pass

        def extract_info(self, query: str, download: bool = False) -> dict[str, object]:
            _ = download
            if "#shorts" in query or "shorts" in query.lower():
                return {"entries": short_entries}
            if "watch?v=" in query or "shorts/" in query:
                vid = query.rsplit("/", 1)[-1].split("v=")[-1]
                for item in short_entries + long_entries:
                    if item["id"] == vid:
                        return {**item, "webpage_url": item["url"]}
                return {}
            return {"entries": long_entries}

    monkeypatch.setattr(yt_dlp, "YoutubeDL", _FakeYdl)
    results = _collect_external_benchmarks(
        "bilim",
        channel_id="UC_OWN",
        channel_name="Kendi Kanalım",
        base_url="https://youtube.com/@kendim",
        own_videos=[],
    )
    shorts_res = [r for r in results if r.get("format") == "short"]
    short_ids = {str(r.get("video_id")) for r in shorts_res}
    assert short_ids == {"sh_a1", "sh_a2", "sh_a3", "sh_90s"}
    long_90s = next(r for r in shorts_res if r.get("video_id") == "sh_90s")
    assert long_90s["format"] == "short"
    assert long_90s["url"] == "https://www.youtube.com/shorts/sh_90s"
    assert len([r for r in results if r.get("format") == "video"]) <= 6












