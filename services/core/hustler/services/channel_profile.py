from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import re
from typing import Optional

import structlog

from services.core.hustler.infrastructure.llm_port import LLMPort
from services.core.hustler.services.channel_nle_presets import (
    PRESET_CATALOG as PRESET_CATALOG,
    PresetMeta as PresetMeta,
    _generate_preset_slots as _generate_preset_slots,
    build_channel_nle_presets as build_channel_nle_presets,
)
from services.core.hustler.storage.channels import Channel

logger = structlog.get_logger()

STOPWORDS: frozenset[str] = frozenset({
    "ve", "veya", "ile", "bir", "bu", "şu", "o", "de", "da", "ki", "için", "olan",
    "gibi", "kadar", "daha", "en", "çok", "az", "her", "tüm", "hep", "kendi",
    "the", "and", "or", "of", "in", "to", "a", "an", "is", "for", "on", "with",
})


@dataclass(frozen=True)
class ChannelProfile:
    niche_label: str
    niche_keywords: list[str]
    audience: str
    tone: str
    content_style: str
    visual_subject_en: str
    top_titles: list[str]
    avg_short_duration_sec: Optional[float]
    confidence: float
    source: str
    default_style_dna: Optional[dict[str, object]] = None

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> ChannelProfile:
        raw_titles = data.get("top_titles")
        top_titles: list[str] = [str(t) for t in raw_titles] if isinstance(raw_titles, list) else []
        raw_kws = data.get("niche_keywords")
        niche_keywords: list[str] = [str(k) for k in raw_kws] if isinstance(raw_kws, list) else []
        raw_dur = data.get("avg_short_duration_sec")
        dur_val: Optional[float] = float(str(raw_dur)) if raw_dur is not None else None
        raw_dna = data.get("default_style_dna")
        style_dna: Optional[dict[str, object]] = (
            {str(k): v for k, v in raw_dna.items()} if isinstance(raw_dna, dict) else None
        )
        return cls(
            niche_label=str(data.get("niche_label") or "Genel İçerik"),
            niche_keywords=niche_keywords,
            audience=str(data.get("audience") or "Geniş izleyici kitlesi"),
            tone=str(data.get("tone") or "dinamik ve merak uyandırıcı"),
            content_style=str(data.get("content_style") or "anlatı/gizem"),
            visual_subject_en=str(data.get("visual_subject_en") or "cinematic dramatic lighting vertical 9:16"),
            top_titles=top_titles,
            avg_short_duration_sec=dur_val,
            confidence=float(str(data.get("confidence", 0.5))),
            source=str(data.get("source") or "description"),
            default_style_dna=style_dna,
        )


@dataclass(frozen=True)
class NicheDefinition:
    niche_id: str
    label: str
    keywords: tuple[str, ...]
    content_style: str
    audience: str
    tone: str
    visual_subject_en: str
    fit_tags: tuple[str, ...]


