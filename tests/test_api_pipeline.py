from pathlib import Path
import pytest
from httpx import ASGITransport, AsyncClient
from services.core.hustler.db import Database
from services.core.hustler.main import app, SESSION_TOKEN

@pytest.mark.asyncio
async def test_pipeline_unauthorized() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/api/v1/pipeline/script", json={"idea_id": "1", "topic": "t", "title": "tt"})
        assert resp.status_code == 401
        assert resp.headers.get("content-type") == "application/problem+json"

@pytest.mark.asyncio
async def test_pipeline_generate_script() -> None:
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {SESSION_TOKEN}"}
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/api/v1/pipeline/script",
            headers=headers,
            json={"idea_id": "idea_1", "topic": "Yapay Zeka", "title": "Geleceğin Teknolojisi"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "script_id" in data
        assert data["title"] == "Geleceğin Teknolojisi"
        assert len(data["scenes"]) == 3
        assert data["is_approved"] is False

@pytest.mark.asyncio
async def test_pipeline_generate_audio() -> None:
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {SESSION_TOKEN}"}
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/api/v1/pipeline/audio",
            headers=headers,
            json={"script_id": "scr_1", "voice_id": "tr-TR", "text": "Bu bir test seslendirme metnidir."},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["is_generated"] is True
        assert data["duration_seconds"] > 0

@pytest.mark.asyncio
async def test_pipeline_prepare_assets() -> None:
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {SESSION_TOKEN}"}
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/api/v1/pipeline/assets",
            headers=headers,
            json={"script_id": "scr_1", "slots": []},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["slots"]) >= 3
        assert data["all_slots_filled"] is True

