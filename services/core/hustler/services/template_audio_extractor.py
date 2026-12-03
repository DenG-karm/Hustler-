"""Kaynak videodan PCM16 WAV ses, vokal-bastırılmış BGM ve akustik profil çıkarıcı."""

from __future__ import annotations

from array import array
import hashlib
import math
from pathlib import Path
import re
import shutil
import subprocess
import wave

from services.core.hustler.generators.timeline_compiler import has_audio_stream
from services.core.hustler.infrastructure.win_proc import win_popen_kwargs

_BGM_MIN_RMS = 120.0


def _empty_stems() -> dict[str, object]:
    return {"has_audio": False, "audio_path": "", "bgm_path": "", "audio_profile": {}}


def _probe_audio_channels(video_path: Path) -> int:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return 1
    res = subprocess.run(
        [ffprobe, "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=channels", "-of", "csv=p=0", str(video_path)],
        capture_output=True, text=True, timeout=8, check=False, **win_popen_kwargs(),
    )
    raw = res.stdout.strip().splitlines()[0].strip() if res.stdout.strip() else ""
    return max(1, int(raw)) if raw.isdigit() else 1


def _read_wav_mono_and_rms(wav_path: Path) -> tuple[list[int], int, float, float]:
    if not wav_path.is_file() or wav_path.stat().st_size <= 44:
        return [], 44100, 0.0, 0.0
    try:
        with wave.open(str(wav_path), "rb") as wf:
            if wf.getsampwidth() != 2:
                return [], wf.getframerate(), 0.0, 0.0
            nch = max(1, wf.getnchannels())
            sr = max(8000, wf.getframerate())
            raw = wf.readframes(wf.getnframes())
    except (wave.Error, OSError):
        return [], 44100, 0.0, 0.0
    samples = array("h")
    samples.frombytes(raw[: len(raw) - (len(raw) % 2)])
    if not samples:
        return [], sr, 0.0, 0.0
    sq_sum = 0.0
    peak = 0
    for s in samples:
        sq_sum += s * s
        a = -s if s < 0 else s
        if a > peak:
            peak = a
    rms = math.sqrt(sq_sum / len(samples))
    mono = list(samples[::nch]) if nch > 1 else list(samples)
    return mono, sr, rms, float(peak)


def _analyze_wav_profile(wav_path: Path) -> tuple[float, dict[str, object]]:
    mono, sr, rms, peak = _read_wav_mono_and_rms(wav_path)
    if not mono:
        return 0.0, {}
    dur = round(len(mono) / float(sr), 2)
    rms_db = round(20.0 * math.log10(max(1.0, rms) / 32768.0), 1)
    peak_db = round(20.0 * math.log10(max(1.0, peak) / 32768.0), 1)

    win = max(1, int(sr * 0.02))
    thr = max(180.0, rms * 0.35)
    active_wins, total_wins = 0, 0
    for idx in range(0, len(mono), win):
        seg = mono[idx : idx + win]
        if not seg:
            continue
        total_wins += 1
        w_rms = math.sqrt(sum(s * s for s in seg) / len(seg))
        if w_rms >= thr:
            active_wins += 1
    speech_ratio = round(active_wins / max(1, total_wins), 2)

    crossings = sum(1 for a, b in zip(mono, mono[1:]) if (a >= 0 > b) or (a < 0 <= b))
    zcr = crossings / max(0.05, len(mono) / float(sr))
    pitch_band = "deep" if zcr < 900.0 else ("bright" if zcr > 2100.0 else "mid")
    if pitch_band == "deep":
        rec_style = "documentary_deep"
    elif speech_ratio >= 0.55 or pitch_band == "bright":
        rec_style = "shorts_energetic"
    else:
        rec_style = "story_calm"

    profile: dict[str, object] = {
        "duration_sec": dur,
        "rms_db": rms_db,
        "peak_db": peak_db,
        "speech_ratio": speech_ratio,
        "estimated_pitch_band": pitch_band,
        "recommended_voice_style": rec_style,
        "source_audio_kind": "source_extracted",
        "waveform_peaks": _peaks_from_mono(mono, 64),
    }
    return rms, profile


