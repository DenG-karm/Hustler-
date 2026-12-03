from typing import List, Optional
from pydantic import Field
from pydantic.dataclasses import dataclass

from services.core.hustler.contracts.base import StrictContractMixin
from services.core.hustler.infrastructure.timestamp_normalizer import WordTiming

PLAY_RES_X = 1080
PLAY_RES_Y = 1920

# shortcut: font adları Windows sistem fontlarına dayanır, diğer platformlarda fontconfig yedek font seçer; font gömme gerekirse yükseltilir.
STUDIO_FONTS: dict[str, str] = {
    "impact": "Impact",
    "sans": "Arial",
    "serif": "Georgia",
    "mono": "Consolas",
    "pop": "Arial Black",
}
STUDIO_SIZES: dict[str, int] = {"sm": 60, "md": 76, "lg": 92, "xl": 112}


def tr_upper(text: str) -> str:
    """Türkçe kurallarına göre (i->İ, ı->I) büyük harfe çevirir."""
    return text.replace("i", "İ").replace("ı", "I").upper()


def hex_to_ass_color(color: str) -> str:
    """'#RRGGBB' değerini ASS '&H00BBGGRR&' biçimine çevirir."""
    h = color.lstrip("#")
    if len(h) != 6 or any(c not in "0123456789abcdefABCDEF" for c in h):
        raise ValueError(f"Geçersiz renk: {color}")
    return f"&H00{h[4:6]}{h[2:4]}{h[0:2]}&".upper()


def _bg_alpha_to_ass_hex(bg_alpha: int) -> str:
    """Yüzde opaklığı (0..100) ASS ters alfa hex baytına çevirir (100=00 opak, 0=FF saydam)."""
    clamped = max(0, min(100, int(bg_alpha)))
    inv = round(255 * (100 - clamped) / 100)
    return f"&H{inv:02X}000000&"


@dataclass
class SubtitleStyle(StrictContractMixin):
    """
    ASS (Advanced SubStation Alpha) Altyazı Stil Kısıtları.
    Renkler her zaman &HBBGGRR& (Blue-Green-Red) formatında olmalıdır.
    """
    font_name: str = Field(default="Arial", description="Kullanılacak Font (Sistemde veya projede yüklü olmalıdır).")
    font_size: int = Field(default=90, description="Font boyutu.")
    primary_color: str = Field(default="&H00FFFFFF&", description="Ana metin rengi (Varsayılan: Beyaz).")
    highlight_color: str = Field(default="&H0000FFFF&", description="Vurgu rengi (Varsayılan: Sarı).")
    alignment: int = Field(default=5, description="Ekranda hizalama (5 = Tam Merkez, 2 = Alt Merkez).")
    margin_v: int = Field(default=50, description="Dikey eksendeki kenar boşluğu.")
    outline_color: str = Field(default="&H00000000&", description="Kontur rengi (BorderStyle 3 iken kutu rengi).")
    back_color: str = Field(default="&H80000000&", description="Gölge/arka plan rengi.")
    bold: bool = Field(default=True, description="Kalın yazı.")
    border_style: int = Field(default=1, description="1 = kontur, 3 = opak kutu.")
    outline: int = Field(default=2, description="Kontur kalınlığı (kutu modunda iç boşluk).")
    pos_y: Optional[int] = Field(default=None, description="Verilirse metin merkezi PlayRes üzerinde bu y koordinatına sabitlenir.")
    words_per_cue: int = Field(default=1, description="1=Hormozi tek kelime, 2-3=öbek, 0=cümle.")
    active_color: str = Field(default="", description="Aktif kelime rengi (#RRGGBB veya ASS hex).")
    uppercase: bool = Field(default=False, description="Metni büyük harfe çevir.")
    outline_px: int = Field(default=6, description="Kenar kontur kalınlığı (px).")
    bg_alpha: int = Field(default=80, description="Kutu arka plan opaklığı (%0..100).")

    @classmethod
    def from_studio(
        cls,
        font: str,
        size: str,
        color: str,
        y_pct: int,
        bg_mode: str,
        words_per_cue: int = 1,
        active_color: str = "",
        uppercase: bool = False,
        outline_px: int = 6,
        bg_alpha: int = 80,
    ) -> "SubtitleStyle":
        """Stüdyo SubtitleStyleConfig değerlerini pro ASS stiline eşler."""
        ass_color = hex_to_ass_color(color)
        hi_color = hex_to_ass_color(active_color) if active_color.strip().startswith("#") and len(active_color.strip()) == 7 else ass_color
        box = bg_mode == "box"
        box_hex = _bg_alpha_to_ass_hex(bg_alpha)
        eff_outline = max(0, int(outline_px))
        return cls(
            font_name=STUDIO_FONTS[font],
            font_size=STUDIO_SIZES[size],
            primary_color=ass_color,
            highlight_color=hi_color,
            alignment=5,
            outline_color=box_hex if box else "&H00000000&",
            back_color=box_hex if box else "&H80000000&",
            border_style=3 if box else 1,
            outline=(14 if box and eff_outline == 6 else max(8, eff_outline + 6)) if box else eff_outline,
            pos_y=round(PLAY_RES_Y * y_pct / 100),
            words_per_cue=words_per_cue,
            active_color=hi_color,
            uppercase=uppercase,
            outline_px=eff_outline,
            bg_alpha=bg_alpha,
        )


