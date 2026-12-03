"""Kanal otomasyonu arka plan çalıştırıcı ve iç zamanlayıcı (Aşama 25.2)."""

from __future__ import annotations

import asyncio
import time
from typing import Optional

from fastapi import FastAPI, Request
import structlog

from services.core.hustler.db import Database
from services.core.hustler.infrastructure.event_broker import EventBroker
from services.core.hustler.services.autonomous_producer import (
    ProduceSpec,
    create_initial_produce_template,
    run_autonomous_produce,
)
from services.core.hustler.storage.channel_automations import (
    ChannelAutomation,
    ChannelAutomationRepository,
    compute_next_run_at,
)
from services.core.hustler.storage.channels import ChannelRepository
from services.core.hustler.storage.jobs import JobRepository, JobStatus

logger = structlog.get_logger()


def _build_internal_request(app: FastAPI) -> Request:
    return Request({"type": "http", "method": "POST", "path": "/internal/automation", "headers": [], "app": app})


def get_automation_repo(app: FastAPI) -> ChannelAutomationRepository:
    existing = getattr(app.state, "automation_repo", None)
    if isinstance(existing, ChannelAutomationRepository):
        return existing
    db = getattr(app.state, "db", None)
    if not isinstance(db, Database):
        raise RuntimeError("Database is not initialized in app.state")
    repo = ChannelAutomationRepository(db)
    app.state.automation_repo = repo
    return repo


def _get_channel_lock(app: FastAPI, channel_id: str) -> asyncio.Lock:
    locks = getattr(app.state, "automation_locks", None)
    if not isinstance(locks, dict):
        locks = {}
        app.state.automation_locks = locks
    lock = locks.get(channel_id)
    if not isinstance(lock, asyncio.Lock):
        lock = asyncio.Lock()
        locks[channel_id] = lock
    return lock


async def _ensure_repos(app: FastAPI) -> tuple[ChannelRepository, JobRepository, ChannelAutomationRepository]:
    db = getattr(app.state, "db", None)
    ch_repo = getattr(app.state, "channel_repo", None)
    if not isinstance(ch_repo, ChannelRepository):
        if not isinstance(db, Database):
            raise RuntimeError("Database is not initialized")
        ch_repo = ChannelRepository(db)
    j_repo = getattr(app.state, "job_repo", None)
    if not isinstance(j_repo, JobRepository):
        if not isinstance(db, Database):
            raise RuntimeError("Database is not initialized")
        j_repo = JobRepository(db)
        await j_repo.init_table()
        app.state.job_repo = j_repo
    auto_repo = get_automation_repo(app)
    await auto_repo.init_table()
    return ch_repo, j_repo, auto_repo


async def _ensure_rule_row(auto_repo: ChannelAutomationRepository, rule: ChannelAutomation) -> None:
    if await auto_repo.get(rule.channel_id) is None:
        await auto_repo.upsert(
            rule.channel_id, enabled=rule.enabled, brief_prompt=rule.brief_prompt, cadence=rule.cadence,
            run_hour=rule.run_hour, run_minute=rule.run_minute, interval_hours=rule.interval_hours,
            template_id=rule.template_id, duration_sec=rule.duration_sec, mode=rule.mode, generate_audio=rule.generate_audio,
        )


