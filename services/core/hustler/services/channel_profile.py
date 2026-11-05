from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import re
from typing import Optional

import structlog

from services.core.hustler.infrastructure.llm_port import LLMPort
from services.core.hustler.services.preset_copy import scene_subtitle, scene_visual, select_hook, style_mood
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


@dataclass(frozen=True)
class PresetMeta:
    preset_id: str
    title: str
    base_duration: float
    fit_tags: tuple[str, ...]
    desc_template: str
    reason_template: str


PRESET_CATALOG: tuple[PresetMeta, ...] = (
    PresetMeta(
        preset_id="preset_hormozi_shock",
        title="Hormozi Hızlı Bilgi",
        base_duration=15.0,
        fit_tags=("hız", "motivasyon", "veri", "eğitim"),
        desc_template="Yüksek tempolu, bold altyazılı, doğrudan bilgi aktaran mikro şablon.",
        reason_template="Kanalınızın tempolu {niche} ve bilgi yoğunluğu odağıyla tam örtüşür.",
    ),
    PresetMeta(
        preset_id="preset_dark_documentary",
        title="Karanlık Belgesel & İnceleme",
        base_duration=45.0,
        fit_tags=("gizem", "tarih", "psikoloji", "suç", "bilim", "anlatı"),
        desc_template="Ağır tempolu, gizemli ve atmosferik sinematik anlatım şablonu.",
        reason_template="Kanalınızın {niche} ve {style} derinliğini sinematik gizemle aktarmak için idealdir.",
    ),
    PresetMeta(
        preset_id="preset_tech_breakdown",
        title="Teknik & Sistem Analizi",
        base_duration=40.0,
        fit_tags=("teknoloji", "eğitim", "veri", "bilim"),
        desc_template="Adım adım mekanizma çözümlemesi ve infografik odaklı anlatım.",
        reason_template="Kanalınızın {niche} verilerini ve analitik mekanizmalarını somutlaştırır.",
    ),
    PresetMeta(
        preset_id="preset_split_comparison",
        title="Bölünmüş Ekran Zıtlık / Kıyas",
        base_duration=25.0,
        fit_tags=("kıyaslama", "finans", "teknoloji", "sağlık", "spor"),
        desc_template="Eski yöntem ile yeni yöntem veya iki zıt gerçekliği yan yana kıyaslayan format.",
        reason_template="Kanalınızın {niche} konularındaki zıtlık ve tercihlerini net karşılaştırır.",
    ),
    PresetMeta(
        preset_id="preset_quiz_challenge",
        title="İnteraktif Soru / Test / Meydan Okuma",
        base_duration=30.0,
        fit_tags=("eğitim", "genel kültür", "eğlence"),
        desc_template="İzleyiciyi ekrana kilitleyen soru, sayaç ve ters köşe cevap formatı.",
        reason_template="Kanalınızın genel kültür ve soru-cevap etkileşimini yükseltir.",
    ),
    PresetMeta(
        preset_id="preset_story_loop",
        title="Döngüsel Hikaye & Ters Köşe",
        base_duration=35.0,
        fit_tags=("anlatı", "gizem", "psikoloji", "hikaye", "yaşam"),
        desc_template="Son karesi ilk saniyesine kusursuz bağlanan, tekrar izletme odaklı kurgu.",
        reason_template="Kanalınızın {niche} hikayelerini döngüsel merak duygusuyla tekrar izletir.",
    ),
)


def _category_preset_bias(preset_id: str, label_lower: str) -> int:
    if "psikoloji" in label_lower or "gizem" in label_lower or "suç" in label_lower:
        if preset_id in ("preset_dark_documentary", "preset_story_loop"):
            return 35
        if preset_id in ("preset_tech_breakdown", "preset_quiz_challenge"):
            return -30
    elif "finans" in label_lower or "yatırım" in label_lower or "ekonomi" in label_lower:
        if preset_id in ("preset_split_comparison", "preset_tech_breakdown", "preset_hormozi_shock"):
            return 35
        if preset_id in ("preset_dark_documentary", "preset_quiz_challenge"):
            return -25
    elif "teknoloji" in label_lower or "bilim" in label_lower or "ai" in label_lower:
        if preset_id in ("preset_tech_breakdown", "preset_hormozi_shock"):
            return 35
        if preset_id in ("preset_quiz_challenge", "preset_dark_documentary"):
            return -15
    return 0


