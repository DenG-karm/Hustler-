from __future__ import annotations

from pathlib import Path
import shutil

from fastapi import FastAPI
import httpx
import pytest

from services.core.hustler.api.routes.channels import router as channels_router
from services.core.hustler.db import Database
from services.core.hustler.providers.transcript import (
    TranscriptProvider,
    TranscriptSegment,
    transcribe_audio_with_groq,
)
from services.core.hustler.services.template_deconstructor import (
    align_transcript_to_slots,
    build_template_cues,
    deconstruct_template_video_v2,
)
from services.core.hustler.storage.channels import ChannelRepository

TOKEN = "test-token-decon"


def test_transcript_segments_and_groq_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class _SegObj:
        def __init__(self, text: str, start: float, duration: float) -> None:
            self.text, self.start, self.duration = text, start, duration

    class _FakeTranscript:
        is_generated = False
        language_code = "tr"

        def fetch(self) -> list[_SegObj]:
            return [_SegObj("Merhaba dünya", 0.5, 2.0), _SegObj("Devam ediyoruz", 2.5, 3.0)]

    class _FakeApi:
        def list(self, _vid: str) -> list[_FakeTranscript]:
            return [_FakeTranscript()]

    monkeypatch.setattr("services.core.hustler.providers.transcript.YouTubeTranscriptApi", _FakeApi)
    res = TranscriptProvider(target_language="tr")._fetch_native_transcript_sync("vid123456")
    assert res.text == "Merhaba dünya Devam ediyoruz"
    assert len(res.segments) == 2
    assert res.segments[0] == TranscriptSegment(text="Merhaba dünya", start_sec=0.5, duration_sec=2.0)

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    sample = tmp_path / "clip.mp4"
    sample.write_bytes(b"\x00" * 64)
    import asyncio
    offline_stt = asyncio.run(transcribe_audio_with_groq(str(sample), "tr"))
    assert offline_stt.requires_whisper is True and offline_stt.text is None


@pytest.mark.asyncio
async def test_groq_whisper_stt_extracts_segments_and_cleans_temp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    vid = tmp_path / "voice.mp4"
    vid.write_bytes(b"\x00" * 128)
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_key")
    monkeypatch.setattr(shutil, "which", lambda _n: "ffmpeg")

    def _fake_mp3(_src: str, out_mp3: Path) -> bool:
        out_mp3.write_bytes(b"ID3" + b"\x00" * 32)
        return True

    class _FakeResp:
        status_code = 200

        def json(self) -> dict[str, object]:
            return {
                "text": "İlk cümle burada ikinci cümle şurada",
                "language": "tr",
                "segments": [
                    {"text": "İlk cümle burada", "start": 0.0, "end": 2.4},
                    {"text": "ikinci cümle şurada", "start": 2.4, "end": 5.1},
                ],
            }

    class _FakeAsyncClient:
        def __init__(self, timeout: float = 45.0) -> None:
            _ = timeout

        async def __aenter__(self) -> "_FakeAsyncClient":
            return self

        async def __aexit__(self, *_a: object) -> None:
            return None

        async def post(self, _url: str, **_kw: object) -> _FakeResp:
            return _FakeResp()

    monkeypatch.setattr("services.core.hustler.providers.transcript._extract_mono_mp3", _fake_mp3)
    monkeypatch.setattr(httpx, "AsyncClient", _FakeAsyncClient)

    res = await transcribe_audio_with_groq(str(vid), "tr")
    assert res.requires_whisper is False
    assert res.language_code == "tr"
    assert len(res.segments) == 2
    assert res.segments[1].start_sec == 2.4


def test_cues_punctuation_unpunctuated_and_align_segments() -> None:
    punctuated = build_template_cues("İlk soru nedir? Harika cevap! Son nokta.", 9.0)
    assert [c["text"] for c in punctuated] == ["İlk soru nedir", "Harika cevap", "Son nokta"]

    unpunctuated = build_template_cues("bir iki üç dört beş altı yedi sekiz dokuz on onbir oniki onüç ondört", 14.0)
    assert len(unpunctuated) >= 2

    slots: list[dict[str, object]] = [
        {"slot_id": "slot_1", "start_sec": 0.0, "end_sec": 3.0},
        {"slot_id": "slot_2", "start_sec": 3.0, "end_sec": 6.0},
    ]
    segs = [
        TranscriptSegment(text="Kanca cümlesi", start_sec=0.4, duration_sec=1.5),
        TranscriptSegment(text="Ana gelişme", start_sec=3.5, duration_sec=2.0),
    ]
    aligned_slots, cues = align_transcript_to_slots(slots, segs, "Kanca cümlesi Ana gelişme", 6.0)
    assert aligned_slots[0]["subtitle"] == "Kanca cümlesi"
    assert aligned_slots[1]["subtitle"] == "Ana gelişme"
    assert len(cues) == 2 and cues[1]["start_sec"] == 3.5