def _peaks_from_mono(mono: list[int], bars: int) -> list[int]:
    if not mono or bars <= 0:
        return []
    n = len(mono)
    raw_rms: list[float] = []
    for i in range(bars):
        start = (i * n) // bars
        end = max(start + 1, ((i + 1) * n) // bars)
        seg = mono[start:end]
        raw_rms.append(math.sqrt(sum(s * s for s in seg) / len(seg)))
    max_rms = max(raw_rms, default=0.0)
    if max_rms <= 1.0:
        return [0] * bars
    return [min(100, max(0, int(round((v / max_rms) * 100.0)))) for v in raw_rms]


def _load_pcm16_mono(audio_path: Path) -> list[int]:
    if audio_path.suffix.lower() == ".wav":
        mono, _, _, _ = _read_wav_mono_and_rms(audio_path)
        if mono:
            return mono
    if not shutil.which("ffmpeg"):
        return []
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-nostdin", "-i", str(audio_path), "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
        capture_output=True, timeout=15, check=False, **win_popen_kwargs(),
    )
    raw = proc.stdout
    if proc.returncode != 0 or len(raw) < 2:
        return []
    samples = array("h")
    samples.frombytes(raw[: len(raw) - (len(raw) % 2)])
    return list(samples)


def compute_audio_waveform_peaks(audio_path: Path, bars: int = 64) -> list[int]:
    """Ses dosyasını 0..100 normalize gerçek RMS tepe dizisine çevirir."""
    if bars <= 0 or not audio_path.is_file() or audio_path.stat().st_size == 0:
        return []
    return _peaks_from_mono(_load_pcm16_mono(audio_path), bars)


def _run_ffmpeg_wav(cmd: list[str], out_path: Path) -> bool:
    proc = subprocess.run(cmd, capture_output=True, timeout=30, check=False, **win_popen_kwargs())
    return proc.returncode == 0 and out_path.is_file() and out_path.stat().st_size > 44


def extract_template_audio_stems(video_path: Path, out_dir: Path) -> dict[str, object]:
    """Kaynak videodan PCM16 WAV konuşma/miks sesi ve stereo ise vokal-bastırılmış BGM izi söker."""
    if not video_path.is_file() or not shutil.which("ffmpeg") or not has_audio_stream(video_path.as_posix()):
        return _empty_stems()

    out_dir.mkdir(parents=True, exist_ok=True)
    safe_stem = re.sub(r"[^a-zA-Z0-9_-]", "_", video_path.stem)[:32] or "clip"
    uid = hashlib.sha1(video_path.resolve().as_posix().encode("utf-8")).hexdigest()[:8]
    src_wav = out_dir / f"{safe_stem}_{uid}_source.wav"

    src_cmd = [
        "ffmpeg", "-y", "-nostdin", "-i", str(video_path),
        "-vn", "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "2", str(src_wav),
    ]
    if not _run_ffmpeg_wav(src_cmd, src_wav):
        src_wav.unlink(missing_ok=True)
        return _empty_stems()

    _rms, audio_profile = _analyze_wav_profile(src_wav)
    if not audio_profile:
        src_wav.unlink(missing_ok=True)
        return _empty_stems()

    bgm_path = ""
    if _probe_audio_channels(video_path) >= 2:
        bgm_wav = out_dir / f"{safe_stem}_{uid}_bgm.wav"
        bgm_cmd = [
            "ffmpeg", "-y", "-nostdin", "-i", str(video_path),
            "-vn", "-af", "pan=stereo|c0=c0-c1|c1=c1-c0,highpass=f=100,lowpass=f=8000",
            "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "2", str(bgm_wav),
        ]
        if _run_ffmpeg_wav(bgm_cmd, bgm_wav):
            _, _, bgm_rms, _ = _read_wav_mono_and_rms(bgm_wav)
            if bgm_rms > _BGM_MIN_RMS:
                bgm_path = bgm_wav.as_posix()
            else:
                bgm_wav.unlink(missing_ok=True)
        else:
            bgm_wav.unlink(missing_ok=True)

    return {
        "has_audio": True,
        "audio_path": src_wav.as_posix(),
        "bgm_path": bgm_path,
        "audio_profile": audio_profile,
    }
