from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
import json
import sqlite3
import time
from typing import Optional
import uuid

import structlog

from services.core.hustler.db import Database

logger = structlog.get_logger()

# Kanal-Merkezli Mimari (Faz 2/2): channel_id ile kanala bağlanan tablolar
CHANNEL_LINKED_TABLES: tuple[str, ...] = ("scripts", "discovery_videos")


def _default_audio_mix() -> dict[str, int | float | bool]:
    return {
        "template": 80,
        "voice": 100,
        "speed": 1.0,
        "bgm": 35,
        "sfx": 80,
        "duck_level": 0.2,
        "suppress_vocals": False,
        "bgm_offset_sec": 0.0,
        "bgm_fade_in": 0.4,
        "bgm_fade_out": 0.8,
    }


def _parse_audio_mix(raw: object) -> dict[str, int | float | bool]:
    base = _default_audio_mix()
    if raw is None or not str(raw).strip():
        return base
    try:
        loaded = json.loads(str(raw))
    except Exception:
        return base
    if not isinstance(loaded, dict):
        return base
    for key in ("template", "voice", "bgm", "sfx"):
        val = loaded.get(key)
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            base[key] = max(0, min(100, int(val)))
    for key in ("speed", "duck_level", "bgm_offset_sec", "bgm_fade_in", "bgm_fade_out"):
        val = loaded.get(key)
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            base[key] = float(val)
    if "suppress_vocals" in loaded:
        base["suppress_vocals"] = _parse_optional_bool(loaded.get("suppress_vocals"), False)
    return base


def _parse_subtitle_style(raw: object) -> Optional[dict[str, object]]:
    if raw is None or not str(raw).strip():
        return None
    try:
        loaded = json.loads(str(raw))
    except Exception:
        return None
    if isinstance(loaded, dict) and loaded:
        return {str(k): v for k, v in loaded.items()}
    return None


def _parse_template_dna(raw: object) -> dict[str, object]:
    if raw is None or not str(raw).strip():
        return {}
    try:
        loaded = json.loads(str(raw))
    except Exception:
        return {}
    if isinstance(loaded, dict):
        return {str(k): v for k, v in loaded.items()}
    return {}


def _parse_optional_bool(raw: object, default: bool = True) -> bool:
    if raw is None:
        return default
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, (int, float)):
        return bool(raw)
    return str(raw).strip().lower() not in {"0", "false", "no", ""}


@dataclass
class ChannelTemplate:
    id: str
    channel_id: str
    title: str
    base_video_path: str
    duration_sec: float = 15.0
    slots: list[dict[str, object]] = field(default_factory=list)
    narration_script: str = ""
    subtitle_cues: list[dict[str, object]] = field(default_factory=list)
    voice_id: str = "21m00Tcm4TlvDq8ikWAM"
    audio_path: str = ""
    ass_path: str = ""
    rendered_output_path: str = ""
    created_at: float = 0.0
    updated_at: float = 0.0
    mode: Optional[str] = None
    audio_mix: dict[str, int | float | bool] = field(default_factory=_default_audio_mix)
    subtitle_style: Optional[dict[str, object]] = None
    has_original_audio: bool = True
    auto_ducking: bool = True
    bgm_path: str = ""
    template_dna: dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "channel_id": self.channel_id,
            "title": self.title,
            "base_video_path": self.base_video_path,
            "duration_sec": self.duration_sec,
            "slots": list(self.slots),
            "narration_script": self.narration_script,
            "subtitle_cues": list(self.subtitle_cues),
            "voice_id": self.voice_id,
            "audio_path": self.audio_path,
            "ass_path": self.ass_path,
            "rendered_output_path": self.rendered_output_path,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "mode": self.mode,
            "audio_mix": dict(self.audio_mix),
            "subtitle_style": dict(self.subtitle_style) if self.subtitle_style is not None else None,
            "has_original_audio": self.has_original_audio,
            "auto_ducking": self.auto_ducking,
            "bgm_path": self.bgm_path,
            "template_dna": dict(self.template_dna),
        }


@dataclass
class ChannelMediaAsset:
    id: str
    channel_id: str
    asset_kind: str
    label: str
    file_path: str
    tags: list[str] = field(default_factory=list)
    duration_sec: float = 0.0
    has_audio: bool = False
    created_at: float = 0.0

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "channel_id": self.channel_id,
            "asset_kind": self.asset_kind,
            "label": self.label,
            "tags": list(self.tags),
            "file_path": self.file_path,
            "duration_sec": self.duration_sec,
            "has_audio": self.has_audio,
            "created_at": self.created_at,
        }


def _empty_metrics() -> dict[str, int | float]:
    return {"total_scripts": 0, "total_research": 0, "avg_viral_score": 0.0}


