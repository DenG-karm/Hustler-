from __future__ import annotations

from collections.abc import AsyncIterator
import json
from pathlib import Path
import shutil
import subprocess
import time

from fastapi import FastAPI
import httpx
import pytest
import pytest_asyncio

from services.core.hustler.api.routes.channels import router as channels_router
from services.core.hustler.db import Database
from services.core.hustler.infrastructure.llm_port import LLMResponse
from services.core.hustler.infrastructure.win_proc import win_popen_kwargs
from services.core.hustler.services.publish_pack import _EMOJI_RE
from services.core.hustler.storage.channels import ChannelRepository

TOKEN = "test-token-publish-pack"
FFMPEG = shutil.which("ffmpeg")
pytestmark = pytest.mark.usefixtures("offline_channel_stats")


class _StubPackLlm:
    api_key = "stub_pack_key"

    def __init__(self) -> None:
        self.calls = 0

    async def generate_text(self, _prompt: str) -> LLMResponse:
        self.calls += 1
        body = {
            "titles": [
                "🔥 Garen Aslında Neden Yenilmez? Detaylar",
                "Demacia Kalkanı ve Garen'in Gizli Gücü 🚀",
                "60 Saniyede Garen Hikayesi",
            ],
            "description": "Garen ve Demacia hikayesinin az bilinen kırılma anları. ⚡\n#shorts #leagueoflegends #garen #oyunhikayesi",
            "tags": ["garen", "demacia", "league of legends", "lol hikaye", "shorts", "garen lol", "runeterra", "oyun analizi"],
            "pinned_comment": "Sence Demacia'nın en güçlü şampiyonu kim? Yorumda buluşalım! 👇",
        }
        return LLMResponse(text=json.dumps(body, ensure_ascii=False), prompt_tokens=10, completion_tokens=20, total_tokens=30)


@pytest_asyncio.fixture
async def pack_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[tuple[FastAPI, Database, ChannelRepository]]:
    monkeypatch.chdir(tmp_path)
    db = Database(tmp_path / "pack.db")
    await db.init()
    repo = ChannelRepository(db)
    await repo.init_table()
    app = FastAPI()
    app.state.session_token = TOKEN
    app.state.db = db
    app.state.channel_repo = repo
    app.include_router(channels_router, prefix="/api/v1")
    try:
        yield app, db, repo
    finally:
        await db.close()


def _assert_zero_emoji(pack: dict[str, object]) -> None:
    raw = json.dumps(pack, ensure_ascii=False)
    assert not _EMOJI_RE.search(raw)


@pytest.mark.asyncio
async def test_publish_pack_llm_cover_extraction_and_cache(
    pack_env: tuple[FastAPI, Database, ChannelRepository], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    app, _db, repo = pack_env
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("GROQ_API_KEY", "")

    vid = tmp_path / "renders" / "garen_final.mp4"
    vid.parent.mkdir(parents=True, exist_ok=True)
    if FFMPEG is not None:
        proc = subprocess.run(
            [FFMPEG, "-y", "-f", "lavfi", "-i", "testsrc=s=360x640:d=1.5:r=24", "-pix_fmt", "yuv420p", str(vid)],
            capture_output=True, text=True, check=False, **win_popen_kwargs(),
        )
        assert proc.returncode == 0, proc.stderr

    ch = await repo.create("LoL Hikayeleri", "https://youtube.com/@lolhikaye", "Oyun hikayeleri")
    await repo.save_profile(ch.id, json.dumps({"niche_label": "Oyun Hikayeleri", "audience": "LoL oyuncuları", "tone": "Sinematik", "niche_keywords": ["garen", "demacia", "lol"]}))
    tpl = await repo.create_template(
        ch.id, "Garen Efsanesi", "", duration_sec=12.0,
        slots=[{"slot_id": "s1", "label": "Kanca", "media_type": "video", "media_path": vid.as_posix() if vid.is_file() else "", "start_sec": 0.0, "end_sec": 4.0}],
        narration_script="Demacia sınırlarında yükselen kılıç aslında tek bir yemini saklıyor.",
    )
    if vid.is_file():
        await repo.update_template(ch.id, tpl.id, rendered_output_path=vid.as_posix())

    stub = _StubPackLlm()
    app.state.llm = stub
    headers = {"Authorization": f"Bearer {TOKEN}"}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        unauth = await client.post(f"/api/v1/channels/{ch.id}/templates/{tpl.id}/publish-pack", json={})
        assert unauth.status_code == 401

        r1 = await client.post(f"/api/v1/channels/{ch.id}/templates/{tpl.id}/publish-pack", json={"force_refresh": False}, headers=headers)
        assert r1.status_code == 200
        b1 = r1.json()
        assert b1["cached"] is False and stub.calls == 1
        p1 = b1["publish_pack"]
        _assert_zero_emoji(p1)
        assert len(p1["titles"]) == 3 and all(len(t) <= 70 for t in p1["titles"])
        assert "#shorts" in p1["description"].lower()
        assert 8 <= len(p1["tags"]) <= 12
        assert p1["pinned_comment"].strip()
        if FFMPEG is not None:
            cover1 = Path(str(p1["cover_path"]))
            assert cover1.is_file() and cover1.read_bytes()[:2] == b"\xff\xd8"

        r2 = await client.post(f"/api/v1/channels/{ch.id}/templates/{tpl.id}/publish-pack", json={"force_refresh": False}, headers=headers)
        assert r2.status_code == 200 and r2.json()["cached"] is True and stub.calls == 1

        time.sleep(0.01)
        r3 = await client.post(f"/api/v1/channels/{ch.id}/templates/{tpl.id}/publish-pack", json={"force_refresh": True}, headers=headers)
        assert r3.status_code == 200 and r3.json()["cached"] is False and stub.calls == 2
        if FFMPEG is not None:
            cover3 = Path(str(r3.json()["publish_pack"]["cover_path"]))
            assert cover3.is_file() and cover3.name != Path(str(p1["cover_path"])).name
            assert not Path(str(p1["cover_path"])).exists()

        # Çevrimdışı yedek paket (LLM yok)
        app.state.llm = None
        r4 = await client.post(f"/api/v1/channels/{ch.id}/templates/{tpl.id}/publish-pack", json={"force_refresh": True}, headers=headers)
        assert r4.status_code == 200
        p4 = r4.json()["publish_pack"]
        _assert_zero_emoji(p4)
        assert len(p4["titles"]) == 3 and "#shorts" in p4["description"].lower() and len(p4["tags"]) >= 8