def word_timings_from_slots(
    slots: list[dict[str, object]], default_duration_sec: float = 15.0
) -> list[WordTiming]:
    """Sahne (slot) altyazı metinlerindeki kelimeleri kendi zaman pencerelerine dağıtır."""
    timings: list[WordTiming] = []
    for slot in slots:
        sub_text = str(slot.get("subtitle") or "").strip()
        if not sub_text:
            continue
        words = [w for w in sub_text.split() if w]
        if not words:
            continue
        s_ms = max(0, int(round(float(str(slot.get("start_sec", 0.0))) * 1000)))
        e_ms = max(s_ms + 250, int(round(float(str(slot.get("end_sec", default_duration_sec))) * 1000)))
        step = max(80, (e_ms - s_ms) // len(words))
        for i, word in enumerate(words):
            ws = min(e_ms - 60, s_ms + i * step)
            we = e_ms if i == len(words) - 1 else max(ws + 60, min(e_ms, s_ms + (i + 1) * step))
            timings.append(WordTiming(word=word, start_ms=ws, end_ms=we))
    return timings


def _group_words_for_cues(words: List[WordTiming], words_per_cue: int) -> list[list[WordTiming]]:
    if words_per_cue == 1:
        return [[w] for w in words]
    limit = max(2, min(4, words_per_cue)) if words_per_cue > 1 else 6
    groups: list[list[WordTiming]] = []
    cur: list[WordTiming] = []
    for w in words:
        if cur and (w.start_ms - cur[-1].end_ms) >= 220:
            groups.append(cur)
            cur = []
        cur.append(w)
        if w.word.endswith((".", "!", "?")) or len(cur) >= limit:
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    return groups


def cues_from_word_timings(words: List[WordTiming], words_per_cue: int = 2) -> list[dict[str, object]]:
    """WordTiming listesini milisaniye uyumlu kelime zamanlı cue sözlüklerine dönüştürür."""
    if not words:
        return []
    return [
        {
            "index": idx + 1,
            "start_sec": round(grp[0].start_ms / 1000.0, 3),
            "end_sec": round(grp[-1].end_ms / 1000.0, 3),
            "text": " ".join(w.word for w in grp),
            "words": [{"w": w.word, "s": round(w.start_ms / 1000.0, 3), "e": round(w.end_ms / 1000.0, 3)} for w in grp],
        }
        for idx, grp in enumerate(_group_words_for_cues(words, words_per_cue))
        if grp
    ]


class AssDocument:
    """
    K-503: AssDocument Jeneratörü
    Kelime zamanlamalarını (WordTiming) alır ve FFmpeg ass filtresine hazır .ass çıktısı üretir.
    """

    @staticmethod
    def ms_to_ass_time(ms: int) -> str:
        """Milisaniye değerini ASS zaman formatına (H:MM:SS.cs) çevirir."""
        if ms < 0:
            raise ValueError(f"Negatif zaman damgası geçersiz: {ms} ms")
        total_seconds = ms / 1000.0
        hours = int(total_seconds // 3600)
        minutes = int((total_seconds % 3600) // 60)
        seconds = int(total_seconds % 60)
        centiseconds = int(round((total_seconds - int(total_seconds)) * 100))
        if centiseconds >= 100:
            centiseconds = 0
            seconds += 1
            if seconds >= 60:
                seconds = 0
                minutes += 1
                if minutes >= 60:
                    minutes = 0
                    hours += 1
        return f"{hours}:{minutes:02d}:{seconds:02d}.{centiseconds:02d}"

    @classmethod
    def _render_single_events(cls, words: List[WordTiming], style: SubtitleStyle, pos_tag: str) -> list[str]:
        events: list[str] = []
        hi = style.active_color or style.highlight_color
        for w in words:
            text = tr_upper(w.word) if style.uppercase else w.word
            text_with_fx = f"{{{pos_tag}\\c{hi}}}{text}"
            events.append(f"Dialogue: 0,{cls.ms_to_ass_time(w.start_ms)},{cls.ms_to_ass_time(w.end_ms)},Default,,0,0,0,,{text_with_fx}")
        return events

    @classmethod
    def _render_grouped_events(cls, words: List[WordTiming], style: SubtitleStyle, pos_tag: str) -> list[str]:
        events: list[str] = []
        hi = style.active_color or style.highlight_color
        for grp in _group_words_for_cues(words, style.words_per_cue):
            for active_idx, active_word in enumerate(grp):
                end_ms = grp[active_idx + 1].start_ms if active_idx + 1 < len(grp) else active_word.end_ms
                end_ms = max(active_word.start_ms + 40, end_ms)
                parts: list[str] = []
                for idx, item in enumerate(grp):
                    txt = tr_upper(item.word) if style.uppercase else item.word
                    col = hi if idx == active_idx else style.primary_color
                    prefix = pos_tag if idx == 0 else ""
                    parts.append(f"{{{prefix}\\c{col}}}{txt}")
                events.append(
                    f"Dialogue: 0,{cls.ms_to_ass_time(active_word.start_ms)},{cls.ms_to_ass_time(end_ms)},Default,,0,0,0,,{' '.join(parts)}"
                )
        return events

    @classmethod
    def generate(cls, words: List[WordTiming], style: SubtitleStyle) -> str:
        """Gerekli başlıkları ve tekli/öbek/karaoke diyaloglarını içeren .ass metnini üretir."""
        header = (
            "[Script Info]\n"
            "ScriptType: v4.00+\n"
            f"PlayResX: {PLAY_RES_X}\n"
            f"PlayResY: {PLAY_RES_Y}\n"
            "WrapStyle: 1\n\n"
            "[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            f"Style: Default,{style.font_name},{style.font_size},{style.primary_color},&H000000FF&,{style.outline_color},{style.back_color},{-1 if style.bold else 0},0,0,0,100,100,0,0,{style.border_style},{style.outline},0,{style.alignment},10,10,{style.margin_v},1\n\n"
            "[Events]\n"
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        )
        pos_tag = f"\\an5\\pos({PLAY_RES_X // 2},{style.pos_y})" if style.pos_y is not None else ""
        events = (
            cls._render_single_events(words, style, pos_tag)
            if style.words_per_cue == 1
            else cls._render_grouped_events(words, style, pos_tag)
        )
        return header + "\n".join(events) + "\n"
