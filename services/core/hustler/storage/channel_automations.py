"""Kanal başına periyodik Shorts otomasyonu kalıcı SQLite deposu (Aşama 25.1)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
import time
from typing import Literal, Optional

from services.core.hustler.db import Database

AutomationCadence = Literal["daily", "weekly", "interval_hours"]
AutomationMode = Literal["balanced", "fast", "deep"]


def _norm_cadence(raw: object) -> AutomationCadence:
    val = str(raw or "daily").strip()
    return "weekly" if val == "weekly" else ("interval_hours" if val == "interval_hours" else "daily")


def _norm_mode(raw: object) -> AutomationMode:
    val = str(raw or "balanced").strip()
    return "fast" if val == "fast" else ("deep" if val == "deep" else "balanced")


def compute_next_run_at(
    cadence: AutomationCadence, run_hour: int = 9, run_minute: int = 0,
    interval_hours: int = 24, now_ts: Optional[float] = None,
) -> float:
    """Seçili sıklığa göre bir sonraki yerel çalışma zaman damgasını hesaplar."""
    base = float(now_ts if now_ts is not None else time.time())
    h, m, ih = max(0, min(23, int(run_hour))), max(0, min(59, int(run_minute))), max(1, min(168, int(interval_hours)))
    if cadence == "interval_hours":
        return round(base + ih * 3600.0, 2)
    now_dt = datetime.fromtimestamp(base)
    cand = now_dt.replace(hour=h, minute=m, second=0, microsecond=0)
    if cand <= now_dt:
        cand = cand + timedelta(days=7 if cadence == "weekly" else 1)
    return round(cand.timestamp(), 2)


@dataclass
class ChannelAutomation:
    channel_id: str
    enabled: bool = False
    brief_prompt: str = ""
    cadence: AutomationCadence = "daily"
    run_hour: int = 9
    run_minute: int = 0
    interval_hours: int = 24
    template_id: Optional[str] = None
    duration_sec: float = 35.0
    mode: AutomationMode = "balanced"
    generate_audio: bool = True
    last_run_at: Optional[float] = None
    next_run_at: Optional[float] = None
    last_template_id: Optional[str] = None
    last_status: str = "idle"
    last_error: str = ""
    unread_draft_count: int = 0
    updated_at: float = 0.0

    def to_dict(self) -> dict[str, object]:
        return dict(asdict(self))


_COLS = (
    "channel_id, enabled, brief_prompt, cadence, run_hour, run_minute, interval_hours, "
    "template_id, duration_sec, mode, generate_audio, last_run_at, next_run_at, "
    "last_template_id, last_status, last_error, unread_draft_count, updated_at"
)


def _row_to_automation(row: tuple[object, ...]) -> ChannelAutomation:
    return ChannelAutomation(
        channel_id=str(row[0]), enabled=bool(int(str(row[1] or 0))), brief_prompt=str(row[2] or ""),
        cadence=_norm_cadence(row[3]), run_hour=int(str(row[4] if row[4] is not None else 9)),
        run_minute=int(str(row[5] if row[5] is not None else 0)), interval_hours=int(str(row[6] if row[6] is not None else 24)),
        template_id=str(row[7]) if row[7] else None, duration_sec=float(str(row[8] if row[8] is not None else 35.0)),
        mode=_norm_mode(row[9]), generate_audio=bool(int(str(row[10] if row[10] is not None else 1))),
        last_run_at=float(str(row[11])) if row[11] is not None else None,
        next_run_at=float(str(row[12])) if row[12] is not None else None,
        last_template_id=str(row[13]) if row[13] else None, last_status=str(row[14] or "idle"),
        last_error=str(row[15] or ""), unread_draft_count=int(str(row[16] or 0)), updated_at=float(str(row[17] or 0.0)),
    )


class ChannelAutomationRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    async def init_table(self) -> None:
        await self.db.execute_write(
            """CREATE TABLE IF NOT EXISTS channel_automations (
                channel_id TEXT PRIMARY KEY, enabled INTEGER NOT NULL DEFAULT 0, brief_prompt TEXT NOT NULL DEFAULT '',
                cadence TEXT NOT NULL DEFAULT 'daily', run_hour INTEGER NOT NULL DEFAULT 9, run_minute INTEGER NOT NULL DEFAULT 0,
                interval_hours INTEGER NOT NULL DEFAULT 24, template_id TEXT, duration_sec REAL NOT NULL DEFAULT 35.0,
                mode TEXT NOT NULL DEFAULT 'balanced', generate_audio INTEGER NOT NULL DEFAULT 1, last_run_at REAL,
                next_run_at REAL, last_template_id TEXT, last_status TEXT NOT NULL DEFAULT 'idle',
                last_error TEXT NOT NULL DEFAULT '', unread_draft_count INTEGER NOT NULL DEFAULT 0, updated_at REAL NOT NULL DEFAULT 0.0
            );"""
        )

    async def get(self, channel_id: str) -> Optional[ChannelAutomation]:
        reader = await self.db.get_reader()
        try:
            cur = await reader.execute(f"SELECT {_COLS} FROM channel_automations WHERE channel_id = ?;", (channel_id,))
            row = await cur.fetchone()
            return _row_to_automation(tuple(row)) if row else None
        finally:
            await reader.close()

    async def upsert(
        self, channel_id: str, *, enabled: bool, brief_prompt: str, cadence: AutomationCadence,
        run_hour: int, run_minute: int, interval_hours: int, template_id: Optional[str] = None,
        duration_sec: float = 35.0, mode: AutomationMode = "balanced", generate_audio: bool = True,
        next_run_at_override: Optional[float] = None,
    ) -> ChannelAutomation:
        now_ts = time.time()
        next_ts = next_run_at_override if next_run_at_override is not None else (
            compute_next_run_at(cadence, run_hour, run_minute, interval_hours, now_ts) if enabled else None
        )
        await self.db.execute_write(
            """INSERT INTO channel_automations (
                channel_id, enabled, brief_prompt, cadence, run_hour, run_minute, interval_hours,
                template_id, duration_sec, mode, generate_audio, next_run_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(channel_id) DO UPDATE SET
                enabled=excluded.enabled, brief_prompt=excluded.brief_prompt, cadence=excluded.cadence,
                run_hour=excluded.run_hour, run_minute=excluded.run_minute, interval_hours=excluded.interval_hours,
                template_id=excluded.template_id, duration_sec=excluded.duration_sec, mode=excluded.mode,
                generate_audio=excluded.generate_audio, next_run_at=excluded.next_run_at, updated_at=excluded.updated_at;""",
            (channel_id, int(enabled), brief_prompt.strip(), cadence, int(run_hour), int(run_minute), int(interval_hours), template_id or None, float(duration_sec), mode, int(generate_audio), next_ts, now_ts),
        )
        return await self.get(channel_id) or ChannelAutomation(channel_id=channel_id, enabled=enabled, brief_prompt=brief_prompt.strip())

    async def list_due(self, now_ts: Optional[float] = None) -> list[ChannelAutomation]:
        cutoff = float(now_ts if now_ts is not None else time.time())
        reader = await self.db.get_reader()
        try:
            cur = await reader.execute(
                f"SELECT {_COLS} FROM channel_automations WHERE enabled = 1 AND next_run_at IS NOT NULL AND next_run_at <= ? ORDER BY next_run_at ASC;",
                (cutoff,),
            )
            return [_row_to_automation(tuple(r)) for r in await cur.fetchall()]
        finally:
            await reader.close()

    async def mark_run_result(
        self, channel_id: str, *, status: str, last_run_at: float, next_run_at: Optional[float],
        last_template_id: Optional[str] = None, last_error: str = "", increment_unread: bool = False,
    ) -> Optional[ChannelAutomation]:
        unread_sql = "unread_draft_count + 1" if increment_unread else "unread_draft_count"
        await self.db.execute_write(
            f"""UPDATE channel_automations SET last_status=?, last_run_at=?, next_run_at=?,
                last_template_id=COALESCE(?, last_template_id), last_error=?, unread_draft_count={unread_sql}, updated_at=?
                WHERE channel_id=?;""",
            (status, last_run_at, next_run_at, last_template_id, last_error[:300], time.time(), channel_id),
        )
        return await self.get(channel_id)

    async def ack_unread(self, channel_id: str) -> Optional[ChannelAutomation]:
        await self.db.execute_write("UPDATE channel_automations SET unread_draft_count = 0, updated_at = ? WHERE channel_id = ?;", (time.time(), channel_id))
        return await self.get(channel_id)
