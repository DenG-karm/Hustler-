from typing import List, Optional
from pydantic import BaseModel, Field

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


def hex_to_ass_color(color: str) -> str:
    """'#RRGGBB' değerini ASS '&H00BBGGRR&' biçimine çevirir."""
    h = color.lstrip("#")
    if len(h) != 6 or any(c not in "0123456789abcdefABCDEF" for c in h):
        raise ValueError(f"Geçersiz renk: {color}")
    return f"&H00{h[4:6]}{h[2:4]}{h[0:2]}&".upper()


class SubtitleStyle(BaseModel):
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

    @classmethod
    def from_studio(cls, font: str, size: str, color: str, y_pct: int, bg_mode: str) -> "SubtitleStyle":
        """Stüdyo SubtitleStyleConfig (font/size/color/yPct/bgMode) değerlerini ASS stiline eşler."""
        ass_color = hex_to_ass_color(color)
        box = bg_mode == "box"
        return cls(
            font_name=STUDIO_FONTS[font],
            font_size=STUDIO_SIZES[size],
            primary_color=ass_color,
            highlight_color=ass_color,
            alignment=5,
            outline_color="&H99000000&" if box else "&H00000000&",
            back_color="&H99000000&" if box else "&H80000000&",
            border_style=3 if box else 1,
            outline=14 if box else 6,
            pos_y=round(PLAY_RES_Y * y_pct / 100),
        )

class AssDocument:
    """
    K-503: AssDocument Jeneratörü
    Milisaniye cinsindeki kelime zamanlamalarını (WordTiming) alır ve 
    FFMPEG'in yakarak (burn-in) videoya basacağı formatlı .ass dosyası içeriğini üretir.
    """
    
    @staticmethod
    def ms_to_ass_time(ms: int) -> str:
        """
        Milisaniye değerini ASS zaman formatına (H:MM:SS.cs) çevirir.
        cs = centisecond (saniyenin yüzde biri, 2 hane).
        Örnek: 1900 ms -> 0:00:01.90
        """
        if ms < 0:
            raise ValueError(f"Negatif zaman damgası geçersiz: {ms} ms")
        total_seconds = ms / 1000.0
        hours = int(total_seconds // 3600)
        minutes = int((total_seconds % 3600) // 60)
        seconds = int(total_seconds % 60)
        centiseconds = int(round((total_seconds - int(total_seconds)) * 100))
        
        # Yuvarlama taşmalarını (100 cs = 1 saniye) düzelt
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
    def generate(cls, words: List[WordTiming], style: SubtitleStyle) -> str:
        """
        Gerekli başlıkları ve zamanlanmış kelimeleri içeren nihai .ass metnini üretir.
        """
        # --- ASS DOSYA BAŞLIKLARI (HEADER) ---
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
        
        # --- ZAMANLANMIŞ DİYALOGLAR (EVENTS) ---
        pos_tag = f"\\an5\\pos({PLAY_RES_X // 2},{style.pos_y})" if style.pos_y is not None else ""
        events = []
        for w in words:
            start_str = cls.ms_to_ass_time(w.start_ms)
            end_str = cls.ms_to_ass_time(w.end_ms)
            
            # Kelime Vurgusu: ASS renk değiştirme etiketi {\c&H...&}
            # Shorts stiline uygun olarak ekranda kelime kelime vurgulama yapıyoruz
            text_with_fx = f"{{{pos_tag}\\c{style.highlight_color}}}{w.word}"
            
            dialogue_line = f"Dialogue: 0,{start_str},{end_str},Default,,0,0,0,,{text_with_fx}"
            events.append(dialogue_line)
            
        return header + "\n".join(events) + "\n"
