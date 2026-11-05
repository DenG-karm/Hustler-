from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Request
import httpx
import pytest
import pytest_asyncio

from services.core.hustler.api.routes import channels as channels_module
from services.core.hustler.api.routes.channels import router as channels_router
from services.core.hustler.db import Database
from services.core.hustler.infrastructure.llm_port import LLMPort, LLMResponse
from services.core.hustler.services.channel_profile import (
    ChannelProfile,
    build_channel_nle_presets,
    build_channel_profile,
    _generate_preset_slots,
)
from services.core.hustler.services.preset_copy import HOOK_PATTERNS
from services.core.hustler.storage.channels import ChannelRepository

TOKEN = "test-token-profile"
pytestmark = pytest.mark.usefixtures("offline_channel_stats")


@pytest_asyncio.fixture
async def temp_db(tmp_path: Path) -> AsyncIterator[Database]:
    db_file = tmp_path / "test_profile.db"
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
async def test_psychology_channel_profile_niche(channel_repo: ChannelRepository) -> None:
    chan = await channel_repo.create(
        name="Zihin Dedektifi",
        channel_url="https://youtube.com/@zihindedektifi",
        description="İnsan davranışı ve karanlık zihin analizleri",
    )
    profile = await build_channel_profile(chan)
    assert profile.niche_label == "Psikoloji & İnsan Davranışı"
    assert "Girişim" not in profile.niche_label
    assert profile.niche_label != "Özel Niş"


@pytest.mark.asyncio
async def test_substring_regression_no_false_positive_niche(channel_repo: ChannelRepository) -> None:
    chan = await channel_repo.create(
        name="Genel Yaşam Notları",
        channel_url="https://youtube.com/@genelyasam",
        description="Her kişi başarılı olmak için çeşitli parametreler belirlemeli ve dengeli yaşamalıdır.",
    )
    profile = await build_channel_profile(chan)
    assert profile.niche_label != "Finans & Borsa"
    assert profile.niche_label != "Yazılım & Teknoloji"
    assert "Girişim" not in profile.niche_label


@pytest.mark.asyncio
async def test_preset_filtering_psychology_vs_finance(channel_repo: ChannelRepository) -> None:
    chan_psych = await channel_repo.create(
        name="Zihin Dedektifi",
        channel_url="https://youtube.com/@zihindedektifi",
        description="İnsan davranışı ve karanlık zihin analizleri",
    )
    prof_psych = await build_channel_profile(chan_psych)
    presets_psych = build_channel_nle_presets(prof_psych)
    psych_ids = [str(p["id"]) for p in presets_psych]

    assert "preset_dark_documentary" in psych_ids
    assert "preset_story_loop" in psych_ids
    assert "preset_quiz_challenge" not in psych_ids
    assert "preset_tech_breakdown" not in psych_ids

    chan_fin = await channel_repo.create(
        name="Borsa & Finans Rehberi",
        channel_url="https://youtube.com/@borsafinans",
        description="Kripto para, hisse senetleri, borsa ve yatırım stratejileri",
    )
    prof_fin = await build_channel_profile(chan_fin)
    presets_fin = build_channel_nle_presets(prof_fin)
    fin_ids = [str(p["id"]) for p in presets_fin]

    assert fin_ids != psych_ids
    assert any(pid in ["preset_hormozi_shock", "preset_split_comparison"] for pid in fin_ids)
    assert "preset_dark_documentary" not in fin_ids


class _FailingMockLlm(LLMPort):
    def __init__(self) -> None:
        super().__init__(api_key="mock-key")

    async def generate_text(self, prompt: str, **kwargs: object) -> LLMResponse:
        raise RuntimeError("LLM rate limit or connection failure")


def _no_llm(request: Request) -> Optional[LLMPort]:
    return None


def _failing_llm(request: Request) -> Optional[LLMPort]:
    return _FailingMockLlm()