@pytest.mark.asyncio
async def test_pipeline_preview() -> None:
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {SESSION_TOKEN}"}
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/api/v1/pipeline/preview",
            headers=headers,
            json={"script_id": "scr_1"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "preview_url" in data
        assert data["is_verified"] is True


@pytest.mark.asyncio
async def test_pipeline_save_script_idempotent(db: Database) -> None:
    from services.core.hustler.storage.scripts import ScriptRepository

    repo = ScriptRepository(db)
    await repo.init_table()
    app.state.db = db
    app.state.script_repo = repo

    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {SESSION_TOKEN}"}
    payload = {
        "script_id": "scr_test_100",
        "title": "İdempotent Senaryo",
        "full_text": "Bu senaryo veritabanına kaydedilecek ve idempotency test edilecektir.",
        "scenes": [{"order": 1, "narration": "Giriş", "visual_prompt": "Prompt 1"}],
        "claims": [{"id": "c1", "text": "İddia 1", "verified": True}],
        "is_approved": True,
    }

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. İlk kayıt: SAVED dönmeli
        resp1 = await client.post("/api/v1/pipeline/script/save", headers=headers, json=payload)
        assert resp1.status_code == 200
        data1 = resp1.json()
        assert data1["status"] == "SAVED"
        assert data1["is_idempotent"] is True
        assert "content_hash" in data1
        assert "updated_at" in data1

        # 2. İkinci kayıt (birebir aynı payload): UNCHANGED dönmeli, hash ve updated_at aynı kalmalı
        resp2 = await client.post("/api/v1/pipeline/script/save", headers=headers, json=payload)
        assert resp2.status_code == 200
        data2 = resp2.json()
        assert data2["status"] == "UNCHANGED"
        assert data2["is_idempotent"] is True
        assert data2["content_hash"] == data1["content_hash"]
        assert data2["updated_at"] == data1["updated_at"]

        # 3. İçerik değiştiğinde: Tekrar SAVED dönmeli ve yeni hash üretilmeli
        modified_payload = dict(payload)
        modified_payload["full_text"] = "Değiştirilmiş senaryo metni burada yer almaktadır ve uzundur."
        resp3 = await client.post("/api/v1/pipeline/script/save", headers=headers, json=modified_payload)
        assert resp3.status_code == 200
        data3 = resp3.json()
        assert data3["status"] == "SAVED"
        assert data3["content_hash"] != data1["content_hash"]
        assert data3["updated_at"] >= data1["updated_at"]


@pytest.mark.asyncio
async def test_pipeline_pydantic_validation_and_real_engine_outputs() -> None:
    from pathlib import Path
    import wave

    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {SESSION_TOKEN}"}
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Boş alan gönderildiğinde Pydantic BaseModel doğrulaması 422 dönmeli
        bad_resp = await client.post(
            "/api/v1/pipeline/script",
            headers=headers,
            json={"idea_id": "", "topic": "", "title": ""},
        )
        assert bad_resp.status_code == 422

        # Audio uç noktası gerçek okunabilir PCM WAV ve .ass altyazı üretmeli
        audio_resp = await client.post(
            "/api/v1/pipeline/audio",
            headers=headers,
            json={"script_id": "scr_real_test", "voice_id": "tr-TR", "text": "Gerçek kelime hizalama ve ses testi."},
        )
        assert audio_resp.status_code == 200
        audio_data = audio_resp.json()
        audio_path = Path(audio_data["audio_path"])
        ass_path = Path(audio_data["ass_path"])
        assert audio_path.is_file() and audio_path.stat().st_size > 44
        if audio_path.suffix.lower() == ".wav":
            with wave.open(str(audio_path), "rb") as wf:
                assert wf.getnchannels() == 1
                assert wf.getnframes() > 0
        else:
            raw = audio_path.read_bytes()
            assert audio_path.suffix.lower() == ".mp3" and len(raw) > 256
            assert raw.startswith(b"ID3") or (raw[0] == 0xFF and (raw[1] & 0xE0) == 0xE0)
            assert audio_data["tts_mode"] in ("edge_tts", "elevenlabs")
        assert ass_path.is_file()
        assert "[Events]" in ass_path.read_text(encoding="utf-8")
        assert audio_data["word_count"] == 6


@pytest.mark.asyncio
async def test_pipeline_rejects_with_503_when_ffmpeg_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    import shutil

    monkeypatch.setattr(shutil, "which", lambda _name: None)
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {SESSION_TOKEN}"}
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        prev_resp = await client.post("/api/v1/pipeline/preview", headers=headers, json={"script_id": "scr_noff"})
        assert prev_resp.status_code == 503

        rnd_resp = await client.post(
            "/api/v1/pipeline/render", headers=headers, json={"script_id": "scr_noff", "profile": "DRAFT"}
        )
        assert rnd_resp.status_code == 503


@pytest.mark.asyncio
async def test_assistant_chat_structured_markdown_detail_level_and_followups(
    db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    from services.core.hustler.api.routes import pipeline as pipe_routes
    from services.core.hustler.infrastructure.llm_port import LLMResponse
    from services.core.hustler.storage.channels import ChannelRepository

    raw = "### Özet\n\n* **Vurgu:** `ffprobe` kontrolü.\n  * Alt madde\n\n\n\n### Sonraki Adım\nDevam et."
    cleaned = pipe_routes._sanitize_assistant_reply(raw)
    assert "### Özet" in cleaned
    assert "**Vurgu:**" in cleaned
    assert "`ffprobe`" in cleaned
    assert "- **Vurgu:**" in cleaned
    assert "  - Alt madde" in cleaned
    assert "\n\n\n" not in cleaned

    ch_repo = ChannelRepository(db)
    await ch_repo.init_table()
    app.state.db = db

    captured_prompts: list[str] = []

    class _FakeAssistantLlm:
        api_key = "test-key"

        async def generate_text(self, prompt: str) -> LLMResponse:
            captured_prompts.append(prompt)
            return LLMResponse(
                text="### Özet\n* **Kanca:** İlk `2s` çok hızlı.\n\n### Aksiyonlar\n- **Kesim:** Süreyi düşür.\n\n### Sonraki Adım\nSeslendir.",
                prompt_tokens=10,
                completion_tokens=20,
                total_tokens=30,
            )

    monkeypatch.setattr(pipe_routes, "_resolve_chat_llm", lambda _req: _FakeAssistantLlm())
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {SESSION_TOKEN}"}

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r_concise = await client.post(
            "/api/v1/pipeline/chat",
            headers=headers,
            json={"message": "İlk 3 saniye kancayı güçlendir", "detail_level": "concise"},
        )
        assert r_concise.status_code == 200
        d1 = r_concise.json()
        assert "### Özet" in d1["reply"]
        assert "**Kanca:**" in d1["reply"]
        assert "`2s`" in d1["reply"]
        assert "- **Kanca:**" in d1["reply"]
        assert isinstance(d1["followups"], list) and len(d1["followups"]) == 3
        assert d1["routed_mode"] in ("fast", "deep")
        assert "concise" in captured_prompts[-1]

        r_local = await client.post(
            "/api/v1/pipeline/chat",
            headers=headers,
            json={"message": "Yerel durum?", "detail_level": "concise", "model_mode": "local"},
        )
        assert r_local.status_code == 200
        assert r_local.json()["provider"] == "hustler-local-analyzer"
        assert r_local.json()["routed_mode"] == "local"

        r_detail = await client.post(
            "/api/v1/pipeline/chat",
            headers=headers,
            json={"message": "Görsel prompt detayı ver", "detail_level": "detailed"},
        )
        assert r_detail.status_code == 200
        assert "detailed" in captured_prompts[-1]
        assert "Görsel Prompt Yaz" in r_detail.json()["followups"]

        r_bad = await client.post(
            "/api/v1/pipeline/chat",
            headers=headers,
            json={"message": "Test", "detail_level": "verbose"},
        )
        assert r_bad.status_code == 422


def test_assistant_router_and_discovery_hook_clean() -> None:
    from services.core.hustler.discovery.service import _entry_to_search_item
    from services.core.hustler.services.assistant_router import select_auto_target

    assert select_auto_target("Kısa soru", "concise") == "fast"
    assert select_auto_target("İlk 3 saniye kanca stratejisi nedir?", "concise") == "deep"
    assert select_auto_target("Kısa soru", "detailed") == "deep"
    assert select_auto_target("x" * 150, "concise") == "deep"

    item = _entry_to_search_item(
        {
            "id": "vid_clean_1",
            "title": "Gece Uyku Hikayesi",
            "duration": 12002,
            "channel": "SleepNomad",
            "view_count": 50000,
        },
        "uyku",
    )
    assert item is not None
    hook = str(item["hook"])
    assert "(Video 16:9)" not in hook
    assert "(Shorts 9:16)" not in hook
    assert "• 200:02" not in hook
    assert item["channel_name"] == "SleepNomad"
    assert item["duration_text"] == "200:02"


def test_stage13_real_dna_metrics_presets_and_style_dna_sync(tmp_path: Path) -> None:
    import asyncio
    from fastapi import FastAPI
    import httpx

    from services.core.hustler.api.routes.channels import router as ch_router
    from services.core.hustler.db import Database
    from services.core.hustler.providers.transcript import TranscriptSegment
    from services.core.hustler.services.channel_nle_presets import build_channel_nle_presets
    from services.core.hustler.services.channel_profile import ChannelProfile
    from services.core.hustler.services.template_dna_metrics import compute_real_dna_metrics
    from services.core.hustler.storage.channels import ChannelRepository

    segs = [
        TranscriptSegment(text="Hızlı kanca burada başlar", start_sec=0.0, duration_sec=2.0),
        TranscriptSegment(text="İkinci cümle hemen devam eder", start_sec=2.0, duration_sec=2.0),
    ]
    trans = [
        {"cut_sec": 2.0, "transition": "whip_left", "transition_duration_sec": 0.22, "sfx": "whoosh"},
        {"cut_sec": 4.2, "transition": "zoom", "transition_duration_sec": 0.26, "sfx": "impact"},
    ]
    dna = compute_real_dna_metrics([2.0, 2.2, 2.4], trans, segs, {"caption_font": "impact", "caption_color": "#FFE600"})
    assert dna["wpm"] == 135
    assert float(str(dna["cps"])) > 10.0
    assert dna["avg_words_per_cue"] == 4.5
    assert dna["words_per_cue"] == 4
    assert dna["avg_cue_duration_sec"] == 2.0
    assert dna["transition_counts"] == {"whip_left": 1, "zoom": 1}
    assert dna["dominant_sfx"] == "none" and dna["sfx_sequence"] == []

    prof = ChannelProfile(
        niche_label="Teknoloji & Yapay Zeka",
        niche_keywords=["yapay zeka", "yazılım"],
        audience="Geliştiriciler",
        tone="net ve hızlı",
        content_style="kıyaslama odaklı",
        visual_subject_en="modern tech desk 9:16",
        top_titles=["Codex vs. Claude Code Full Review 2026"],
        avg_short_duration_sec=24.0,
        confidence=0.85,
        source="test",
    )
    presets = build_channel_nle_presets(prof)
    assert presets
    for p in presets:
        assert int(str(p["fit_score"])) >= 65
        slots = p["slots"]
        assert isinstance(slots, list) and len(slots) >= 7
        for s in slots:
            assert isinstance(s, dict)
            assert "Codex vs. Claude Code" not in str(s.get("subtitle", ""))

    async def _post_style_dna() -> None:
        db = Database(tmp_path / "stage13.db")
        await db.init()
        try:
            repo = ChannelRepository(db)
            await repo.init_table()
            chan = await repo.create("Tech Lab", "https://youtube.com/@techlab", "Yapay zeka karşılaştırma")

            local_app = FastAPI()
            local_app.state.session_token = SESSION_TOKEN
            local_app.state.db = db
            local_app.state.channel_repo = repo
            local_app.include_router(ch_router, prefix="/api/v1")

            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=local_app), base_url="http://test"
            ) as client:
                resp = await client.post(
                    f"/api/v1/channels/{chan.id}/style-dna",
                    headers={"Authorization": f"Bearer {SESSION_TOKEN}"},
                    json={
                        "subtitle_style": {"font": "pop", "size": "lg", "color": "#00F0FF", "yPct": 76, "bgMode": "box"},
                        "dominant_transition": "whip_left",
                        "transition_sequence": ["cut", "whip_left", "zoom"],
                        "avg_cut_sec": 2.1,
                        "sfx_pattern": ["none", "whoosh", "impact"],
                        "pacing_label": "Hızlı",
                    },
                )
            assert resp.status_code == 200
            assert resp.json()["default_style_dna"]["dominant_transition"] == "whip_left"
            saved_chan = await repo.get_by_id(chan.id)
            assert saved_chan is not None and saved_chan.profile_json is not None
            assert "whip_left" in saved_chan.profile_json
        finally:
            await db.close()

    asyncio.run(_post_style_dna())


