# Hustler — "Prompt → Editör Kalitesinde Shorts" Mimarisi

> **Hedef:** Kanala tek cümle yaz ("Bugün piyasaları yorumla" / "Radahn rehberi, samimi ve şakalı, 35 sn") → sistem araştırır, yazar, kurgular, seslendirir, kendi kendini denetler → **Stüdyo'da düzenlenebilir taslak** olarak önüne koyar → istersen yine prompt ile düzeltirsin ("3. sahneyi daha komik yap"). Google Stitch modeli: **önce üret, sonra konuşarak düzelt.**

---

## 1. Beş Temel Karar

| # | Karar | Bugünkü durum | Yeni durum |
|---|---|---|---|
| **K1** | **Şablon = Format Reçetesi, piksel değil** | `blueprint` modu kaynak MP4'ü taban alıp üstüne medya basıyor | Kaynak video **yalnızca analiz için okunur**; çıktı, sıfırdan yeniden kurulabilen bir **reçete** (sahne ritmi, çekim tipleri, altyazı DNA'sı, ses yapısı, anlatım kalıbı). Render'da kaynak pikseli **hiç kullanılmaz** (telif riski de biter). |
| **K2** | **Tek gerçek kaynak: `ShortSpec`** | Veri `slots` + `subtitle_style` + `audio_mix` + `template_dna` arasında dağınık | Her video tek bir yapılandırılmış belge: AI üretir, Stüdyo düzenler, `TimelineCompiler` render eder. Hepsi aynı JSON'u konuşur. |
| **K3** | **Ajan üretim hattı (arka plan işi)** | Butonlar tek tek: "AI Kurgu Üret", "Seslendir", "Görsel Üret" | Tek prompt → aşamalı iş (`Job`) → her aşama kaydedilir, SSE ile canlı ilerleme, hata olursa kaldığı yerden devam. |
| **K4** | **Prompt ile düzenleme = Spec yaması** | Düzenleme sadece elle | "Kancayı güçlendir" → LLM yalnızca ilgili alanları değiştiren bir **yama** döndürür → Stüdyo Undo geçmişine işlenir → sadece değişen sahnenin sesi/görseli yeniden üretilir. |
| **K5** | **Kalite ölçülebilir olmalı** | Kalite LLM'in keyfine kalmış | Her taslak bir **Eleştirmen** rubriğinden geçer (kanca, tempo, görsel alaka, döngü, reçeteye sadakat). Eşik altı → otomatik 2. geçiş. Skor Stüdyo'da görünür. |

---

## 2. Uçtan Uca Akış

```mermaid
flowchart LR
    P["Prompt + Kanal + (ops.) Format"] --> B["1 Brief Ajanı"]
    B --> R["2 Araştırma Ajanı"]
    R --> S["3 Senarist"]
    S --> D["4 Yönetmen (Reçeteye Oturt)"]
    D --> A["5 Varlık Toplayıcı"]
    A --> V["6 Ses + Hizalama"]
    V --> C{"7 Eleştirmen Skor >= 85?"}
    C -- Hayır, max 2 tur --> S
    C -- Evet --> T["8 DRAFT Render"]
    T --> ST["Stüdyo: İzle / Elle Düzenle / Prompt ile Düzenle"]
    ST -- "Sahne 3'ü komik yap" --> PE["Spec Yaması"] --> ST
    ST --> F["FINAL Render"]
```

| Aşama | Görev | Yeniden kullanılan mevcut modül |
|---|---|---|
| 1 Brief | Prompt'u yapılandırır: konu, ton, süre, hedef kitle, format seçimi (seçilmediyse kanala en uygun reçeteyi önerir) | `channel_profile.py`, `channel_nle_presets.py` |
| 2 Araştırma | Güncel/olgusal bilgi + **kaynak listesi** (finans: haber + piyasa verisi; oyun: boss mekanikleri, faz, zayıflık) | yeni (`httpx` + Gemini Google Search grounding) |
| 3 Senarist | Reçetenin anlatım kalıbına uygun, süreye göre kelime bütçeli senaryo (WPM hedefi) | `channel_storyboard.py` / `original_shorts_builder.py` birleşir |
| 4 Yönetmen | Senaryoyu sahnelere böler; her sahneye çekim tipi, hareket, geçiş, altyazı vurgusu, görsel sorgusu atar | `template_dna_metrics.py` ritim verisi |
| 5 Varlık | Her sahne için en iyi görseli seçer (öncelik sırası §4) | `slot_image_generator.py`, medya havuzu |
| 6 Ses | TTS + kelime hizalama + BGM/ducking | `pipeline.py` TTS zinciri, `audio_cache`, `voice_mastering`, `align_words_to_audio_envelope` |
| 7 Eleştirmen | Rubrik puanı + somut düzeltme listesi | yeni (deterministik ölçüm + LLM yargısı) |
| 8 Render | `ShortSpec` → FFmpeg | `TimelineCompiler`, `template_render_prep.py` |

