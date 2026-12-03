from __future__ import annotations

from array import array
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import wave

from services.core.hustler.infrastructure.timestamp_normalizer import WordTiming
from services.core.hustler.infrastructure.win_proc import win_popen_kwargs

_TR_VOWELS: frozenset[str] = frozenset("aeıioöuüAEIİOÖUÜ")


@dataclass(frozen=True)
class VoiceStylePreset:
    key: str
    label: str
    gemini_directive: str
    edge_rate: str
    edge_pitch: str


VOICE_STYLE_PRESETS: dict[str, VoiceStylePreset] = {
    "shorts_energetic": VoiceStylePreset("shorts_energetic", "Enerjik Shorts", "Canlı, enerjik ve akıcı bir Türkçe YouTube Shorts anlatıcısı gibi net vurgularla oku:", "+14%", "+2Hz"),
    "documentary_deep": VoiceStylePreset("documentary_deep", "Derin Belgesel", "Tok, sinematik, gizemli ve derin bir Türkçe belgesel anlatıcısı tonunda oku:", "+4%", "-3Hz"),
    "news_fast": VoiceStylePreset("news_fast", "Hızlı Analiz", "Keskin diksiyonlu, tempolu ve özgüvenli bir Türkçe teknoloji/analiz spikeri gibi oku:", "+18%", "+0Hz"),
    "story_calm": VoiceStylePreset("story_calm", "Sıcak Hikâye", "Samimi, akıcı, doğal ve dinleyiciyi içine çeken sıcak bir hikâye tonunda oku:", "+6%", "-1Hz"),
}


def resolve_voice_preset(style_key: str) -> VoiceStylePreset:
    return VOICE_STYLE_PRESETS.get((style_key or "").strip(), VOICE_STYLE_PRESETS["shorts_energetic"])


def build_mastering_filter_chain(trim_silence: bool = True) -> str:
    chain = "highpass=f=85,equalizer=f=180:t=q:w=1.2:g=2.2,equalizer=f=3200:t=q:w=1.4:g=2.8,acompressor=threshold=-18dB:ratio=3:attack=8:release=120:makeup=2,loudnorm=I=-14:TP=-1.5:LRA=7"
    if trim_silence:
        return f"silenceremove=start_periods=1:start_silence=0.05:start_threshold=-45dB:stop_periods=-1:stop_silence=0.22:stop_threshold=-45dB,{chain}"
    return chain


def master_voice_file(input_path: Path, output_path: Path, trim_silence: bool = True) -> bool:
    if not shutil.which("ffmpeg") or not input_path.is_file():
        return False
    ext = ".mp3" if output_path.suffix.lower() == ".mp3" else ".wav"
    tmp_out = output_path.with_name(f"{output_path.stem}.master_tmp{ext}")
    codec_args = ["-c:a", "libmp3lame", "-b:a", "192k", "-ar", "44100", "-ac", "1"] if ext == ".mp3" else ["-c:a", "pcm_s16le", "-ar", "24000", "-ac", "1"]
    cmd = ["ffmpeg", "-y", "-nostdin", "-i", str(input_path), "-af", build_mastering_filter_chain(trim_silence=trim_silence), *codec_args, str(tmp_out)]
    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run(cmd, capture_output=True, timeout=30, check=False, **win_popen_kwargs())
        if proc.returncode == 0 and tmp_out.is_file() and tmp_out.stat().st_size > 100:
            os.replace(tmp_out, output_path)
            return True
    except Exception:
        pass
    finally:
        tmp_out.unlink(missing_ok=True)
    return False


def probe_audio_duration_sec(audio_path: Path) -> float:
    if audio_path.is_file() and audio_path.suffix.lower() == ".wav":
        try:
            with wave.open(str(audio_path), "rb") as wf:
                if wf.getframerate() > 0:
                    return round(wf.getnframes() / float(wf.getframerate()), 3)
        except Exception:
            pass
    if audio_path.is_file() and shutil.which("ffprobe"):
        try:
            proc = subprocess.run(
                ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", str(audio_path)],
                capture_output=True, text=True, timeout=6, check=False, **win_popen_kwargs(),
            )
            dur = float(str(json.loads(proc.stdout or "{}").get("format", {}).get("duration", 0.0) or 0.0))
            if dur > 0.05:
                return round(dur, 3)
        except Exception:
            pass
    return 0.0


def estimate_word_timings_for_duration(text: str, duration_sec: float) -> list[WordTiming]:
    words = [w for w in text.split() if w.strip()]
    if not words:
        return []
    total_ms = max(500, int(round(max(0.5, duration_sec) * 1000)))
    weights = [max(2.0, float(len(re.sub(r"\W+", "", w))) + (3.0 if w[-1:] in ".!?" else (1.5 if w[-1:] in ",;:" else 0.0))) for w in words]
    w_sum = max(1.0, sum(weights))
    timings: list[WordTiming] = []
    cursor = 0.0
    for idx, (word, w_val) in enumerate(zip(words, weights)):
        start_ms = min(total_ms - 40, int(round(cursor))) if total_ms > 40 else 0
        span = (w_val / w_sum) * total_ms
        cursor += span
        end_ms = total_ms if idx == len(words) - 1 else min(total_ms, max(start_ms + 40, int(round(cursor))))
        timings.append(WordTiming(word=word, start_ms=start_ms, end_ms=end_ms))
    return timings


