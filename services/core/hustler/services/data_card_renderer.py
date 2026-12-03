"""FFmpeg lavfi ile %100 niş-bağımsız 1080x1920 9:16 veri / karşılaştırma kartı üreticisi."""

from __future__ import annotations

from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import textwrap
import time

from services.core.hustler.infrastructure.win_proc import win_popen_kwargs

_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_FONT_CANDIDATES: tuple[str, ...] = (
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
)
_METRIC_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"%\s*\d+(?:[.,]\d+)?|\d+(?:[.,]\d+)?\s*%"),
    re.compile(r"\b\d+(?:[.,]\d+)?\s*[xX×]\b|\b\d+\s*/\s*\d+\b"),
    re.compile(
        r"(?:\$|€|₺)\s*\d+(?:[.,]\d+)?[KMBkmb]?|\b\d+(?:[.,]\d+)?\s*(?:mK|ms|sn|dk|sa|km|kg|mg|gb|mb|tb|tl|usd|eur|kcal|hz|fps|wpm|[kmb])\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b[A-Za-zÇĞIİÖŞÜçğıöşü0-9]{2,14}\s+(?:vs\.?|karşı)\s+[A-Za-zÇĞIİÖŞÜçğıöşü0-9]{2,14}\b", re.IGNORECASE),
    re.compile(r"\b\d{2,}(?:[.,]\d+)?\b"),
)


def _find_metric_token(text: str) -> str | None:
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if not clean:
        return None
    for pat in _METRIC_PATTERNS:
        m = pat.search(clean)
        if m:
            tok = re.sub(r"\s+", " ", m.group(0)).strip(" ,.;:!?")
            if tok:
                return tok[:22]
    return None


def _pick_matching_fact(subtitle: str, facts: list[str]) -> tuple[str, str] | None:
    sub_words = {w.lower() for w in re.findall(r"[a-zA-ZçğıöşüÇĞIİÖŞÜ0-9]{4,}", subtitle)}
    best_fact = ""
    best_tok = ""
    best_overlap = -1
    for fact in facts:
        tok = _find_metric_token(fact)
        if not tok:
            continue
        f_words = {w.lower() for w in re.findall(r"[a-zA-ZçğıöşüÇĞIİÖŞÜ0-9]{4,}", fact)}
        overlap = len(sub_words & f_words)
        if overlap > best_overlap:
            best_overlap, best_fact, best_tok = overlap, fact.strip(), tok
    if best_tok and (best_overlap > 0 or not subtitle.strip()):
        return best_tok, best_fact
    return None


def extract_metric_callout(subtitle: str, facts: list[str] | None = None) -> tuple[str, str, str] | None:
    """Metindeki veya eşleşen araştırma bulgusundaki gerçek sayısal vurguyu ayıklar."""
    clean_sub = re.sub(r"\s+", " ", (subtitle or "").strip())
    tok = _find_metric_token(clean_sub)
    if tok:
        headline = clean_sub[:76]
        subline = ""
        for fact in facts or []:
            ftok = _find_metric_token(fact)
            if ftok and fact.strip() != clean_sub:
                subline = fact.strip()[:88]
                break
        return tok, headline, subline
    if facts:
        matched = _pick_matching_fact(clean_sub, facts)
        if matched:
            mtok, mfact = matched
            return mtok, (clean_sub or mfact)[:76], mfact[:88]
    return None


def _wrap_text(text: str, width: int, max_lines: int) -> str:
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if not clean:
        return ""
    lines = textwrap.wrap(clean, width=width, break_long_words=True)
    return "\n".join(lines[:max_lines])


def _resolve_fontfile() -> str:
    for cand in _FONT_CANDIDATES:
        if Path(cand).is_file():
            return cand
    return ""


def _ff_escape_path(path: Path | str) -> str:
    return str(path).replace("\\", "/").replace(":", "\\:")