---

## 3. Format Reçetesi (Şablonun Yeni Tanımı)

Kaynak videodan **çıkarılan** ama kaynağa **bağımlı olmayan** bilgi:

| Katman | İçerik | Kaynağı (mevcut) |
|---|---|---|
| Ritim | Toplam süre, sahne sayısı, ortalama kesim, ilk kesim anı, kesim eğrisi | `template_dna_metrics.py` |
| Anlatım kalıbı | Beat dizisi: Kanca → Bağlam → Gerilim → Kanıt → Ters köşe → Kapanış/Loop; her beat'in süre payı | `video_transcriber.py` + LLM |
| Görsel dil | Sahne başına çekim tipi (yakın/geniş/ekran kaydı/grafik/yüz), hareket, renk/ton, yazı-ekran oranı | `template_vision_dna.py` |
| Altyazı DNA | Font, boyut, renk, konum, kelime/cue, büyük harf, kontur, vurgu rengi | `caption_band_detector.py` |
| Ses yapısı | Konuşma oranı, ses karakteri, BGM varlığı/enerjisi, ducking | `template_audio_extractor.py` |
| Ton | Ciddi / samimi / esprili / dramatik + örnek cümle kalıpları | LLM |

**Sonuç:** "Bu formatla Radahn videosu" dediğinde sistem kaynağın hiçbir karesini kullanmadan aynı ritim, aynı altyazı stili, aynı anlatım iskeletiyle **yeni** bir video kurar. Reçetede promptla küçük değişiklik ("altyazı beyaz olsun, 45 sn olsun") doğrudan reçete alanını değiştirir.

---

## 4. "Dandik Değil, Editör Elinden Çıkmış" — Evrensel (Niş-Bağımsız) Görsel Öncelik

Sistem hiçbir nişe (finans, oyun, spor, tarih, psikoloji vb.) özel kod veya özel API taşımaz. Her kanal kendi kimliği, format reçetesi ve havuzuyla bağımsız çalışır. Sahne başına görsel seçimi **evrensel** öncelik zinciriyle yapılır:

1. **Kanalın kendi havuzu** (kanal hangi nişteyse onun kayıtları: oyun kaydı, ürün çekimi, vlog, ekran kaydı; sistem sahne algılama + konuşma eşlemesiyle doğru anı kendisi keser)
2. **Genel amaçlı veri / karşılaştırma kartı** (senaryoda sayısal veri, oran, sıralama veya karşılaştırma varsa — finans, spor istatistiği, oyun statı, tarih kronolojisi fark etmez — araştırma verisinden otomatik çizilir)
3. **Stok video API** (opsiyonel ücretsiz Pexels anahtarı; her nişe uygun gerçek hareketli B-Roll)
4. **AI görsel** (mevcut Gemini Image — stokta bulunmayan, soyut, tarihi, fantastik veya özel sahneler için)
5. **AI video** (mevcut Gemini anahtarıyla Veo — opsiyonel, yalnızca kanca sahnesi için)

**Araştırma (tek evrensel kaynak):** Mevcut `GEMINI_API_KEY` üzerinden **Gemini + Google Search Grounding**. Herhangi bir nişte güncel bilgi + kaynak linki getirir; nişe özel RSS veya harici veri API'si eklenmez.

**Eleştirmen rubriği (her biri 0–100):**

