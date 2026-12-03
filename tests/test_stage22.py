from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator
import json
from pathlib import Path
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
from services.core.hustler.services.autonomous_producer import ProduceSpec, create_initial_produce_template
from services.core.hustler.services.format_recipe import build_format_recipe
from services.core.hustler.services.web_researcher import ResearchPack, run_web_research
from services.core.hustler.storage.channels import ChannelRepository

TOKEN = "test-token-stage22"
pytestmark = pytest.mark.usefixtures("offline_channel_stats")


class _MockGeminiResp:
    status_code = 200

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, object]:
        return {
            "candidates": [{
                "content": {"parts": [{"text": json.dumps({"summary": "Kuantum çipleri ultra düşük sıcaklıkta çalışır.", "facts": ["İşlemciler 15 milikelvin düzeyinde soğutulur.", "Hata oranı yeni mimariyle %40 azaldı."]}, ensure_ascii=False)}]},
                "groundingMetadata": {
                    "groundingChunks": [
                        {"web": {"uri": "https://example.org/quantum-chip", "title": "Quantum Chip Report"}},
                        {"web": {"uri": "https://nature.com/articles/q1", "title": "Nature Cryo Study"}},
                        {"web": {"uri": "javascript:alert(1)", "title": "Bad"}},
                    ]
                },
            }]
        }


class _MockGeminiClient:
    captured_payload: dict[str, object] | None = None

    def __init__(self, timeout: float = 20.0) -> None:
        _ = timeout

    async def __aenter__(self) -> "_MockGeminiClient":
        return self

    async def __aexit__(self, *_a: object) -> None:
        return None

    async def post(self, _u: str, headers: dict[str, str], json: dict[str, object]) -> _MockGeminiResp:
        assert headers["x-goog-api-key"] == "gem_test_22"
        _MockGeminiClient.captured_payload = json
        return _MockGeminiResp()


@pytest.mark.asyncio
async def test_stage22_web_researcher_grounding_and_offline_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    offline = await run_web_research("Kuantum bilgisayar nedir?", api_key="")
    assert offline.provider == "offline_fallback"
    assert offline.sources == []
    assert offline.facts == []

    monkeypatch.setattr("services.core.hustler.services.web_researcher.httpx.AsyncClient", _MockGeminiClient)
    pack = await run_web_research("Kuantum çipleri neden soğutulur?", "Bilim", api_key="gem_test_22")
    assert pack.provider == "gemini_grounding"
    assert _MockGeminiClient.captured_payload is not None
    assert _MockGeminiClient.captured_payload.get("tools") == [{"google_search": {}}]
    assert len(pack.facts) == 2
    assert pack.sources == [
        {"title": "Quantum Chip Report", "url": "https://example.org/quantum-chip"},
        {"title": "Nature Cryo Study", "url": "https://nature.com/articles/q1"},
    ]