def _build_card_filter(
    metric_file: Path, head_file: Path, sub_file: Path | None, fontfile: str
) -> str:
    font_opt = f"fontfile='{_ff_escape_path(fontfile)}':" if fontfile else ""
    layers = [
        "drawbox=x=72:y=320:w=936:h=1240:color=0x112240@0.96:t=fill",
        "drawbox=x=72:y=320:w=936:h=1240:color=0x38BDF8@0.55:t=4",
        "drawbox=x=120:y=320:w=240:h=14:color=0x38BDF8@1.0:t=fill",
        "drawbox=x=160:y=785:w=760:h=6:color=0xF59E0B@0.85:t=fill",
        (
            f"drawtext={font_opt}textfile='{_ff_escape_path(metric_file)}':expansion=none:"
            "fontcolor=0x38BDF8:fontsize=156:x=(w-text_w)/2:y=495"
        ),
        (
            f"drawtext={font_opt}textfile='{_ff_escape_path(head_file)}':expansion=none:"
            "fontcolor=0xF8FAFC:fontsize=54:line_spacing=18:x=(w-text_w)/2:y=870"
        ),
    ]
    if sub_file is not None:
        layers.append(
            f"drawtext={font_opt}textfile='{_ff_escape_path(sub_file)}':expansion=none:"
            "fontcolor=0x94A3B8:fontsize=38:line_spacing=14:x=(w-text_w)/2:y=1185"
        )
    return ",".join(layers)


def _prepare_card_dest(channel_id: str, prefix_slot: str) -> tuple[str, Path]:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("FFmpeg ikilisi bulunamadı; veri kartı üretilemedi.")
    safe_ch = re.sub(r"[^a-zA-Z0-9_-]", "_", channel_id) or "default"
    safe_slot = re.sub(r"[^a-zA-Z0-9_-]", "_", prefix_slot) or "slot"
    out_dir = Path("assets/channels") / safe_ch / "cards"
    out_dir.mkdir(parents=True, exist_ok=True)
    return ffmpeg_bin, out_dir / f"{safe_slot}_{int(time.time() * 1000)}.png"


def _run_ffmpeg_png(ffmpeg_bin: str, bg_hex: str, vf: str, dest: Path) -> str:
    cmd = [ffmpeg_bin, "-y", "-f", "lavfi", "-i", f"color=c={bg_hex}:s=1080x1920:d=1", "-vf", vf, "-frames:v", "1", str(dest)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=25, **win_popen_kwargs())
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg kart hatası: {(proc.stderr or '')[-200:]}")
    raw = dest.read_bytes() if dest.is_file() else b""
    if len(raw) < 100 or not raw.startswith(_PNG_MAGIC):
        raise RuntimeError("Üretilen PNG geçerli bir PNG başlığı taşımıyordu.")
    return dest.as_posix()


def render_data_card_png(
    channel_id: str, slot_id: str, metric: str, headline: str, subline: str = ""
) -> str:
    """FFmpeg lavfi ile 1080x1920 koyu stüdyo veri kartı PNG'si üretir ve magic-byte doğrular."""
    ffmpeg_bin, dest = _prepare_card_dest(channel_id, slot_id)
    fontfile = _resolve_fontfile()
    with tempfile.TemporaryDirectory(prefix="hustler_card_") as tmp_dir:
        tdir = Path(tmp_dir)
        m_file, h_file, s_file = tdir / "metric.txt", tdir / "headline.txt", tdir / "subline.txt"
        m_file.write_text((metric or "")[:24], encoding="utf-8")
        h_file.write_text(_wrap_text(headline or metric, 24, 3), encoding="utf-8")
        has_sub = bool(subline.strip())
        if has_sub:
            s_file.write_text(_wrap_text(subline, 32, 3), encoding="utf-8")
        vf = _build_card_filter(m_file, h_file, s_file if has_sub else None, fontfile)
        return _run_ffmpeg_png(ffmpeg_bin, "0x0A192F", vf, dest)


_SCENE_PALETTES: dict[str, tuple[str, str, str, str]] = {
    "hook": ("0x0A1024", "0x121B3A", "0xEF4444", "KANCA"),
    "tension": ("0x160C2E", "0x24154A", "0xF59E0B", "GERİLİM"),
    "twist": ("0x1A0F30", "0x28174E", "0xF59E0B", "KIRILMA"),
    "proof": ("0x0A192F", "0x112240", "0x38BDF8", "KANIT"),
    "context": ("0x0A192F", "0x112545", "0x38BDF8", "BAĞLAM"),
    "payoff": ("0x062019", "0x0E342A", "0xFBBF24", "KAPANIŞ"),
    "payoff_loop": ("0x062019", "0x0E342A", "0xFBBF24", "DÖNGÜ"),
    "loop": ("0x062019", "0x0E342A", "0xFBBF24", "DÖNGÜ"),
}


