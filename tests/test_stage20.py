from __future__ import annotations

import math
from pathlib import Path
import shutil
import struct
import subprocess
import wave

from fastapi import FastAPI
import httpx
import pytest

from services.core.hustler.api.routes.channels import router as channels_router
from services.core.hustler.db import Database
from services.core.hustler.services.template_audio_extractor import (
    compute_audio_waveform_peaks,
    extract_template_audio_stems,
)
from services.core.hustler.storage.channels import ChannelRepository

TOKEN = "test-token-stage20"
FFMPEG = shutil.which("ffmpeg")


def _write_half_silent_half_loud_wav(wav_path: Path, sample_rate: int = 16000) -> None:
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    half_n = sample_rate
    frames = bytearray(b"\x00\x00" * half_n)
    for i in range(half_n):
        val = int(24000 * math.sin(2.0 * math.pi * 440.0 * i / sample_rate))
        frames.extend(struct.pack("<h", val))
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))


def test_stage20_compute_audio_waveform_peaks_silent_then_loud(tmp_path: Path) -> None:
    wav_path = tmp_path / "half_loud.wav"
    _write_half_silent_half_loud_wav(wav_path)

    peaks = compute_audio_waveform_peaks(wav_path, bars=64)
    assert len(peaks) == 64
    assert all(0 <= p <= 100 for p in peaks)
    assert max(peaks[:30]) <= 5
    assert min(peaks[34:]) >= 70

    silent_wav = tmp_path / "silent.wav"
    with wave.open(str(silent_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * 16000)
    assert compute_audio_waveform_peaks(silent_wav, bars=64) == [0] * 64
    assert compute_audio_waveform_peaks(tmp_path / "missing.wav", bars=64) == []


@pytest.mark.skipif(FFMPEG is None, reason="ffmpeg kurulu değil")
def test_stage20_extract_template_audio_stems_includes_waveform_peaks(tmp_path: Path) -> None:
    assert FFMPEG is not None
    clip = tmp_path / "tone.mp4"
    cmd = [
        FFMPEG, "-y", "-nostdin",
        "-f", "lavfi", "-i", "color=c=black:s=160x284:d=2.0",
        "-f", "lavfi", "-i", "sine=frequency=440:d=2.0",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(clip),
    ]
    assert subprocess.run(cmd, capture_output=True, check=False).returncode == 0

    stems = extract_template_audio_stems(clip, tmp_path / "stems")
    assert stems["has_audio"] is True
    prof = stems["audio_profile"]
    assert isinstance(prof, dict)
    peaks = prof.get("waveform_peaks")
    assert isinstance(peaks, list) and len(peaks) == 64
    assert all(isinstance(v, int) and 0 <= v <= 100 for v in peaks)
    assert max(peaks) >= 70


@pytest.mark.asyncio
async def test_stage20_synthesize_template_voice_saves_waveform_peaks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from services.core.hustler.api.routes import channel_render as cr_routes

    monkeypatch.chdir(tmp_path)
    db = Database(tmp_path / "s20_wave.db")
    await db.init()
    repo = ChannelRepository(db)
    await repo.init_table()
    app = FastAPI()
    app.state.session_token = TOKEN
    app.state.db = db
    app.state.channel_repo = repo
    app.include_router(channels_router, prefix="/api/v1")

    wav_file = tmp_path / "cache_audio" / "tts_wave.wav"
    _write_half_silent_half_loud_wav(wav_file)

    async def _fake_generate_audio(_payload: object, _req: object) -> dict[str, object]:
        ass_p = tmp_path / "cache_audio" / "tts_wave.ass"
        ass_p.write_text("[Events]\n", encoding="utf-8")
        return {
            "audio_path": str(wav_file),
            "ass_path": str(ass_p),
            "duration_seconds": 2.0,
            "has_real_alignment": False,
            "tts_mode": "elevenlabs",
        }

    monkeypatch.setattr(cr_routes, "generate_audio", _fake_generate_audio)

    base_mp4 = tmp_path / "base.mp4"
    base_mp4.write_bytes(b"\x00" * 64)
    try:
        chan = await repo.create("Wave Kanal", "https://youtube.com/@wave", "Test")
        tpl = await repo.create_template(
            chan.id, "Wave Tpl", str(base_mp4), 2.0,
            slots=[{"slot_id": "s1", "label": "S1", "media_type": "image", "media_path": "", "start_sec": 0.0, "end_sec": 2.0}],
            narration_script="Dalga formu testi",
        )
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            res = await client.post(
                f"/api/v1/channels/{chan.id}/templates/{tpl.id}/tts",
                headers={"Authorization": f"Bearer {TOKEN}"},
                json={"voice_id": "21m00Tcm4TlvDq8ikWAM", "narration_script": "Dalga formu testi"},
            )
            assert res.status_code == 200
            dna = res.json()["template"]["template_dna"]
            peaks = dna["waveform_peaks"]
            assert isinstance(peaks, list) and len(peaks) == 64
            assert max(peaks[:30]) <= 5
            assert min(peaks[34:]) >= 70

            reloaded = await repo.get_template(chan.id, tpl.id)
            assert reloaded is not None and reloaded.template_dna is not None
            assert reloaded.template_dna["waveform_peaks"] == peaks
    finally:
        await db.close()