NICHE_CATALOG: tuple[NicheDefinition, ...] = (
    NicheDefinition(
        niche_id="psikoloji",
        label="Psikoloji & İnsan Davranışı",
        keywords=(
            "zihin", "zihinsel", "beyin", "psikoloji", "psikolojik", "davranış",
            "manipülasyon", "manipüle", "narsist", "empati", "bilinçaltı", "beden dili",
            "algı", "hafıza", "travma", "duygu", "duygular", "karanlık psikoloji",
            "ikna", "profilleme", "bilinç", "kişilik", "psikolog",
        ),
        content_style="anlatı/gizem",
        audience="İnsan psikolojisi, zihinsel sınırlar ve gizli dinamikleri merak eden derinlemesine analiz arayan izleyiciler",
        tone="gizemli, derinlemesine sorgulayıcı ve merak uyandırıcı",
        visual_subject_en="psychological depth, introspective human portraits, intense dramatic lighting, metaphorical subconscious imagery",
        fit_tags=("psikoloji", "gizem", "anlatı", "insan", "felsefe"),
    ),
    NicheDefinition(
        niche_id="suc_gizem",
        label="Gizem & Kriminoloji",
        keywords=(
            "suç", "suçlu", "cinayet", "cinayetler", "dosya", "vaka", "gizem", "gizemli",
            "faili meçhul", "dedektif", "seri katil", "soruşturma", "delil", "adli",
            "komplo", "olay yeri", "katil", "mafya", "kartel", "kaçış", "adalet",
        ),
        content_style="anlatı/gizem",
        audience="Gerçek suç hikayeleri, gizemli vakalar ve zeka dolu soruşturmaları takip eden meraklı kitle",
        tone="gerilim dolu, sürükleyici ve dramatik",
        visual_subject_en="noir detective atmosphere, crime investigation board with red string pins, atmospheric low-key shadows, cold forensic mood",
        fit_tags=("suç", "gizem", "tarih", "anlatı", "soruşturma"),
    ),
    NicheDefinition(
        niche_id="tarih",
        label="Tarih & Medeniyetler",
        keywords=(
            "tarih", "tarihi", "savaş", "savaşlar", "imparatorluk", "padişah", "osmanlı",
            "roma", "komutan", "zafer", "antik", "medeniyet", "ihtilal", "hanedan",
            "arkeoloji", "göbeklitepe", "firavun", "fetih", "sefer", "devrim",
        ),
        content_style="anlatı/gizem",
        audience="Geçmişin dönüm noktalarını, kayıp medeniyetleri ve tarihi stratejileri inceleyenler",
        tone="epik, sürükleyici ve belgesel tarzı",
        visual_subject_en="epic historical documentary recreation, ancient relics, dramatic museum lighting, cinematic classical grandeur",
        fit_tags=("tarih", "gizem", "anlatı", "belgesel"),
    ),
    NicheDefinition(
        niche_id="bilim",
        label="Bilim & Evren",
        keywords=(
            "bilim", "uzay", "astrofizik", "kuantum", "evren", "galaksi", "karadelik",
            "kara delik", "gezegen", "gezegenler", "fizik", "kimya", "biyoloji", "atom",
            "kozmoloji", "nasa", "dna", "deney", "deneyler", "teori", "teleskop",
        ),
        content_style="veri/analiz",
        audience="Evrenin işleyişini, fizik kurallarını ve bilimsel sınırları keşfetmek isteyen meraklı zihinler",
        tone="merak uyandırıcı, aydınlatıcı ve analitik",
        visual_subject_en="cosmic astrophysics visualization, microscopic quantum particles, glowing volumetric nebula, hyperdetailed scientific realism",
        fit_tags=("bilim", "veri", "eğitim", "keşif"),
    ),
    NicheDefinition(
        niche_id="teknoloji_ai",
        label="Teknoloji & Yapay Zeka",
        keywords=(
            "teknoloji", "teknolojik", "yapay zeka", "ai", "yazılım", "kodlama",
            "donanım", "işlemci", "çip", "çipler", "robot", "robotik", "otomasyon",
            "siber", "yazılımcı", "algoritma", "nvidia", "apple", "bilgisayar", "internet",
        ),
        content_style="veri/analiz",
        audience="Geleceğin teknolojisini, yapay zeka araçlarını ve dijital dönüşümü yakından izleyen profesyoneller ve meraklılar",
        tone="yenilikçi, tempolu ve vizyoner",
        visual_subject_en="futuristic cyberpunk technology, glowing silicon microchips, holographic neural network nodes, clean modern aesthetics",
        fit_tags=("teknoloji", "eğitim", "veri", "hız"),
    ),
    NicheDefinition(
        niche_id="finans",
        label="Finans & Yatırım",
        keywords=(
            "finans", "finansal", "ekonomi", "ekonomik", "borsa", "borsada", "hisse",
            "hisseler", "kripto", "bitcoin", "btc", "yatırım", "yatırımcı", "yatırımlar",
            "portföy", "enflasyon", "faiz", "faizler", "temettü", "fon", "fonlar",
            "sermaye", "para", "paralar", "paranın", "paraya", "parayla", "zenginlik", "servet",
        ),
        content_style="veri/analiz",
        audience="Finansal özgürlük, borsa trendleri, makro ekonomi ve akılcı yatırım peşindeki bilinçli kitle",
        tone="net, otoriter ve sonuç odaklı",
        visual_subject_en="financial markets visualization, glowing stock market candlestick charts, luxury gold and deep navy lighting, high-end economic concept",
        fit_tags=("finans", "kıyaslama", "veri", "hız"),
    ),
    NicheDefinition(
        niche_id="saglik",
        label="Sağlık & Biyoloji",
        keywords=(
            "sağlık", "sağlıklı", "beslenme", "diyet", "vitamin", "vitaminler", "tıp",
            "doktor", "hormon", "hormonlar", "uyku", "bağışıklık", "hücre", "tedavi",
            "longevity", "ömür", "metabolizma", "detoks", "beyin sisi",
        ),
        content_style="eğitim",
        audience="Biyolojik yaşını optimize etmek, beslenme ve sağlığını bilimsel geliştirmek isteyen izleyiciler",
        tone="bilimsel temelli, güven verici ve rehber niteliğinde",
        visual_subject_en="clean medical and cellular visualization, glowing healthy organs, bright high-key studio lighting, modern wellness aesthetic",
        fit_tags=("sağlık", "kıyaslama", "eğitim", "yaşam"),
    ),
    NicheDefinition(
        niche_id="spor",
        label="Spor & Atletizm",
        keywords=(
            "spor", "sporcu", "futbol", "basketbol", "antrenman", "fitness", "kas",
            "kaslar", "maç", "şampiyon", "olimpiyat", "atlet", "vücut geliştirme",
            "koşu", "gol", "transfer", "lig", "egzersiz",
        ),
        content_style="kıyaslama",
        audience="Yüksek fiziksel performans, maç taktikleri ve antrenman disiplinini takip eden spor tutkunları",
        tone="yüksek enerjili, motive edici ve coşkulu",
        visual_subject_en="dynamic athletic movement, intense sweat and gym stadium lighting, dramatic slow-motion peak action shot",
        fit_tags=("spor", "hız", "motivasyon", "kıyaslama"),
    ),
    NicheDefinition(
        niche_id="oyun",
        label="Oyun & Kültür",
        keywords=(
            "oyun", "oyunlar", "gaming", "gamer", "gameplay", "gta", "minecraft",
            "steam", "playstation", "konsol", "rpg", "fps", "lore", "boss", "easter egg",
        ),
        content_style="anlatı/gizem",
        audience="Oyun evrenlerinin hikayelerini, mekaniklerini ve gizli detaylarını inceleyen oyuncular",
        tone="eğlenceli, tutkulu ve sürükleyici",
        visual_subject_en="cinematic AAA video game aesthetic, stylized neon gaming atmosphere, dramatic character render",
        fit_tags=("oyun", "gizem", "anlatı", "eğlence"),
    ),
    NicheDefinition(
        niche_id="egitim",
        label="Eğitim & Kişisel Gelişim",
        keywords=(
            "eğitim", "öğren", "öğrenme", "nasıl", "taktik", "taktikler", "metot",
            "hafıza tekniği", "dil öğrenme", "sınav", "ders", "rehber", "ipucu",
            "ipuçları", "kitap", "okuma", "hızlandır",
        ),
        content_style="eğitim",
        audience="Hızlı öğrenme, yeni beceri kazanma ve zihinsel verimliliğini artırmak isteyen öğrenciler ve profesyoneller",
        tone="yapıcı, öğretici ve ilham verici",
        visual_subject_en="minimalist modern educational workspace, elegant typography concepts, crisp bright studio lighting",
        fit_tags=("eğitim", "hız", "veri", "genel kültür"),
    ),
    NicheDefinition(
        niche_id="yasam_motivasyon",
        label="Yaşam Stratejisi & Motivasyon",
        keywords=(
            "motivasyon", "disiplin", "başarı", "alışkanlık", "alışkanlıklar",
            "üretkenlik", "rutin", "felsefe", "stoacılık", "irade", "hedef", "zihniyet",
            "odaklanma", "hayat dersi",
        ),
        content_style="anlatı/gizem",
        audience="Hayatında disiplin, zihinsel odaklanma ve yüksek verimlilik kurmak isteyen kararlı bireyler",
        tone="etkileyici, kararlı ve ilham verici",
        visual_subject_en="dramatic solitary thinker in monumental landscape, stoic cinematic framing, intense golden hour lighting",
        fit_tags=("motivasyon", "hız", "anlatı", "yaşam"),
    ),
)


