"""Dahili telifsiz geçiş SFX üreticisi (saf Python stdlib: wave + struct + math)."""

from __future__ import annotations

import math
from pathlib import Path
import struct
import wave

SAMPLE_RATE = 44100

SFX_SPECS: tuple[tuple[str, str, float], ...] = (
    ("whoosh", "Whoosh (Geçiş)", 0.38),
    ("pop", "Pop (Vurgu)", 0.14),
    ("impact", "Impact (Bas)", 0.48),
    ("glitch", "Glitch (Dijital)", 0.24),
    ("riser", "Riser (Gerilim)", 0.65),
)


def _synth_sample(kind: str, t: float, dur: float, idx: int) -> float:
    prog = min(1.0, max(0.0, t / dur))
    if kind == "whoosh":
        env = math.sin(math.pi * prog) ** 1.4
        noise = math.sin(idx * 12.9898) * 43758.5453
        pseudo_noise = (noise - math.floor(noise)) * 2.0 - 1.0
        sweep = math.sin(2.0 * math.pi * (160.0 + 780.0 * math.sin(math.pi * prog)) * t)
        return float((0.58 * pseudo_noise + 0.42 * sweep) * env * 0.45)
    if kind == "pop":
        env = math.exp(-26.0 * prog)
        freq = 540.0 * math.exp(-7.5 * prog) + 120.0
        return float(math.sin(2.0 * math.pi * freq * t) * env * 0.65)
    if kind == "impact":
        env = math.exp(-5.5 * prog)
        sub = math.sin(2.0 * math.pi * (115.0 * math.exp(-3.2 * prog) + 38.0) * t)
        thump = math.sin(2.0 * math.pi * 180.0 * t) * math.exp(-22.0 * prog)
        return float((0.8 * sub + 0.2 * thump) * env * 0.72)
    if kind == "glitch":
        step = int(prog * 12)
        freq = 320.0 + ((step * 277) % 1400)
        sq = 1.0 if math.sin(2.0 * math.pi * freq * t) >= 0 else -1.0
        env = (1.0 - prog) * (0.25 if step % 3 == 1 else 1.0)
        return float(sq * env * 0.35)
    # riser
    env = (prog**1.6) * (1.0 - 0.15 * max(0.0, (prog - 0.9) / 0.1))
    freq = 180.0 + 1350.0 * (prog**1.8)
    return float(math.sin(2.0 * math.pi * freq * t) * env * 0.45)


def _write_wav(path: Path, kind: str, duration_sec: float) -> None:
    total = max(1, int(SAMPLE_RATE * duration_sec))
    pcm = bytearray()
    for i in range(total):
        val = max(-0.98, min(0.98, _synth_sample(kind, i / SAMPLE_RATE, duration_sec, i)))
        pcm.extend(struct.pack("<h", int(32767.0 * val)))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm)


def ensure_sfx_pack(sfx_dir: Path = Path("assets/sfx")) -> dict[str, Path]:
    """Eksik geçiş SFX WAV dosyalarını sentezler ve kimlik -> dosya yolu haritası döner."""
    result: dict[str, Path] = {}
    for sfx_id, _, dur in SFX_SPECS:
        out = sfx_dir / f"{sfx_id}.wav"
        if not out.is_file() or out.stat().st_size < 128:
            _write_wav(out, sfx_id, dur)
        result[sfx_id] = out
    return result
