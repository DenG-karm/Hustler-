"""Yanık altyazı bandı piksel dedektörü ve FFmpeg delogo/blur/box filtre üreticisi."""

from __future__ import annotations

import shutil
import subprocess

from services.core.hustler.infrastructure.win_proc import win_popen_kwargs

_W = 180
_H = 320
_CAPTION_COLORS: tuple[str, ...] = ("#FFE600", "#FFFFFF", "#FF7A00", "#FF2A55", "#00F0FF", "#00FF66", "#C084FC")
_OUTLINE_OFFSETS: tuple[tuple[int, int], ...] = (
    (-1, 0), (1, 0), (0, -1), (0, 1),
    (-2, 0), (2, 0), (0, -2), (0, 2),
)


def _decode_frame_rgb24(frame_bytes: bytes, w: int = _W, h: int = _H) -> bytes:
    if not frame_bytes or not shutil.which("ffmpeg"):
        return b""
    try:
        proc = subprocess.run(
            [
                "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
                "-i", "pipe:0", "-vf", f"scale={w}:{h}", "-frames:v", "1",
                "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1",
            ],
            input=frame_bytes,
            capture_output=True,
            timeout=5,
            check=False,
            **win_popen_kwargs(),
        )
        expected = w * h * 3
        return proc.stdout[:expected] if proc.returncode == 0 and len(proc.stdout) >= expected else b""
    except Exception:
        return b""


def _classify_bright_pixel(r: int, g: int, b: int) -> str:
    if r >= 185 and g >= 165 and b <= 135:
        return "#FFE600"
    if r >= 200 and 95 <= g < 165 and b <= 90:
        return "#FF7A00"
    if r >= 195 and g <= 105 and b <= 135:
        return "#FF2A55"
    if g >= 180 and b >= 180 and r <= 120:
        return "#00F0FF"
    if g >= 185 and r <= 130 and b <= 130:
        return "#00FF66"
    if r >= 150 and b >= 195 and g <= 165:
        return "#C084FC"
    return "#FFFFFF" if (r >= 220 and g >= 220 and b >= 220) else ""


def _has_dark_outline(raw: bytes, w: int, h: int, x: int, y: int) -> bool:
    for dx, dy in _OUTLINE_OFFSETS:
        nx, ny = x + dx, y + dy
        if 0 <= nx < w and 0 <= ny < h:
            idx = (ny * w + nx) * 3
            if raw[idx] < 38 and raw[idx + 1] < 38 and raw[idx + 2] < 38:
                return True
    return False


def _scan_frame_rows(raw: bytes, w: int = _W, h: int = _H) -> tuple[list[int], list[int], list[int], dict[str, int]]:
    row_hits = [0] * h
    row_min_x = [w] * h
    row_max_x = [0] * h
    colors: dict[str, int] = {c: 0 for c in _CAPTION_COLORS}
    y_start, y_end = int(h * 0.18), int(h * 0.88)
    for y in range(y_start, y_end):
        row_base = y * w * 3
        for x in range(4, w - 4, 2):
            idx = row_base + x * 3
            col = _classify_bright_pixel(raw[idx], raw[idx + 1], raw[idx + 2])
            if col and _has_dark_outline(raw, w, h, x, y):
                row_hits[y] += 1
                colors[col] += 1
                if x < row_min_x[y]:
                    row_min_x[y] = x
                if x > row_max_x[y]:
                    row_max_x[y] = x
    return row_hits, row_min_x, row_max_x, colors


def _find_peak_band(row_hits: list[int], h: int) -> tuple[int, int, int]:
    peak_y = max(range(h), key=lambda y: row_hits[y])
    peak_val = row_hits[peak_y]
    if peak_val <= 0:
        return int(h * 0.72), int(h * 0.84), 0
    thresh = max(1, int(peak_val * 0.25))
    top_y, bot_y = peak_y, peak_y
    while top_y > int(h * 0.15) and row_hits[top_y - 1] >= thresh:
        top_y -= 1
    while bot_y < int(h * 0.90) and row_hits[bot_y + 1] >= thresh:
        bot_y += 1
    return top_y, bot_y, sum(row_hits[top_y : bot_y + 1])


def _estimate_box_mode(decoded: list[bytes], w: int, top_y: int, bot_y: int, min_x: int, max_x: int) -> str:
    dark, bg_total = 0, 0
    for raw in decoded:
        for y in range(max(0, top_y), min(_H, bot_y + 1), 2):
            row_base = y * w * 3
            for x in range(max(0, min_x), min(w, max_x + 1), 3):
                idx = row_base + x * 3
                r, g, b = raw[idx], raw[idx + 1], raw[idx + 2]
                if not _classify_bright_pixel(r, g, b):
                    bg_total += 1
                    if r < 48 and g < 48 and b < 48:
                        dark += 1
    return "box" if bg_total > 0 and (dark / bg_total) >= 0.58 else "outline"


def _estimate_typography(top_y: int, bot_y: int, min_x: int, max_x: int, total_hits: int, frame_count: int) -> tuple[str, str, int]:
    band_h = max(1, bot_y - top_y + 1)
    size = "xl" if band_h >= 34 else ("lg" if band_h >= 22 else ("md" if band_h >= 13 else "sm"))
    density = total_hits / max(1.0, band_h * max(8.0, (max_x - min_x) / 2.0) * max(1, frame_count))
    font = "impact" if (density >= 0.24 or band_h >= 24) else ("pop" if density >= 0.14 else "sans")
    outline_px = max(4, min(10, round(4 + band_h * 0.18)))
    return size, font, outline_px