| Eksen | Ölçüm |
|---|---|
| Kanca | İlk 1.5 sn'de görsel değişim + ilk cümle ≤ 12 kelime + merak/zıtlık öğesi |
| Tempo | WPM reçete hedefinin ±%10'u; sahne başına 1.8–3.2 sn; ≥ 3 sn statik kare yok |
| Görsel alaka | Sahne metni ↔ görsel etiket/prompt uyumu; arka arkaya aynı tip görsel ≤ 2 |
| Reçete sadakati | Kesim ritmi, altyazı DNA'sı, beat payları kaynağa ne kadar yakın |
| Doğruluk | Araştırma kaynaklarıyla çelişen iddia yok (özellikle finans) |
| Döngü | Son cümle/kare açılışa bağlanıyor mu |

---

## 5. İki Örnek Akış

**Finans — "Bugün piyasaları incele, yorumla, kanal tarzımızda içerik üret"**
1. Brief: kanal reçetesi "Günlük Piyasa Özeti", 40 sn, ciddi-anlaşılır ton.
2. Araştırma: günün öne çıkan 3 gelişmesi + endeks/kur/emtia değişimleri + **kaynak URL'leri**.
3. Senarist: "BIST bugün %X düştü, sebebi tek bir karar…" kancasıyla 3 başlık + kapanış sorusu.
4. Varlık: 2 sahne gerçek veriden grafik, 1 sahne yüzde kartı, diğerleri stok/AI görsel.
5. Eleştirmen: doğruluk ekseni kaynaklarla karşılaştırır; "yatırım tavsiyesi değildir" ibaresi otomatik eklenir.
6. Stüdyo'da hazır taslak + kaynak listesi yan panelde.