@pytest_asyncio.fixture
async def env22(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[tuple[FastAPI, Database, ChannelRepository]]:
    monkeypatch.chdir(tmp_path)
    db = Database(tmp_path / "s22.db")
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


class _FakeProduceLlm:
    api_key = "fake_llm"

    async def generate_text(self, _prompt: str) -> LLMResponse:
        body = json.dumps({
            "scenes": [
                {"subtitle": "Kuantum çipleri neden buzdolabından soğuk?", "visual_prompt": "Cryogenic quantum chandelier close-up --ar 9:16", "motionEffect": "zoom_in", "transition": "zoom"},
                {"subtitle": "İşlemciler on beş milikelvinde çalışıyor.", "visual_prompt": "Vertical lab sensor array neon lighting --ar 9:16", "motionEffect": "push_in", "transition": "cut"},
                {"subtitle": "Isı en küçük titreşimde veriyi bozar.", "visual_prompt": "Dynamic electron interference waves --ar 9:16", "motionEffect": "pulse", "transition": "whip"},
                {"subtitle": "Yeni mimari hatayı yüzde kırk düşürdü.", "visual_prompt": "Clean silicon wafer circuit macro --ar 9:16", "motionEffect": "slow_zoom", "transition": "crossfade"},
                {"subtitle": "Bu yüzden her kübit soğutulmak zorunda.", "visual_prompt": "Looping golden cryostat reflection --ar 9:16", "motionEffect": "pull_out", "transition": "loop_seam"},
            ]
        }, ensure_ascii=False)
        return LLMResponse(text=body, prompt_tokens=10, completion_tokens=40, total_tokens=50)


@pytest.mark.asyncio
async def test_stage22_produce_5_steps_sse_grounding_tts_and_fast_mode(
    env22: tuple[FastAPI, Database, ChannelRepository], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _db, repo = env22
    chan = await repo.create("Bilim Lab", "https://youtube.com/@bilim22", "Bilim Shorts")
    app.state.chat_llm_port = _FakeProduceLlm()

    async def _fake_research(prompt: str, niche: str = "", audience: str = "", **_kw: object) -> ResearchPack:
        _ = (prompt, niche, audience)
        return ResearchPack(
            summary="Cryo soğutma kuantum hatalarını azaltır.",
            facts=["İşlemciler 15 milikelvinde çalışır."],
            sources=[{"title": "Quantum Lab", "url": "https://example.org/quantum-lab"}],
            provider="gemini_grounding",
        )

    wav = tmp_path / "cache_audio" / "prod_tts.wav"
    wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x10\x00" * (16000 * 12))

    async def _fake_gen_audio(payload: object, _req: object) -> dict[str, object]:
        _ = payload
        ass = tmp_path / "cache_audio" / "prod_tts.ass"
        ass.write_text("[Events]\n", encoding="utf-8")
        return {
            "audio_path": str(wav), "ass_path": str(ass), "duration_seconds": 12.0,
            "has_real_alignment": False, "subtitle_cues": [{"index": 1, "start_sec": 0.0, "end_sec": 3.0, "text": "Kuantum çipleri"}],
        }

    monkeypatch.setattr("services.core.hustler.services.autonomous_producer.run_web_research", _fake_research)
    monkeypatch.setattr("services.core.hustler.services.autonomous_producer.generate_audio", _fake_gen_audio)

    broker: EventBroker = app.state.event_broker
    sub = broker.subscribe()
    await anext(sub)
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            unauth = await client.post(f"/api/v1/channels/{chan.id}/produce", json={"prompt": "Kuantum çipleri"})
            assert unauth.status_code == 401

            res = await client.post(
                f"/api/v1/channels/{chan.id}/produce",
                headers={"Authorization": f"Bearer {TOKEN}"},
                json={"prompt": "Kuantum çipleri neden soğutulur?", "duration_sec": 12.0, "mode": "balanced", "generate_audio": True},
            )
            assert res.status_code == 200, res.text
            job_id = str(res.json()["job_id"])
            task = app.state.running_jobs.get(job_id)
            if task is not None:
                await task

            poll = await client.get(f"/api/v1/channels/{chan.id}/produce/{job_id}", headers={"Authorization": f"Bearer {TOKEN}"})
            assert poll.status_code == 200
            p_body = poll.json()
            assert p_body["job"]["status"] == "COMPLETED"
            assert p_body["job"]["progress_pct"] == 100
            tpl = p_body["template"]
            assert tpl["base_video_path"] == ""
            assert tpl["mode"] == "broll"
            assert tpl["audio_path"] == str(wav)
            assert len(tpl["subtitle_cues"]) >= 1
            assert tpl["template_dna"]["research"]["sources"] == [{"title": "Quantum Lab", "url": "https://example.org/quantum-lab"}]
            assert 8 <= len(tpl["narration_script"].split()) <= 45
            assert all(s["prompt"] and s["subtitle"] for s in tpl["slots"])

        steps_seen: list[int] = []
        for _ in range(20):
            raw_evt = await asyncio.wait_for(anext(sub), timeout=2.0)
            if raw_evt.startswith("data: "):
                evt = json.loads(raw_evt[6:])
                if evt.get("event") == "produce.progress" and evt.get("job_id") == job_id:
                    steps_seen.append(int(evt["step"]))
                    if evt.get("status") == "COMPLETED":
                        break
        assert [1, 2, 3, 4, 5] == steps_seen[:5]

        # mode='fast' web araştırmayı atlar
        research_called = False

        async def _should_not_run(*_a: object, **_kw: object) -> ResearchPack:
            nonlocal research_called
            research_called = True
            return ResearchPack(summary="", facts=[], sources=[], provider="offline_fallback")

        monkeypatch.setattr("services.core.hustler.services.autonomous_producer.run_web_research", _should_not_run)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            fast_res = await client.post(
                f"/api/v1/channels/{chan.id}/produce",
                headers={"Authorization": f"Bearer {TOKEN}"},
                json={"prompt": "Borsa açılış psikolojisi", "duration_sec": 15.0, "mode": "fast", "generate_audio": False},
            )
            assert fast_res.status_code == 200
            fast_job = str(fast_res.json()["job_id"])
            if fast_job in app.state.running_jobs:
                await app.state.running_jobs[fast_job]
            fast_poll = await client.get(f"/api/v1/channels/{chan.id}/produce/{fast_job}", headers={"Authorization": f"Bearer {TOKEN}"})
            assert fast_poll.json()["job"]["status"] == "COMPLETED"
            assert fast_poll.json()["template"]["template_dna"]["research"]["sources"] == []
            assert research_called is False
    finally:
        if isinstance(sub, AsyncGenerator):
            await sub.aclose()


@pytest.mark.asyncio
async def test_stage22_tts_failure_preserves_completed_script_with_warning(
    env22: tuple[FastAPI, Database, ChannelRepository], monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _db, repo = env22
    chan = await repo.create("Uyarı Kanalı", "https://youtube.com/@warn22", "Finans")

    async def _boom_audio(*_a: object, **_kw: object) -> dict[str, object]:
        raise RuntimeError("TTS geçici kesinti")

    monkeypatch.setattr("services.core.hustler.services.autonomous_producer.generate_audio", _boom_audio)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        res = await client.post(
            f"/api/v1/channels/{chan.id}/produce",
            headers={"Authorization": f"Bearer {TOKEN}"},
            json={"prompt": "Enflasyon sepeti nasıl ölçülür?", "mode": "fast", "generate_audio": True},
        )
        assert res.status_code == 200
        job_id = str(res.json()["job_id"])
        if job_id in app.state.running_jobs:
            await app.state.running_jobs[job_id]
        poll = await client.get(f"/api/v1/channels/{chan.id}/produce/{job_id}", headers={"Authorization": f"Bearer {TOKEN}"})
        body = poll.json()
        assert body["job"]["status"] == "COMPLETED"
        assert body["template"]["narration_script"]
        assert body["template"]["template_dna"]["production_warnings"]


@pytest.mark.asyncio
async def test_stage22_produce_preserves_recipe_subtitle_style_in_ass(
    env22: tuple[FastAPI, Database, ChannelRepository], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _db, repo = env22
    chan = await repo.create("Tipografi Kanalı", "https://youtube.com/@typo22", "Bilim")
    recipe = build_format_recipe(
        10.0,
        [
            {"slot_id": "slot_1", "start_sec": 0.0, "end_sec": 5.0},
            {"slot_id": "slot_2", "start_sec": 5.0, "end_sec": 10.0},
        ],
        {"subtitle_style": {"font": "mono", "size": "lg", "color": "#00F0FF", "y_pct": 72, "bg_mode": "outline"}},
        "Test reçete metni",
    )
    recipe_tpl = await repo.create_template(
        chan.id,
        "Özel Stil Reçetesi",
        "",
        duration_sec=10.0,
        slots=[{"slot_id": "slot_1", "start_sec": 0.0, "end_sec": 10.0}],
        template_dna={"recipe": recipe},
    )

    wav = tmp_path / "cache_audio" / "custom_style.wav"
    wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x10\x00" * (16000 * 10))

    seen_sub_style: dict[str, object] = {}

    async def _fake_gen_audio(payload: object, _req: object) -> dict[str, object]:
        sub = getattr(payload, "subtitle_style", None)
        if sub is not None:
            seen_sub_style["font"] = getattr(sub, "font", None)
            seen_sub_style["color"] = getattr(sub, "color", None)
        ass = tmp_path / "cache_audio" / "custom_style.ass"
        ass.write_text("[Events]\n", encoding="utf-8")
        return {
            "audio_path": str(wav),
            "ass_path": str(ass),
            "duration_seconds": 10.0,
            "has_real_alignment": False,
            "subtitle_cues": [{"index": 1, "start_sec": 0.0, "end_sec": 5.0, "text": "Özel stil testi"}],
        }

    monkeypatch.setattr("services.core.hustler.services.autonomous_producer.generate_audio", _fake_gen_audio)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        res = await client.post(
            f"/api/v1/channels/{chan.id}/produce",
            headers={"Authorization": f"Bearer {TOKEN}"},
            json={"prompt": "Özel yazı stili testi", "template_id": recipe_tpl.id, "duration_sec": 10.0, "mode": "fast", "generate_audio": True},
        )
        assert res.status_code == 200
        job_id = str(res.json()["job_id"])
        if job_id in app.state.running_jobs:
            await app.state.running_jobs[job_id]
        poll = await client.get(f"/api/v1/channels/{chan.id}/produce/{job_id}", headers={"Authorization": f"Bearer {TOKEN}"})
        body = poll.json()
        assert body["job"]["status"] == "COMPLETED"
        assert seen_sub_style == {"font": "mono", "color": "#00F0FF"}
        ass_content = Path(str(body["template"]["ass_path"])).read_text(encoding="utf-8")
        assert "Consolas" in ass_content
        assert "&H00FFF000&" in ass_content


@pytest.mark.asyncio
async def test_stage22_default_30s_produce_builds_balanced_6_to_10_scenes(
    env22: tuple[FastAPI, Database, ChannelRepository],
) -> None:
    _app, _db, repo = env22
    chan = await repo.create("Dinamik Ritim 22", "https://youtube.com/@dyn22", "Psikoloji")
    old_three = await repo.create_template(
        chan.id, "Eski 3 Sahne", "", duration_sec=30.0,
        slots=[
            {"slot_id": "o1", "start_sec": 0.0, "end_sec": 10.0},
            {"slot_id": "o2", "start_sec": 10.0, "end_sec": 20.0},
            {"slot_id": "o3", "start_sec": 20.0, "end_sec": 30.0},
        ],
    )
    tpl, _rec = await create_initial_produce_template(
        repo, chan, [old_three], ProduceSpec(channel_id=chan.id, prompt="Dark psikoloji sinyalleri", duration_sec=30.0)
    )
    assert 6 <= len(tpl.slots) <= 10
    spans = [float(str(s["end_sec"])) - float(str(s["start_sec"])) for s in tpl.slots]
    assert max(spans) <= 5.5


@pytest.mark.asyncio
async def test_stage22_generate_audio_hashes_filename_and_cleans_stale(
    env22: tuple[FastAPI, Database, ChannelRepository], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from services.core.hustler.api.routes.pipeline import AudioRequest, generate_audio
    from services.core.hustler.infrastructure.timestamp_normalizer import WordTiming
    from starlette.requests import Request as StarletteRequest

    app, _db, _repo = env22
    monkeypatch.setattr("services.core.hustler.api.routes.pipeline._resolve_env_key", lambda _n: "")

    class _FakeTtsPort:
        async def generate_audio_stream(self, text: str, output_path: str, voice_id: str, **_kw: object) -> None:
            _ = (text, voice_id)
            Path(output_path).write_bytes(b"MP3" + text.encode("utf-8"))

        async def generate_audio_with_timing(self, text: str, output_path: str, voice_id: str, **_kw: object) -> list[WordTiming]:
            _ = voice_id
            Path(output_path).write_bytes(b"ID3" + text.encode("utf-8") * 5)
            return [WordTiming(word=w, start_ms=i * 400, end_ms=(i + 1) * 400) for i, w in enumerate(text.split() or ["test"])]

        def get_total_chars_processed(self) -> int:
            return 10

    app.state.tts_port = _FakeTtsPort()
    req = StarletteRequest({"type": "http", "app": app})
    res1 = await generate_audio(AudioRequest(script_id="tpl_hash_1", text="Birinci senaryo metni", voice_id="nPczCjzI2devNBz1zQrb"), req)
    p1 = Path(str(res1["audio_path"]))
    assert p1.is_file() and p1.name.startswith("tpl_hash_1_") and len(p1.stem.split("_")[-1]) == 8

    res2 = await generate_audio(AudioRequest(script_id="tpl_hash_1", text="Tamamen farklı ikinci senaryo metni", voice_id="nPczCjzI2devNBz1zQrb"), req)
    p2 = Path(str(res2["audio_path"]))
    assert p2.is_file() and p2 != p1 and not p1.exists()


@pytest.mark.asyncio
async def test_stage22_default_voice_priority_and_last_slot_end_scaling(
    env22: tuple[FastAPI, Database, ChannelRepository], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from services.core.hustler.services.autonomous_producer import _run_audio_step
    from starlette.requests import Request as StarletteRequest

    app, _db, repo = env22
    chan = await repo.create("Ses Önceliği", "https://youtube.com/@voice22", "Bilim")
    monkeypatch.setattr("services.core.hustler.services.autonomous_producer._resolve_env_key", lambda name: "k" if name == "ELEVENLABS_API_KEY" else "")
    t_el, _ = await create_initial_produce_template(repo, chan, [], ProduceSpec(channel_id=chan.id, prompt="ElevenLabs testi", duration_sec=12.0))
    assert t_el.voice_id == "nPczCjzI2devNBz1zQrb"

    monkeypatch.setattr("services.core.hustler.services.autonomous_producer._resolve_env_key", lambda name: "k" if name == "GEMINI_API_KEY" else "")
    t_gem, _ = await create_initial_produce_template(repo, chan, [], ProduceSpec(channel_id=chan.id, prompt="Gemini testi", duration_sec=12.0))
    assert t_gem.voice_id == "gemini:Charon:documentary_deep"

    monkeypatch.setattr("services.core.hustler.services.autonomous_producer._resolve_env_key", lambda _name: "")
    t_edge, _ = await create_initial_produce_template(repo, chan, [], ProduceSpec(channel_id=chan.id, prompt="Edge testi", duration_sec=12.0))
    assert t_edge.voice_id == "edge:tr-TR-AhmetNeural@documentary_deep"

    tpl_drift = await repo.create_template(
        chan.id, "Kayma Testi", "", duration_sec=10.0,
        slots=[{"slot_id": "s1", "start_sec": 0.0, "end_sec": 4.0, "subtitle": "A"}, {"slot_id": "s2", "start_sec": 4.0, "end_sec": 7.5, "subtitle": "B"}],
        narration_script="İlk iki üç dört",
    )
    wav = tmp_path / "cache_audio" / "drift.wav"
    wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x01\x00" * 16000)

    async def _fake_audio(_payload: object, _req: object) -> dict[str, object]:
        return {"audio_path": str(wav), "ass_path": str(tmp_path / "cache_audio" / "drift.ass"), "duration_seconds": 10.0, "has_real_alignment": False, "subtitle_cues": [{"index": 1, "start_sec": 0.0, "end_sec": 10.0, "text": "İlk iki üç dört"}]}

    monkeypatch.setattr("services.core.hustler.services.autonomous_producer.generate_audio", _fake_audio)
    _ap, scaled_slots, _dna, _msg = await _run_audio_step(tpl_drift, tpl_drift.narration_script, tpl_drift.slots, {}, repo, StarletteRequest({"type": "http", "app": app}))
    assert float(str(scaled_slots[-1]["end_sec"])) == pytest.approx(10.0, abs=0.05)
