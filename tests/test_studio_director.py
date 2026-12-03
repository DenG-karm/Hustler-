from __future__ import annotations

from collections.abc import AsyncIterator
import json
from pathlib import Path

from fastapi import FastAPI, Request
import httpx
import pytest
import pytest_asyncio

from services.core.hustler.api.routes.channel_produce import router as produce_router
from services.core.hustler.api.routes.channels import router as channels_router
from services.core.hustler.db import Database
from services.core.hustler.infrastructure.event_broker import EventBroker
from services.core.hustler.infrastructure.llm_port import LLMResponse
from services.core.hustler.services.spec_patcher import _parse_edit_targets, apply_chat_edit_patch
from services.core.hustler.services.studio_director import _build_director_prompt, _format_canvas_context
from services.core.hustler.storage.channels import ChannelRepository

TOKEN = "test-token-director"


class _StubDirectorLlm:
    api_key = "stub-director-key"

    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.prompts: list[str] = []

    async def generate_text(self, prompt: str) -> LLMResponse:
        self.prompts.append(prompt)
        text = self._responses.pop(0) if self._responses else '{"intent":"chat","reply":"Tamam","ideas":[]}'
        return LLMResponse(text=text, prompt_tokens=10, completion_tokens=20, total_tokens=30)


@pytest_asyncio.fixture
async def dir_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[FastAPI, Database, ChannelRepository]]:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr("services.core.hustler.services.studio_director._resolve_env_key", lambda _name: "")
    monkeypatch.setattr("services.core.hustler.api.routes.pipeline._resolve_env_key", lambda _name: "")
    db = Database(tmp_path / "director.db")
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
    app.include_router(produce_router, prefix="/api/v1")
    try:
        yield app, db, repo
    finally:
        await db.close()


def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}"}


@pytest.mark.asyncio
async def test_director_brainstorm_on_hub_returns_ideas_without_creating_template(
    dir_env: tuple[FastAPI, Database, ChannelRepository],
) -> None:
    app, _db, repo = dir_env
    ch = await repo.create(name="Dark Psikoloji", channel_url="https://youtube.com/@darkpsy", description="Niş kanal")
    app.state.llm = _StubDirectorLlm([
        json.dumps({
            "intent": "brainstorm",
            "reply": "İşte kanalına uygun 3 viral Shorts fikri:",
            "ideas": [
                {"title": "Sessiz Manipülasyon", "hook": "Biri bunu yapıyorsa...", "prompt": "Sessiz manipülasyon taktikleri 35s", "reason": "Yüksek merak"},
                {"title": "Narsist Kanca", "hook": "3 saniyede anla", "prompt": "Narsist davranış testi 30s", "reason": "Paylaşım yüksek"},
                {"title": "İlk İzlenim Hilesi", "hook": "İnsanlar neden ilk 4 saniyede karar verir?", "prompt": "İlk izlenim psikolojisi 35s", "reason": "Global trend"},
            ],
        }, ensure_ascii=False)
    ])

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        res = await client.post(
            f"/api/v1/channels/{ch.id}/studio-chat",
            json={"message": "fikir ver", "surface": "hub", "mode": "balanced"},
            headers=_headers(),
        )
    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "brainstorm"
    assert body["degraded"] is False
    assert len(body["ideas"]) == 3
    assert await repo.list_templates(ch.id) == []