def _tr_lower(text: str) -> str:
    return text.replace("İ", "i").replace("I", "ı").lower()


def _tokenize_text(text: str) -> set[str]:
    cleaned = _tr_lower(text)
    tokens = re.findall(r"[\wçğıöşü]+", cleaned)
    return {t for t in tokens if len(t) >= 2}


def _extract_top_titles(live_stats: Optional[dict[str, object]]) -> list[str]:
    if not live_stats:
        return []
    titles: list[str] = []
    for key in ("shorts", "videos"):
        items = live_stats.get(key)
        if isinstance(items, list):
            for it in items:
                if isinstance(it, dict) and it.get("title"):
                    titles.append(str(it["title"]).strip())
    return titles[:15]


def _extract_avg_short_duration(live_stats: Optional[dict[str, object]]) -> Optional[float]:
    if not live_stats:
        return None
    shorts = live_stats.get("shorts")
    if not isinstance(shorts, list) or not shorts:
        return None
    durs: list[float] = []
    for s in shorts:
        if isinstance(s, dict) and "duration" in s:
            try:
                val = float(str(s["duration"]))
                if 5.0 <= val <= 90.0:
                    durs.append(val)
            except (ValueError, TypeError):
                pass
    return round(sum(durs) / len(durs), 1) if durs else None


