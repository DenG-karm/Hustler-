from __future__ import annotations

from collections.abc import AsyncIterator
import json
from pathlib import Path
from fastapi import FastAPI
import httpx
import pytest
import pytest_asyncio
import yt_dlp

from services.core.hustler.api.routes.channels import (
    _extract_profile_niche_hint,
    _maybe_refresh_cached_benchmarks,
    router as channels_router,
)
from services.core.hustler.db import Database
from services.core.hustler.discovery.peer_shorts import (
    BENCHMARKS_VERSION,
    build_niche_topic_stems,
    discover_peer_benchmarks,
    is_non_global_english,
    is_turkish_content,
    title_matches_niche,
    translate_niche_to_global_en,
)
from services.core.hustler.infrastructure.event_broker import EventBroker
from services.core.hustler.services.channel_sync import sync_channel_incremental
from services.core.hustler.storage.channels import ChannelRepository

TOKEN = "test-stage21a-cache"


@pytest_asyncio.fixture
async def cache_app(tmp_path: Path) -> AsyncIterator[tuple[FastAPI, str]]:
    db = Database(tmp_path / "stage21a_cache.db")
    await db.init()
    repo = ChannelRepository(db)
    await repo.init_table()
    chan = await repo.create("Bilim Kanalı", "https://youtube.com/@bilim21a", "Bilim Shorts")
    app = FastAPI()
    app.state.session_token = TOKEN
    app.state.db = db
    app.state.channel_repo = repo
    app.include_router(channels_router, prefix="/api/v1")
    try:
        yield app, chan.id
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_live_stats_sqlite_cache_and_incremental_merge(
    cache_app: tuple[FastAPI, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    app, chan_id = cache_app
    headers = {"Authorization": f"Bearer {TOKEN}"}
    calls = 0

    async def mock_fetch(url: str, force_refresh: bool = False) -> dict[str, object]:
        nonlocal calls
        calls += 1
        if calls == 1:
            return {
                "channel_name": "Bilim Kanalı",
                "subscribers": 12000,
                "videos": [{"id": "v1", "title": "Eski Uzun Video", "view_count": 1000}],
                "shorts": [{"id": "s1", "title": "Eski Short", "view_count": 15000}],
                "niche_benchmarks": [{"video_id": "b1", "title": "Eski Örnek", "view_count": 25000}],
                "is_live": True,
            }
        return {
            "channel_name": "Bilim Kanalı",
            "subscribers": 12500,
            "videos": [{"id": "v2", "title": "Yeni Uzun Video", "view_count": 4000}],
            "shorts": [{"id": "s1", "title": "Eski Short", "view_count": 19500}, {"id": "s2", "title": "Yeni Short", "view_count": 32000}],
            "niche_benchmarks": [{"video_id": "b2", "title": "Yeni Örnek", "view_count": 41000}],
            "is_live": True,
        }

    monkeypatch.setattr("services.core.hustler.api.routes.channels.fetch_channel_live_stats", mock_fetch)

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # 1. İlk çağrı YouTube'dan çeker ve SQLite'a yazar
        r1 = await client.get(f"/api/v1/channels/{chan_id}/live-stats", headers=headers)
        assert r1.status_code == 200
        d1 = r1.json()["live_data"]
        assert d1["cached"] is False
        assert d1["cached_at"] > 0
        assert calls == 1

        # 2. İkinci çağrı refresh=False ile fetch_channel_live_stats ÇAĞIRMADAN önbellekten döner
        r2 = await client.get(f"/api/v1/channels/{chan_id}/live-stats", headers=headers)
        assert r2.status_code == 200
        d2 = r2.json()["live_data"]
        assert d2["cached"] is True
        assert d2["cached_at"] == d1["cached_at"]
        assert calls == 1

        # 3. refresh=True eski + yeni videoları ID bazlı artımlı birleştirir
        r3 = await client.get(f"/api/v1/channels/{chan_id}/live-stats?refresh=true", headers=headers)
        assert r3.status_code == 200
        d3 = r3.json()["live_data"]
        assert d3["cached"] is False
        assert calls == 2
        assert [v["id"] for v in d3["videos"]] == ["v2", "v1"]
        shorts_by_id = {s["id"]: s for s in d3["shorts"]}
        assert shorts_by_id["s1"]["view_count"] == 19500
        assert shorts_by_id["s2"]["view_count"] == 32000
        assert [b["video_id"] for b in d3["niche_benchmarks"]] == ["b2"]


def test_extract_profile_niche_hint_preserves_keyword_phrases() -> None:
    p1 = json.dumps({"niche_label": "Yazılım", "niche_keywords": ["Yazılım Geliştirme", "Yapay Zeka"]}, ensure_ascii=False)
    p2 = json.dumps({"niche_label": "Psikoloji", "niche_keywords": ["Dark Psikoloji", "İnsan Doğası"]}, ensure_ascii=False)
    p3 = json.dumps({"niche_label": "Vlog", "niche_keywords": ["vlog", "eğlence", "seyahat"]}, ensure_ascii=False)
    p4 = json.dumps({"niche_label": "Finans ve Ekonomi Analiz Rehberleri", "niche_keywords": []}, ensure_ascii=False)
    assert _extract_profile_niche_hint(p1) == "Yazılım Geliştirme Yapay Zeka"
    assert _extract_profile_niche_hint(p2) == "Dark Psikoloji İnsan Doğası"
    assert _extract_profile_niche_hint(p3) == "vlog eğlence seyahat"
    assert _extract_profile_niche_hint(p4) == "Finans Ekonomi"


def test_translate_niche_to_global_en_and_turkish_filter() -> None:
    q1 = translate_niche_to_global_en("Yazılım Geliştirme Yapay Zeka")
    q2 = translate_niche_to_global_en("Dark Psikoloji İnsan Doğası")
    q3 = translate_niche_to_global_en("vlog eğlence seyahat")
    q4 = translate_niche_to_global_en("gaming speedrun action RPG")
    assert q1 == "software engineering AI"
    assert q2 == "dark psychology human"
    assert q3 == "vlog challenge travel"
    assert q4 == "gaming speedrun action RPG"
    for q in (q1, q2, q3, q4):
        assert not is_turkish_content(q)
    rel_q = translate_niche_to_global_en("bilinmeyen", "cinematic vertical 9:16 psychology philosophy shadows")
    assert "psychology" in rel_q and "philosophy" in rel_q and "cinematic" not in rel_q and "shadows" not in rel_q

    assert is_turkish_content("Türkçe Psikoloji Kanalı")
    assert is_turkish_content("Nasil Manipule Edilir")
    assert is_non_global_english("Agar Main Apna School Kholunga")
    assert is_non_global_english("Lo bhai aagyi bhabhi")
    assert is_non_global_english("한국어 심리학 쇼츠")
    assert is_non_global_english("Why People Lie", "TEDx Talks")
    assert is_non_global_english("How Mind Works", "TED-Ed")
    assert is_non_global_english("₹500 For A Day Challenge")
    assert is_non_global_english("500 Rupees Challenge")
    assert is_non_global_english("Shami Govt Update")
    assert not is_non_global_english("Psych2Go - Dark Psychology Tricks", "Psych2Go")

    coding_stems = build_niche_topic_stems("software engineering coding")
    assert not title_matches_niche("Morning routine 5:00AM", coding_stems)
    assert title_matches_niche("Fix This Code #shorts", coding_stems)


def test_discover_peer_benchmarks_excludes_own_diversifies_and_filters_low_views(monkeypatch: pytest.MonkeyPatch) -> None:
    like_map: dict[str, int] = {
        "a1": 8_000,   # 100k views -> %8 (score 130k -> 1st on UC_A!)
        "a2": 1_500,   # 120k views -> %1.25 (score 75k -> 3rd on UC_A -> capped!)
        "a3": 2_000,   # 130k views -> %1.54 (score 85k -> 2nd on UC_A)
        "b_zero_like": 0,      # rejected when >=4 verified exist
        "b1": 9_000,   # 180k views -> %5
        "b2": 1_000,   # 500k views -> %0.2 (< %1 -> rejected!)
        "c1": 3_000,   # 60k views -> %5
        "a_offtopic": 15_000,  # off-topic -> filtered before enrichment
    }

    def _fake_enrich(item: dict[str, object]) -> dict[str, object]:
        out = dict(item)
        vid = str(out.get("video_id") or "")
        out["like_count"] = like_map.get(vid, 0)
        return out

    class _PeerYdl:
        def __init__(self, _opts: object) -> None:
            pass

        def __enter__(self) -> _PeerYdl:
            return self

        def __exit__(self, *_a: object) -> None:
            pass

        def extract_info(self, url: str, download: bool = False) -> dict[str, object]:
            _ = download
            if url.startswith("ytsearch20:"):
                return {
                    "entries": [
                        {"id": "own_long", "title": "Own Long", "duration": 200, "view_count": 90_000, "channel": "My", "channel_id": "UC_OWN", "channel_url": "https://www.youtube.com/channel/UC_OWN"},
                        {"id": "tr_long", "title": "Türkçe Yazılım", "duration": 220, "view_count": 400_000, "channel": "TrKanal", "channel_id": "UC_TR", "channel_url": "https://www.youtube.com/channel/UC_TR"},
                        {"id": "ted_long", "title": "Talk About Coding", "duration": 300, "view_count": 500_000, "channel": "TEDx Talks", "channel_id": "UC_TED", "channel_url": "https://www.youtube.com/channel/UC_TED"},
                        {"id": "peer_a_long", "title": "Peer A Coding Long", "duration": 300, "view_count": 170_000, "channel": "PeerA", "channel_id": "UC_A", "channel_url": "https://www.youtube.com/channel/UC_A"},
                        {"id": "peer_b_long", "title": "Peer B Tech Long", "duration": 250, "view_count": 95_000, "channel": "PeerB", "channel_id": "UC_B", "channel_url": "https://www.youtube.com/channel/UC_B"},
                        {"id": "peer_c_long", "title": "Peer C AI Long", "duration": 280, "view_count": 60_000, "channel": "PeerC", "channel_id": "UC_C", "channel_url": "https://www.youtube.com/channel/UC_C"},
                        {"id": "peer_low_long", "title": "Small Long", "duration": 210, "view_count": 12_000, "channel": "PeerD", "channel_id": "UC_D", "channel_url": "https://www.youtube.com/channel/UC_D"},
                    ]
                }
            if "/channel/UC_A/shorts" in url:
                return {
                    "entries": [
                        {"id": "a1", "title": "Fix This Python Code", "duration": 30, "view_count": 100_000, "channel": "PeerA", "channel_id": "UC_A"},
                        {"id": "a2", "title": "Senior Coding Tip", "duration": 35, "view_count": 120_000, "channel": "PeerA", "channel_id": "UC_A"},
                        {"id": "a3", "title": "Algorithm Trick #shorts", "duration": 40, "view_count": 130_000, "channel": "PeerA", "channel_id": "UC_A"},
                        {"id": "a_offtopic", "title": "Morning routine 5:00AM", "duration": 30, "view_count": 900_000, "channel": "PeerA", "channel_id": "UC_A"},
                        {"id": "a_hinglish", "title": "Lo bhai aagyi bhabhi coding", "duration": 25, "view_count": 999_000, "channel": "PeerA", "channel_id": "UC_A"},
                    ]
                }
            if "/channel/UC_B/shorts" in url:
                return {
                    "entries": [
                        {"id": "b1", "title": "Software Dev Linux Secret", "duration": 25, "view_count": 180_000, "channel": "PeerB", "channel_id": "UC_B"},
                        {"id": "b2", "title": "React Bug Explained", "duration": 25, "view_count": 500_000, "channel": "PeerB", "channel_id": "UC_B"},
                        {"id": "b_zero_like", "title": "Debug App Fast", "duration": 30, "view_count": 400_000, "channel": "PeerB", "channel_id": "UC_B"},
                    ]
                }
            if "/channel/UC_C/shorts" in url:
                return {
                    "entries": [
                        {"id": "c1", "title": "AI Terminal Workflow", "duration": 28, "view_count": 60_000, "channel": "PeerC", "channel_id": "UC_C"},
                    ]
                }
            return {"entries": []}

    monkeypatch.setattr(yt_dlp, "YoutubeDL", _PeerYdl)
    monkeypatch.setattr("services.core.hustler.discovery.peer_shorts._enrich_single_candidate", _fake_enrich)
    shorts, longs = discover_peer_benchmarks(
        "software engineering AI coding", target_channel_id="UC_OWN", target_channel_name="My",
        target_handle="@my", own_video_ids={"own_long"}, max_shorts=10, max_longs=6,
    )
    short_ids = [str(x["video_id"]) for x in shorts]
    assert [str(x["video_id"]) for x in longs] == ["peer_a_long", "peer_b_long", "peer_c_long"]
    assert all(x["video_id"] not in ("own_long", "tr_long", "ted_long", "peer_low_long") for x in longs)
    assert "a_hinglish" not in short_ids and "a_offtopic" not in short_ids
    assert "b_zero_like" not in short_ids and "b2" not in short_ids and "a2" not in short_ids
    assert sum(1 for x in shorts if x["channel_id"] == "UC_A") == 2
    assert set(short_ids) == {"a1", "a3", "b1", "c1"}
    assert short_ids.index("a1") < short_ids.index("a3")


@pytest.mark.asyncio
async def test_maybe_refresh_cached_benchmarks_upgrades_legacy_version(monkeypatch: pytest.MonkeyPatch) -> None:
    assert BENCHMARKS_VERSION == 4
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    saved_payloads: list[dict[str, object]] = []

    class _FakeRepo:
        async def save_live_stats_cache(self, _cid: str, payload: dict[str, object]) -> float:
            saved_payloads.append(payload)
            return 1234.5

    async def _fake_refresh(*_a: object, **_kw: object) -> list[dict[str, object]]:
        return [
            {"video_id": "new_1", "format": "short", "url": "https://youtube.com/shorts/new_1", "view_count": 250000},
            {"video_id": "new_2", "format": "short", "url": "https://youtube.com/shorts/new_2", "view_count": 200000},
            {"video_id": "new_3", "format": "short", "url": "https://youtube.com/shorts/new_3", "view_count": 150000},
        ]

    monkeypatch.setattr("services.core.hustler.api.routes.channels.refresh_external_benchmarks", _fake_refresh)
    legacy_cache: dict[str, object] = {
        "benchmarks_version": 3,
        "niche_benchmarks": [
            {"video_id": "old_1", "format": "short", "url": "https://youtube.com/shorts/old_1"},
            {"video_id": "old_2", "format": "short", "url": "https://youtube.com/shorts/old_2"},
            {"video_id": "old_3", "format": "short", "url": "https://youtube.com/shorts/old_3"},
        ],
    }
    upgraded = await _maybe_refresh_cached_benchmarks(
        _FakeRepo(), "ch_1", "Kanal", "https://youtube.com/@kanal", legacy_cache, 100.0, "Dark Psikoloji"
    )
    assert upgraded["benchmarks_version"] == 4
    assert len(saved_payloads) == 1 and saved_payloads[0]["benchmarks_version"] == 4
    new_bench = upgraded["niche_benchmarks"]
    assert isinstance(new_bench, list)
    assert [b["video_id"] for b in new_bench if isinstance(b, dict)] == ["new_1", "new_2", "new_3"]

    # Version == 4 and >= 3 shorts should hit cache without saving again
    cached_again = await _maybe_refresh_cached_benchmarks(
        _FakeRepo(), "ch_1", "Kanal", "https://youtube.com/@kanal", upgraded, 1234.5, "Dark Psikoloji"
    )
    assert len(saved_payloads) == 1
    assert cached_again["cached"] is True


@pytest.mark.asyncio
async def test_sync_channel_incremental_preserves_dates_merges_v4_and_broadcasts_sse(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = Database(tmp_path / "sync_delta.db")
    await db.init()
    repo = ChannelRepository(db)
    await repo.init_table()
    chan = await repo.create("Sync Psy", "https://youtube.com/@syncpsy", "Dark Psikoloji")
    await repo.save_profile(chan.id, json.dumps({"niche_label": "Dark Psikoloji", "niche_keywords": ["Dark Psikoloji", "İnsan Doğası"]}, ensure_ascii=False))
    await repo.save_live_stats_cache(chan.id, {
        "channel_name": "Sync Psy",
        "videos": [{"id": "v_old", "type": "video", "title": "Eski", "view_count": 1000, "publish_date": "2025-10-01", "time_period": "old"}],
        "shorts": [{"id": "s_old", "type": "short", "title": "Eski Short", "view_count": 2000, "publish_date": "2025-10-02", "time_period": "old"}],
        "benchmarks_version": BENCHMARKS_VERSION,
        "niche_benchmarks": [
            {"video_id": "b1", "format": "short", "url": "https://youtube.com/shorts/b1", "view_count": 110_000, "like_count": 4000},
            {"video_id": "b2", "format": "short", "url": "https://youtube.com/shorts/b2", "view_count": 120_000, "like_count": 5000},
            {"video_id": "b3", "format": "short", "url": "https://youtube.com/shorts/b3", "view_count": 130_000, "like_count": 6000},
        ],
    })

    app = FastAPI()
    app.state.db = db
    app.state.channel_repo = repo
    broker = EventBroker()
    events: list[tuple[str, dict[str, object]]] = []
    monkeypatch.setattr(broker, "broadcast", lambda ev, payload: events.append((ev, dict(payload))))
    app.state.event_broker = broker

    class _DeltaYdl:
        def __init__(self, _opts: object) -> None:
            pass

        def __enter__(self) -> _DeltaYdl:
            return self

        def __exit__(self, *_a: object) -> None:
            pass

        def extract_info(self, url: str, download: bool = False) -> dict[str, object]:
            _ = download
            if url.endswith("/videos"):
                return {"entries": [
                    {"id": "v_new", "title": "Yeni Video", "view_count": 900, "duration": 300},
                    {"id": "v_old", "title": "Eski", "view_count": 2500, "duration": 300},
                ]}
            if url.endswith("/shorts"):
                return {"entries": [
                    {"id": "s_new", "title": "Yeni Short", "view_count": 5000, "duration": 30},
                    {"id": "s_old", "title": "Eski Short", "view_count": 4000, "duration": 30},
                ]}
            return {"entries": []}

    enriched_ids: list[str] = []

    def _track_enrich(items: list[dict[str, object]], _now_ts: float) -> None:
        enriched_ids.extend(str(it.get("id") or "") for it in items)

    async def _fake_bench(*_a: object, **_kw: object) -> list[dict[str, object]]:
        return [{"video_id": "b4_new", "format": "short", "url": "https://youtube.com/shorts/b4_new", "view_count": 300_000, "like_count": 12000}]

    monkeypatch.setattr(yt_dlp, "YoutubeDL", _DeltaYdl)
    monkeypatch.setattr("services.core.hustler.services.channel_sync._fetch_main_channel_meta_sync", lambda *_a: (None, 50_000, "Sync Psy", "Desc", "UC_SYNC"))
    monkeypatch.setattr("services.core.hustler.services.channel_sync._get_channel_tab_time_map_and_totals", lambda *_a: ({}, {"total_videos": 4, "total_views": 12400}))
    monkeypatch.setattr("services.core.hustler.services.channel_sync._get_channel_tab_time_map", lambda *_a: {})
    monkeypatch.setattr("services.core.hustler.services.channel_sync._enrich_missing_dates", _track_enrich)
    monkeypatch.setattr("services.core.hustler.services.channel_sync.refresh_external_benchmarks", _fake_bench)

    try:
        synced = await sync_channel_incremental(app, chan)
        assert synced is not None
        assert enriched_ids == ["v_new", "s_new"]
        assert "v_old" not in enriched_ids and "s_old" not in enriched_ids
        videos = synced["videos"]
        assert isinstance(videos, list)
        assert [v["id"] for v in videos] == ["v_new", "v_old"]
        v_old = next(v for v in videos if v["id"] == "v_old")
        assert v_old["publish_date"] == "2025-10-01" and v_old["view_count"] == 2500
        assert synced["benchmarks_version"] == BENCHMARKS_VERSION
        raw_bench = synced["niche_benchmarks"]
        assert isinstance(raw_bench, list)
        bench_ids = {str(b["video_id"]) for b in raw_bench if isinstance(b, dict)}
        assert {"b1", "b2", "b3", "b4_new"}.issubset(bench_ids)
        assert len(events) == 1
        assert events[0][0] == "channel.live_stats_updated"
        assert events[0][1]["channel_id"] == chan.id and events[0][1]["new_videos"] == 1 and events[0][1]["new_shorts"] == 1
    finally:
        await db.close()