@pytest.mark.asyncio
async def test_director_chat_on_canvas_leaves_slots_untouched(
    dir_env: tuple[FastAPI, Database, ChannelRepository],
) -> None:
    app, _db, repo = dir_env
    ch = await repo.create(name="Kuantum", channel_url="https://youtube.com/@kuantum", description="Bilim")
    tpl = await repo.create_template(
        channel_id=ch.id,
        title="Karadelik Kısa",
        base_video_path="",
        slots=[
            {"slot_id": "s1", "label": "Kanca", "media_type": "image", "media_path": "", "start_sec": 0, "end_sec": 5, "subtitle": "İlk kanca"},
            {"slot_id": "s2", "label": "Gelişme", "media_type": "image", "media_path": "", "start_sec": 5, "end_sec": 12, "subtitle": "Orta kısım"},
        ],
        narration_script="İlk kanca Orta kısım",
    )
    app.state.llm = _StubDirectorLlm([
        json.dumps({"intent": "chat", "reply": "Kanca süresi gayet dengeli, ritim iyi.", "ideas": []}, ensure_ascii=False)
    ])

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        res = await client.post(
            f"/api/v1/channels/{ch.id}/studio-chat",
            json={"message": "Bu kanca sence nasıl?", "surface": "canvas", "template_id": tpl.id, "mode": "balanced"},
            headers=_headers(),
        )
    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "chat"
    assert body["template"]["template_dna"]["chat_history"][0]["role"] == "user"
    assert body["template"]["template_dna"]["chat_history"][0]["text"] == "Bu kanca sence nasıl?"
    assert body["template"]["template_dna"]["chat_history"][1]["role"] == "director"
    assert body["template"]["template_dna"]["chat_history"][1]["text"] == "Kanca süresi gayet dengeli, ritim iyi."
    saved = await repo.get_template(ch.id, tpl.id)
    assert saved is not None
    assert saved.slots[0]["subtitle"] == "İlk kanca"
    assert saved.slots[1]["subtitle"] == "Orta kısım"
    saved_hist = saved.template_dna.get("chat_history")
    assert isinstance(saved_hist, list) and len(saved_hist) == 2
    assert saved_hist[0]["text"] == "Bu kanca sence nasıl?"
    assert saved_hist[1]["text"] == "Kanca süresi gayet dengeli, ritim iyi."


@pytest.mark.asyncio
async def test_director_edit_on_canvas_applies_surgical_patch(
    dir_env: tuple[FastAPI, Database, ChannelRepository], monkeypatch: pytest.MonkeyPatch,
) -> None:
    app, _db, repo = dir_env
    ch = await repo.create(name="Kuantum", channel_url="https://youtube.com/@kuantum", description="Bilim")
    tpl = await repo.create_template(
        channel_id=ch.id,
        title="Zaman Bükülmesi",
        base_video_path="",
        duration_sec=12.0,
        slots=[
            {"slot_id": "s1", "label": "Kanca", "media_type": "image", "media_path": "", "start_sec": 0, "end_sec": 4, "subtitle": "Zaman yavaşlar mı?"},
            {"slot_id": "s2", "label": "Gelişme", "media_type": "image", "media_path": "", "start_sec": 4, "end_sec": 8, "subtitle": "Eski ikinci sahne"},
            {"slot_id": "s3", "label": "Kapanış", "media_type": "image", "media_path": "", "start_sec": 8, "end_sec": 12, "subtitle": "Abone ol"},
        ],
        narration_script="Zaman yavaşlar mı? Eski ikinci sahne Abone ol",
    )
    stub = _StubDirectorLlm([
        json.dumps({
            "intent": "edit",
            "reply": "2. sahneyi istediğin gibi güncelledim.",
            "edit_instruction": "2. sahneyi komik yap",
            "ideas": [],
        }, ensure_ascii=False),
        json.dumps({
            "patches": [{"index": 1, "subtitle": "Saat bile kahve molası verdi!", "prompt": "funny wall clock --ar 9:16"}]
        }, ensure_ascii=False),
    ])
    app.state.llm = stub
    monkeypatch.setattr("services.core.hustler.services.spec_patcher._resolve_chat_llm", lambda _req: stub)
    async def _fake_audio_step(
        tpl_arg: object,
        _nar: str,
        slots_arg: list[dict[str, object]],
        dna_arg: dict[str, object],
        _repo: object,
        _req: object,
    ) -> tuple[str, list[dict[str, object]], dict[str, object], str]:
        return ("", slots_arg, dna_arg, "ok")
    monkeypatch.setattr("services.core.hustler.services.studio_director._run_audio_step", _fake_audio_step)

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        res = await client.post(
            f"/api/v1/channels/{ch.id}/studio-chat",
            json={"message": "2. sahneyi komik yap", "surface": "canvas", "template_id": tpl.id, "mode": "balanced"},
            headers=_headers(),
        )
    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "edit"
    assert len(body["changes"]) >= 1
    assert body["touched_slots"] == [1]
    assert body["template"]["slots"][1]["subtitle"] == "Saat bile kahve molası verdi!"
    saved = await repo.get_template(ch.id, tpl.id)
    assert saved is not None
    assert saved.slots[0]["subtitle"] == "Zaman yavaşlar mı?"
    assert saved.slots[1]["subtitle"] == "Saat bile kahve molası verdi!"
    assert isinstance(saved.template_dna.get("critic"), dict)
    saved_hist = saved.template_dna.get("chat_history")
    assert isinstance(saved_hist, list) and len(saved_hist) == 2
    assert saved_hist[0]["text"] == "2. sahneyi komik yap"
    assert saved_hist[1]["text"] == "2. sahneyi istediğin gibi güncelledim."