def _find_top_frequent_words(tokens: set[str], titles: list[str], desc: str) -> list[str]:
    combined = f"{desc} {' '.join(titles)}"
    words = re.findall(r"[\wçğıöşü]+", _tr_lower(combined))
    counts: dict[str, int] = {}
    for w in words:
        if len(w) >= 3 and w not in STOPWORDS:
            counts[w] = counts.get(w, 0) + 1
    sorted_words = sorted(counts.items(), key=lambda x: x[1], reverse=True)
    return [w for w, _ in sorted_words[:3]]


def _match_niche_definition(tokens: set[str]) -> tuple[Optional[NicheDefinition], list[str], int]:
    best_niche: Optional[NicheDefinition] = None
    best_matches: list[str] = []
    max_score = 0
    for nd in NICHE_CATALOG:
        matched = [k for k in nd.keywords if k in tokens]
        score = len(matched)
        if score > max_score:
            max_score = score
            best_niche = nd
            best_matches = matched
    return best_niche, best_matches, max_score


def _build_deterministic_profile(
    channel: Channel,
    tokens: set[str],
    top_titles: list[str],
    avg_dur: Optional[float],
    has_live_stats: bool,
) -> ChannelProfile:
    niche_def, matched_kws, score = _match_niche_definition(tokens)
    if niche_def is not None and score >= 1:
        if has_live_stats and score >= 2:
            confidence, source = 0.85, "live_stats"
        elif channel.description.strip():
            confidence, source = 0.68, "description"
        else:
            confidence, source = 0.45, "name_only"

        return ChannelProfile(
            niche_label=niche_def.label,
            niche_keywords=matched_kws[:6] or list(niche_def.keywords[:4]),
            audience=niche_def.audience,
            tone=niche_def.tone,
            content_style=niche_def.content_style,
            visual_subject_en=niche_def.visual_subject_en,
            top_titles=top_titles,
            avg_short_duration_sec=avg_dur,
            confidence=confidence,
            source=source,
        )

    top_w = _find_top_frequent_words(tokens, top_titles, channel.description)
    label_stem = " ".join(top_w).title() if top_w else channel.name
    label = f"{label_stem} Analizleri"
    return ChannelProfile(
        niche_label=label,
        niche_keywords=top_w or [channel.name.lower()],
        audience=f"{channel.name} içeriklerini ve güncel gelişmelerini takip eden kitle",
        tone="merak uyandırıcı ve tempolu",
        content_style="anlatı/gizem",
        visual_subject_en="cinematic vertical 9:16 dynamic lighting and hyperdetailed visual composition",
        top_titles=top_titles,
        avg_short_duration_sec=avg_dur,
        confidence=0.40,
        source="description" if channel.description.strip() else "name_only",
    )


