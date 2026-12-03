"""Global İngilizce niş çevirisi, Latin-dışı/Hinglish içerik reddi ve başlık-kök eşleştirici."""

from __future__ import annotations

import re

from services.core.hustler.discovery.service import _normalize_search_query

_NON_GLOBAL_RE = re.compile(
    r"[ğüşöçıĞÜŞÖÇİ\u20B9\u0900-\u097F\uAC00-\uD7AF\u0600-\u06FF\u0400-\u04FF\u4E00-\u9FFF\u3040-\u30FF]"
)
_SPAM_WORD_RE = re.compile(
    r"\b(turkiye|turkce|yazilim|psikoloji|eglence|seyahat|nasil|neden|icin|gercek|sadece|"
    r"felsefe|oyunlari|korku|bhai|bhabhi|agar|apna|mein|kholunga|toh|kya|hai|nahi|yaar|"
    r"desi|pune|mumbai|bollywood|hindi|urdu|rupee|rupees|inr|shami|sree|govt)\b",
    re.IGNORECASE,
)
_BLOCKED_CHANNELS: frozenset[str] = frozenset({"tedx talks", "ted-ed"})

_PHRASE_EN_MAP: tuple[tuple[str, str], ...] = (
    ("yazılım geliştirme", "software engineering"),
    ("yapay zeka", "AI"),
    ("siber güvenlik", "cybersecurity"),
    ("dark psikoloji", "dark psychology"),
    ("karanlık psikoloji", "dark psychology"),
    ("insan doğası", "human psychology"),
    ("insan davranışı", "human psychology"),
    ("güç stratejileri", "power psychology"),
    ("güç dinamikleri", "power psychology"),
    ("yaşam tarzı", "lifestyle"),
    ("meydan okuma", "challenge"),
    ("korku oyunları", "horror games"),
    ("hız koşusu", "speedrun"),
)

_WORD_EN_MAP: dict[str, str] = {
    "yazılım": "coding", "kodlama": "coding", "teknoloji": "tech", "psikoloji": "psychology",
    "manipülasyon": "manipulation", "felsefe": "philosophy", "eğlence": "challenge",
    "seyahat": "travel", "komedi": "comedy", "korku": "horror games", "aksiyon": "action",
    "oyun": "gaming", "oyunları": "gaming", "tarih": "history", "bilim": "science",
    "uzay": "space", "finans": "finance", "yatırım": "investing", "suç": "true crime",
    "gizem": "mystery", "spor": "fitness", "yemek": "cooking", "sinema": "movies",
    "girişimcilik": "business", "ai": "AI", "rpg": "RPG",
}

_KEEP_EN_WORDS: frozenset[str] = frozenset({
    "coding", "ai", "dark", "psychology", "vlog", "travel", "challenge", "gaming",
    "speedrun", "action", "rpg", "horror", "tech", "software", "engineering",
    "cybersecurity", "science", "space", "finance", "investing", "history", "mystery",
    "fitness", "cooking", "movies", "business", "lifestyle", "comedy", "philosophy",
    "manipulation", "human", "power", "crime",
})

_NOISE_EN_WORDS: frozenset[str] = frozenset({
    "cinematic", "vertical", "9:16", "aspect", "ratio", "lighting", "shadows",
    "aesthetic", "modern", "video", "shorts", "style", "dynamic", "perspective",
    "close-up", "close", "up", "short", "the", "and", "for", "with", "that", "this",
})

_STOP_EN_2: frozenset[str] = frozenset({
    "to", "in", "of", "is", "on", "at", "my", "me", "it", "we", "us", "by", "an", "or",
    "so", "no", "up", "do", "be", "go", "if", "as", "am", "pm", "he",
})