@pytest.mark.asyncio
async def test_director_forwards_history_and_global_v4_trends_to_llm(
    dir_env: tuple[FastAPI, Database, ChannelRepository],
) -> None:
    app, _db, repo = dir_env
    ch = await repo.create(name="Finans Lab", channel_url="https://youtube.com/@finanslab", description="Ekonomi")
    await repo.save_live_stats_cache(
        ch.id,
        {
            "niche_benchmarks": [
                {"title": "Why Rich People Never Buy New Cars", "view_count": 480_000, "like_count": 21_000, "channel_name": "WealthBrief"}
            ]
        },
    )
    stub = _StubDirectorLlm([json.dumps({"intent": "chat", "reply": "Bileşik faizi öne çıkaralım.", "ideas": []})])
    app.state.llm = stub

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        res = await client.post(
            f"/api/v1/channels/{ch.id}/studio-chat",
            json={
                "message": "Peki ilk cümle nasıl olmalı?",
                "surface": "hub",
                "history": [
                    {"role": "user", "text": "Bütçe kanalı açtım"},
                    {"role": "director", "text": "Harika, tasarruf açılarından başlayalım"},
                ],
            },
            headers=_headers(),
        )
    assert res.status_code == 200
    assert len(stub.prompts) == 1
    sent = stub.prompts[0]
    assert "Bütçe kanalı açtım" in sent
    assert "Harika, tasarruf açılarından başlayalım" in sent
    assert "Why Rich People Never Buy New Cars" in sent


@pytest.mark.asyncio
async def test_director_degraded_without_api_keys_or_llm(
    dir_env: tuple[FastAPI, Database, ChannelRepository],
) -> None:
    app, _db, repo = dir_env
    ch = await repo.create(name="Vlog Dünyası", channel_url="https://youtube.com/@vlog", description="Günlük")
    await repo.save_live_stats_cache(
        ch.id,
        {"niche_benchmarks": [{"title": "Morning Reset Routine That Worked", "view_count": 310_000, "channel_name": "DailyLab"}]},
    )
    tpl = await repo.create_template(
        channel_id=ch.id,
        title="Vlog Taslak",
        base_video_path="",
        slots=[{"slot_id": "s1", "label": "Giriş", "media_type": "image", "media_path": "", "start_sec": 0, "end_sec": 5, "subtitle": "Sabah 6"}],
    )

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        hub_res = await client.post(
            f"/api/v1/channels/{ch.id}/studio-chat",
            json={"message": "selam", "surface": "hub"},
            headers=_headers(),
        )
        canvas_res = await client.post(
            f"/api/v1/channels/{ch.id}/studio-chat",
            json={"message": "kancayı değiştir", "surface": "canvas", "template_id": tpl.id},
            headers=_headers(),
        )

    assert hub_res.status_code == 200
    hub_body = hub_res.json()
    assert hub_body["intent"] == "chat"
    assert hub_body["degraded"] is True
    assert "GEMINI_API_KEY" in hub_body["reply"]
    assert len(hub_body["ideas"]) == 1
    assert "Morning Reset Routine That Worked" in hub_body["ideas"][0]["title"]

    assert canvas_res.status_code == 200
    canvas_body = canvas_res.json()
    assert canvas_body["intent"] == "chat"
    assert canvas_body["degraded"] is True
    assert "template" not in canvas_body


@pytest.mark.asyncio
async def test_director_plain_text_llm_reply_not_degraded(
    dir_env: tuple[FastAPI, Database, ChannelRepository],
) -> None:
    app, _db, repo = dir_env
    ch = await repo.create(name="Bilim Shorts", channel_url="https://youtube.com/@bilim", description="Bilim")
    app.state.llm = _StubDirectorLlm(["Kancayı 2 saniyeye indirip ilk kareye zıtlık ekleyelim."])

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        res = await client.post(
            f"/api/v1/channels/{ch.id}/studio-chat",
            json={"message": "kancayı nasıl iyileştiririm?", "surface": "hub"},
            headers=_headers(),
        )
    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "chat"
    assert body["degraded"] is False
    assert body["reply"] == "Kancayı 2 saniyeye indirip ilk kareye zıtlık ekleyelim."