async def _try_llm_channel_profile(
    channel: Channel,
    top_titles: list[str],
    avg_dur: Optional[float],
    llm: LLMPort,
) -> Optional[ChannelProfile]:
    titles_str = ", ".join(top_titles[:15]) if top_titles else "Başlık verisi henüz yok"
    prompt = (
        f"Kanal Adı: {channel.name}\n"
        f"Açıklama: {channel.description or 'Açıklama girilmemiş'}\n"
        f"Video Başlıkları: {titles_str}\n\n"
        "Bu YouTube kanalının kimliğini analiz et. Saf JSON döndür (yıldız, markdown ve emoji kullanma):\n"
        "{\n"
        '  "niche_label": "Kanalın tam ve spesifik niş adı (örn. Psikoloji & İnsan Davranışı, Finans & Yatırım)",\n'
        '  "niche_keywords": ["anahtar1", "anahtar2", "anahtar3", "anahtar4"],\n'
        '  "audience": "Doğrudan hitap edilen hedef kitle tanımı",\n'
        '  "tone": "Anlatım tonu (örn. gizemli ve derinlemesine sorgulayıcı)",\n'
        '  "content_style": "anlatı/gizem VEYA veri/analiz VEYA eğitim VEYA kıyaslama",\n'
        '  "visual_subject_en": "Detailed English visual aesthetic keywords for Midjourney/Flux vertical 9:16 generation"\n'
        "}"
    )
    try:
        res = await llm.generate_text(prompt)
        text = res.text.strip()
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if not m:
            return None
        data = json.loads(m.group(0))
        if not isinstance(data, dict):
            return None
        label = str(data.get("niche_label") or "").strip()
        if not label or label.lower() == "özel niş":
            return None
        raw_kws = data.get("niche_keywords")
        kws = [str(k).strip() for k in raw_kws if str(k).strip()] if isinstance(raw_kws, list) else []
        return ChannelProfile(
            niche_label=label,
            niche_keywords=kws[:6] or [channel.name.lower()],
            audience=str(data.get("audience") or "Kanal izleyici kitlesi"),
            tone=str(data.get("tone") or "dinamik ve merak uyandırıcı"),
            content_style=str(data.get("content_style") or "anlatı/gizem"),
            visual_subject_en=str(data.get("visual_subject_en") or "cinematic vertical 9:16 photography"),
            top_titles=top_titles,
            avg_short_duration_sec=avg_dur,
            confidence=0.95,
            source="llm",
        )
    except Exception as e:
        logger.warning("channel_profile_llm_failed", error=str(e), channel_id=channel.id)
        return None


async def build_channel_profile(
    channel: Channel,
    live_stats: Optional[dict[str, object]] = None,
    llm: Optional[LLMPort] = None,
) -> ChannelProfile:
    """Tek kaynaklı kanal profili oluşturur; LLM aktifse öncelik verir, yoksa token eşleşmesine düşer."""
    top_titles = _extract_top_titles(live_stats)
    avg_dur = _extract_avg_short_duration(live_stats)
    has_live = bool(top_titles)

    if llm is not None:
        llm_profile = await _try_llm_channel_profile(channel, top_titles, avg_dur, llm)
        if llm_profile is not None:
            return llm_profile

    tokens = _tokenize_text(f"{channel.name} {channel.description} {' '.join(top_titles)}")
    return _build_deterministic_profile(channel, tokens, top_titles, avg_dur, has_live)

