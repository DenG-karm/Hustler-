"""NLE preset metin ve görsel prompt kataloğu: Türkçe senaryo/alt yazı, İngilizce Midjourney promptları."""

from __future__ import annotations

HookKind = str

HOOK_PATTERNS: dict[str, dict[HookKind, str]] = {
    "Psikoloji & İnsan Davranışı": {
        "question": "Zihniniz sizi her gün kandırıyor, peki bunu fark edebiliyor musunuz?",
        "paradox": "İnsan en çok istediği şeyden kaçar, nedeni bilinçaltında saklı.",
        "confession": "Yıllarca kendi davranışımı yanlış okumuşum, tek bir ipucu her şeyi değiştirdi.",
    },
    "Gizem & Kriminoloji": {
        "question": "Kapalı kapılar ardında o gece gerçekte ne yaşandı?",
        "paradox": "En sağlam delil, çoğu zaman dosyanın en yanlış yerinde durur.",
        "confession": "Bu dosyayı ilk okuduğumda herkes gibi yanlış kişiyi suçladım.",
    },
    "Tarih & Medeniyetler": {
        "question": "Koca bir imparatorluk tek bir kararla nasıl çöktü?",
        "paradox": "Tarihi kazananlar yazar ama gerçeği kaybedenler saklar.",
        "confession": "Okulda anlatılan bu olayın en önemli yarısı bize hiç söylenmedi.",
    },
    "Bilim & Evren": {
        "question": "Evrenin en büyük sorusunun cevabı bu kadar basit olabilir mi?",
        "paradox": "Ne kadar çok bilirsek, bilmediğimiz şey o kadar büyür.",
        "confession": "Bu deneyin sonucunu ilk gördüğümde ölçüm hatası sandım.",
    },
    "Teknoloji & Yapay Zeka": {
        "question": "Yapay zeka sizin yerinize karar verdiğinde ne olur?",
        "paradox": "Makineler hızlandıkça en çok yavaşlayan şey insan oluyor.",
        "confession": "Bu aracı denemeden önce işimin yarısını boşuna yaptığımı fark ettim.",
    },
    "Finans & Yatırım": {
        "question": "Paranız siz uyurken nereye gidiyor, hiç baktınız mı?",
        "paradox": "Daha çok kazanmak, çoğu zaman daha az biriktirmek demek.",
        "confession": "İlk yatırımımdaki hatayı herkes yapıyor, ben sadece fark ettim.",
    },
    "Sağlık & Biyoloji": {
        "question": "Bedeniniz her sabah size bir şey söylüyor, duyuyor musunuz?",
        "paradox": "Daha az yemek bazen daha fazla enerji demek.",
        "confession": "Yıllarca sağlıklı sandığım alışkanlık aslında beni yoruyormuş.",
    },
    "Spor & Atletizm": {
        "question": "Şampiyonları sıradan sporculardan ayıran tek şey nedir?",
        "paradox": "En iyi antrenman, çoğu zaman en az yorulduğunuz antrenmandır.",
        "confession": "Yıllarca yanlış çalışmışım, tek bir detay formumu değiştirdi.",
    },
    "Oyun & Kültür": {
        "question": "Bu oyunun sakladığı sır neden hâlâ çözülmedi?",
        "paradox": "En kolay görünen boss, aslında oyunun en zor sınavı.",
        "confession": "Bu oyunu yüzlerce saat oynadım ama bu detayı ilk kez fark ettim.",
    },
    "Eğitim & Kişisel Gelişim": {
        "question": "Aynı sürede iki kat fazla öğrenmek mümkün olsa denerdiniz mi?",
        "paradox": "Daha çok çalışmak, çoğu zaman daha az öğrenmek demek.",
        "confession": "Yıllarca yanlış yöntemle çalıştım, sonra bu tekniği keşfettim.",
    },
    "Yaşam Stratejisi & Motivasyon": {
        "question": "Disiplin sizde neden bir türlü kalıcı olmuyor?",
        "paradox": "Motivasyonu bekleyenler başlamaz, başlayanlar motive olur.",
        "confession": "Her gün aynı hatayı yaptım, sonra rutinimi tek bir kuralla değiştirdim.",
    },
}

DEFAULT_HOOKS: dict[HookKind, str] = {
    "question": "Bu konunun çoğu kişinin bilmediği yönünü hiç merak ettiniz mi?",
    "paradox": "Herkesin doğru sandığı şey, aslında işin en yanlış tarafı.",
    "confession": "Bunu yıllarca yanlış anlamışım, şimdi nedenini anlatıyorum.",
}

PRESET_HOOK_KIND: dict[str, HookKind] = {
    "preset_hormozi_shock": "confession",
    "preset_dark_documentary": "question",
    "preset_split_comparison": "paradox",
    "preset_quiz_challenge": "question",
    "preset_tech_breakdown": "confession",
    "preset_story_loop": "paradox",
}

HOOK_ROLES: frozenset[str] = frozenset({"Kanca", "Açılış"})