@pytest.mark.asyncio
async def test_director_prompt_no_stitch_and_agentic_actions(
    dir_env: tuple[FastAPI, Database, ChannelRepository], monkeypatch: pytest.MonkeyPatch,
) -> None:
    app, _db, repo = dir_env
    ch = await repo.create(name="Dark Psikoloji", channel_url="https://youtube.com/@darkpsy", description="Psikoloji")
    tpl = await repo.create_template(
        channel_id=ch.id,
        title="Psikoloji Taslak",
        base_video_path="",
        duration_sec=8.0,
        slots=[
            {"slot_id": "s1", "label": "Kanca", "media_type": "video", "media_path": "media/channels/c1/broll/hook_clip.mp4", "prompt": "dark hallway shadows --ar 9:16", "start_sec": 0, "end_sec": 4, "subtitle": "İlk cümle"},
            {"slot_id": "s2", "label": "Gelişme", "media_type": "image", "media_path": "", "prompt": "psychological reaction", "start_sec": 4, "end_sec": 8, "subtitle": "İkinci cümle"},
        ],
        narration_script="İlk cümle İkinci cümle",
    )
    ctx_txt = _format_canvas_context(tpl)
    assert "hook_clip.mp4" in ctx_txt and "dark hallway shadows" in ctx_txt

    prompt_txt = _build_director_prompt(ch, {"niche_label": "Psikoloji"}, tpl, "video üret", "canvas", [], None)
    assert "google stitch" not in prompt_txt.lower()
    assert "Hustler" in prompt_txt and "fill_media" in prompt_txt and "clone_reference" in prompt_txt

    app.state.llm = _StubDirectorLlm([
        json.dumps({"intent": "produce", "reply": "Psikoloji dosyasını sıfırdan üretiyorum!", "refined_prompt": "Dark psikoloji manipülasyon sinyalleri 35s"}),
        json.dumps({"intent": "produce", "reply": "", "refined_prompt": "Yedek yanıt testi"}),
        json.dumps({"intent": "fill_media", "reply": "B-Roll klibi şimdi tüm boş sahnelere ekleniyor."}),
        json.dumps({"intent": "clone_reference", "reply": "Referans videonun ritmini söküyorum.", "reference_url": "https://youtube.com/shorts/abc12345678"}),
        json.dumps({"intent": "edit", "reply": "Sahne 1 değiştirildi!", "edit_instruction": "Manipülasyon hakkında yeni video üret"}),
        json.dumps({"intent": "edit", "reply": "Altyazı stili değişmedi ama kurguyu korudum.", "edit_instruction": "ALTYAZI YENİ"}),
    ])
    monkeypatch.setattr("services.core.hustler.services.spec_patcher._resolve_chat_llm", lambda _req: None)
    monkeypatch.setattr("services.core.hustler.services.studio_director.apply_chat_edit_patch", lambda *_a, **_kw: _fake_unchanged_edit())

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        p_res = await client.post(f"/api/v1/channels/{ch.id}/studio-chat", json={"message": "bunu üret", "surface": "canvas"}, headers=_headers())
        p_empty = await client.post(f"/api/v1/channels/{ch.id}/studio-chat", json={"message": "üret", "surface": "canvas"}, headers=_headers())
        f_res = await client.post(f"/api/v1/channels/{ch.id}/studio-chat", json={"message": "görselleri doldur", "surface": "canvas"}, headers=_headers())
        c_res = await client.post(f"/api/v1/channels/{ch.id}/studio-chat", json={"message": "https://youtube.com/shorts/abc12345678 bunu sök", "surface": "hub"}, headers=_headers())
        u_res = await client.post(f"/api/v1/channels/{ch.id}/studio-chat", json={"message": "manipülasyon videosu kurgula", "surface": "canvas"}, headers=_headers())
        e_res = await client.post(f"/api/v1/channels/{ch.id}/studio-chat", json={"message": "kontrol et", "surface": "canvas", "template_id": tpl.id}, headers=_headers())

    p_body, pe_body, f_body, c_body, u_body, e_body = p_res.json(), p_empty.json(), f_res.json(), c_res.json(), u_res.json(), e_res.json()
    assert p_body["intent"] == "produce" and p_body["reply"] == "Psikoloji dosyasını sıfırdan üretiyorum!"
    assert p_body["refined_prompt"] == "Dark psikoloji manipülasyon sinyalleri 35s"
    assert "hazırlanıyor" in pe_body["reply"].lower()
    assert f_body["intent"] == "fill_media" and f_body["reply"] == "B-Roll klibi şimdi tüm boş sahnelere ekleniyor."
    assert c_body["intent"] == "clone_reference" and c_body["reply"] == "Referans videonun ritmini söküyorum."
    assert u_body["intent"] == "produce" and "Manipülasyon" in u_body["refined_prompt"]
    assert e_body["intent"] == "edit" and e_body["reply"] == "Altyazı stili değişmedi ama kurguyu korudum."
    assert e_body["changes"] == []