async def _execute_rule(
    app: FastAPI, rule: ChannelAutomation, run_at: float,
    ch_repo: ChannelRepository, j_repo: JobRepository, auto_repo: ChannelAutomationRepository,
) -> dict[str, object]:
    channel = await ch_repo.get_by_id(rule.channel_id)
    if channel is None:
        return {"status": "missing_channel", "channel_id": rule.channel_id}
    await _ensure_rule_row(auto_repo, rule)
    templates = await ch_repo.list_templates(channel.id)
    prompt = rule.brief_prompt.strip() or f"{channel.name} için güncel viral Shorts taslağı"
    spec = ProduceSpec(
        channel_id=channel.id, prompt=prompt, template_id=rule.template_id,
        duration_sec=rule.duration_sec, mode=rule.mode, generate_audio=rule.generate_audio,
    )
    tpl, recipe = await create_initial_produce_template(ch_repo, channel, templates, spec)
    job_id = await j_repo.create()
    await j_repo.update(job_id, JobStatus.GENERATING, progress_pct=5, current_step="1/5 • Brief & Reçete", output_path=tpl.id)

    broker_obj = getattr(app.state, "event_broker", None)
    broker = broker_obj if isinstance(broker_obj, EventBroker) else None
    req = _build_internal_request(app)
    await run_autonomous_produce(job_id, tpl, recipe, channel, spec, ch_repo, j_repo, req, broker=broker)

    next_ts = compute_next_run_at(rule.cadence, rule.run_hour, rule.run_minute, rule.interval_hours, run_at) if rule.enabled else None
    job = await j_repo.get(job_id)
    if job is not None and job.status == JobStatus.FAILED:
        updated = await auto_repo.mark_run_result(
            channel.id, status="failed", last_run_at=run_at, next_run_at=next_ts,
            last_error=job.error_message or "Otonom üretim başarısız", increment_unread=False,
        )
        return {"status": "failed", "job_id": job_id, "error": job.error_message or "", "automation": (updated or rule).to_dict()}

    final_tpl = await ch_repo.get_template(channel.id, tpl.id) or tpl
    updated = await auto_repo.mark_run_result(
        channel.id, status="completed", last_run_at=run_at, next_run_at=next_ts,
        last_template_id=final_tpl.id, last_error="", increment_unread=True,
    )
    unread_cnt = updated.unread_draft_count if updated else rule.unread_draft_count + 1
    if broker:
        broker.broadcast("automation.draft_ready", {
            "channel_id": channel.id, "channel_name": channel.name,
            "template_id": final_tpl.id, "title": final_tpl.title, "unread_draft_count": unread_cnt,
        })
    return {"status": "completed", "job_id": job_id, "template": final_tpl.to_dict(), "automation": (updated or rule).to_dict()}


async def trigger_channel_automation(
    app: FastAPI, rule: ChannelAutomation, *, now_ts: Optional[float] = None
) -> dict[str, object]:
    """Tek kanalın otomasyon brief'ini kilit altında çalıştırır ve taslağı bildirir."""
    lock = _get_channel_lock(app, rule.channel_id)
    if lock.locked():
        return {"status": "skipped", "channel_id": rule.channel_id}
    async with lock:
        run_at = float(now_ts if now_ts is not None else time.time())
        ch_repo, j_repo, auto_repo = await _ensure_repos(app)
        try:
            return await _execute_rule(app, rule, run_at, ch_repo, j_repo, auto_repo)
        except Exception as exc:
            next_ts = compute_next_run_at(rule.cadence, rule.run_hour, rule.run_minute, rule.interval_hours, run_at) if rule.enabled else None
            updated = await auto_repo.mark_run_result(
                rule.channel_id, status="failed", last_run_at=run_at, next_run_at=next_ts,
                last_error=str(exc)[:300], increment_unread=False,
            )
            return {"status": "failed", "error": str(exc)[:300], "automation": (updated or rule).to_dict()}


async def run_due_automations(app: FastAPI, now_ts: Optional[float] = None) -> list[dict[str, object]]:
    """Vakti gelen tüm etkin kanal otomasyon kurallarını sırayla yürütür."""
    auto_repo = get_automation_repo(app)
    await auto_repo.init_table()
    due_rules = await auto_repo.list_due(now_ts)
    results: list[dict[str, object]] = []
    for rule in due_rules:
        try:
            results.append(await trigger_channel_automation(app, rule, now_ts=now_ts))
        except Exception as exc:
            logger.warning("automation_rule_failed", channel_id=rule.channel_id, error=str(exc))
    return results


async def automation_loop(app: FastAPI, tick_sec: int = 60) -> None:
    """Sidecar açıkken periyodik kanal otomasyonunu yürüten arka plan döngüsü."""
    interval = max(5, int(tick_sec))
    while True:
        try:
            await asyncio.sleep(interval)
            await run_due_automations(app)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.warning("automation_loop_error", error=str(exc))
