from __future__ import annotations

from collections.abc import AsyncIterator
import json
from pathlib import Path
import wave

from fastapi import FastAPI
import httpx
import pytest
import pytest_asyncio
import yt_dlp

from services.core.hustler.api.routes.channels import _extract_profile_niche_hint, router as channels_router
from services.core.hustler.api.routes.pipeline import router as pipeline_router
from services.core.hustler.db import Database
from services.core.hustler.discovery.service import _search_youtube_shorts_sync
from services.core.hustler.infrastructure.event_broker import EventBroker
from services.core.hustler.infrastructure.llm_port import LLMResponse
from services.core.hustler.services.channel_stats import (
    _broaden_short_queries,
    _collect_external_benchmarks,
    _filter_and_rank_by_niche,
    fetch_channel_live_stats,
    infer_channel_niche_query,
    merge_live_stats,
)
from services.core.hustler.services.short_critic import evaluate_short_draft
from services.core.hustler.services.web_researcher import ResearchPack
from services.core.hustler.storage.channels import ChannelRepository

TOKEN = "test-token-stage24"
pytestmark = pytest.mark.usefixtures("offline_channel_stats")


def test_stage24_merge_live_stats_preserves_avatar_url() -> None:
    old: dict[str, object] = {"avatar_url": "https://yt3.ggpht.com/valid-avatar.jpg", "videos": [], "shorts": []}
    merged_none = merge_live_stats(old, {"avatar_url": None, "videos": [], "shorts": []})
    assert merged_none["avatar_url"] == "https://yt3.ggpht.com/valid-avatar.jpg"

    merged_empty = merge_live_stats(old, {"avatar_url": "   ", "videos": [], "shorts": []})
    assert merged_empty["avatar_url"] == "https://yt3.ggpht.com/valid-avatar.jpg"

    merged_new = merge_live_stats(old, {"avatar_url": "https://yt3.ggpht.com/new.jpg", "videos": [], "shorts": []})
    assert merged_new["avatar_url"] == "https://yt3.ggpht.com/new.jpg"