@dataclass
class Channel:
    id: str
    name: str
    channel_url: str
    description: str
    created_at: float
    metrics: dict[str, int | float] = field(default_factory=_empty_metrics)
    profile_json: Optional[str] = None
    ai_summary: str = ""
    ai_chat_json: str = "[]"

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "channel_url": self.channel_url,
            "description": self.description,
            "created_at": self.created_at,
            "metrics": dict(self.metrics),
            "profile_json": self.profile_json,
            "ai_summary": self.ai_summary,
            "ai_chat_json": self.ai_chat_json,
        }


class ChannelMetricPair(tuple[Channel, dict[str, int | float]]):
    """(Channel, metrics) tuple'ı; geriye dönük erişim için .id ve .metrics sağlar."""

    @property
    def id(self) -> str:
        return self[0].id

    @property
    def metrics(self) -> dict[str, int | float]:
        return self[1]


def _coerce_score(raw: object) -> float:
    if isinstance(raw, (int, float)):
        return float(raw)
    return 0.0


class ChannelRepository:
    """Kanal-Merkezli Mimari: SQLite channels Tablosu, İlişkisel Bağ ve Gerçek Metrikler."""

    def __init__(self, db: Database) -> None:
        self.db = db

    async def _table_columns(self, table_name: str) -> set[str]:
        """Verilen tablonun mevcut sütun adlarını döndürür."""
        reader = await self.db.get_reader()
        try:
            async with reader.execute(f"PRAGMA table_info({table_name});") as cursor:
                rows = await cursor.fetchall()
                return {str(row[1]) for row in rows}
        except sqlite3.OperationalError:
            return set()
        finally:
            await reader.close()

    async def _migrate_columns(
        self, table_name: str, migrations: tuple[tuple[str, str], ...]
    ) -> None:
        cols = await self._table_columns(table_name)
        for col_name, col_def in migrations:
            if col_name not in cols:
                try:
                    await self.db.execute_write(
                        f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def};"
                    )
                    logger.info("sqlite_column_migrated", table=table_name, column=col_name)
                except sqlite3.OperationalError:
                    pass

    async def init_table(self) -> None:
        """channels tablosunu başlatır ve bağlı tablolara idempotent sütun göçlerini uygular."""
        await self.db.execute_write(
            """
            CREATE TABLE IF NOT EXISTS channels (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                channel_url TEXT NOT NULL,
                description TEXT NOT NULL,
                created_at REAL NOT NULL,
                profile_json TEXT,
                ai_summary TEXT NOT NULL DEFAULT '',
                ai_chat_json TEXT NOT NULL DEFAULT '[]',
                live_stats_json TEXT NOT NULL DEFAULT '',
                live_stats_updated_at REAL NOT NULL DEFAULT 0.0
            );
            """
        )
        await self.db.execute_write(
            "CREATE INDEX IF NOT EXISTS idx_channels_created ON channels(created_at DESC);"
        )
        await self._migrate_columns(
            "channels",
            (
                ("profile_json", "TEXT"),
                ("ai_summary", "TEXT NOT NULL DEFAULT ''"),
                ("ai_chat_json", "TEXT NOT NULL DEFAULT '[]'"),
                ("live_stats_json", "TEXT NOT NULL DEFAULT ''"),
                ("live_stats_updated_at", "REAL NOT NULL DEFAULT 0.0"),
            ),
        )

        await self.db.execute_write(
            """
            CREATE TABLE IF NOT EXISTS ai_chat_sessions (
                scope_id TEXT PRIMARY KEY,
                chat_json TEXT NOT NULL DEFAULT '[]',
                updated_at REAL NOT NULL
            );
            """
        )

        await self.db.execute_write(
            """
            CREATE TABLE IF NOT EXISTS scripts (
                script_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                full_text TEXT NOT NULL,
                scenes_json TEXT NOT NULL DEFAULT '[]',
                claims_json TEXT NOT NULL DEFAULT '[]',
                is_approved INTEGER NOT NULL DEFAULT 0,
                content_hash TEXT NOT NULL,
                updated_at REAL NOT NULL,
                channel_id TEXT
            );
            """
        )
        await self.db.execute_write(
            """
            CREATE TABLE IF NOT EXISTS discovery_videos (
                video_id TEXT PRIMARY KEY,
                title TEXT,
                topic TEXT,
                score REAL,
                discovered_at REAL,
                channel_id TEXT
            );
            """
        )

        for table in CHANNEL_LINKED_TABLES:
            await self._migrate_columns(table, (("channel_id", "TEXT"),))

        for idx_sql in (
            "CREATE INDEX IF NOT EXISTS idx_scripts_channel ON scripts(channel_id);",
            "CREATE INDEX IF NOT EXISTS idx_discovery_channel ON discovery_videos(channel_id);",
        ):
            try:
                await self.db.execute_write(idx_sql)
            except sqlite3.OperationalError:
                pass

        await self.db.execute_write(
            """
            CREATE TABLE IF NOT EXISTS channel_templates (
                id TEXT PRIMARY KEY,
                channel_id TEXT NOT NULL,
                title TEXT NOT NULL,
                base_video_path TEXT NOT NULL,
                duration_sec REAL NOT NULL DEFAULT 15.0,
                slots_json TEXT NOT NULL DEFAULT '[]',
                narration_script TEXT NOT NULL DEFAULT '',
                subtitle_cues_json TEXT NOT NULL DEFAULT '[]',
                voice_id TEXT NOT NULL DEFAULT '21m00Tcm4TlvDq8ikWAM',
                audio_path TEXT NOT NULL DEFAULT '',
                ass_path TEXT NOT NULL DEFAULT '',
                rendered_output_path TEXT NOT NULL DEFAULT '',
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL,
                mode TEXT NOT NULL DEFAULT '',
                audio_mix_json TEXT NOT NULL DEFAULT '{"template":80,"voice":100,"speed":1.0}',
                subtitle_style_json TEXT NOT NULL DEFAULT '',
                has_original_audio INTEGER NOT NULL DEFAULT 1,
                auto_ducking INTEGER NOT NULL DEFAULT 1,
                bgm_path TEXT NOT NULL DEFAULT '',
                template_dna_json TEXT NOT NULL DEFAULT '{}'
            );
            """
        )
        await self._migrate_columns(
            "channel_templates",
            (
                ("mode", "TEXT NOT NULL DEFAULT ''"),
                ("audio_mix_json", "TEXT NOT NULL DEFAULT '{\"template\":80,\"voice\":100,\"speed\":1.0}'"),
                ("subtitle_style_json", "TEXT NOT NULL DEFAULT ''"),
                ("has_original_audio", "INTEGER NOT NULL DEFAULT 1"),
                ("auto_ducking", "INTEGER NOT NULL DEFAULT 1"),
                ("bgm_path", "TEXT NOT NULL DEFAULT ''"),
                ("template_dna_json", "TEXT NOT NULL DEFAULT '{}'"),
            ),
        )
        await self.db.execute_write(
            "UPDATE channel_templates SET mode = 'broll' WHERE mode = 'blueprint';"
        )
        await self.db.execute_write(
            "CREATE INDEX IF NOT EXISTS idx_templates_channel ON channel_templates(channel_id, created_at DESC);"
        )
        await self.db.execute_write(
            """
            CREATE TABLE IF NOT EXISTS channel_media_assets (
                id TEXT PRIMARY KEY,
                channel_id TEXT NOT NULL,
                asset_kind TEXT NOT NULL,
                label TEXT NOT NULL,
                tags_json TEXT NOT NULL DEFAULT '[]',
                file_path TEXT NOT NULL,
                duration_sec REAL NOT NULL DEFAULT 0.0,
                has_audio INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL
            );
            """
        )
        await self.db.execute_write(
            "CREATE INDEX IF NOT EXISTS idx_assets_channel_kind ON channel_media_assets(channel_id, asset_kind, created_at DESC);"
        )

    async def create(
        self,
        name: str,
        channel_url: str,
        description: str,
        channel_id: Optional[str] = None,
    ) -> Channel:
        """Yeni bir kanal kaydı oluşturur."""
        cid = channel_id or f"chn_{uuid.uuid4().hex[:12]}"
        now = max(time.time(), getattr(self, "_last_created_at", 0.0) + 0.001)
        self._last_created_at = now
        await self.db.execute_write(
            """
            INSERT INTO channels (id, name, channel_url, description, created_at)
            VALUES (?, ?, ?, ?, ?);
            """,
            (cid, name, channel_url, description, now),
        )
        return Channel(
            id=cid,
            name=name,
            channel_url=channel_url,
            description=description,
            created_at=now,
        )

    async def list_all(self) -> list[Channel]:
        """Tüm kayıtlı kanalları en yeniden eskiye listeler."""
        reader = await self.db.get_reader()
        try:
            async with reader.execute(
                """
                SELECT id, name, channel_url, description, created_at,
                       COALESCE(ai_summary, ''), COALESCE(ai_chat_json, '[]')
                FROM channels
                ORDER BY created_at DESC, rowid DESC;
                """
            ) as cursor:
                rows = await cursor.fetchall()
        finally:
            await reader.close()
        return [
            Channel(
                id=str(r[0]),
                name=str(r[1]),
                channel_url=str(r[2]),
                description=str(r[3]),
                created_at=float(str(r[4])),
                ai_summary=str(r[5] or ""),
                ai_chat_json=str(r[6] or "[]"),
            )
            for r in rows
        ]

    async def get_metrics(self, channel_id: str) -> dict[str, int | float]:
        """Tek bir kanalın metriklerini tek SQL sorgusuyla döndürür."""
        sql = """
            SELECT
              (SELECT COUNT(*) FROM scripts WHERE channel_id = ?) AS total_scripts,
              (SELECT COUNT(*) FROM discovery_videos WHERE channel_id = ?) AS total_research,
              (SELECT COALESCE(AVG(score), 0.0) FROM discovery_videos WHERE channel_id = ?) AS avg_viral_score;
        """
        reader = await self.db.get_reader()
        try:
            async with reader.execute(sql, (channel_id, channel_id, channel_id)) as cursor:
                row = await cursor.fetchone()
                if not row:
                    return _empty_metrics()
                return {
                    "total_scripts": int(str(row[0] or 0)),
                    "total_research": int(str(row[1] or 0)),
                    "avg_viral_score": round(float(str(row[2] or 0.0)), 1),
                }
        except sqlite3.OperationalError:
            return _empty_metrics()
        finally:
            await reader.close()

    async def list_all_with_metrics(
        self,
    ) -> list[tuple[Channel, dict[str, int | float]]]:
        """Alt sorgulu tek bir SELECT ile tüm kanalları ve metriklerini çeker."""
        sql = """
            SELECT c.id, c.name, c.channel_url, c.description, c.created_at,
                   COALESCE(s.script_count, 0) AS total_scripts,
                   COALESCE(d.research_count, 0) AS total_research,
                   ROUND(COALESCE(d.avg_score, 0.0), 1) AS avg_viral_score,
                   COALESCE(c.ai_summary, ''), COALESCE(c.ai_chat_json, '[]')
            FROM channels c
            LEFT JOIN (
                SELECT channel_id, COUNT(*) AS script_count
                FROM scripts GROUP BY channel_id
            ) s ON s.channel_id = c.id
            LEFT JOIN (
                SELECT channel_id, COUNT(*) AS research_count, AVG(score) AS avg_score
                FROM discovery_videos GROUP BY channel_id
            ) d ON d.channel_id = c.id
            ORDER BY c.created_at DESC, c.rowid DESC;
        """
        reader = await self.db.get_reader()
        try:
            async with reader.execute(sql) as cursor:
                rows = await cursor.fetchall()
        except sqlite3.OperationalError:
            channels = await self.list_all()
            return [ChannelMetricPair((ch, _empty_metrics())) for ch in channels]
        finally:
            await reader.close()

        result: list[tuple[Channel, dict[str, int | float]]] = []
        for r in rows:
            metrics: dict[str, int | float] = {
                "total_scripts": int(str(r[5] or 0)),
                "total_research": int(str(r[6] or 0)),
                "avg_viral_score": round(float(str(r[7] or 0.0)), 1),
            }
            channel = Channel(
                id=str(r[0]),
                name=str(r[1]),
                channel_url=str(r[2]),
                description=str(r[3]),
                created_at=float(str(r[4])),
                metrics=metrics,
                ai_summary=str(r[8] or ""),
                ai_chat_json=str(r[9] or "[]"),
            )
            result.append(ChannelMetricPair((channel, metrics)))
        return result

    async def get_by_id(self, channel_id: str) -> Optional[Channel]:
        """Belirtilen kimliğe sahip kanalı döndürür, yoksa None."""
        cols = await self._table_columns("channels")
        select_profile = ", profile_json" if "profile_json" in cols else ", NULL"
        select_ai_summary = ", COALESCE(ai_summary, '')" if "ai_summary" in cols else ", ''"
        select_ai_chat = ", COALESCE(ai_chat_json, '[]')" if "ai_chat_json" in cols else ", '[]'"
        reader = await self.db.get_reader()
        try:
            async with reader.execute(
                f"SELECT id, name, channel_url, description, created_at{select_profile}{select_ai_summary}{select_ai_chat} FROM channels WHERE id = ?;",
                (channel_id,),
            ) as cursor:
                row = await cursor.fetchone()
        finally:
            await reader.close()
        if not row:
            return None
        metrics = await self.get_metrics(channel_id)
        prof_val = str(row[5]) if len(row) > 5 and row[5] is not None else None
        ai_sum = str(row[6] or "") if len(row) > 6 else ""
        ai_chat = str(row[7] or "[]") if len(row) > 7 else "[]"
        return Channel(
            id=str(row[0]),
            name=str(row[1]),
            channel_url=str(row[2]),
            description=str(row[3]),
            created_at=float(str(row[4])),
            metrics=metrics,
            profile_json=prof_val,
            ai_summary=ai_sum,
            ai_chat_json=ai_chat,
        )

    async def update_channel(
        self,
        channel_id: str,
        *,
        ai_summary: Optional[str] = None,
        ai_chat_json: Optional[str] = None,
        name: Optional[str] = None,
        description: Optional[str] = None,
    ) -> Optional[Channel]:
        """Kanal üstverilerini ve AI özet/sohbet geçmişini günceller."""
        ex = await self.get_by_id(channel_id)
        if ex is None:
            return None
        await self.db.execute_write(
            """
            UPDATE channels
            SET name = ?, description = ?, ai_summary = ?, ai_chat_json = ?
            WHERE id = ?;
            """,
            (
                self._pick(name, ex.name),
                self._pick(description, ex.description),
                self._pick(ai_summary, ex.ai_summary),
                self._pick(ai_chat_json, ex.ai_chat_json),
                channel_id,
            ),
        )
        return await self.get_by_id(channel_id)

    async def get_ai_chat_scope(self, scope_id: str) -> str:
        """Kanal-dışı veya global AI sohbet oturumunun JSON kaydını döndürür."""
        reader = await self.db.get_reader()
        try:
            async with reader.execute(
                "SELECT chat_json FROM ai_chat_sessions WHERE scope_id = ?;",
                (scope_id,),
            ) as cursor:
                row = await cursor.fetchone()
                return str(row[0] or "[]") if row else "[]"
        except sqlite3.OperationalError:
            return "[]"
        finally:
            await reader.close()

    async def save_ai_chat_scope(self, scope_id: str, chat_json: str) -> str:
        """Global AI sohbet oturumunun JSON kaydını SQLite'a yazar."""
        await self.db.execute_write(
            """
            INSERT INTO ai_chat_sessions (scope_id, chat_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(scope_id) DO UPDATE SET
                chat_json = excluded.chat_json,
                updated_at = excluded.updated_at;
            """,
            (scope_id, chat_json, time.time()),
        )
        return chat_json

    async def save_profile(self, channel_id: str, profile_json: str) -> bool:
        """Kanalın profil JSON verisini kaydeder."""
        cols = await self._table_columns("channels")
        if "profile_json" not in cols:
            try:
                await self.db.execute_write("ALTER TABLE channels ADD COLUMN profile_json TEXT;")
            except sqlite3.OperationalError:
                pass
        await self.db.execute_write(
            "UPDATE channels SET profile_json = ? WHERE id = ?;",
            (profile_json, channel_id),
        )
        return True

    async def record_research(
        self,
        channel_id: str,
        topic: str,
        items: Sequence[dict[str, object]],
    ) -> int:
        """Keşif sonuçlarını channel_id ile discovery_videos tablosuna bağlar (upsert)."""
        now = time.time()
        params: list[tuple[object, ...]] = []
        for item in items:
            vid = item.get("video_id") or item.get("id")
            if not vid:
                continue
            params.append((
                str(vid),
                str(item.get("title") or ""),
                topic,
                _coerce_score(item.get("score")),
                now,
                channel_id,
            ))
        if not params:
            return 0
        await self.db.executemany_write(
            """
            INSERT INTO discovery_videos (video_id, title, topic, score, discovered_at, channel_id)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(video_id) DO UPDATE SET
                title = excluded.title,
                score = excluded.score,
                discovered_at = excluded.discovered_at,
                channel_id = excluded.channel_id
            """,
            params,
        )
        return len(params)

    async def delete(self, channel_id: str) -> bool:
        """Kanalı siler; mevcut değilse False, silindiyse True döner.

        Bağlı senaryo/araştırma kayıtları korunur, yalnızca kanal bağı (channel_id) çözülür.
        """
        reader = await self.db.get_reader()
        try:
            async with reader.execute(
                "SELECT 1 FROM channels WHERE id = ?;",
                (channel_id,),
            ) as cursor:
                exists = await cursor.fetchone()
        finally:
            await reader.close()

        if not exists:
            return False

        for table in CHANNEL_LINKED_TABLES:
            try:
                await self.db.execute_write(
                    f"UPDATE {table} SET channel_id = NULL WHERE channel_id = ?;",
                    (channel_id,),
                )
            except sqlite3.OperationalError:
                pass

        await self.db.execute_write(
            "DELETE FROM channel_templates WHERE channel_id = ?;",
            (channel_id,),
        )
        await self.db.execute_write(
            "DELETE FROM channel_media_assets WHERE channel_id = ?;",
            (channel_id,),
        )
        await self.db.execute_write(
            "DELETE FROM channels WHERE id = ?;",
            (channel_id,),
        )
        return True

    _TPL_SELECT_COLS = (
        "id, channel_id, title, base_video_path, duration_sec, "
        "slots_json, narration_script, subtitle_cues_json, voice_id, "
        "audio_path, ass_path, rendered_output_path, created_at, updated_at, "
        "mode, audio_mix_json, subtitle_style_json, has_original_audio, auto_ducking, "
        "bgm_path, template_dna_json"
    )

    @staticmethod
    def _row_to_template(r: Sequence[object]) -> ChannelTemplate:
        try:
            slots_raw = json.loads(str(r[5] or "[]"))
            slots = [s for s in slots_raw if isinstance(s, dict)] if isinstance(slots_raw, list) else []
        except Exception:
            slots = []
        try:
            cues_raw = json.loads(str(r[7] or "[]"))
            cues = [c for c in cues_raw if isinstance(c, dict)] if isinstance(cues_raw, list) else []
        except Exception:
            cues = []
        raw_mode = str(r[14] or "").strip() if len(r) > 14 and r[14] is not None else ""
        mode_val = "broll" if raw_mode in {"blueprint", "broll"} else None
        mix_val = _parse_audio_mix(r[15]) if len(r) > 15 else _default_audio_mix()
        sub_style_val = _parse_subtitle_style(r[16]) if len(r) > 16 else None
        has_orig_val = _parse_optional_bool(r[17], True) if len(r) > 17 else True
        auto_duck_val = _parse_optional_bool(r[18], True) if len(r) > 18 else True
        bgm_val = str(r[19] or "") if len(r) > 19 and r[19] is not None else ""
        dna_val = _parse_template_dna(r[20]) if len(r) > 20 else {}
        return ChannelTemplate(
            id=str(r[0]),
            channel_id=str(r[1]),
            title=str(r[2]),
            base_video_path=str(r[3]),
            duration_sec=float(str(r[4]) if r[4] is not None else 15.0),
            slots=slots,
            narration_script=str(r[6] or ""),
            subtitle_cues=cues,
            voice_id=str(r[8] or "21m00Tcm4TlvDq8ikWAM"),
            audio_path=str(r[9] or ""),
            ass_path=str(r[10] or ""),
            rendered_output_path=str(r[11] or ""),
            created_at=float(str(r[12]) if r[12] is not None else 0.0),
            updated_at=float(str(r[13]) if r[13] is not None else 0.0),
            mode=mode_val,
            audio_mix=mix_val,
            subtitle_style=sub_style_val,
            has_original_audio=has_orig_val,
            auto_ducking=auto_duck_val,
            bgm_path=bgm_val,
            template_dna=dna_val,
        )

    @staticmethod
    def _pick(val: Optional[str], fallback: str) -> str:
        return val if val is not None else fallback

    async def create_template(
        self,
        channel_id: str,
        title: str,
        base_video_path: str,
        duration_sec: float = 15.0,
        slots: Optional[list[dict[str, object]]] = None,
        narration_script: str = "",
        voice_id: str = "21m00Tcm4TlvDq8ikWAM",
        template_id: Optional[str] = None,
        mode: Optional[str] = None,
        audio_mix: Optional[dict[str, int | float | bool]] = None,
        subtitle_style: Optional[dict[str, object]] = None,
        has_original_audio: bool = True,
        auto_ducking: bool = True,
        bgm_path: str = "",
        template_dna: Optional[dict[str, object]] = None,
    ) -> ChannelTemplate:
        tid = template_id or f"tpl_{uuid.uuid4().hex[:10]}"
        now = time.time()
        clean_slots = slots or []
        eff_mode = "broll" if mode in {"blueprint", "broll"} else None
        eff_mix = dict(_default_audio_mix())
        if audio_mix is not None:
            eff_mix.update(audio_mix)
        sub_style_json = json.dumps(subtitle_style, ensure_ascii=False) if subtitle_style else ""
        eff_dna = dict(template_dna) if template_dna is not None else {}
        await self.db.execute_write(
            """
            INSERT INTO channel_templates (
                id, channel_id, title, base_video_path, duration_sec,
                slots_json, narration_script, subtitle_cues_json, voice_id,
                audio_path, ass_path, rendered_output_path, created_at, updated_at,
                mode, audio_mix_json, subtitle_style_json, has_original_audio, auto_ducking,
                bgm_path, template_dna_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, '[]', ?, '', '', '', ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                tid,
                channel_id,
                title,
                base_video_path,
                duration_sec,
                json.dumps(clean_slots, ensure_ascii=False),
                narration_script,
                voice_id,
                now,
                now,
                eff_mode or "",
                json.dumps(eff_mix, ensure_ascii=False),
                sub_style_json,
                1 if has_original_audio else 0,
                1 if auto_ducking else 0,
                bgm_path,
                json.dumps(eff_dna, ensure_ascii=False),
            ),
        )
        return ChannelTemplate(
            id=tid,
            channel_id=channel_id,
            title=title,
            base_video_path=base_video_path,
            duration_sec=duration_sec,
            slots=clean_slots,
            narration_script=narration_script,
            voice_id=voice_id,
            created_at=now,
            updated_at=now,
            mode=eff_mode,
            audio_mix=eff_mix,
            subtitle_style=dict(subtitle_style) if subtitle_style else None,
            has_original_audio=has_original_audio,
            auto_ducking=auto_ducking,
            bgm_path=bgm_path,
            template_dna=eff_dna,
        )

    async def list_templates(self, channel_id: str) -> list[ChannelTemplate]:
        reader = await self.db.get_reader()
        try:
            async with reader.execute(
                f"""
                SELECT {self._TPL_SELECT_COLS}
                FROM channel_templates
                WHERE channel_id = ?
                ORDER BY created_at DESC, rowid DESC;
                """,
                (channel_id,),
            ) as cursor:
                rows = await cursor.fetchall()
        except sqlite3.OperationalError:
            return []
        finally:
            await reader.close()
        return [self._row_to_template(r) for r in rows]

    async def get_template(self, channel_id: str, template_id: str) -> Optional[ChannelTemplate]:
        reader = await self.db.get_reader()
        try:
            async with reader.execute(
                f"""
                SELECT {self._TPL_SELECT_COLS}
                FROM channel_templates
                WHERE id = ? AND channel_id = ?;
                """,
                (template_id, channel_id),
            ) as cursor:
                row = await cursor.fetchone()
        except sqlite3.OperationalError:
            return None
        finally:
            await reader.close()
        return self._row_to_template(row) if row else None

    async def update_template(
        self,
        channel_id: str,
        template_id: str,
        *,
        title: Optional[str] = None,
        duration_sec: Optional[float] = None,
        slots: Optional[list[dict[str, object]]] = None,
        narration_script: Optional[str] = None,
        subtitle_cues: Optional[list[dict[str, object]]] = None,
        voice_id: Optional[str] = None,
        audio_path: Optional[str] = None,
        ass_path: Optional[str] = None,
        rendered_output_path: Optional[str] = None,
        mode: Optional[str] = None,
        audio_mix: Optional[dict[str, int | float | bool]] = None,
        subtitle_style: Optional[dict[str, object]] = None,
        has_original_audio: Optional[bool] = None,
        auto_ducking: Optional[bool] = None,
        bgm_path: Optional[str] = None,
        template_dna: Optional[dict[str, object]] = None,
    ) -> Optional[ChannelTemplate]:
        ex = await self.get_template(channel_id, template_id)
        if ex is None:
            return None
        now = time.time()
        next_mode = "broll" if mode in {"blueprint", "broll"} else ("broll" if ex.mode == "blueprint" else ex.mode)
        next_mix = dict(ex.audio_mix)
        if audio_mix is not None:
            next_mix.update(audio_mix)
        next_sub_style = dict(subtitle_style) if subtitle_style is not None else ex.subtitle_style
        next_has_orig = has_original_audio if has_original_audio is not None else ex.has_original_audio
        next_duck = auto_ducking if auto_ducking is not None else ex.auto_ducking
        next_bgm = self._pick(bgm_path, ex.bgm_path)
        next_dna = dict(template_dna) if template_dna is not None else ex.template_dna
        await self.db.execute_write(
            """
            UPDATE channel_templates
            SET title = ?, duration_sec = ?, slots_json = ?, narration_script = ?,
                subtitle_cues_json = ?, voice_id = ?, audio_path = ?, ass_path = ?,
                rendered_output_path = ?, updated_at = ?,
                mode = ?, audio_mix_json = ?, subtitle_style_json = ?,
                has_original_audio = ?, auto_ducking = ?,
                bgm_path = ?, template_dna_json = ?
            WHERE id = ? AND channel_id = ?;
            """,
            (
                self._pick(title, ex.title),
                duration_sec if duration_sec is not None else ex.duration_sec,
                json.dumps(slots if slots is not None else ex.slots, ensure_ascii=False),
                self._pick(narration_script, ex.narration_script),
                json.dumps(subtitle_cues if subtitle_cues is not None else ex.subtitle_cues, ensure_ascii=False),
                self._pick(voice_id, ex.voice_id),
                self._pick(audio_path, ex.audio_path),
                self._pick(ass_path, ex.ass_path),
                self._pick(rendered_output_path, ex.rendered_output_path),
                now,
                next_mode or "",
                json.dumps(next_mix, ensure_ascii=False),
                json.dumps(next_sub_style, ensure_ascii=False) if next_sub_style else "",
                1 if next_has_orig else 0,
                1 if next_duck else 0,
                next_bgm,
                json.dumps(next_dna, ensure_ascii=False),
                template_id,
                channel_id,
            ),
        )
        return await self.get_template(channel_id, template_id)

    async def delete_template(self, channel_id: str, template_id: str) -> bool:
        existing = await self.get_template(channel_id, template_id)
        if existing is None:
            return False
        await self.db.execute_write(
            "DELETE FROM channel_templates WHERE id = ? AND channel_id = ?;",
            (template_id, channel_id),
        )
        return True

    async def add_media_asset(
        self,
        channel_id: str,
        asset_kind: str,
        label: str,
        file_path: str,
        tags: Optional[list[str]] = None,
        duration_sec: float = 0.0,
        has_audio: bool = False,
        asset_id: Optional[str] = None,
    ) -> ChannelMediaAsset:
        aid = asset_id or f"ast_{uuid.uuid4().hex[:10]}"
        now = time.time()
        clean_tags = [t.strip() for t in (tags or []) if t.strip()]
        await self.db.execute_write(
            """
            INSERT INTO channel_media_assets (
                id, channel_id, asset_kind, label, tags_json, file_path, duration_sec, has_audio, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (aid, channel_id, asset_kind.strip(), label.strip(), json.dumps(clean_tags, ensure_ascii=False), file_path.strip(), float(duration_sec), 1 if has_audio else 0, now),
        )
        return ChannelMediaAsset(
            id=aid, channel_id=channel_id, asset_kind=asset_kind.strip(), label=label.strip(),
            file_path=file_path.strip(), tags=clean_tags, duration_sec=float(duration_sec), has_audio=bool(has_audio), created_at=now,
        )

    async def list_media_assets(
        self, channel_id: str, asset_kind: Optional[str] = None
    ) -> list[ChannelMediaAsset]:
        where = "WHERE channel_id = ? AND asset_kind = ?" if asset_kind else "WHERE channel_id = ?"
        params: tuple[object, ...] = (channel_id, asset_kind) if asset_kind else (channel_id,)
        reader = await self.db.get_reader()
        try:
            async with reader.execute(
                f"SELECT id, channel_id, asset_kind, label, tags_json, file_path, duration_sec, has_audio, created_at FROM channel_media_assets {where} ORDER BY created_at DESC, rowid DESC;",
                params,
            ) as cursor:
                rows = await cursor.fetchall()
        except sqlite3.OperationalError:
            return []
        finally:
            await reader.close()
        assets: list[ChannelMediaAsset] = []
        for r in rows:
            try:
                raw_tags = json.loads(str(r[4] or "[]"))
                tags = [str(t) for t in raw_tags] if isinstance(raw_tags, list) else []
            except Exception:
                tags = []
            assets.append(
                ChannelMediaAsset(
                    id=str(r[0]), channel_id=str(r[1]), asset_kind=str(r[2]), label=str(r[3]),
                    tags=tags, file_path=str(r[5]), duration_sec=float(str(r[6] or 0.0)),
                    has_audio=_parse_optional_bool(r[7], False), created_at=float(str(r[8] or 0.0)),
                )
            )
        return assets

    async def delete_media_asset(self, channel_id: str, asset_id: str) -> bool:
        reader = await self.db.get_reader()
        try:
            async with reader.execute(
                "SELECT 1 FROM channel_media_assets WHERE id = ? AND channel_id = ?;",
                (asset_id, channel_id),
            ) as cursor:
                exists = await cursor.fetchone()
        finally:
            await reader.close()
        if not exists:
            return False
        await self.db.execute_write(
            "DELETE FROM channel_media_assets WHERE id = ? AND channel_id = ?;",
            (asset_id, channel_id),
        )
        return True

    async def get_live_stats_cache(self, channel_id: str) -> tuple[dict[str, object] | None, float]:
        """Kanalın SQLite'ta saklanan son canlı istatistik önbelleğini ve zaman damgasını döner."""
        reader = await self.db.get_reader()
        try:
            async with reader.execute(
                "SELECT live_stats_json, live_stats_updated_at FROM channels WHERE id = ?;",
                (channel_id,),
            ) as cursor:
                row = await cursor.fetchone()
        except sqlite3.OperationalError:
            return None, 0.0
        finally:
            await reader.close()
        if not row or not row[0]:
            return None, 0.0
        try:
            parsed = json.loads(str(row[0]))
            ts = float(str(row[1] or 0.0))
            return (parsed, ts) if isinstance(parsed, dict) else (None, 0.0)
        except Exception:
            return None, 0.0

    async def save_live_stats_cache(self, channel_id: str, live_data: dict[str, object]) -> float:
        """Kanal canlı istatistik önbelleğini SQLite'a yazar ve güncelleme zaman damgasını döner."""
        now = time.time()
        payload = json.dumps(live_data, ensure_ascii=False)
        await self.db.execute_write(
            "UPDATE channels SET live_stats_json = ?, live_stats_updated_at = ? WHERE id = ?;",
            (payload, now, channel_id),
        )
        return now