@pytest.mark.asyncio
async def test_default_broll_mode_on_template_create_and_vision_dna(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "gm_test")
    db = Database(tmp_path / "decon.db")
    await db.init()
    repo = ChannelRepository(db)
    await repo.init_table()
    app = FastAPI()
    app.state.session_token = TOKEN
    app.state.db = db
    app.state.channel_repo = repo
    app.include_router(channels_router, prefix="/api/v1")

    sample_mp4 = tmp_path / "ref_clip.mp4"
    sample_mp4.write_bytes(b"\x00" * 512)
    monkeypatch.setattr("services.core.hustler.services.template_deconstructor._extract_sample_frames", lambda _f, _d: [b"\xff\xd8\xff"])
    monkeypatch.setattr("services.core.hustler.services.template_deconstructor._extract_slot_reference_frame", lambda _f, sid, _s, _e: f"cache_media/thumbs/ref_{sid}.jpg")

    class _VisionResp:
        status_code = 200

        def json(self) -> dict[str, object]:
            return {
                "candidates": [{
                    "content": {
                        "parts": [{
                            "text": '{"detected_caption_y_pct": 74, "caption_box_mode": "box", "has_burned_captions": true, "mask_y_pct": 72, "mask_height_pct": 16, "caption_font": "serif", "caption_color": "#00FFAA", "caption_active_color": "#FFFFFF", "caption_uppercase": false, "caption_outline_px": 4, "caption_bg_alpha": 90, "scene_specs": [{"layout": "center_overlay", "motion": "push_in", "prompt": "Dark macro shot"}]}'
                        }]
                    }
                }]
            }

    class _VisionClient:
        def __init__(self, timeout: float = 12.0) -> None:
            _ = timeout

        async def __aenter__(self) -> "_VisionClient":
            return self

        async def __aexit__(self, *_a: object) -> None:
            return None

        async def post(self, _u: str, **_kw: object) -> _VisionResp:
            return _VisionResp()

    try:
        with monkeypatch.context() as mp:
            mp.setattr(httpx, "AsyncClient", _VisionClient)
            dur, slots, _ha, dna, sub_style = await deconstruct_template_video_v2(str(sample_mp4), 12.0, narration="Deneme", sensitivity="high")
        assert dur >= 6.0
        assert slots[0]["reference_frame"] == "cache_media/thumbs/ref_slot_1.jpg"
        assert slots[0]["layout"] == "center_overlay"
        assert dna["caption_font"] == "serif" and dna["mask_y_pct"] == 72 and dna["mask_height_pct"] == 16
        assert sub_style["mask_y_pct"] == 72 and sub_style["mask_height_pct"] == 16

        chan = await repo.create("Decon Kanal", "https://youtube.com/@decon", "Test")
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            res = await client.post(
                f"/api/v1/channels/{chan.id}/templates",
                json={"title": "Temiz İskelet Şablon", "base_video_path": "missing_ok.mp4", "duration_sec": 10.0},
                headers={"Authorization": f"Bearer {TOKEN}"},
            )
            imported_ok = await client.post(
                f"/api/v1/channels/{chan.id}/templates",
                json={"title": "JSON İçe Aktarılan", "base_video_path": "", "duration_sec": 8.0, "slots": [{"slot_id": "s1", "label": "#1 Kanca", "start_sec": 0.0, "end_sec": 8.0}]},
                headers={"Authorization": f"Bearer {TOKEN}"},
            )
            empty_rejected = await client.post(
                f"/api/v1/channels/{chan.id}/templates",
                json={"title": "Tamamen Boş", "base_video_path": "", "duration_sec": 8.0, "slots": []},
                headers={"Authorization": f"Bearer {TOKEN}"},
            )
        assert res.status_code == 201
        assert res.json()["template"]["mode"] == "broll"
        assert imported_ok.status_code == 201
        assert imported_ok.json()["template"]["base_video_path"] == ""
        assert empty_rejected.status_code == 422
    finally:
        await db.close()