_NICHE_SYNONYM_GROUPS: tuple[tuple[frozenset[str], tuple[str, ...]], ...] = (
    (frozenset({"coding", "software", "engineering", "ai", "tech", "cybersecurity", "code", "dev"}),
     ("coding", "code", "programmer", "programming", "software", "developer", "tech", "javascript", "python", "ai", "cybersecurity", "algorithm", "bug", "debug", "app", "linux", "react", "typescript", "terminal", "api")),
    (frozenset({"psychology", "dark", "human", "power", "manipulation", "philosophy"}),
     ("psychology", "psych", "manipulation", "dark", "narcissist", "mind", "mental", "behavior", "body", "language", "habit", "stoic", "philosophy", "cognitive", "persuasion", "social", "charisma", "respect", "ego")),
    (frozenset({"travel", "vlog", "challenge", "lifestyle", "comedy"}),
     ("travel", "vlog", "trip", "flight", "country", "city", "challenge", "survived", "prank", "hotel", "tour", "adventure", "explore", "street", "day", "life", "food", "funny")),
    (frozenset({"gaming", "speedrun", "action", "rpg", "horror", "games", "game"}),
     ("gaming", "game", "gamer", "speedrun", "boss", "horror", "elden", "minecraft", "gta", "fps", "rpg", "level", "quest", "play", "scary", "mod", "npc", "dlc", "weapon")),
    (frozenset({"finance", "investing", "money", "crypto"}),
     ("finance", "investing", "money", "stock", "stocks", "rich", "wealth", "crypto", "market", "tax", "bank", "income", "dollar")),
    (frozenset({"science", "space", "physics", "biology"}),
     ("science", "space", "universe", "planet", "nasa", "physics", "quantum", "earth", "black", "hole", "star", "atom", "dna")),
    (frozenset({"history", "war", "empire", "ancient"}),
     ("history", "ancient", "empire", "war", "king", "rome", "medieval", "battle", "century", "ww2", "historical")),
    (frozenset({"fitness", "workout", "gym", "muscle"}),
     ("fitness", "gym", "workout", "muscle", "lift", "training", "protein", "cardio", "strength", "run", "bodybuilding")),
    (frozenset({"crime", "mystery", "detective", "murder"}),
     ("crime", "mystery", "case", "murder", "fbi", "detective", "serial", "disappeared", "unsolved", "forensic", "trial")),
    (frozenset({"movies", "cinema", "film", "business", "entrepreneur", "cooking", "food", "recipe"}),
     ("movie", "movies", "film", "cinema", "actor", "scene", "business", "startup", "ceo", "founder", "brand", "recipe", "cook", "cooking", "chef", "kitchen")),
)


def is_non_global_english(text: str, channel_name: str = "") -> bool:
    """TEDx/TED-Ed veya Türkçe/Hintçe/Hinglish/Latin-dışı içeriklerde True döner."""
    if channel_name.strip().lower() in _BLOCKED_CHANNELS:
        return True
    return bool(_NON_GLOBAL_RE.search(text) or _SPAM_WORD_RE.search(text))


is_turkish_content = is_non_global_english


def _add_en_words(out: list[str], seen: set[str], phrase: str, max_words: int = 4) -> None:
    for w in phrase.split():
        low = w.lower()
        if low not in seen and len(out) < max_words:
            seen.add(low)
            out.append(w)


def _extract_en_relevance_words(relevance_text: str) -> list[str]:
    clean = relevance_text.replace("İ", "i").lower()
    words: list[str] = []
    for raw in re.findall(r"[a-z0-9]{2,}", clean):
        if raw in _NOISE_EN_WORDS:
            continue
        mapped = _WORD_EN_MAP.get(raw)
        if mapped:
            words.extend(mapped.split())
        elif raw in _KEEP_EN_WORDS or len(raw) >= 4:
            words.append("AI" if raw == "ai" else ("RPG" if raw == "rpg" else raw))
    return words


def translate_niche_to_global_en(niche_text: str, relevance_text: str = "") -> str:
    """Türkçe veya karma niş ifadesini temiz 2-4 kelimelik Global İngilizce sorguya çevirir."""
    low = " ".join(niche_text.replace("İ", "i").lower().split())
    out: list[str] = []
    seen: set[str] = set()
    for tr_phrase, en_phrase in _PHRASE_EN_MAP:
        if tr_phrase in low:
            _add_en_words(out, seen, en_phrase)
            low = low.replace(tr_phrase, " ")
    for tok in re.findall(r"[0-9a-zçğıöşü]+", low):
        mapped = _WORD_EN_MAP.get(tok)
        if mapped:
            _add_en_words(out, seen, mapped)
        elif tok in _KEEP_EN_WORDS:
            _add_en_words(out, seen, tok)
    if len(out) < 2 and relevance_text:
        for rw in _extract_en_relevance_words(relevance_text):
            _add_en_words(out, seen, rw)
            if len(out) >= 4:
                break
    return " ".join(out[:4]) or _normalize_search_query(niche_text)


def _tokenize_stems(text: str) -> set[str]:
    stems: set[str] = set()
    for tok in re.findall(r"[a-z0-9]{2,}", text.lower()):
        if tok in _STOP_EN_2 or tok in _NOISE_EN_WORDS:
            continue
        stems.add(tok)
        if len(tok) >= 5:
            stems.add(tok[:5])
    return stems


def build_niche_topic_stems(en_query: str) -> set[str]:
    """İngilizce sorgu kelimelerinden kökler ve alan eşanlamlılarını üretir."""
    stems = _tokenize_stems(en_query)
    q_words = set(re.findall(r"[a-z0-9]{2,}", en_query.lower()))
    for triggers, synonyms in _NICHE_SYNONYM_GROUPS:
        if q_words & triggers:
            for syn in synonyms:
                stems.update(_tokenize_stems(syn))
    return stems


def title_matches_niche(title: str, stems: set[str]) -> bool:
    """Video başlığında niş konu köklerinden en az birinin geçmesini zorunlu kılar."""
    return True if not stems else bool(_tokenize_stems(title) & stems)