@pytest.mark.asyncio
async def test_analyze_ai_mode_fallback_and_llm_failed(
    temp_db: Database, channel_repo: ChannelRepository, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = FastAPI()
    app.state.session_token = TOKEN
    app.state.db = temp_db
    app.state.channel_repo = channel_repo
    app.include_router(channels_router, prefix="/api/v1")
    headers = {"Authorization": f"Bearer {TOKEN}"}

    chan = await channel_repo.create(
        "Zihin Dedektifi", "https://youtube.com/@zihin", "İnsan psikolojisi ve zihin yapısı"
    )
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        res_tpl = await client.post(
            f"/api/v1/channels/{chan.id}/templates",
            json={"title": "Test Şablon", "base_video_path": "assets/test.mp4", "duration_sec": 30.0},
            headers=headers,
        )
        assert res_tpl.status_code == 201
        tpl_id = res_tpl.json()["template"]["id"]

        # Scenario A: No LLM configured -> ai_mode == "fallback"
        monkeypatch.setattr(channels_module, "_resolve_chat_llm", _no_llm)
        res_fb = await client.post(
            f"/api/v1/channels/{chan.id}/templates/{tpl_id}/analyze",
            json={"topic": "Bilinçaltı Mesajları"},
            headers=headers,
        )
        assert res_fb.status_code == 200
        data_fb = res_fb.json()
        assert data_fb["ai_mode"] == "fallback"
        assert len(str(data_fb["ai_notice"])) > 0

        # Scenario B: LLM throws exception -> ai_mode == "llm_failed"
        monkeypatch.setattr(channels_module, "_resolve_chat_llm", _failing_llm)
        res_fail = await client.post(
            f"/api/v1/channels/{chan.id}/templates/{tpl_id}/analyze",
            json={"topic": "Bilinçaltı Mesajları"},
            headers=headers,
        )
        assert res_fail.status_code == 200
        data_fail = res_fail.json()
        assert data_fail["ai_mode"] == "llm_failed"
        assert len(str(data_fail["ai_notice"])) > 0


@pytest.mark.asyncio
async def test_topic_change_does_not_mutate_channel_niche(
    temp_db: Database, channel_repo: ChannelRepository
) -> None:
    app = FastAPI()
    app.state.session_token = TOKEN
    app.state.db = temp_db
    app.state.channel_repo = channel_repo
    app.include_router(channels_router, prefix="/api/v1")
    headers = {"Authorization": f"Bearer {TOKEN}"}

    chan = await channel_repo.create(
        "Zihin Dünyası", "https://youtube.com/@zihindunyasi", "İnsan davranışı ve karanlık zihin analizleri"
    )
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        res_prof1 = await client.get(f"/api/v1/channels/{chan.id}/profile", headers=headers)
        assert res_prof1.status_code == 200
        assert res_prof1.json()["niche_label"] == "Psikoloji & İnsan Davranışı"

        res_tpl = await client.post(
            f"/api/v1/channels/{chan.id}/templates",
            json={"title": "Analiz Şablonu", "base_video_path": "assets/test.mp4", "duration_sec": 30.0},
            headers=headers,
        )
        assert res_tpl.status_code == 201
        tpl_id = res_tpl.json()["template"]["id"]

        res_an = await client.post(
            f"/api/v1/channels/{chan.id}/templates/{tpl_id}/analyze",
            json={"topic": "Python ve Makine Öğrenimi Yazılım İpuçları"},
            headers=headers,
        )
        assert res_an.status_code == 200

        res_prof2 = await client.get(f"/api/v1/channels/{chan.id}/profile", headers=headers)
        assert res_prof2.status_code == 200
        assert res_prof2.json()["niche_label"] == "Psikoloji & İnsan Davranışı"


def test_preset_slots_visual_prompt_diversity() -> None:
    profile = ChannelProfile(
        niche_label="Teknoloji & Yapay Zeka",
        niche_keywords=["yapay zeka", "teknoloji"],
        audience="Test kitle",
        tone="yenilikçi",
        content_style="veri/analiz",
        visual_subject_en="futuristic cyberpunk technology, glowing silicon microchips",
        top_titles=["AI Geleceği 2026"],
        avg_short_duration_sec=None,
        confidence=0.5,
        source="test",
    )

    hormozi_slots = _generate_preset_slots("preset_hormozi_shock", 15.0, profile)
    doc_slots = _generate_preset_slots("preset_dark_documentary", 45.0, profile)
    tech_slots = _generate_preset_slots("preset_tech_breakdown", 40.0, profile)
    quiz_slots = _generate_preset_slots("preset_quiz_challenge", 30.0, profile)

    # Her sahnenin benzersiz prompt'u olmalı (kamera açısı ile ayrım)
    hormozi_prompts = [str(s["prompt"]) for s in hormozi_slots]
    assert len(set(hormozi_prompts)) == len(hormozi_prompts)

    doc_prompts = [str(s["prompt"]) for s in doc_slots]
    assert len(set(doc_prompts)) == len(doc_prompts)

    tech_prompts = [str(s["prompt"]) for s in tech_slots]
    assert len(set(tech_prompts)) == len(tech_prompts)

    quiz_prompts = [str(s["prompt"]) for s in quiz_slots]
    assert len(set(quiz_prompts)) == len(quiz_prompts)

    # Kameralı açı rollerine uygun
    assert str(hormozi_slots[0]["prompt"]).startswith("extreme close-up,")
    assert any("wide cinematic establishing shot," in str(s["prompt"]) for s in tech_slots)
    assert any("low angle power shot," in str(s["prompt"]) for s in quiz_slots)

    # Midjourney v6 standart parametreleri her promptta
    assert "--ar 9:16 --style raw --v 6.0 --c 5" in str(hormozi_slots[0]["prompt"])
    assert "--ar 9:16 --style raw --v 6.0 --c 5" in str(doc_slots[0]["prompt"])
    assert "--ar 9:16 --style raw --v 6.0 --c 5" in str(tech_slots[0]["prompt"])
    assert "--ar 9:16 --style raw --v 6.0 --c 5" in str(quiz_slots[0]["prompt"])
    assert "futuristic cyberpunk technology" in str(hormozi_slots[0]["prompt"])
    assert "futuristic cyberpunk technology" in str(doc_slots[0]["prompt"])
    assert "futuristic cyberpunk technology" in str(tech_slots[0]["prompt"])


def test_anti_generic_hooks_integrated() -> None:
    profile = ChannelProfile(
        niche_label="Psikoloji & İnsan Davranışı",
        niche_keywords=["zihin", "psikoloji"],
        audience="Test kitle",
        tone="gizemli",
        content_style="anlatı/gizem",
        visual_subject_en="psychological depth, introspective human portraits",
        top_titles=["Bilinçaltı Mesajları"],
        avg_short_duration_sec=None,
        confidence=0.5,
        source="test",
    )

    slots = _generate_preset_slots("preset_hormozi_shock", 15.0, profile)
    doc_slots = _generate_preset_slots("preset_dark_documentary", 45.0, profile)
    niche_hooks = HOOK_PATTERNS["Psikoloji & İnsan Davranışı"]

    assert slots[0]["subtitle"] == niche_hooks["confession"]
    assert doc_slots[0]["subtitle"] == niche_hooks["question"]
    assert slots[0]["subtitle"] != doc_slots[0]["subtitle"]

    placeholders = ("Sahne 1", "Giriş metni buraya", "Video başlığı", "{kw}", "{title}")
    for slot in slots + doc_slots:
        for placeholder in placeholders:
            assert placeholder not in str(slot["subtitle"])
            assert placeholder not in str(slot["prompt"])

    assert "zihin" in str(slots[1]["subtitle"]) or "Bilinçaltı Mesajları" in str(slots[1]["subtitle"])
    assert "Ton: gizemli" in str(slots[0]["directive"])
    assert "Kitle: Test kitle" in str(slots[0]["directive"])


def test_preset_prompts_are_english_only_and_camera_diverse() -> None:
    profile = ChannelProfile(
        niche_label="Psikoloji & İnsan Davranışı",
        niche_keywords=["zihin"],
        audience="Test kitle",
        tone="gizemli",
        content_style="anlatı/gizem",
        visual_subject_en="psychological depth, introspective portraits",
        top_titles=[],
        avg_short_duration_sec=None,
        confidence=0.5,
        source="test",
    )
    doc_slots = _generate_preset_slots("preset_dark_documentary", 45.0, profile)
    for preset_id in ("preset_hormozi_shock", "preset_dark_documentary", "preset_quiz_challenge", "preset_story_loop"):
        for slot in _generate_preset_slots(preset_id, 30.0, profile):
            assert str(slot["prompt"]).isascii()
    cameras = {str(s["prompt"]).split(",")[0] for s in doc_slots}
    assert len(cameras) >= 4
    assert all("mysterious narrative mood" in str(s["prompt"]) for s in doc_slots)


def test_preset_contract_matches_frontend_and_spec_durations() -> None:
    profile = ChannelProfile(
        niche_label="Teknoloji & Yapay Zeka",
        niche_keywords=["teknoloji", "veri"],
        audience="Test kitle",
        tone="yenilikçi",
        content_style="veri/analiz",
        visual_subject_en="futuristic technology",
        top_titles=[],
        avg_short_duration_sec=7.0,
        confidence=0.5,
        source="test",
    )
    expected = {
        "preset_hormozi_shock": 15.0,
        "preset_dark_documentary": 45.0,
        "preset_split_comparison": 25.0,
        "preset_quiz_challenge": 30.0,
        "preset_tech_breakdown": 40.0,
        "preset_story_loop": 35.0,
    }
    presets = build_channel_nle_presets(profile)
    assert presets
    for p in presets:
        assert p["duration_sec"] == expected[str(p["id"])]
        assert isinstance(p["description"], str) and p["description"]
        assert isinstance(p["fit_score"], int)
        assert isinstance(p["subtitle_style"], str)


@pytest.mark.asyncio
async def test_preset_contains_required_fields(channel_repo: ChannelRepository) -> None:
    chan = await channel_repo.create(
        name="Zihin Dedektifi",
        channel_url="https://youtube.com/@zihindedektifi",
        description="İnsan davranışı ve karanlık zihin analizleri",
    )
    profile = await build_channel_profile(chan)
    presets = build_channel_nle_presets(profile)
    required = {"category", "duration_sec", "subtitle_style", "slots"}
    for p in presets:
        assert required.issubset(p.keys()), f"Missing fields in preset {p.get('id')}: {set(p.keys())}"
        assert isinstance(p["duration_sec"], float)
        assert isinstance(p["slots"], list)
        assert len(p["slots"]) > 0


def test_preset_slots_structural_diversity() -> None:
    psych_profile = ChannelProfile(
        niche_label="Psikoloji & İnsan Davranışı",
        niche_keywords=["zihin", "psikoloji"],
        audience="Test kitle",
        tone="gizemli",
        content_style="anlatı/gizem",
        visual_subject_en="cinematic vertical 9:16",
        top_titles=["Test Başlık"],
        avg_short_duration_sec=None,
        confidence=0.5,
        source="test",
    )
    tech_profile = ChannelProfile(
        niche_label="Teknoloji & Yapay Zeka",
        niche_keywords=["yapay zeka", "teknoloji"],
        audience="Test kitle",
        tone="yenilikçi",
        content_style="veri/analiz",
        visual_subject_en="futuristic cyberpunk technology",
        top_titles=["AI Geleceği 2026"],
        avg_short_duration_sec=None,
        confidence=0.5,
        source="test",
    )

    hormozi_slots = _generate_preset_slots("preset_hormozi_shock", 15.0, psych_profile)
    doc_slots = _generate_preset_slots("preset_dark_documentary", 45.0, psych_profile)
    story_slots = _generate_preset_slots("preset_story_loop", 35.0, psych_profile)
    split_slots = _generate_preset_slots("preset_split_comparison", 25.0, psych_profile)
    tech_slots = _generate_preset_slots("preset_tech_breakdown", 40.0, tech_profile)

    assert len(hormozi_slots) == 3
    assert len(doc_slots) == 6
    assert len(story_slots) == 5
    assert len(split_slots) == 4
    assert len(tech_slots) == 6

    assert all(str(s["transition"]) == "cut" for s in hormozi_slots)
    assert all(s["transition"] in ("crossfade", "fade_black") for s in doc_slots)
    assert all(str(s["transition"]) == "loop_seam" for s in story_slots)
    assert hormozi_slots[0]["subtitle"] != tech_slots[0]["subtitle"]

    split_vertical_slots = [
        s for s in split_slots if str(s["label"]).endswith(("Zıtlık A", "Zıtlık B"))
    ]
    assert len(split_vertical_slots) == 2
    assert all(s["layout"] == "split_vertical" for s in split_vertical_slots)
