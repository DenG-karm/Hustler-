from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime
import json
from pathlib import Path

from fastapi import FastAPI
import httpx
import pytest
import pytest_asyncio

from services.core.hustler.api.routes.channels import router as channels_router
from services.core.hustler.api.routes.pipeline import router as pipeline_router
from services.core.hustler.db import Database
from services.core.hustler.infrastructure.event_broker import EventBroker
from services.core.hustler.infrastructure.llm_port import LLMResponse
from services.core.hustler.services.channel_automation import run_due_automations
from services.core.hustler.services.web_researcher import ResearchPack
from services.core.hustler.storage.channel_automations import (
    ChannelAutomationRepository,
    compute_next_run_at,
)
from services.core.hustler.storage.channels import ChannelRepository

TOKEN = "test-token-stage25"
pytestmark = pytest.mark.usefixtures("offline_channel_stats")


def test_stage25_compute_next_run_at_modes() -> None:
    now_dt = datetime(2026, 12, 1, 10, 0, 0)
    now_ts = now_dt.timestamp()

    assert compute_next_run_at("interval_hours", interval_hours=6, now_ts=now_ts) == round(now_ts + 6 * 3600.0, 2)

    daily_later = compute_next_run_at("daily", run_hour=15, run_minute=30, now_ts=now_ts)
    assert datetime.fromtimestamp(daily_later) == datetime(2026, 12, 1, 15, 30, 0)

    daily_next_day = compute_next_run_at("daily", run_hour=9, run_minute=0, now_ts=now_ts)
    assert datetime.fromtimestamp(daily_next_day) == datetime(2026, 12, 2, 9, 0, 0)

    weekly_next = compute_next_run_at("weekly", run_hour=9, run_minute=0, now_ts=now_ts)
    assert datetime.fromtimestamp(weekly_next) == datetime(2026, 12, 8, 9, 0, 0)