def test_extract_slot_reference_frame_uses_unique_short_hash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import re
    import subprocess
    from services.core.hustler.services import template_deconstructor as td

    monkeypatch.chdir(tmp_path)
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    va, vb = tmp_path / "a" / "clip.mp4", tmp_path / "b" / "clip.mp4"
    va.write_bytes(b"\x00" * 16)
    vb.write_bytes(b"\x00" * 16)
    monkeypatch.setattr(shutil, "which", lambda _n: "ffmpeg")

    def _fake_run(cmd: list[str], **_kw: object) -> subprocess.CompletedProcess[bytes]:
        Path(cmd[-1]).write_bytes(b"\xff\xd8\xff" + b"\x00" * 160)
        return subprocess.CompletedProcess(cmd, 0, b"", b"")

    monkeypatch.setattr(subprocess, "run", _fake_run)
    p1 = td._extract_slot_reference_frame(va, "slot_1", 0.0, 2.0)
    p2 = td._extract_slot_reference_frame(vb, "slot_1", 0.0, 2.0)
    assert p1 != p2
    assert re.fullmatch(r"cache_media/thumbs/clip_[0-9a-f]{6}_slot_1\.jpg", p1)
    assert td._extract_slot_reference_frame(va, "slot_1", 0.0, 2.0) == p1


@pytest.mark.asyncio
async def test_transcribe_audio_with_groq_reads_resolve_env_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from services.core.hustler.api.routes import pipeline as pipeline_routes

    vid = tmp_path / "sample.mp4"
    vid.write_bytes(b"\x00" * 128)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(pipeline_routes, "_resolve_env_key", lambda k: "groq_env_file_key" if k == "GROQ_API_KEY" else "")
    monkeypatch.setattr("services.core.hustler.providers.transcript.shutil.which", lambda _n: "ffmpeg")
    monkeypatch.setattr("services.core.hustler.providers.transcript._extract_mono_mp3", lambda _v, out: out.write_bytes(b"ID3" + b"\x00" * 32) > 0)

    class _Resp:
        status_code = 200

        def json(self) -> dict[str, object]:
            return {"text": "Ortam dosyasından okundu.", "language": "tr", "segments": [{"start": 0.0, "end": 1.8, "text": "Ortam dosyasından okundu."}]}

    class _Client:
        def __init__(self, timeout: float = 45.0) -> None:
            _ = timeout

        async def __aenter__(self) -> "_Client":
            return self

        async def __aexit__(self, *_a: object) -> None:
            return None

        async def post(self, _u: str, headers: dict[str, str], **_kw: object) -> _Resp:
            assert headers["Authorization"] == "Bearer groq_env_file_key"
            return _Resp()

    with monkeypatch.context() as mp:
        mp.setattr(httpx, "AsyncClient", _Client)
        res = await transcribe_audio_with_groq(str(vid), "tr")
    assert res.requires_whisper is False
    assert res.text == "Ortam dosyasından okundu."


def test_clean_transcript_text_and_gap_splitting_and_mask_alignment() -> None:
    from services.core.hustler.providers.transcript import _clean_transcript_text, _extract_groq_segments
    from services.core.hustler.services.template_deconstructor import _split_large_gaps
    from services.core.hustler.services.template_vision_dna import _default_vision_dna, _merge_vision_payload

    assert _clean_transcript_text("[müzik] İlk cümle [Music] [alkış] ♪") == "İlk cümle"
    segs, full = _extract_groq_segments({
        "text": "[müzik] İlk cümle.",
        "segments": [
            {"start": 0.0, "end": 1.0, "text": "[Müzik]"},
            {"start": 1.0, "end": 3.0, "text": "[alkış] İlk cümle."},
        ],
    })
    assert len(segs) == 1 and segs[0].text == "İlk cümle." and full == "İlk cümle."

    pts = _split_large_gaps([0.0, 2.0, 24.2])
    assert pts[0] == 0.0 and pts[-1] == 24.2
    assert len(pts) >= 7
    assert all(b - a <= 5.0 for a, b in zip(pts, pts[1:]))

    base = _default_vision_dna(True, True, 1080, 1920, 30.0, 2)
    merged = _merge_vision_payload(
        '{"detected_caption_y_pct": 72, "has_burned_captions": true, "mask_y_pct": 10, "mask_height_pct": 5}',
        base,
        4,
    )
    assert merged["mask_y_pct"] == 72
    assert merged["mask_height_pct"] == 12