**Oyun — "Elden Ring Radahn kesme rehberi, samimi ve tatlı şakalı, 35 sn"**
1. Brief: format seçilmemiş → kanalın en iyi performans gösteren reçetesi önerilir (veya "Boss Rehberi" reçetesi).
2. Araştırma: Radahn fazları, zayıflıklar, önerilen build/strateji.
3. Senarist: 35 sn = ~90 kelime bütçesi, her 2 ipucunda bir hafif espri.
4. Varlık: havuzda Radahn kaydın varsa sahnelere otomatik kesilir; yoksa AI görsel + metin kartı (telif nedeniyle YouTube'dan oyun görüntüsü çekilmez).
5. Stüdyo: "2. sahnedeki şakayı değiştir" → yalnızca o sahne yeniden yazılır, seslendirilir, hizalanır.

---

## 6. Sadeleştirme

| Kaldırılan / Birleşen | Yerine |
|---|---|
| `blueprint` modu (MP4 üstüne basma) | Kaynak yalnızca analiz; tek üretim modu = reçete tabanlı |
| "Şablon Çıkart" → taban video kaydetme | "Format Çıkar" → Reçete kartı (kaynak video referans olarak saklanır, render'a girmez) |
| `original_shorts_builder` + `channel_storyboard /analyze` + Aşama 21'deki ayrı "otonom motor" | Tek **Üretim Hattı** servisi |
| Stüdyoda dağınık "AI Kurgu Üret / Seslendir / Görsel Üret" butonları | Üstte tek **Prompt Çubuğu** (üret + düzenle); manuel kontroller "Gelişmiş" altında kalır |
| Kanal ekranında üretim akışı sekmelere dağınık | **Kanal Ana Ekranı = Prompt kutusu + Format seçici + son üretimler**; Prototip/Analitik/Tablolar destek ekranı olarak kalır |

---

## 7. Gerçekçi Sınırlar ve Riskler

> [!WARNING]
> **Finans doğruluğu ve yasal sorumluluk:** LLM güncel piyasa verisini uydurabilir. Araştırma aşaması **kaynak göstermeyen iddiayı senaryoya alamaz**; her videoya "yatırım tavsiyesi değildir" ibaresi zorunlu. Yayın öncesi son kontrol yine sende olmalı.

> [!WARNING]
> **Oyun görüntüsü telifi:** Başkalarının YouTube videolarından oyun görüntüsü kesmek telif ihlali riskidir. Editör kalitesindeki oyun içeriği için **kendi oyun kayıtların** medya havuzuna girmeli; sistem onları otomatik keser.

- **Maliyet / süre:** Video başına birden çok LLM çağrısı + TTS + görsel üretim. AI video (Veo) en pahalı kalem — varsayılan kapalı, sadece kanca için açılabilir.
- **API anahtarları:** Araştırma (Gemini grounding) ve stok video için anahtar gerekir; yoksa sistem yerel yedeğe düşer ve bunu açıkça söyler.
- **JS bütçesi:** `run_bench.py` toplam JS'i ölçüyor (`498.2 / 500 KB`). Prompt çubuğu + üretim ekranı bu bütçeye **sığmaz**; ya katı diyet ya da bütçe revizyonu kararı gerekiyor.
- **"Her gün otomatik":** Masaüstü uygulaması açık değilken iş çalışmaz. Zamanlama için uygulama açıkken iç zamanlayıcı, kapalıyken Windows Görev Zamanlayıcı ayrı bir aşamadır.

---

## 8. Onaylı Yol Haritası (Stitch-Uyarlı İki Ekranlı UX + Otonom Üretim)

- **Ekran 1 (`Üretim Stüdyosu` Girişi — Stitch Ana Ekran Uyarlaması, Hustler 60-30-10 Aydınlık Tema):** Sol `Projelerim | Formatlarım` + arama; ortada noktalı tuval üzerinde büyük Prompt Kutusu (`+ Referansla Başla`, `+ Boş Proje`, `Shorts 9:16`, Format/Süre/Mod seçicileri, `↑`); altta `İlham mı lazım?` yatay kart rafı.
- **Ekran 2 (`Üretim Çalışma Alanı` — Stitch Editör Uyarlaması):** Sol sürekli AI Yönetmen sohbet & adım/değişiklik özeti paneli (*"Neler değişti?"* + altta *"Ne değiştirelim?"* kutusu); ortada 9:16 canlı video önizleme + sahne akış kartları + altta daraltılabilir 5 katmanlı Pro NLE Zaman Çizelgesi; sağda ince yüzer araç çubuğu (`Senaryo/Ses`, `Havuz`, `Altyazı`, `Reçete/Kaynaklar`, `Zaman Çizelgesi`).

| Aşama | Kapsam | Bitti sayılması için |
|---|---|---|
| **21A — Kanal Sadeleştirme + Stitch Giriş** | `Analitik` \| `Tablolar` \| `Üretim Stüdyosu` 3 sekme, tam genişlik dağılım, Stitch-uyarlı `ChannelStudioHub` (Ekran 1), bütçe `560/170 KB` | Kanala girince `Prototip`/`Şablonlar` yok; `Üretim Stüdyosu` Stitch düzeninde açılır, prompt ile Stüdyo başlar |
| **21B — Reçete Çekirdeği** | `blueprint` üretimden emekli, kaynak MP4/ses render'a girmez, `FormatRecipe` sökümü + `+ Referansla Başla` → `Formatlarım` | Kaynak MP4'ten kopyalamasız reçete çıkar → yeni video render komutunda kaynak MP4 yok |
| **22 — Stitch Çalışma Alanı (Ekran 2) + Üretim Hattı** | Sol AI Yönetmen sohbet paneli + orta tuval + daraltılabilir NLE + sağ yüzer araçlar; Brief → Evrensel Gemini Search Grounding → Senarist → Yönetmen → Ses (`Job` + SSE) | Herhangi bir nişteki kanalda tek cümle yaz → canlı adımlarla Ekran 2'de izlenebilir taslak hazır olur |
| **23 — Evrensel Görsel Kaynak Katmanı** | Kanal havuzu otomatik kesme, genel amaçlı veri/karşılaştırma kartı, opsiyonel Pexels stok video, AI görsel, opsiyonel Veo kanca | AI slaytı yerine havuz klipleri / veri kartları / hareketli stok videolarla editör kalitesi |
| **24 — Eleştirmen + Sohbetten Anlık Düzenle** | 6 eksenli rubrik + otomatik 2. geçiş; sol sohbetten *"3. sahneyi komik yap"* → spec yaması → seçici yeniden üretim + *"Neler değişti?"* + Undo | Sadece istenen sahne yenilenir, kalite skoru ve değişiklik özeti görünür |
| **25 — Kanal Otomasyonu** | Kanal başına periyodik brief + zamanlayıcı + taslak bildirimi | Belirlenen saatte taslak hazır bekler |