@pytest_asyncio.fixture
async def env25(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[tuple[FastAPI, Database, ChannelRepository, ChannelAutomationRepository]]:
    monkeypatch.chdir(tmp_path)
    db = Database(tmp_path / "s25.db")
    await db.init()
    ch_repo = ChannelRepository(db)
    await ch_repo.init_table()
    auto_repo = ChannelAutomationRepository(db)
    await auto_repo.init_table()

    app = FastAPI()
    app.state.session_token = TOKEN
    app.state.db = db
    app.state.channel_repo = ch_repo
    app.state.automation_repo = auto_repo
    app.state.event_broker = EventBroker()
    app.state.running_jobs = {}
    app.include_router(channels_router, prefix="/api/v1")
    app.include_router(pipeline_router, prefix="/api/v1")
    try:
        yield app, db, ch_repo, auto_repo
    finally:
        await db.close()


class _FakeAutoLlm:
    api_key = "fake_25"

    async def generate_text(self, _prompt: str) -> LLMResponse:
        scenes = [
            {"subtitle": "Bugün neden herkes bunu konuşuyor?", "visual_prompt": "hook shot --ar 9:16", "motionEffect": "zoom_in", "transition": "zoom"},
            {"subtitle": "Yeni veriler %45 artış gösteriyor.", "visual_prompt": "data chart --ar 9:16", "motionEffect": "push_in", "transition": "cut"},
            {"subtitle": "Kısacası bu gelişme her şeyi değiştiriyor.", "visual_prompt": "closing shot --ar 9:16", "motionEffect": "pull_out", "transition": "loop_seam"},
        ]
        return LLMResponse(text=json.dumps({"scenes": scenes}, ensure_ascii=False), prompt_tokens=10, completion_tokens=20, total_tokens=30)


@pytest.mark.asyncio
async def test_stage25_automation_api_crud_run_now_sse_and_ack(
    env25: tuple[FastAPI, Database, ChannelRepository, ChannelAutomationRepository], monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _db, ch_repo, _auto_repo = env25
    chan = await ch_repo.create("Oto 25", "https://youtube.com/@oto25", "Teknoloji")
    llm = _FakeAutoLlm()
    monkeypatch.setattr("services.core.hustler.services.autonomous_producer._resolve_chat_llm", lambda _req: llm)
    monkeypatch.setenv("PEXELS_API_KEY", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")

    async def _fake_res(*_a: object, **_kw: object) -> ResearchPack:
        return ResearchPack(summary="Özet", facts=["Artış %45 ölçüldü"], sources=[], provider="gemini_grounding")

    monkeypatch.setattr("services.core.hustler.services.autonomous_producer.run_web_research", _fake_res)

    events: list[tuple[str, dict[str, object]]] = []
    broker = app.state.event_broker
    assert isinstance(broker, EventBroker)
    orig_broadcast = broker.broadcast

    def _capture_broadcast(event_type: str, payload: dict[str, object]) -> None:
        events.append((event_type, payload))
        orig_broadcast(event_type, payload)

    monkeypatch.setattr(broker, "broadcast", _capture_broadcast)

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        unauth = await client.get(f"/api/v1/channels/{chan.id}/automation")
        assert unauth.status_code == 401

        put_res = await client.put(
            f"/api/v1/channels/{chan.id}/automation",
            headers={"Authorization": f"Bearer {TOKEN}"},
            json={
                "enabled": True, "brief_prompt": "Günlük yapay zeka özeti", "cadence": "daily",
                "run_hour": 9, "run_minute": 30, "interval_hours": 24, "duration_sec": 25.0,
                "mode": "balanced", "generate_audio": False,
            },
        )
        assert put_res.status_code == 200
        assert put_res.json()["automation"]["enabled"] is True
        assert put_res.json()["automation"]["next_run_at"] is not None

        get_res = await client.get(f"/api/v1/channels/{chan.id}/automation", headers={"Authorization": f"Bearer {TOKEN}"})
        assert get_res.status_code == 200
        assert get_res.json()["automation"]["brief_prompt"] == "Günlük yapay zeka özeti"

        run_res = await client.post(f"/api/v1/channels/{chan.id}/automation/run-now", headers={"Authorization": f"Bearer {TOKEN}"})
        assert run_res.status_code == 200
        r_body = run_res.json()
        assert r_body["status"] == "completed"
        assert r_body["automation"]["unread_draft_count"] == 1
        assert r_body["automation"]["last_template_id"] == r_body["template"]["id"]
        assert any(ev == "automation.draft_ready" and pl.get("channel_id") == chan.id and pl.get("unread_draft_count") == 1 for ev, pl in events)

        ack_res = await client.post(f"/api/v1/channels/{chan.id}/automation/ack", headers={"Authorization": f"Bearer {TOKEN}"})
        assert ack_res.status_code == 200
        assert ack_res.json()["automation"]["unread_draft_count"] == 0


@pytest.mark.asyncio
async def test_stage25_run_due_automations_triggers_only_due_rules(
    env25: tuple[FastAPI, Database, ChannelRepository, ChannelAutomationRepository], monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _db, ch_repo, auto_repo = env25
    ch_due = await ch_repo.create("Vakti Gelen", "https://youtube.com/@due25", "Bilim")
    ch_future = await ch_repo.create("Gelecek", "https://youtube.com/@future25", "Bilim")
    llm = _FakeAutoLlm()
    monkeypatch.setattr("services.core.hustler.services.autonomous_producer._resolve_chat_llm", lambda _req: llm)
    monkeypatch.setenv("PEXELS_API_KEY", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")

    async def _fake_res(*_a: object, **_kw: object) -> ResearchPack:
        return ResearchPack(summary="Özet", facts=["Artış %45 ölçüldü"], sources=[], provider="gemini_grounding")

    monkeypatch.setattr("services.core.hustler.services.autonomous_producer.run_web_research", _fake_res)

    now_ts = 1_800_000_000.0
    await auto_repo.upsert(
        ch_due.id, enabled=True, brief_prompt="Vakti gelen taslak", cadence="interval_hours",
        run_hour=9, run_minute=0, interval_hours=6, duration_sec=25.0, mode="fast",
        generate_audio=False, next_run_at_override=now_ts - 60.0,
    )
    await auto_repo.upsert(
        ch_future.id, enabled=True, brief_prompt="Sonraki taslak", cadence="interval_hours",
        run_hour=9, run_minute=0, interval_hours=6, duration_sec=25.0, mode="fast",
        generate_audio=False, next_run_at_override=now_ts + 3600.0,
    )

    results = await run_due_automations(app, now_ts=now_ts)
    assert len(results) == 1
    assert results[0]["status"] == "completed"

    due_after = await auto_repo.get(ch_due.id)
    future_after = await auto_repo.get(ch_future.id)
    assert due_after is not None and due_after.next_run_at is not None and due_after.next_run_at > now_ts
    assert due_after.unread_draft_count == 1
    assert future_after is not None and future_after.last_run_at is None and future_after.unread_draft_count == 0