@pytest.mark.asyncio
async def test_deconstruct_parallel_reference_frames_preserves_order_and_single_probe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import time
    from services.core.hustler.services import template_deconstructor as td

    monkeypatch.chdir(tmp_path)
    clip = tmp_path / "par_clip.mp4"
    clip.write_bytes(b"\x00" * 512)

    def _fail_pool(*_a: object, **_kw: object) -> object:
        raise AssertionError("ThreadPoolExecutor must not open when vfile is None")

    with monkeypatch.context() as mp:
        mp.setattr(td, "ThreadPoolExecutor", _fail_pool)
        dur_empty, slots_empty, _ = td.deconstruct_template_video("", 12.0)
        assert dur_empty == 12.0 and len(slots_empty) == 3

    probe_calls = 0

    def _fake_probe(vf: Path, fallback: float) -> tuple[float, bool, int, int, float]:
        nonlocal probe_calls
        _ = (vf, fallback)
        probe_calls += 1
        return 12.0, True, 1080, 1920, 30.0

    def _delayed_ref(_vf: Path | None, sid: str, _s: float, _e: float) -> str:
        idx = int(sid.split("_")[-1])
        time.sleep(0.015 * max(0, 4 - idx))
        return f"cache_media/thumbs/ordered_{sid}.jpg"

    monkeypatch.setattr(td, "_probe_media_meta", _fake_probe)
    monkeypatch.setattr(td, "_detect_scene_cuts", lambda _vf, _d, sensitivity="normal": [3.0, 6.0, 9.0])
    monkeypatch.setattr(td, "_extract_slot_reference_frame", _delayed_ref)
    monkeypatch.setattr(td, "_extract_sample_frames", lambda _vf, _d: [])
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    _dur, slots, _ha = td.deconstruct_template_video(str(clip), 12.0)
    assert [s["slot_id"] for s in slots] == ["slot_1", "slot_2", "slot_3", "slot_4"]
    assert [s["reference_frame"] for s in slots] == [
        "cache_media/thumbs/ordered_slot_1.jpg",
        "cache_media/thumbs/ordered_slot_2.jpg",
        "cache_media/thumbs/ordered_slot_3.jpg",
        "cache_media/thumbs/ordered_slot_4.jpg",
    ]

    probe_calls = 0
    dur2, slots2, _ha2, _dna, _sub = await td.deconstruct_template_video_v2(str(clip), 12.0)
    assert probe_calls == 1
    assert dur2 == 12.0
    assert [s["reference_frame"] for s in slots2] == [
        "cache_media/thumbs/ordered_slot_1.jpg",
        "cache_media/thumbs/ordered_slot_2.jpg",
        "cache_media/thumbs/ordered_slot_3.jpg",
        "cache_media/thumbs/ordered_slot_4.jpg",
    ]


def test_cut_transition_signalstats_and_vision_transition_sfx_merge(tmp_path: Path) -> None:
    from services.core.hustler.services.template_deconstructor import (
        _apply_vision_specs_to_slots,
        _classify_cut_signalstats,
        _collect_vision_frames,
    )
    from services.core.hustler.services.template_vision_dna import _default_vision_dna, _merge_vision_payload

    assert _classify_cut_signalstats("lavfi.signalstats.YAVG=12.4\nlavfi.signalstats.YDIF=4.0") == ("fade_black", "none")
    assert _classify_cut_signalstats("lavfi.signalstats.YAVG=110.0\nlavfi.signalstats.YDIF=42.5") == ("whip", "none")
    assert _classify_cut_signalstats("lavfi.signalstats.YAVG=110.0\nlavfi.signalstats.YDIF=4.0\nlavfi.signalstats.YAVG=142.0") == ("zoom", "none")
    assert _classify_cut_signalstats("lavfi.signalstats.YAVG=110.0\nlavfi.signalstats.YDIF=4.0") == ("cut", "none")

    base = _default_vision_dna(True, True, 1080, 1920, 30.0, 2)
    merged = _merge_vision_payload(
        '{"scene_specs": [{"layout": "split_vertical", "transition": "fade_black", "sfx": "riser", "motion": "push_in", "prompt": "Dark lab"}]}',
        base,
        3,
    )
    slots: list[dict[str, object]] = [{"slot_id": "s1", "layout": "fullscreen", "transition": "cut", "sfx": "none"}]
    _apply_vision_specs_to_slots(slots, merged["scene_specs"])
    assert slots[0]["layout"] == "split_vertical"
    assert slots[0]["transition"] == "fade_black"
    assert slots[0]["sfx"] == "none"
    assert slots[0]["motionEffect"] == "push_in"

    ref_slots: list[dict[str, object]] = []
    for i in range(8):
        p = tmp_path / f"f{i}.jpg"
        p.write_bytes(b"\xff\xd8\xff" + bytes([i]) * 140)
        ref_slots.append({"reference_frame": str(p)})
    frames = _collect_vision_frames(ref_slots, None, 10.0)
    assert len(frames) == 6