def test_stage14_external_prototypes_and_create_original_short(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Aşama 14: trust_shorts_shelf, dış-kanal + izlenme/beğeni barajı ve %100 özgün Shorts üretimi."""
    import asyncio
    import httpx
    import yt_dlp
    from fastapi import FastAPI
    from services.core.hustler.api.routes.channels import router as ch_router
    from services.core.hustler.discovery.external_prototypes import enrich_and_filter_external_prototypes
    from services.core.hustler.discovery.service import _entry_to_search_item
    from services.core.hustler.storage.channels import ChannelRepository

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    shelf_none = _entry_to_search_item(
        {"id": "shelf001", "title": "Shorts Raf Öğesi", "url": "https://www.youtube.com/watch?v=shelf001", "view_count": 45000, "duration": None, "channel": "Dış Kaynak"},
        "kuantum",
        shorts_only=True,
        trust_shorts_shelf=True,
    )
    assert shelf_none is not None and shelf_none["format"] == "short"
    assert _entry_to_search_item(
        {"id": "long001", "title": "Uzun", "duration": 180, "view_count": 50000},
        "kuantum",
        shorts_only=True,
        trust_shorts_shelf=True,
    ) is None

    class _MockYdl:
        def __init__(self, _opts: object) -> None:
            pass

        def __enter__(self) -> "_MockYdl":
            return self

        def __exit__(self, *_a: object) -> None:
            pass

        def extract_info(self, url: str, download: bool = False) -> dict[str, object]:
            _ = download
            if "ext_good" in url:
                return {"id": "ext_good", "view_count": 120_000, "like_count": 4200, "duration": 34, "channel": "Yabancı Bilim", "channel_id": "UC_EXT1"}
            return {"id": "ext_low", "view_count": 1200, "like_count": 15, "duration": 29, "channel": "Küçük Kanal", "channel_id": "UC_LOW"}

    monkeypatch.setattr(yt_dlp, "YoutubeDL", _MockYdl)
    candidates: list[dict[str, object]] = [
        {"video_id": "own_vid_1", "id": "own_vid_1", "title": "Kendi Video ID", "view_count": 500_000, "like_count": 20_000, "duration": 35, "channel_name": "Başka Ad"},
        {"video_id": "own_name_1", "id": "own_name_1", "title": "Kendi Adım", "view_count": 300_000, "like_count": 9_000, "duration": 40, "channel_name": "Benim Kanalım"},
        {"video_id": "own_handle_1", "id": "own_handle_1", "title": "Kendi Handle", "view_count": 250_000, "like_count": 8_000, "duration": 30, "channel_name": "@benimkanal", "channel_url": "https://youtube.com/@benimkanal"},
        {"video_id": "ext_good", "id": "ext_good", "title": "Viral Dış Short", "view_count": 120_000, "like_count": 0, "duration": 0, "channel_name": "Yabancı Bilim", "format": "short"},
        {"video_id": "ext_ok2", "id": "ext_ok2", "title": "İkinci Dış Short", "view_count": 80_000, "like_count": 1500, "duration": 28, "channel_name": "Diğer Kanal", "format": "short"},
        {"video_id": "ext_ok3", "id": "ext_ok3", "title": "Üçüncü Dış Short", "view_count": 40_000, "like_count": 900, "duration": 31, "channel_name": "Üçüncü Kanal", "format": "short"},
        {"video_id": "ext_low", "id": "ext_low", "title": "Baraj Altı", "view_count": 1200, "like_count": 15, "duration": 29, "channel_name": "Küçük Kanal", "format": "short"},
    ]
    filtered = enrich_and_filter_external_prototypes(
        candidates,
        target_channel_id="UC_MINE",
        target_channel_name="Benim Kanalım",
        target_handle="@benimkanal",
        own_video_ids={"own_vid_1"},
        min_views=10_000,
        min_likes=250,
        shorts_only=True,
    )
    out_ids = [str(x["video_id"]) for x in filtered]
    assert "own_vid_1" not in out_ids
    assert "own_name_1" not in out_ids
    assert "own_handle_1" not in out_ids
    assert "ext_low" not in out_ids
    assert out_ids == ["ext_good", "ext_ok2", "ext_ok3"]
    assert filtered[0]["like_count"] == 4200

    async def _run_original_endpoint() -> None:
        db = Database(tmp_path / "stage14.db")
        await db.init()
        try:
            repo = ChannelRepository(db)
            await repo.init_table()
            chan = await repo.create("Bilim Lab", "https://youtube.com/@bilimlab", "Evren ve astrofizik")
            await repo.add_media_asset(chan.id, "broll_video", "Uzay B-Roll", "assets/pool/space.mp4", tags=["uzay", "evren"])
            await repo.add_media_asset(chan.id, "bgm", "Karanlık Synth", "assets/pool/dark.mp3")

            local_app = FastAPI()
            local_app.state.session_token = SESSION_TOKEN
            local_app.state.db = db
            local_app.state.channel_repo = repo
            local_app.include_router(ch_router, prefix="/api/v1")
            headers = {"Authorization": f"Bearer {SESSION_TOKEN}"}

            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=local_app), base_url="http://test") as client:
                await client.post(
                    f"/api/v1/channels/{chan.id}/style-dna",
                    headers=headers,
                    json={
                        "subtitle_style": {"font": "pop", "size": "lg", "color": "#00F0FF", "yPct": 76, "bgMode": "box"},
                        "dominant_transition": "whip_left",
                        "transition_sequence": ["cut", "whip_left"],
                        "avg_cut_sec": 2.2,
                        "sfx_pattern": ["none", "whoosh"],
                        "pacing_label": "Hızlı",
                    },
                )
                resp = await client.post(
                    f"/api/v1/channels/{chan.id}/prototypes/create-original",
                    headers=headers,
                    json={
                        "prototype_title": "Why Quantum Computers Break Everything",
                        "prototype_hook": "In 5 seconds encryption fails",
                        "source_channel": "GlobalTech",
                        "source_url": "https://youtube.com/shorts/xyz987",
                        "view_count": 250000,
                        "like_count": 8200,
                    },
                )
            assert resp.status_code == 201
            body = resp.json()
            assert body["applied_channel_dna"] is True
            assert body["pool_matched_slots"] >= 8
            tpl = body["template"]
            assert tpl["base_video_path"] == ""
            assert tpl["has_original_audio"] is False
            assert tpl["mode"] == "broll"
            assert tpl["bgm_path"] == "assets/pool/dark.mp3"
            assert tpl["title"] != "Why Quantum Computers Break Everything"
            assert tpl["subtitle_style"]["font"] == "pop"
            assert tpl["subtitle_style"]["mask_source_caption"] is False
            assert 8 <= len(tpl["slots"]) <= 13
            assert len(tpl["subtitle_cues"]) == len(tpl["slots"])
        finally:
            await db.close()

    asyncio.run(_run_original_endpoint())


def test_stage16_audio_envelope_word_cues_blur_and_fresh_ass(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio
    import base64
    from array import array
    import math
    import wave
    import httpx
    from fastapi import FastAPI
    from services.core.hustler.api.routes import pipeline as pipe_routes
    from services.core.hustler.api.routes.channels import router as ch_router
    from services.core.hustler.db import Database
    from services.core.hustler.domain.models.profile import RenderProfile
    from services.core.hustler.generators.subtitle_generator import cues_from_word_timings
    from services.core.hustler.generators.timeline_compiler import AudioMixSpec, SlotClip, TimelineCompiler
    from services.core.hustler.infrastructure.audio_cache import AudioCache
    from services.core.hustler.services.caption_band_detector import build_caption_cleanup_filter
    from services.core.hustler.services.voice_mastering import align_words_to_audio_envelope
    from services.core.hustler.storage.channels import ChannelRepository

    sr = 16000
    tone = [int(12000 * math.sin(2.0 * math.pi * 440.0 * i / sr)) for i in range(int(sr * 0.60))]
    pcm = array("h", ([0] * int(sr * 0.40)) + tone + ([0] * int(sr * 0.35)) + tone + ([0] * int(sr * 0.15)))
    wav_path = tmp_path / "speech_gaps.wav"
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())

    timings = align_words_to_audio_envelope("Birinci cümle. İkinci cümle.", wav_path, 2.1)
    assert len(timings) == 4
    assert timings[0].start_ms >= 340
    assert timings[1].end_ms <= 1080
    assert timings[2].start_ms >= 1280
    assert timings[-1].end_ms <= 2020

    cues = cues_from_word_timings(timings, words_per_cue=2)
    assert len(cues) == 2 and cues[0]["words"] == [
        {"w": "Birinci", "s": round(timings[0].start_ms / 1000.0, 3), "e": round(timings[0].end_ms / 1000.0, 3)},
        {"w": "cümle.", "s": round(timings[1].start_ms / 1000.0, 3), "e": round(timings[1].end_ms / 1000.0, 3)},
    ]

    blur_f = build_caption_cleanup_filter(True, "blur", 10, 48, 80, 14, 1080, 1920)
    assert "boxblur=" in blur_f and "delogo=" not in blur_f
    cmd = TimelineCompiler(RenderProfile.DRAFT).build(
        [SlotClip(0.0, 2.1)], audio_path=str(wav_path), ass_path=str(tmp_path / "x.ass"),
        output_path=str(tmp_path / "out.mp4"), total_sec=2.1, mix=AudioMixSpec(mask_source_caption=True, mask_mode="blur"),
    )
    assert "boxblur=" in cmd[cmd.index("-filter_complex") + 1]

    raw_wav = wav_path.read_bytes()

    class _GmTtsResp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            return {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(raw_wav).decode("ascii")}}]}}]}

    class _GmTtsClient:
        def __init__(self, timeout: float = 60.0) -> None:
            _ = timeout

        async def __aenter__(self) -> "_GmTtsClient":
            return self

        async def __aexit__(self, *_a: object) -> None:
            return None

        async def post(self, _u: str, **_kw: object) -> _GmTtsResp:
            return _GmTtsResp()

    async def _run_tts_sync() -> None:
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(pipe_routes, "_resolve_env_key", lambda k: "gm_key" if k == "GEMINI_API_KEY" else "")
        monkeypatch.setattr("services.core.hustler.infrastructure.gemini_tts_adapter.master_voice_file", lambda _i, _o, trim_silence=True: False)

        db = Database(tmp_path / "stage16.db")
        await db.init()
        try:
            repo = ChannelRepository(db)
            await repo.init_table()
            chan = await repo.create("Sync Kanal", "https://youtube.com/@sync", "Test")
            tpl = await repo.create_template(
                chan.id, "Sync Şablon", "", 2.1,
                slots=[
                    {"slot_id": "s1", "label": "#1", "start_sec": 0.0, "end_sec": 1.15, "subtitle": "Eski 1"},
                    {"slot_id": "s2", "label": "#2", "start_sec": 1.15, "end_sec": 2.1, "subtitle": "Eski 2"},
                ],
                narration_script="Birinci cümle. İkinci cümle.",
                voice_id="gemini:Kore:shorts_energetic",
            )
            local_app = FastAPI()
            local_app.state.session_token = SESSION_TOKEN
            local_app.state.db = db
            local_app.state.channel_repo = repo
            local_app.state.audio_cache = AudioCache(str(tmp_path / "acache"))
            local_app.include_router(ch_router, prefix="/api/v1")
            headers = {"Authorization": f"Bearer {SESSION_TOKEN}"}

            real_client = httpx.AsyncClient(transport=httpx.ASGITransport(app=local_app), base_url="http://test")
            monkeypatch.setattr(httpx, "AsyncClient", _GmTtsClient)
            async with real_client as client:
                r1 = await client.post(
                    f"/api/v1/channels/{chan.id}/templates/{tpl.id}/tts",
                    headers=headers,
                    json={"voice_id": "gemini:Kore:shorts_energetic", "subtitle_style": {"font": "impact", "size": "lg", "color": "#FFFFFF", "yPct": 50, "bgMode": "outline", "words_per_cue": 2}},
                )
                assert r1.status_code == 200
                b1 = r1.json()
                assert b1["has_real_alignment"] is True
                assert len(b1["subtitle_cues"]) == 2 and "words" in b1["subtitle_cues"][0]
                ass_txt1 = Path(str(b1["ass_path"])).read_text(encoding="utf-8")
                assert "&H00FFFFFF&" in ass_txt1

                r2 = await client.post(
                    f"/api/v1/channels/{chan.id}/templates/{tpl.id}/tts",
                    headers=headers,
                    json={"voice_id": "gemini:Kore:shorts_energetic", "subtitle_style": {"font": "impact", "size": "lg", "color": "#00FF66", "yPct": 50, "bgMode": "outline", "words_per_cue": 1}},
                )
                assert r2.status_code == 200
                ass_txt2 = Path(str(r2.json()["ass_path"])).read_text(encoding="utf-8")
                assert "&H0066FF00&" in ass_txt2 and "&H00FFFFFF&" not in ass_txt2
        finally:
            await db.close()

    asyncio.run(_run_tts_sync())