async def _fake_unchanged_edit() -> tuple[dict[str, object], list[str], list[int]]:
    return ({"slots": None, "subtitle_cues": None, "subtitle_style": None, "template_dna": None, "critic": None}, ["Mevcut kurgu korundu"], [])


@pytest.mark.asyncio
async def test_spec_patcher_style_instruction_without_style_flags_targets_all_slots(
    dir_env: tuple[FastAPI, Database, ChannelRepository], monkeypatch: pytest.MonkeyPatch,
) -> None:
    app, _db, repo = dir_env
    ch = await repo.create(name="Silent Hill TR", channel_url="https://youtube.com/@sh", description="Oyun")
    tpl = await repo.create_template(
        channel_id=ch.id,
        title="Silent Hill Townfall",
        base_video_path="",
        duration_sec=8.0,
        slots=[
            {"slot_id": "s1", "label": "Kanca", "media_type": "image", "media_path": "", "prompt": "foggy town", "start_sec": 0, "end_sec": 4, "subtitle": "Eski 1"},
            {"slot_id": "s2", "label": "Gelişme", "media_type": "image", "media_path": "", "prompt": "radio static", "start_sec": 4, "end_sec": 8, "subtitle": "Eski 2"},
        ],
        narration_script="Eski 1 Eski 2",
    )
    stub = _StubDirectorLlm([
        json.dumps({
            "patches": [
                {"index": 0, "subtitle": "Silent Hill kasabası sessizliğe gömüldü.", "prompt": "foggy silent hill street --ar 9:16"},
                {"index": 1, "subtitle": "Telsizdeki frekans gerçeği ele veriyor.", "prompt": "vintage radio static desk --ar 9:16"},
            ]
        }, ensure_ascii=False)
    ])
    monkeypatch.setattr("services.core.hustler.services.spec_patcher._resolve_chat_llm", lambda _req: stub)
    req = Request({"type": "http", "app": app})
    patch, changes, touched = await apply_chat_edit_patch(tpl, "altyazıları kurguya uygun hale getirelim", "balanced", "Oyun", req)
    assert touched == [0, 1]
    assert len(stub.prompts) == 1
    assert len(changes) == 2
    patched_slots = patch["slots"]
    assert isinstance(patched_slots, list)
    assert patched_slots[0]["subtitle"] == "Silent Hill kasabası sessizliğe gömüldü."
    assert patched_slots[1]["subtitle"] == "Telsizdeki frekans gerçeği ele veriyor."
    assert _parse_edit_targets("sahneleri videonun içerisine yerleştir", 4) == ([0, 1, 2, 3], False, False)