@pytest_asyncio.fixture
async def env24(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[tuple[FastAPI, Database, ChannelRepository]]:
    monkeypatch.chdir(tmp_path)
    db = Database(tmp_path / "s24.db")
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


class _TwoPassCriticLlm:
    api_key = "fake_24"

    def __init__(self) -> None:
        self.calls = 0

    async def generate_text(self, _prompt: str) -> LLMResponse:
        self.calls += 1
        if self.calls == 1:
            scenes = [
                {"subtitle": "Bugün bu videoda size oldukça uzun sıradan ve hiç soru işareti içermeyen bir giriş anlatacağım", "visual_prompt": "shot 1", "motionEffect": "zoom_in", "transition": "cut"},
                {"subtitle": "Devamında başka bir genel cümle kuruyoruz", "visual_prompt": "shot 2", "motionEffect": "push_in", "transition": "cut"},
                {"subtitle": "Üçüncü sahne de burada bitiyor", "visual_prompt": "shot 3", "motionEffect": "pull_out", "transition": "cut"},
            ]
        else:
            scenes = [
                {"subtitle": "Batarya neden %60 daha hızlı doluyor?", "visual_prompt": "battery macro --ar 9:16", "motionEffect": "zoom_in", "transition": "zoom"},
                {"subtitle": "Yeni katı hal anot %60 sıçrama sağladı.", "visual_prompt": "lab chart --ar 9:16", "motionEffect": "push_in", "transition": "cut"},
                {"subtitle": "Kısacası batarya devrimi tam bu yüzden başlıyor.", "visual_prompt": "closing shot --ar 9:16", "motionEffect": "pull_out", "transition": "loop_seam"},
            ]
        return LLMResponse(text=json.dumps({"scenes": scenes}, ensure_ascii=False), prompt_tokens=10, completion_tokens=20, total_tokens=30)


@pytest.mark.asyncio
async def test_stage24_critic_6_axes_and_autonomous_second_pass(
    env24: tuple[FastAPI, Database, ChannelRepository], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    weak_slots: list[dict[str, object]] = [
        {"slot_id": "s1", "start_sec": 0.0, "end_sec": 6.0, "subtitle": "Bu çok uzun ve sıkıcı başlangıç cümlesi kimsenin merakını uyandırmadan sadece uzayıp gidiyor durmadan", "media_path": "", "transition": "cut"},
        {"slot_id": "s2", "start_sec": 6.0, "end_sec": 12.0, "subtitle": "Alakasız bir kapanış.", "media_path": "", "transition": "cut"},
    ]
    weak = evaluate_short_draft(weak_slots, "Bu çok uzun cümle. Alakasız kapanış.", None, ["Verim %60 arttı"], {"pool": 0})
    weak_axes = weak["axes"]
    assert isinstance(weak_axes, dict)
    assert set(weak_axes.keys()) == {"hook", "pacing", "visual_relevance", "recipe_fidelity", "accuracy", "loop"}
    assert int(str(weak["overall"])) < 85
    assert weak["passed"] is False

    app, _db, repo = env24
    chan = await repo.create("Bilim 24", "https://youtube.com/@bilim24", "Teknoloji")
    tpl_ref = await repo.create_template(
        chan.id, "3 Sahne Reçete", "", duration_sec=9.0,
        slots=[
            {"slot_id": "r1", "label": "Kanca", "beat_role": "hook", "start_sec": 0.0, "end_sec": 3.0},
            {"slot_id": "r2", "label": "Kanıt", "beat_role": "proof", "start_sec": 3.0, "end_sec": 6.0},
            {"slot_id": "r3", "label": "Döngü", "beat_role": "payoff_loop", "start_sec": 6.0, "end_sec": 9.0},
        ],
    )
    llm = _TwoPassCriticLlm()
    app.state.chat_llm_port = llm
    monkeypatch.setattr("services.core.hustler.services.autonomous_producer._resolve_chat_llm", lambda _req: llm)
    monkeypatch.setenv("PEXELS_API_KEY", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")

    async def _fake_res(*_a: object, **_kw: object) -> ResearchPack:
        return ResearchPack(summary="Batarya araştırması", facts=["Verim %60 arttı"], sources=[], provider="gemini_grounding")

    wav = tmp_path / "cache_audio" / "p24.wav"
    wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x01\x00" * 16000)

    async def _fake_aud(*_a: object, **_kw: object) -> dict[str, object]:
        ass = tmp_path / "cache_audio" / "p24.ass"
        ass.write_text("[Events]\n", encoding="utf-8")
        return {"audio_path": str(wav), "ass_path": str(ass), "duration_seconds": 9.0, "has_real_alignment": False}

    monkeypatch.setattr("services.core.hustler.services.autonomous_producer.run_web_research", _fake_res)
    monkeypatch.setattr("services.core.hustler.services.autonomous_producer.generate_audio", _fake_aud)

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        res = await client.post(
            f"/api/v1/channels/{chan.id}/produce",
            headers={"Authorization": f"Bearer {TOKEN}"},
            json={"prompt": "Batarya verimi", "template_id": tpl_ref.id, "duration_sec": 9.0, "mode": "balanced", "generate_audio": False},
        )
        assert res.status_code == 200
        job_id = str(res.json()["job_id"])
        if job_id in app.state.running_jobs:
            await app.state.running_jobs[job_id]
        poll = await client.get(f"/api/v1/channels/{chan.id}/produce/{job_id}", headers={"Authorization": f"Bearer {TOKEN}"})
        p_tpl = poll.json()["template"]
        critic = p_tpl["template_dna"]["critic"]
        assert llm.calls == 2
        assert critic["revision_count"] == 1
        assert set(critic["axes"].keys()) == {"hook", "pacing", "visual_relevance", "recipe_fidelity", "accuracy", "loop"}


@pytest.mark.asyncio
async def test_stage24_chat_edit_route_surgical_patch_and_style(
    env24: tuple[FastAPI, Database, ChannelRepository], monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _db, repo = env24
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("GROQ_API_KEY", "")
    app.state.chat_llm_port = None

    chan = await repo.create("Edit 24", "https://youtube.com/@edit24", "Bilim")
    s0 = {"slot_id": "s1", "label": "Kanca", "beat_role": "hook", "start_sec": 0.0, "end_sec": 3.0, "subtitle": "Birinci sahne sabit.", "prompt": "hook shot", "media_path": "a.png"}
    s1 = {"slot_id": "s2", "label": "Gelişme", "beat_role": "context", "start_sec": 3.0, "end_sec": 6.0, "subtitle": "İkinci sahne normal.", "prompt": "context shot", "media_path": "b.png"}
    s2 = {"slot_id": "s3", "label": "Kapanış", "beat_role": "payoff_loop", "start_sec": 6.0, "end_sec": 9.0, "subtitle": "Üçüncü sahne sabit.", "prompt": "loop shot", "media_path": "c.png"}
    tpl = await repo.create_template(
        chan.id, "Kurgu 24", "", duration_sec=9.0, slots=[s0, s1, s2],
        subtitle_style={"font": "impact", "size": "md", "color": "#FFFFFF", "yPct": 80, "bgMode": "box"},
    )

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        unauth = await client.post(f"/api/v1/channels/{chan.id}/templates/{tpl.id}/chat-edit", json={"instruction": "2. sahneyi komik yap"})
        assert unauth.status_code == 401

        res = await client.post(
            f"/api/v1/channels/{chan.id}/templates/{tpl.id}/chat-edit",
            headers={"Authorization": f"Bearer {TOKEN}"},
            json={"instruction": "2. sahneyi daha komik yap", "mode": "balanced"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["touched_slots"] == [1]
        assert len(body["changes"]) >= 1
        assert body["critic"]["overall"] >= 0
        slots_after = body["template"]["slots"]
        assert slots_after[0]["subtitle"] == s0["subtitle"]
        assert slots_after[2]["subtitle"] == s2["subtitle"]
        assert slots_after[1]["subtitle"] != s1["subtitle"]

        style_res = await client.post(
            f"/api/v1/channels/{chan.id}/templates/{tpl.id}/chat-edit",
            headers={"Authorization": f"Bearer {TOKEN}"},
            json={"instruction": "altyazıyı büyüt", "mode": "fast"},
        )
        assert style_res.status_code == 200
        s_body = style_res.json()
        assert s_body["touched_slots"] == []
        assert s_body["template"]["subtitle_style"]["size"] == "lg"

        free_res = await client.post(
            f"/api/v1/channels/{chan.id}/templates/free_chat_24/chat-edit",
            headers={"Authorization": f"Bearer {TOKEN}"},
            json={"instruction": "kancayı güçlendir", "mode": "fast"},
        )
        assert free_res.status_code == 200
        assert free_res.json()["template"]["id"] == "free_chat_24"


@pytest.mark.asyncio
async def test_stage24_niche_hint_stopwords_and_overlap_ranking(monkeypatch: pytest.MonkeyPatch) -> None:
    q = infer_channel_niche_query(
        "Test Channel",
        "Official channel videos trying world biggest",
        [{"title": "World biggest tried every week kuantum fizik", "view_count": 5000}],
        [{"title": "Kuantum fizik official videos", "view_count": 9000}],
    )
    assert "world" not in q and "biggest" not in q and "tried" not in q and "official" not in q
    assert "kuantum" in q and "fizik" in q

    ranked = _filter_and_rank_by_niche(
        [
            {"title": "Baby Shark Cartoon Dance", "view_count": 9_000_000},
            {"title": "Aksiyon RPG Korku Oyunu İnceleme", "view_count": 45_000},
        ],
        "Aksiyon RPG Korku",
    )
    assert [r["title"] for r in ranked] == ["Aksiyon RPG Korku Oyunu İnceleme"]

    monkeypatch.setattr("services.core.hustler.services.channel_stats._fetch_main_channel_meta_sync", lambda *_a: (None, 1000, "Oyun 24", "Desc", "UC24"))
    monkeypatch.setattr("services.core.hustler.services.channel_stats._fetch_videos_bundle_sync", lambda *_a: ({"total_videos": 1, "total_views": 1000}, []))
    monkeypatch.setattr("services.core.hustler.services.channel_stats._fetch_shorts_bundle_sync", lambda *_a: [])
    monkeypatch.setattr("services.core.hustler.services.channel_stats._collect_external_benchmarks", lambda nq, *_a: [{"title": nq, "view_count": 20000}])

    stats = await fetch_channel_live_stats("https://youtube.com/@oyun24", force_refresh=True, niche_hint="Aksiyon RPG Korku")
    assert stats["niche_query"] == "Aksiyon RPG Korku"


def test_stage24_profile_niche_hint_replace_benchmarks_and_widening(monkeypatch: pytest.MonkeyPatch) -> None:
    long_prof = json.dumps({"niche_label": "İnsan Davranışı Güç Dinamikleri ve Stratejik Psikoloji Analiz Rehberleri", "niche_keywords": []}, ensure_ascii=False)
    hint_label = _extract_profile_niche_hint(long_prof)
    assert len(hint_label.split()) <= 3
    assert "Psiko" not in hint_label or "Psikoloji" in hint_label

    kw_prof = json.dumps({"niche_label": "Uzun Başlık", "niche_keywords": ["psikoloji", "manipülasyon", "beden dili"]}, ensure_ascii=False)
    hint_kw = _extract_profile_niche_hint(kw_prof)
    assert hint_kw == "psikoloji manipülasyon beden dili"

    old_s: dict[str, object] = {"videos": [], "shorts": [], "niche_benchmarks": [{"video_id": "junk1", "title": "Alakasız"}]}
    new_s: dict[str, object] = {"videos": [], "shorts": [], "niche_benchmarks": [{"video_id": "fresh1", "title": "Psikoloji"}]}
    replaced = merge_live_stats(old_s, new_s, replace_benchmarks=True)
    rep_bench = replaced["niche_benchmarks"]
    assert isinstance(rep_bench, list)
    assert [b["video_id"] for b in rep_bench] == ["fresh1"]

    seen_queries: list[str] = []

    def _fake_shorts_search(q: str, _limit: int) -> list[dict[str, object]]:
        seen_queries.append(q)
        if len(q.split()) >= 3:
            return []
        return [
            {"id": "own_vid", "title": "Kendi Videom", "url": "https://youtube.com/shorts/own_vid", "view_count": 90000, "like_count": 4000, "channel": "Benim Kanal", "duration": 25},
            {"id": "ext_vid_1", "title": "Dış Psikoloji Short", "url": "https://youtube.com/shorts/ext_vid_1", "view_count": 55000, "like_count": 2100, "channel": "Dış Kanal", "duration": 30},
        ]

    monkeypatch.setattr("services.core.hustler.services.channel_stats.discover_peer_benchmarks", lambda *_a, **_kw: ([], []))
    monkeypatch.setattr("services.core.hustler.services.channel_stats._search_youtube_shorts_sync", _fake_shorts_search)
    monkeypatch.setattr("services.core.hustler.services.channel_stats._search_youtube_ytdlp_sync", lambda *_a: [])
    monkeypatch.setattr(
        "services.core.hustler.services.channel_stats.enrich_and_filter_external_prototypes",
        lambda raw, **_kw: [
            {"video_id": str(r["id"]), "title": str(r["title"]), "url": str(r["url"]), "view_count": r["view_count"], "format": "short"}
            for r in raw if str(r.get("channel")) != "Benim Kanal"
        ],
    )
    res = _collect_external_benchmarks("psikoloji manipülasyon beden", "UC_OWN", "Benim Kanal", "https://youtube.com/@benim", [])
    assert len(seen_queries) >= 2
    assert [r["video_id"] for r in res] == ["ext_vid_1"]


def test_stage24_shorts_search_uses_sp_cama_and_strict_niche_filter(monkeypatch: pytest.MonkeyPatch) -> None:
    assert "Psikoloji" in _broaden_short_queries("Dark Psikoloji İnsan")

    seen_urls: list[str] = []

    class _SearchYdl:
        def __init__(self, _opts: object) -> None:
            pass

        def __enter__(self) -> _SearchYdl:
            return self

        def __exit__(self, *_a: object) -> None:
            pass

        def extract_info(self, query_url: str, download: bool = False) -> dict[str, object]:
            _ = download
            seen_urls.append(query_url)
            if "sp=CAMSAhAB" in query_url:
                return {
                    "entries": [
                        {"id": "flat_zero_1", "title": "Düz Psikoloji Short", "duration": 0, "view_count": 0, "url": "https://www.youtube.com/watch?v=flat_zero_1"},
                        {"id": "short_180_1", "title": "3dk Sınır Psikoloji Short", "duration": 180, "view_count": 15000, "url": "https://www.youtube.com/watch?v=short_180_1"},
                        {"id": "too_long_1", "title": "Çok Uzun Video", "duration": 240, "view_count": 90000, "url": "https://www.youtube.com/watch?v=too_long_1"},
                    ]
                }
            return {"entries": []}

    monkeypatch.setattr(yt_dlp, "YoutubeDL", _SearchYdl)
    items = _search_youtube_shorts_sync("psikoloji manipülasyon", max_results=6)
    ids = {str(it["video_id"]) for it in items}
    assert any("sp=CAMSAhAB" in q for q in seen_urls)
    assert not any("/hashtag/" in q for q in seen_urls)
    assert {"flat_zero_1", "short_180_1"}.issubset(ids)
    assert "too_long_1" not in ids

    filtered = _filter_and_rank_by_niche(
        [
            {"title": "SU 950 TL?", "channel_name": "Vlog Kanal", "view_count": 2_000_000},
            {"title": "Paralel evrende kedi olmak", "channel_name": "Kedi", "view_count": 1_500_000},
            {"title": "Klinik Psikolog - Manipülasyon", "channel_name": "Bilim", "view_count": 35_000},
        ],
        "Dark Psikoloji İnsan manipülasyon",
    )
    assert [r["title"] for r in filtered] == ["Klinik Psikolog - Manipülasyon"]


@pytest.mark.asyncio
async def test_stage24_refresh_inspirations_route_updates_cache(
    env24: tuple[FastAPI, Database, ChannelRepository], monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _db, repo = env24
    chan = await repo.create("Psy 24", "https://youtube.com/@psy24", "Dark Psikoloji İnsan")
    await repo.save_profile(chan.id, json.dumps({"niche_label": "Dark Psikoloji İnsan", "niche_keywords": []}, ensure_ascii=False))
    await repo.save_live_stats_cache(chan.id, {"videos": [], "shorts": [], "niche_benchmarks": [{"video_id": "stale_1"}]})
    seen_rel: list[str] = []

    async def _fake_refresh(*_a: object, **kw: object) -> list[dict[str, object]]:
        seen_rel.append(str(kw.get("relevance_text") or ""))
        return [{"video_id": "fresh_psy_1", "title": "Psikoloji Short", "url": "https://www.youtube.com/shorts/fresh_psy_1", "format": "short", "view_count": 45000}]

    monkeypatch.setattr("services.core.hustler.api.routes.channels.refresh_external_benchmarks", _fake_refresh)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        unauth = await client.post(f"/api/v1/channels/{chan.id}/refresh-inspirations", json={})
        assert unauth.status_code == 401
        res = await client.post(
            f"/api/v1/channels/{chan.id}/refresh-inspirations",
            headers={"Authorization": f"Bearer {TOKEN}"},
            json={},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["count"] == 1
        assert body["live_data"]["niche_benchmarks"][0]["video_id"] == "fresh_psy_1"
        assert "Dark Psikoloji İnsan" in seen_rel[0]

    cached, _ = await repo.get_live_stats_cache(chan.id)
    assert isinstance(cached, dict)
    bench = cached["niche_benchmarks"]
    assert isinstance(bench, list) and bench[0]["video_id"] == "fresh_psy_1"


def test_stage24_honest_critic_zero_media_all_cards_and_missing_audio() -> None:
    empty_slots = [
        {"slot_id": f"e{i}", "start_sec": i * 3.0, "end_sec": (i + 1) * 3.0, "subtitle": "Neden böyle?", "media_path": ""}
        for i in range(5)
    ]
    res_empty = evaluate_short_draft(empty_slots, "Neden böyle? " * 4, None, [], {"pool": 0})
    axes_empty = res_empty["axes"]
    assert isinstance(axes_empty, dict)
    assert axes_empty["visual_relevance"] == 0
    assert int(str(res_empty["overall"])) <= 45
    assert res_empty["passed"] is False

    card_slots = [{**s, "media_path": f"c_{i}.png", "visual_source": "data_card"} for i, s in enumerate(empty_slots)]
    res_cards = evaluate_short_draft(card_slots, "Neden böyle? " * 4, None, [], {"data_card": 5})
    axes_cards = res_cards["axes"]
    assert isinstance(axes_cards, dict)
    assert int(str(axes_cards["visual_relevance"])) <= 74

    pexels_slots = [{**s, "media_path": f"v_{i}.mp4", "visual_source": "pexels"} for i, s in enumerate(empty_slots)]
    res_no_aud = evaluate_short_draft(pexels_slots, "Neden böyle? " * 4, None, [], {"pexels": 5}, has_audio=False)
    assert int(str(res_no_aud["overall"])) <= 65
    assert res_no_aud["passed"] is False
    issues_no_aud = res_no_aud["issues"]
    assert isinstance(issues_no_aud, list) and issues_no_aud[0] == "Seslendirme üretilmedi."


@pytest.mark.asyncio
async def test_stage24_autonomous_producer_tts_fallback_chain(
    env24: tuple[FastAPI, Database, ChannelRepository], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _db, repo = env24
    chan = await repo.create("TTS Yedek 24", "https://youtube.com/@tts24", "Bilim")
    llm = _TwoPassCriticLlm()
    app.state.chat_llm_port = llm
    monkeypatch.setattr("services.core.hustler.services.autonomous_producer._resolve_chat_llm", lambda _req: llm)
    monkeypatch.setenv("PEXELS_API_KEY", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")

    seen_voices: list[str] = []
    wav = tmp_path / "cache_audio" / "ahmet_ok.wav"
    wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x02\x00" * 16000)

    async def _flaky_aud(payload: object, _req: object) -> dict[str, object]:
        vid = str(getattr(payload, "voice_id", ""))
        seen_voices.append(vid)
        if "Emel" in vid:
            raise RuntimeError("403 edge voice error")
        ass = tmp_path / "cache_audio" / "ahmet_ok.ass"
        ass.write_text("[Events]\n", encoding="utf-8")
        return {"audio_path": str(wav), "ass_path": str(ass), "duration_seconds": 9.0, "has_real_alignment": False}

    monkeypatch.setattr("services.core.hustler.services.autonomous_producer.generate_audio", _flaky_aud)

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        res = await client.post(
            f"/api/v1/channels/{chan.id}/produce",
            headers={"Authorization": f"Bearer {TOKEN}"},
            json={"prompt": "Batarya soğutma fiziği", "duration_sec": 9.0, "mode": "fast", "generate_audio": True, "voice_id": "edge:tr-TR-EmelNeural@shorts_energetic"},
        )
        assert res.status_code == 200
        job_id = str(res.json()["job_id"])
        if job_id in app.state.running_jobs:
            await app.state.running_jobs[job_id]
        poll = await client.get(f"/api/v1/channels/{chan.id}/produce/{job_id}", headers={"Authorization": f"Bearer {TOKEN}"})
        p_body = poll.json()
        assert p_body["job"]["status"] == "COMPLETED"
        assert seen_voices[:2] == ["edge:tr-TR-EmelNeural@shorts_energetic", "edge:tr-TR-AhmetNeural"]
        assert p_body["template"]["audio_path"] == str(wav)
        assert "Seslendirme üretilmedi." not in (p_body["template"]["template_dna"]["critic"]["issues"] or [])