def _compute_preset_fit(preset: PresetMeta, profile: ChannelProfile) -> int:
    score = 30
    profile_tags = set(profile.niche_keywords)
    if "/" in profile.content_style:
        profile_tags.update(profile.content_style.split("/"))
    else:
        profile_tags.add(profile.content_style)

    overlap = len(set(preset.fit_tags).intersection(profile_tags))
    score += overlap * 20
    score += _category_preset_bias(preset.preset_id, profile.niche_label.lower())
    return max(10, min(99, score))


_PRESET_SUBTITLE_STYLE: dict[str, str] = {
    "preset_hormozi_shock": "hormozi_yellow_caps",
    "preset_dark_documentary": "cinematic_minimal",
    "preset_split_comparison": "bold_contrast",
    "preset_quiz_challenge": "karaoke_highlight",
    "preset_tech_breakdown": "clean_modern",
    "preset_story_loop": "story_narrative",
}

_PRESET_CATEGORY: dict[str, str] = {
    "preset_hormozi_shock": "Hızlı Bilgi",
    "preset_dark_documentary": "Belgesel",
    "preset_split_comparison": "Kıyaslama",
    "preset_quiz_challenge": "İnteraktif",
    "preset_tech_breakdown": "Veri & Analiz",
    "preset_story_loop": "Hikaye & Döngü",
}

_PRESET_TRANSITIONS: dict[str, list[str]] = {
    "preset_hormozi_shock": ["cut", "cut", "cut"],
    "preset_dark_documentary": ["crossfade", "fade_black", "crossfade", "fade_black", "crossfade", "fade_black"],
    "preset_split_comparison": ["whip_left", "whip_right", "whip_left", "whip_right"],
    "preset_quiz_challenge": ["pop", "pop", "pop", "pop", "pop"],
    "preset_tech_breakdown": ["slide_up", "slide_up", "slide_up", "slide_up", "slide_up", "slide_up"],
    "preset_story_loop": ["loop_seam", "loop_seam", "loop_seam", "loop_seam", "loop_seam"],
}

_PRESET_MOTIONS: dict[str, list[str]] = {
    "preset_hormozi_shock": ["zoom_in", "zoom_in", "zoom_in"],
    "preset_dark_documentary": ["push_in", "pull_out", "slow_zoom", "push_in", "pull_out", "slow_zoom"],
    "preset_split_comparison": ["slide_left", "slide_right", "slide_left", "slide_right"],
    "preset_quiz_challenge": ["pulse", "pulse", "pulse", "pulse", "pulse"],
    "preset_tech_breakdown": ["hud_scan", "hud_glow", "hud_scan", "hud_glow", "hud_scan", "hud_glow"],
    "preset_story_loop": ["parallax", "parallax", "parallax", "parallax", "parallax"],
}

_PRESET_ROLES: dict[str, tuple[str, ...]] = {
    "preset_hormozi_shock": ("Kanca", "Gelişme #1", "Sonuç & CTA"),
    "preset_dark_documentary": ("Açılış", "Gelişme #1", "Gelişme #2", "Gelişme #3", "Gelişme #4", "Sonuç & CTA"),
    "preset_split_comparison": ("Kanca", "Zıtlık A", "Zıtlık B", "Sonuç & CTA"),
    "preset_quiz_challenge": ("Geri Sayım", "Soru #1", "Soru #2", "Soru #3", "Cevap & CTA"),
    "preset_tech_breakdown": ("Kanca", "Veri Noktası #1", "Veri Noktası #2", "Veri Noktası #3", "Veri Noktası #4", "Sonuç & CTA"),
    "preset_story_loop": ("Kanca", "Gelişme #1", "Gelişme #2", "Gelişme #3", "Loop Dikişi & CTA"),
}