@pytest.mark.asyncio
async def test_director_composite_edit_and_backend_fill_media(
    dir_env: tuple[FastAPI, Database, ChannelRepository], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    app, _db, repo = dir_env
    ch = await repo.create(name="LoL Hikayeleri", channel_url="https://youtube.com/@loltr", description="Oyun")
    tpl = await repo.create_template(
        channel_id=ch.id, title="Garen Demacia Efsanesi", base_video_path="", duration_sec=8.0,
        slots=[
            {"slot_id": "s1", "label": "Kanca", "beat_role": "hook", "media_type": "image", "visual_source": "data_card", "media_path": "media/channels/lol/scene_card_1.png", "prompt": "garen sword", "start_sec": 0.0, "end_sec": 4.0, "subtitle": "Eski 1"},
            {"slot_id": "s2", "label": "Gelişme", "beat_role": "context", "media_type": "image", "visual_source": "data_card", "media_path": "media/channels/lol/scene_card_2.png", "prompt": "demacia fortress", "start_sec": 4.0, "end_sec": 8.0, "subtitle": "Eski 2"},
        ],
        narration_script="Eski 1 Eski 2",
    )
    prompt_txt = _build_director_prompt(ch, {"niche_label": "Oyun"}, tpl, "sahneleri video yap ve sesi yenile", "canvas", [], None)
    assert "refresh_media" in prompt_txt and "resynthesize_audio" in prompt_txt and "sayfayı yenile" in prompt_txt
    media_dir = tmp_path / "media"
    media_dir.mkdir(parents=True, exist_ok=True)
    audio_dir = tmp_path / "cache_audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    async def _fake_broll(_ch: str, queries: list[tuple[int, str, float]], **_kw: object) -> dict[int, tuple[str, float]]:
        out_m: dict[int, tuple[str, float]] = {}
        for idx, _q, _dur in queries:
            p = media_dir / f"lol_{idx}.mp4"
            p.write_bytes(b"MP4" * 200)
            out_m[idx] = (p.as_posix(), 1.0)
        return out_m

    audio_called = 0

    async def _fake_audio_step(_t: object, nar: str, slots_arg: list[dict[str, object]], dna_arg: dict[str, object], repo_arg: ChannelRepository, _req: object) -> tuple[str, list[dict[str, object]], dict[str, object], str]:
        nonlocal audio_called
        audio_called += 1
        ap = audio_dir / f"{tpl.id}_abcd1234.wav"
        ap.write_bytes(b"RIFF" + b"\x00" * 40)
        await repo_arg.update_template(ch.id, tpl.id, audio_path=ap.as_posix(), narration_script=nar, slots=slots_arg, template_dna=dna_arg)
        return ap.as_posix(), slots_arg, dna_arg, "ok"

    async def _fake_single(_ch: str, idx: int, _q: str, _dur: float, **_kw: object) -> tuple[str, float]:
        p = media_dir / f"yt_single_{idx}.mp4"
        p.write_bytes(b"MP4" * 200)
        return p.as_posix(), 0.0
    monkeypatch.setattr("services.core.hustler.services.visual_asset_resolver.fetch_yt_broll_clips", _fake_broll)
    monkeypatch.setattr("services.core.hustler.services.studio_director.fetch_single_yt_broll_clip", _fake_single)
    monkeypatch.setattr("services.core.hustler.services.studio_director._run_audio_step", _fake_audio_step)
    stub = _StubDirectorLlm([
        json.dumps({"intent": "fill_media", "reply": "Sahneleri Garen videolarıyla doldurdum."}),
        json.dumps({"intent": "edit", "reply": "Senaryo, video ve ses yenilendi.", "edit_instruction": "1. sahneyi güncelle", "refresh_media": True, "resynthesize_audio": True}),
        json.dumps({"patches": [{"index": 0, "subtitle": "Demacia'nın kılıcı asla kırılmaz!"}]}),
    ])
    app.state.llm = stub
    monkeypatch.setattr("services.core.hustler.services.spec_patcher._resolve_chat_llm", lambda _req: stub)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        f_res = await client.post(f"/api/v1/channels/{ch.id}/studio-chat", json={"message": "gerçek video koy", "surface": "canvas", "template_id": tpl.id}, headers=_headers())
        e_res = await client.post(f"/api/v1/channels/{ch.id}/studio-chat", json={"message": "1. sahneyi güncelle, medya ve sesi yenile", "surface": "canvas", "template_id": tpl.id}, headers=_headers())
    f_body, e_body = f_res.json(), e_res.json()
    assert f_res.status_code == 200 and e_res.status_code == 200 and audio_called == 1
    assert f_body["visual_summary"]["stock"] == 2 and f_body["template"]["slots"][0]["visual_source"] == "stock"
    assert "yt_single_0.mp4" in e_body["template"]["slots"][0]["media_path"] and "lol_1.mp4" in e_body["template"]["slots"][1]["media_path"]
    assert e_body["template"]["slots"][0]["subtitle"] == "Demacia'nın kılıcı asla kırılmaz!" and e_body["template"]["audio_path"].endswith("_abcd1234.wav")
    assert any("Seslendirme" in c for c in e_body["changes"]) and any("görsel/B-Roll" in c for c in e_body["changes"])