def detect_burned_caption_band(frames: list[bytes]) -> dict[str, object]:
    """Karelerde yanık/gömülü altyazının dikey/yatay bandını, rengini, boyutunu ve kutu modunu tespit eder."""
    default_out: dict[str, object] = {
        "has_burned_captions": False, "detected_caption_y_pct": 78,
        "mask_x_pct": 10, "mask_w_pct": 80, "mask_y_pct": 78, "mask_height_pct": 14,
        "caption_color": "#FFFFFF", "caption_box_mode": "outline",
        "caption_size": "lg", "caption_font": "impact", "caption_outline_px": 6,
    }
    decoded = [d for raw in frames[:4] for d in [_decode_frame_rgb24(raw)] if d]
    if not decoded:
        return default_out
    agg_hits = [0] * _H
    min_x, max_x = _W, 0
    colors: dict[str, int] = {c: 0 for c in _CAPTION_COLORS}
    for raw in decoded:
        rh, rmin, rmax, col = _scan_frame_rows(raw)
        for y in range(_H):
            agg_hits[y] += rh[y]
        for k, v in col.items():
            colors[k] += v
    top_y, bot_y, total_hits = _find_peak_band(agg_hits, _H)
    if total_hits < 6:
        return default_out
    for raw in decoded:
        rh, rmin, rmax, _ = _scan_frame_rows(raw)
        for y in range(top_y, bot_y + 1):
            if rh[y] > 0:
                min_x, max_x = min(min_x, rmin[y]), max(max_x, rmax[y])
    if min_x >= max_x:
        min_x, max_x = 18, 162
    y_pct = max(18, min(88, round(((top_y + bot_y) / 2.0) / _H * 100)))
    h_pct = max(12, min(28, round(((bot_y - top_y + 1) / _H) * 100) + 6))
    x_pct = max(8, min(25, round(min_x / _W * 100) - 4))
    w_pct = max(40, min(96 - x_pct, round(max_x / _W * 100) + 4 - x_pct))
    dom_col = max(colors, key=lambda c: colors[c]) if max(colors.values()) > 0 else "#FFFFFF"
    box_mode = _estimate_box_mode(decoded, _W, top_y, bot_y, min_x, max_x)
    cap_size, cap_font, cap_outline = _estimate_typography(top_y, bot_y, min_x, max_x, total_hits, len(decoded))
    return {
        "has_burned_captions": True, "detected_caption_y_pct": y_pct,
        "mask_x_pct": x_pct, "mask_w_pct": w_pct, "mask_y_pct": y_pct, "mask_height_pct": h_pct,
        "caption_color": dom_col, "caption_box_mode": box_mode,
        "caption_size": cap_size, "caption_font": cap_font, "caption_outline_px": cap_outline,
    }


def _compute_cleanup_box(
    x_pct: int, y_pct: int, w_pct: int, h_pct: int, width: int, height: int
) -> tuple[int, int, int, int]:
    cx_pct = max(0, min(45, int(x_pct)))
    cw_pct = max(20, min(100 - cx_pct, int(w_pct)))
    cy_pct = max(10, min(95, int(y_pct)))
    ch_pct = max(5, min(35, int(h_pct)))
    px_w = max(16, min(width - 4, round(width * cw_pct / 100.0)))
    px_h = max(16, min(height - 4, round(height * ch_pct / 100.0)))
    px_x = max(2, min(width - px_w - 2, round(width * cx_pct / 100.0)))
    px_y = max(2, min(height - px_h - 2, round((height * cy_pct / 100.0) - (px_h / 2.0))))
    return px_x, px_y, px_w, px_h


def build_caption_cleanup_filter(
    mask_enabled: bool, mask_mode: str, x_pct: int, y_pct: int, w_pct: int, h_pct: int, width: int, height: int
) -> str:
    """Seçilen moda göre güvenli sınırlar içinde FFmpeg delogo/blur/drawbox filtresi üretir."""
    mode = (mask_mode or "delogo").strip().lower()
    if not mask_enabled or mode == "none":
        return ""
    px_x, px_y, px_w, px_h = _compute_cleanup_box(x_pct, y_pct, w_pct, h_pct, width, height)
    if mode == "box":
        return f"drawbox=x={px_x}:y={px_y}:w={px_w}:h={px_h}:color=black@0.86:t=fill,"
    if mode == "blur":
        rad = min(10, max(1, min(px_w, px_h) // 4))
        return f"split=2[cb0][cb1];[cb1]crop={px_w}:{px_h}:{px_x}:{px_y},boxblur={rad}:2[cb2];[cb0][cb2]overlay={px_x}:{px_y},"
    return f"delogo=x={px_x}:y={px_y}:w={px_w}:h={px_h}:show=0,"


def build_caption_cleanup_steps(
    in_label: str, mask_enabled: bool, mask_mode: str, x_pct: int, y_pct: int, w_pct: int, h_pct: int, width: int, height: int
) -> tuple[list[str], str]:
    """GraphValidator uyumlu tek/çoklu satır temizleme adımları ve çıkış etiketi döndürür."""
    mode = (mask_mode or "delogo").strip().lower()
    if not mask_enabled or mode == "none":
        return [], in_label
    px_x, px_y, px_w, px_h = _compute_cleanup_box(x_pct, y_pct, w_pct, h_pct, width, height)
    if mode == "blur":
        rad = min(10, max(1, min(px_w, px_h) // 4))
        return [
            f"[{in_label}]split=2[cb0][cb1]",
            f"[cb1]crop={px_w}:{px_h}:{px_x}:{px_y},boxblur={rad}:2[cb2]",
            f"[cb0][cb2]overlay={px_x}:{px_y}[cb_out]",
        ], "cb_out"
    fx = build_caption_cleanup_filter(True, mode, x_pct, y_pct, w_pct, h_pct, width, height).rstrip(",")
    return [f"[{in_label}]{fx}[cb_out]"], "cb_out"