def _is_redundant_subline(headline: str, subline: str) -> bool:
    head_c = re.sub(r"\s+", " ", (headline or "").strip().lower())
    sub_c = re.sub(r"\s+", " ", (subline or "").strip().lower())
    if not sub_c:
        return True
    if len(head_c) >= 6 and head_c[:20] in sub_c:
        return True
    h_words = {w for w in re.findall(r"[a-zA-ZçğıöşüÇĞIİÖŞÜ0-9]{3,}", head_c)}
    s_words = {w for w in re.findall(r"[a-zA-ZçğıöşüÇĞIİÖŞÜ0-9]{3,}", sub_c)}
    return bool(s_words) and (s_words <= h_words or len(s_words & h_words) / len(s_words) >= 0.7)


def _build_scene_card_filter(
    badge_file: Path, head_files: list[Path], sub_files: list[Path], fontfile: str, card_hex: str, accent_hex: str
) -> str:
    font_opt = f"fontfile='{_ff_escape_path(fontfile)}':" if fontfile else ""
    layers = [
        f"drawbox=x=72:y=290:w=936:h=1300:color={card_hex}@0.96:t=fill",
        f"drawbox=x=72:y=290:w=936:h=1300:color={accent_hex}@0.60:t=4",
        f"drawbox=x=120:y=290:w=280:h=14:color={accent_hex}@1.0:t=fill",
        f"drawbox=x=160:y=980:w=760:h=5:color={accent_hex}@0.75:t=fill",
        f"drawtext={font_opt}textfile='{_ff_escape_path(badge_file)}':expansion=none:fontcolor={accent_hex}:fontsize=38:x=(w-text_w)/2:y=400",
    ]
    for i, hf in enumerate(head_files[:3]):
        layers.append(f"drawtext={font_opt}textfile='{_ff_escape_path(hf)}':expansion=none:fontcolor=0xF8FAFC:fontsize=58:x=(w-text_w)/2:y={600 + i * 86}")
    for i, sf in enumerate(sub_files[:2]):
        layers.append(f"drawtext={font_opt}textfile='{_ff_escape_path(sf)}':expansion=none:fontcolor=0xCBD5E1:fontsize=36:x=(w-text_w)/2:y={1045 + i * 54}")
    return ",".join(layers)


def render_scene_card_png(
    channel_id: str, slot_id: str, beat_role: str, headline: str, subline: str = "", scene_num: int = 1
) -> str:
    """Sayısal metrik gerekmeksizin sahne rolüne göre 1080x1920 sinematik tipografik kart üretir."""
    ffmpeg_bin, dest = _prepare_card_dest(channel_id, f"sc_{slot_id}_{scene_num}")
    bg_hex, card_hex, accent_hex, badge_tr = _SCENE_PALETTES.get(beat_role.strip().lower(), _SCENE_PALETTES["context"])
    fontfile = _resolve_fontfile()
    head_lines = [ln for ln in _wrap_text(headline or f"Sahne {scene_num}", 20, 3).splitlines() if ln.strip()] or [f"Sahne {scene_num}"]
    sub_lines = [] if _is_redundant_subline(headline, subline) else [ln for ln in _wrap_text(subline, 30, 2).splitlines() if ln.strip()]
    with tempfile.TemporaryDirectory(prefix="hustler_scard_") as tmp_dir:
        tdir = Path(tmp_dir)
        b_file = tdir / "badge.txt"
        b_file.write_text(f"SAHNE {scene_num:02d} • {badge_tr}", encoding="utf-8")
        head_files: list[Path] = []
        for i, ln in enumerate(head_lines[:3]):
            p = tdir / f"head_{i}.txt"
            p.write_text(ln, encoding="utf-8")
            head_files.append(p)
        sub_files: list[Path] = []
        for i, ln in enumerate(sub_lines[:2]):
            p = tdir / f"sub_{i}.txt"
            p.write_text(ln, encoding="utf-8")
            sub_files.append(p)
        vf = _build_scene_card_filter(b_file, head_files, sub_files, fontfile, card_hex, accent_hex)
        return _run_ffmpeg_png(ffmpeg_bin, bg_hex, vf, dest)