ROLE_VISUAL_EN: dict[str, tuple[str, str]] = {
    "Kanca": ("extreme close-up", "striking opening hook frame"),
    "Açılış": ("extreme close-up", "slow atmospheric opening frame"),
    "Gelişme #1": ("medium tracking shot", "story development beat one"),
    "Gelişme #2": ("over-the-shoulder shot", "story development beat two"),
    "Gelişme #3": ("overhead top-down shot", "tension building beat"),
    "Gelişme #4": ("backlit silhouette shot", "revelation beat"),
    "Sonuç & CTA": ("low angle power shot", "confident closing frame with call to action"),
    "Zıtlık A": ("wide cinematic establishing shot", "the old way, muted desaturated tones"),
    "Zıtlık B": ("wide cinematic establishing shot", "the new way, vivid saturated tones"),
    "Geri Sayım": ("extreme close-up", "countdown tension frame"),
    "Soru #1": ("low angle power shot", "first question reveal frame"),
    "Soru #2": ("low angle power shot", "second question reveal frame"),
    "Soru #3": ("low angle power shot", "third question reveal frame"),
    "Cevap & CTA": ("medium close-up", "answer reveal with call to action"),
    "Veri Noktası #1": ("wide cinematic establishing shot", "first data point visualization"),
    "Veri Noktası #2": ("macro detail shot", "second data point visualization"),
    "Veri Noktası #3": ("isometric HUD overlay shot", "third data point visualization"),
    "Veri Noktası #4": ("overhead top-down shot", "fourth data point visualization"),
    "Loop Dikişi & CTA": ("extreme close-up", "seamless loop frame echoing the opening"),
}

DEFAULT_VISUAL_EN: tuple[str, str] = ("medium cinematic shot", "story beat")

STYLE_MOOD_EN: dict[str, str] = {
    "anlatı/gizem": "mysterious narrative mood",
    "veri/analiz": "analytical data-driven mood",
    "eğitim": "clear instructive mood",
    "kıyaslama": "high-contrast comparative mood",
}

DEFAULT_MOOD_EN = "dynamic engaging mood"

ROLE_SUBTITLE_TPL: dict[str, str] = {
    "Gelişme #1": "{kw} konusunda herkesin atladığı ilk kritik detay burada gizli.",
    "Gelişme #2": "Asıl fark şu: {kw} göründüğünden çok daha derin çalışıyor.",
    "Gelişme #3": "İşte {kw} hakkında çoğu kişinin gözden kaçırdığı dönüm noktası.",
    "Gelişme #4": "Ve bu kanıt, {kw} hakkında bildiğimiz her şeyi değiştiriyor.",
    "Sonuç & CTA": "{kw} hakkında sen ne düşünüyorsun? Yorumlara yaz ve takip et.",
    "Zıtlık A": "Eskiden {kw} yaklaşımı tam olarak böyle işlerdi.",
    "Zıtlık B": "Bugün ise {kw} dengesi tamamen tersine dönmüş durumda.",
    "Geri Sayım": "Üç, iki, bir: {kw} bilginizi hemen test ediyoruz.",
    "Soru #1": "Birinci soru: {kw} konusunda hangisi gerçekten işe yarıyor?",
    "Soru #2": "İkinci soru: {kw} alanında en yaygın yanılgı hangisi?",
    "Soru #3": "Son soru: {kw} için hangi tercih öne çıkıyor?",
    "Cevap & CTA": "Doğru cevap yorumlarda, {kw} analizini kaydet ve takip et.",
    "Veri Noktası #1": "{kw} verisinde ilk dikkat çeken sinyal hemen öne çıkıyor.",
    "Veri Noktası #2": "İkinci veri, {kw} trendini bütünüyle tersine çeviriyor.",
    "Veri Noktası #3": "Üçüncü gösterge, {kw} dinamiklerinin asıl yönünü çiziyor.",
    "Veri Noktası #4": "Son veri, {kw} tablosundaki eksik parçayı tamamlıyor.",
    "Loop Dikişi & CTA": "Ve {kw} hikayesi, başladığı kritik noktaya yeniden bağlanıyor.",
}

_EXTRA_ANGLES: tuple[str, ...] = (
    "low angle tracking shot", "macro close-up shot", "wide establishing shot",
    "overhead top-down shot", "over-the-shoulder shot", "dutch angle tension shot",
    "backlit silhouette shot", "smooth dolly push-in shot",
)


def select_hook(niche_label: str, preset_id: str) -> str:
    kind = PRESET_HOOK_KIND.get(preset_id, "question")
    hooks = HOOK_PATTERNS.get(niche_label)
    if hooks is None:
        lowered = niche_label.lower()
        hooks = next(
            (h for key, h in HOOK_PATTERNS.items() if key.split(" & ")[0].lower() in lowered),
            DEFAULT_HOOKS,
        )
    return hooks.get(kind, DEFAULT_HOOKS[kind])


def scene_visual(role: str, idx: int = 0) -> tuple[str, str]:
    base = ROLE_VISUAL_EN.get(role)
    if base is not None:
        return base
    return _EXTRA_ANGLES[idx % len(_EXTRA_ANGLES)], f"visual rhythm beat {idx + 1}"


def style_mood(content_style: str) -> str:
    return STYLE_MOOD_EN.get(content_style, DEFAULT_MOOD_EN)


def scene_subtitle(role: str, hook: str, keyword: str, niche_tag: str = "") -> str:
    if role in HOOK_ROLES:
        return hook
    kw = keyword.strip() or niche_tag.strip() or "bu konu"
    template = ROLE_SUBTITLE_TPL.get(role)
    if template:
        return template.format(kw=kw)
    if role.startswith("Gelişme #"):
        return f"{kw} analizinde bir sonraki kritik kanıt tam burada."
    if role.startswith("Veri Noktası #"):
        return f"{kw} göstergesinde öne çıkan bir diğer önemli ayrıntı."
    if role.startswith("Soru #"):
        return f"{kw} konusunda bir sonraki kritik soru sırada."
    return f"{kw} üzerine kritik bir sonraki adım."