def _scene_duration(duration: float, idx: int, count: int) -> tuple[float, float]:
    step = round(duration / count, 1)
    start_t = round(idx * step, 1)
    end_t = round(duration if idx == count - 1 else (idx + 1) * step, 1)
    return start_t, end_t


def _generate_preset_slots(
    preset_id: str,
    duration: float,
    profile: ChannelProfile,
) -> list[dict[str, object]]:
    roles = _PRESET_ROLES[preset_id]
    count = len(roles)
    transitions = _PRESET_TRANSITIONS[preset_id]
    motions = _PRESET_MOTIONS[preset_id]
    niche = profile.niche_label
    keyword = profile.niche_keywords[0] if profile.niche_keywords else niche
    title_ref = profile.top_titles[0] if profile.top_titles else keyword
    hook = select_hook(niche, preset_id)
    mood = style_mood(profile.content_style)
    slots: list[dict[str, object]] = []

    for i, role in enumerate(roles):
        start_t, end_t = _scene_duration(duration, i, count)
        seg_dur = round(end_t - start_t, 1)
        if preset_id == "preset_split_comparison" and role in ("Zıtlık A", "Zıtlık B"):
            layout = "split_vertical"
        elif role in ("Geri Sayım", "Soru #1", "Soru #2", "Soru #3"):
            layout = "center_overlay"
        else:
            layout = "fullscreen"
        camera, intent = scene_visual(role)

        slots.append({
            "slot_id": f"slot_{i + 1}",
            "label": f"#{i + 1} {role}",
            "media_type": "video" if i % 2 == 0 else "image",
            "media_path": "",
            "start_sec": start_t,
            "end_sec": end_t,
            "layout": layout,
            "transition": transitions[i] if i < len(transitions) else "cut",
            "motionEffect": motions[i] if i < len(motions) else "zoom_in",
            "keepTemplateAudio": True,
            "fitMode": "cover",
            "subtitle": scene_subtitle(role, hook, keyword, title_ref),
            "directive": (
                f"{role} kadrajı | {niche} ({profile.content_style}) | "
                f"Ton: {profile.tone} | Kitle: {profile.audience} | Süre: {seg_dur}s"
            ),
            "prompt": (
                f"{camera}, {intent}, {profile.visual_subject_en}, {mood}, "
                f"hyperdetailed 8k photography, photorealistic "
                f"--ar 9:16 --style raw --v 6.0 --c 5 --no text, watermark, letters, blurry"
            ),
        })
    return slots


def build_channel_nle_presets(profile: ChannelProfile) -> list[dict[str, object]]:
    """Profil uyum skoruna göre elenmiş ve sıralanmış NLE kalıplarını döndürür."""
    scored: list[tuple[int, PresetMeta]] = []
    for meta in PRESET_CATALOG:
        fit = _compute_preset_fit(meta, profile)
        scored.append((fit, meta))

    scored.sort(key=lambda x: x[0], reverse=True)
    threshold = 45
    filtered = [item for item in scored if item[0] >= threshold]
    if len(filtered) < 3:
        filtered = scored[:3]
    selected = filtered[:6]

    res: list[dict[str, object]] = []

    for fit_score, meta in selected:
        dur_target = meta.base_duration
        reason = meta.reason_template.format(niche=profile.niche_label, style=profile.content_style)
        slots = _generate_preset_slots(meta.preset_id, dur_target, profile)
        res.append({
            "id": meta.preset_id,
            "title": meta.title,
            "description": meta.desc_template,
            "category": _PRESET_CATEGORY[meta.preset_id],
            "duration_sec": float(dur_target),
            "subtitle_style": _PRESET_SUBTITLE_STYLE[meta.preset_id],
            "fit_score": fit_score,
            "slots": slots,
            "fit_reason": reason,
        })
    return res