def test_stage71_query_normalization_and_clean_storyboard_pacing() -> None:
    from services.core.hustler.api.routes.channel_storyboard import _generate_mathematical_storyboard
    from services.core.hustler.discovery.service import _normalize_search_query
    from services.core.hustler.services.channel_profile import ChannelProfile

    raw = "Why Most People Quit Right Before The Breakthrough (Scientific Proof) #shorts #psychology #mindset"
    cleaned = _normalize_search_query(raw)
    assert cleaned == "Why Most People Quit Right Before"
    assert len(cleaned) <= 60 and len(cleaned.split()) <= 6 and "#" not in cleaned

    profile = ChannelProfile(
        niche_label="Bilim", niche_keywords=["bilim"], audience="Genel",
        tone="energetic", content_style="belgesel", visual_subject_en="laboratory",
        top_titles=[], avg_short_duration_sec=45.0, confidence=0.8, source="test",
    )
    slots, narration, _, _, _, _ = _generate_mathematical_storyboard(profile, raw, 45.0, slot_count=16)
    assert len(slots) == 16
    assert "#shorts" not in narration.lower() and "#" not in narration
    assert len(narration.split()) / 45.0 <= 3.0


@pytest.mark.asyncio
async def test_stage11_real_video_clip_slicing_gemini_transcriber_and_deconstruct_endpoint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from services.core.hustler.services import template_deconstructor as td
    from services.core.hustler.services.video_transcriber import extract_video_transcript, parse_gemini_transcript_json

    monkeypatch.chdir(tmp_path)
    src = tmp_path / "src_shorts.mp4"
    src.write_bytes(b"\x00" * 512)
    monkeypatch.setattr(td, "_probe_media_meta", lambda _vf, _fb: (9.0, True, 1080, 1920, 30.0))
    monkeypatch.setattr(td, "_detect_scene_cuts", lambda _vf, _d, sensitivity="normal": [3.0, 6.0])
    monkeypatch.setattr(td, "_extract_slot_reference_frame", lambda _vf, sid, _s, _e: f"cache_media/thumbs/{sid}.jpg")
    monkeypatch.setattr(td, "_detect_cut_transition", lambda _vf, _c: ("cut", "none"))
    monkeypatch.setattr(td, "_extract_sample_frames", lambda _vf, _d: [])

    _dur, slots, _ha = td.deconstruct_template_video(str(src), 9.0)
    assert len(slots) == 3
    assert slots[0]["media_type"] == "video" and slots[0]["media_path"] == src.as_posix()
    assert slots[1]["mediaOffsetSec"] == 3.0 and slots[1]["source_start_sec"] == 3.0 and slots[1]["source_end_sec"] == 6.0
    assert slots[1]["scale"] == 100 and slots[1]["cropX"] == 50 and slots[1]["cropY"] == 50
    assert slots[1]["clipSpeed"] == 1.0 and slots[1]["clipVolume"] == 100

    txt, segs = parse_gemini_transcript_json('```json\n[{"start_sec": 0.2, "end_sec": 2.8, "text": "İlk söz [müzik]"}, {"start_sec": 3.1, "end_sec": 5.9, "text": "İkinci cümle"}]\n```')
    assert txt == "İlk söz İkinci cümle" and len(segs) == 2 and segs[1].start_sec == 3.1

    monkeypatch.setenv("GEMINI_API_KEY", "gm_key")
    monkeypatch.setattr("services.core.hustler.services.video_transcriber.shutil.which", lambda _n: "ffmpeg")
    monkeypatch.setattr("services.core.hustler.services.video_transcriber._extract_light_mp3", lambda _v, out: out.write_bytes(b"ID3" + b"\x00" * 32) > 0)

    class _GmResp:
        status_code = 200

        def json(self) -> dict[str, object]:
            return {"candidates": [{"content": {"parts": [{"text": '[{"start_sec": 0.0, "end_sec": 2.5, "text": "Gemini ses kaydı"}, {"start_sec": 3.0, "end_sec": 5.5, "text": "Devam cümlesi"}]'}]}}]}

    class _GmClient:
        def __init__(self, timeout: float = 35.0) -> None:
            _ = timeout

        async def __aenter__(self) -> "_GmClient":
            return self

        async def __aexit__(self, *_a: object) -> None:
            return None

        async def post(self, _u: str, **_kw: object) -> _GmResp:
            return _GmResp()

    with monkeypatch.context() as mp:
        mp.setattr(httpx, "AsyncClient", _GmClient)
        g_txt, g_segs = await extract_video_transcript(str(src), "tr")
    assert g_txt == "Gemini ses kaydı Devam cümlesi" and len(g_segs) == 2

    db = Database(tmp_path / "s11.db")
    await db.init()
    repo = ChannelRepository(db)
    await repo.init_table()
    app = FastAPI()
    app.state.session_token, app.state.db, app.state.channel_repo = TOKEN, db, repo
    app.include_router(channels_router, prefix="/api/v1")
    try:
        chan = await repo.create("S11 Kanal", "https://youtube.com/@s11", "Test")
        tpl = await repo.create_template(channel_id=chan.id, title="S11 Tpl", base_video_path=src.as_posix(), duration_sec=9.0, slots=[])
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            with monkeypatch.context() as mp:
                mp.setattr(httpx, "AsyncClient", _GmClient)
                mp.setenv("GEMINI_API_KEY", "gm_key")
                r = await client.post(
                    f"/api/v1/channels/{chan.id}/templates/{tpl.id}/deconstruct",
                    headers={"Authorization": f"Bearer {TOKEN}"},
                )
        assert r.status_code == 200
        body = r.json()
        assert body["transcript_found"] is True and body["extracted_cuts"] == 3
        assert body["template"]["slots"][0]["subtitle"] == "Gemini ses kaydı"
    finally:
        await db.close()