def _read_wav_pcm16(audio_path: Path) -> tuple[bytes, int]:
    try:
        with wave.open(str(audio_path), "rb") as wf:
            ch, sw, sr, nf = wf.getnchannels(), wf.getsampwidth(), wf.getframerate(), wf.getnframes()
            if sw != 2 or sr <= 0 or nf <= 0:
                return b"", 0
            raw = wf.readframes(nf)
            if ch == 1:
                return raw, sr
            if ch == 2:
                smp = array("h")
                smp.frombytes(raw)
                return array("h", ((smp[i] + smp[i + 1]) // 2 for i in range(0, len(smp) - 1, 2))).tobytes(), sr
    except Exception:
        pass
    return b"", 0


def _read_pcm16_mono(audio_path: Path) -> tuple[bytes, int]:
    if not audio_path.is_file():
        return b"", 0
    if audio_path.suffix.lower() == ".wav":
        pcm, sr = _read_wav_pcm16(audio_path)
        if pcm:
            return pcm, sr
    if shutil.which("ffmpeg"):
        try:
            cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-i", str(audio_path), "-f", "s16le", "-ac", "1", "-ar", "16000", "pipe:1"]
            proc = subprocess.run(cmd, capture_output=True, timeout=10, check=False, **win_popen_kwargs())
            if proc.returncode == 0 and proc.stdout:
                return proc.stdout, 16000
        except Exception:
            pass
    return b"", 0


def _merge_speech_spans(raw: list[tuple[int, int]], min_gap_ms: int) -> list[tuple[int, int]]:
    merged: list[tuple[int, int]] = []
    for s, e in raw:
        if merged and s - merged[-1][1] < min_gap_ms:
            merged[-1] = (merged[-1][0], e)
        else:
            merged.append((s, e))
    return [(s, e) for s, e in merged if e - s >= 40]


def _detect_speech_islands(pcm: bytes, sample_rate: int, win_ms: int = 20, min_gap_ms: int = 110) -> tuple[list[tuple[int, int]], int]:
    if not pcm or sample_rate <= 0:
        return [], 0
    smp = array("h")
    smp.frombytes(pcm[: len(pcm) - (len(pcm) % 2)])
    total_ms = int(round(len(smp) * 1000.0 / sample_rate))
    step = max(1, (sample_rate * win_ms) // 1000)
    rms = [math.sqrt(sum(v * v for v in smp[i : i + step : 4]) / max(1, len(smp[i : i + step : 4]))) for i in range(0, len(smp), step)]
    if not rms or total_ms <= 0 or max(rms) < 50.0:
        return [], total_ms
    thresh, raw, in_sp, st_i = max(40.0, max(rms) * 0.06), [], False, 0
    for idx, val in enumerate(rms):
        if val >= thresh and not in_sp:
            in_sp, st_i = True, idx
        elif val < thresh and in_sp:
            raw.append((st_i * win_ms, min(total_ms, idx * win_ms)))
            in_sp = False
    if in_sp:
        raw.append((st_i * win_ms, total_ms))
    return _merge_speech_spans(raw, min_gap_ms), total_ms


def _word_weight(word: str) -> float:
    clean = re.sub(r"\W+", "", word)
    return max(1.5, max(1, sum(1 for ch in clean if ch in _TR_VOWELS)) * 1.4 + len(clean) * 0.45)


def _distribute_words_in_span(words: list[str], start_ms: int, end_ms: int) -> list[WordTiming]:
    span = max(40 * len(words), end_ms - start_ms)
    weights = [_word_weight(w) for w in words]
    w_sum, out, cur = max(1.0, sum(weights)), [], float(start_ms)
    for i, (w, wv) in enumerate(zip(words, weights)):
        ws = max(0, min(end_ms - 40, int(round(cur)))) if end_ms - start_ms > 40 else max(0, start_ms)
        cur += (wv / w_sum) * span
        we = end_ms if i == len(words) - 1 else min(end_ms, max(ws + 40, int(round(cur))))
        out.append(WordTiming(word=w, start_ms=ws, end_ms=max(ws + 40, we)))
    return out


def _assign_words_to_islands(words: list[str], islands: list[tuple[int, int]]) -> list[WordTiming]:
    phrases = [c.split() for c in re.split(r"(?<=[.!?,;:])\s+", " ".join(words)) if c.strip()]
    if len(phrases) == len(islands):
        return [t for grp, (s, e) in zip(phrases, islands) for t in _distribute_words_in_span(grp, s, e)]
    if len(islands) == 1:
        return _distribute_words_in_span(words, islands[0][0], islands[0][1])
    durs, weights = [max(40, e - s) for s, e in islands], [_word_weight(w) for w in words]
    tot_d, tot_w = float(sum(durs)), max(1.0, sum(weights))
    out, w_idx, w_acc, d_acc = [], 0, 0.0, 0.0
    for isl_i, ((s, e), d_ms) in enumerate(zip(islands, durs)):
        d_acc += d_ms
        if isl_i == len(islands) - 1 or w_idx >= len(words):
            grp, w_idx = words[w_idx:], len(words)
        else:
            target_w, rem_isl, grp = (d_acc / tot_d) * tot_w, len(islands) - 1 - isl_i, []
            while w_idx < len(words) - rem_isl and (not grp or w_acc + weights[w_idx] * 0.5 <= target_w):
                grp.append(words[w_idx])
                w_acc += weights[w_idx]
                w_idx += 1
        if grp:
            out.extend(_distribute_words_in_span(grp, s, e))
    return out


def align_words_to_audio_envelope(text: str, audio_path: Path, fallback_dur: float) -> list[WordTiming]:
    """Ses dosyasının 20ms RMS zarfından konuşma adacıklarını çıkarıp kelimeleri milisaniyeye oturtur."""
    words = [w for w in text.split() if w.strip()]
    if not words:
        return []
    pcm, sr = _read_pcm16_mono(audio_path)
    islands, total_ms = _detect_speech_islands(pcm, sr)
    if not islands:
        return estimate_word_timings_for_duration(text, total_ms / 1000.0 if total_ms >= 200 else fallback_dur)
    return _assign_words_to_islands(words, islands)