def test_stage15_caption_band_detector_delogo_and_tr_upper(tmp_path: Path) -> None:
    import shutil
    import subprocess
    from services.core.hustler.generators.subtitle_generator import tr_upper
    from services.core.hustler.services.caption_band_detector import (
        build_caption_cleanup_filter,
        detect_burned_caption_band,
    )

    assert tr_upper("taşımamak için") == "TAŞIMAMAK İÇİN"
    assert build_caption_cleanup_filter(False, "delogo", 10, 48, 80, 14, 1080, 1920) == ""
    assert build_caption_cleanup_filter(True, "none", 10, 48, 80, 14, 1080, 1920) == ""
    delogo_f = build_caption_cleanup_filter(True, "delogo", 10, 48, 80, 14, 1080, 1920)
    assert delogo_f.startswith("delogo=x=") and delogo_f.endswith(":show=0,")
    box_f = build_caption_cleanup_filter(True, "box", 0, 80, 100, 14, 540, 960)
    assert box_f.startswith("drawbox=x=") and "black@0.86" in box_f

    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        frame_path = tmp_path / "center_sub.jpg"
        vf = (
            "drawbox=x=38:y=146:w=104:h=16:color=#000000@1.0:t=2,"
            "drawbox=x=42:y=148:w=96:h=12:color=#FFE600@1.0:t=fill,"
            "drawbox=x=34:y=130:w=112:h=48:color=#225588@0.01:t=1"
        )
        proc = subprocess.run(
            [ffmpeg, "-y", "-nostdin", "-f", "lavfi", "-i", "color=c=#336699:s=180x320:d=0.1", "-vf", vf, "-frames:v", "1", str(frame_path)],
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert proc.returncode == 0
        detected = detect_burned_caption_band([frame_path.read_bytes()])
        assert detected["has_burned_captions"] is True
        y_pct = int(str(detected["detected_caption_y_pct"]))
        assert 40 <= y_pct <= 56
        assert detected["caption_box_mode"] == "outline"
        assert detected["caption_color"] == "#FFE600"
