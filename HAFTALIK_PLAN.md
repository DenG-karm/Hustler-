# HUSTLER v1.1 — MİMARİ KRİTİKLİK SIRALI MASTER YOL HARİTASI VE GÖREV YÖNERGESİ (HAFTA 5 – HAFTA 8)

> **MİMARİ ANAYASA VE İŞLEYİŞ KURALI (CODER & TESTER AJANLARI İÇİN ZORUNLU):**
> 1. **Tek Stüdyo Mimarisi (Single Production Studio):** Uygulamada video üretimi yapılan **tek çalışma alanı** `ShortsProductionStudio.tsx` bileşenidir. Eski 6 adımlı vitrin akışı (`FlowContainer` altındaki `AudioScreen`, `AssetsScreen`, `PreviewScreen`, `RenderScreen`) kaldırılarak tüm üretim akışı Tek Stüdyo üzerinde birleştirilir.
> 2. **Sıfır Yeni Paket:** `npm install`, `pnpm add`, `uv add`, `cargo add` kesinlikle yasaktır. Yalnızca mevcut standart kütüphaneler ve kurulu paketler (`windows = "0.62"` vb.) kullanılır.
> 3. **Sıfır Sahte Veri / Sıfır Tip İhlali:** `_DUMMY_MP4` gibi sahte dosya üretimi, `# type: ignore`, `Any`, `any`, `@ts-ignore` ve `[key: string]: unknown` kullanımı yasaktır.
> 4. **Her Görev Sonu Zorunlu Derleyici Kapıları:**
>    - Backend: `uv run ruff check services/ tools/ --select C901 --config "lint.mccabe.max-complexity = 10" && uv run mypy --strict services/core/hustler/`
>    - Frontend: `pnpm --filter desktop exec tsc -b && pnpm --filter desktop test -- --run`
>    - Güvenlik & Bütçe: `uv run python tools/security/static_audit.py && uv run python tools/bench/run_bench.py` (`Raw JS <= 500.0 KB`, `Gzip <= 150.0 KB`)

---

## MİMARİ KRİTİKLİK SIRALAMASI ÖZET TABLOSU

| Kritik Seviye | Faz / Hafta | Mimari Odak | Neden Bu Sırada? |
| :--- | :--- | :--- | :--- |
| **KRİTİK SEVİYE 1 (P0 - Bloklayıcı UX & Bundle)** | **HAFTA 5** | **Tek Stüdyo Konsolidasyonu (`ShortsProductionStudio`) & NLE Ergonomi Bütünlüğü** | JS bundle bütçesi `491.08 / 500.0 KB` sınırındadır (`8.92 KB` marj). Önce iki rakip üretim ekranı (`FlowContainer` vs `Studio`) tek stüdyoda birleştirilmeli ve mükerrer UI kontrolleri silinerek hem tasarım kopukluğu çözülmeli hem de ~35–45 KB bundle alanı açılmalıdır. |
| **KRİTİK SEVİYE 2 (P0 - Sistem Dürüstlüğü & Masaüstü)** | **HAFTA 6** | **Sıfır Sahte Dosya (`_DUMMY_MP4` Tasfiyesi) & Saf Rust Yerel Dosya/Pano Köprüsü** | Tek Stüdyo kurulduktan sonra stüdyonun medya seçimi (Base64 RAM yerine yerel dosya yolu), MP4 dışa aktarma (`Farklı Kaydet`) ve hata yönetimi (`422/503` + Toast) gerçek masaüstü seviyesine çıkarılmalıdır. |
| **KRİTİK SEVİYE 3 (P1 - Veri Bütünlüğü)** | **HAFTA 7** | **Stüdyo Ayarları ve AI Hafızasının Tam SQLite Kalıcılığı** | Stüdyodaki `audio_mix`, `mode`, `subtitle_style`, `has_original_audio`, `auto_ducking` ve `ai_summary` verileri `localStorage` geçiciliğinden kurtarılıp SQLite veritabanına bağlanmalıdır. |
| **KRİTİK SEVİYE 4 (P2 - Ölçeklenebilirlik & SLA)** | **HAFTA 8** | **Monolit Bölme, Varlık Diyeti (`6 MB` PNG → `< 50 KB`) & Gerçek 60sn SLA Kanıtı** | 1.500+ satırlık dosyalar alt modüllere bölünmeli, kurulum paketindeki çift 3 MB logo optimize edilmeli ve 30–60 saniyelik gerçek Shorts videosu ile 15 dk SLA kapısı doğrulanmalıdır. |

---

# HAFTA 5 (KRİTİK SEVİYE 1): TEK STÜDYO KONSOLİDASYONU VE BÜTÜNLEŞİK NLE ERGONOMİSİ

### GÖREV 5.1 — Tek Stüdyo Mimarisi: `FlowContainer` Vitrin Ekranlarının Tasfiyesi ve Çalışma Alanının Tekleştirilmesi
- **Mimari Gerekçe:** Uygulamada aynı işi yapmaya çalışan iki kopuk dünya vardır: üst menüdeki eski 6 adımlı akış (`FlowContainer.tsx` -> `ScriptScreen`, `AudioScreen`, `AssetsScreen`, `PreviewScreen`, `RenderScreen`) ve `ChannelsScreen.tsx` içindeki gerçek `ShortsProductionStudio.tsx`. Üstelik 6 adımlı akışın sonunda çağrılan render rotası (`pipeline.py`) gerçek sahneleri değil, 2 adet sabit PNG dosyasını (`4.0 sn`) birleştirmektedir. Tüm çalışma alanı **Tek Stüdyo (`ShortsProductionStudio.tsx`)** altında birleştirilecektir.
- **Coder Ajanı Direktifi:**
  1. `apps/desktop/src/App.tsx`:
     - `activeTab === 'pipeline'` dalındaki `<FlowContainer />` kullanımını kaldır; `activeView` olarak `'pipeline'` tetiklendiğinde kullanıcıyı doğrudan `'channels'` (Kanal ve Üretim Stüdyosu çalışma alanı) görünümüne yönlendir.
  2. `apps/desktop/src/components/channels/ChannelsScreen.tsx`:
     - Kanal fikir listesinden veya "Üretime Geç / Stüdyoda Aç" aksiyonlarından eski 6 adımlı akışa (`setActiveView('pipeline')`) geçiş yapan tüm noktaları doğrudan `ShortsProductionStudio` açacak (`selectedTemplate` / yeni şablon oluşturup stüdyoyu aktif edecek) şekilde bağla.
  3. Ölü/Mükerrer Bileşen Tasfiyesi (Bundle Diyeti):
     - Artık hiçbir yerden çağrılmayan eski akış ekranlarını (`FlowContainer.tsx`, `FlowStepper.tsx`, `AudioScreen.tsx`, `AssetsScreen.tsx`, `PreviewScreen.tsx`, `RenderScreen.tsx`, `ScriptScreen.tsx`), kullanılmayan `TemplateManager.tsx` (`src/components/templates/TemplateManager.tsx`, `src/lib/templates.ts`) ve tek-tema mimarisinde işlevsiz kalan `src/theme/ThemeContext.tsx` dosyalarını kaldır (veya yalnızca aktif kullanılan yardımcı fonksiyonları koru).
     - İlgili birim testlerini (`src/test/flow-e2e.test.tsx`, `src/test/template-manager.test.ts`, `src/theme/ThemeContext.test.tsx`) Tek Stüdyo (`ShortsProductionStudio`) akışını test edecek şekilde güncelle/temizle.
- **Tester Ajanı Doğrulama Kriterleri:**
  - `pnpm --filter desktop exec tsc -b` -> `0 hata`.
  - `pnpm --filter desktop test -- --run` -> Tüm test dosyaları `PASS` (`act(...)` uyarısı olmadan).
  - `uv run python tools/bench/run_bench.py` -> Raw JS bundle boyutunun `491.08 KB`'dan **`<= 465.0 KB`** seviyesine düştüğünü doğrula.

---

### GÖREV 5.2 — Stüdyo Kabuk Bütünlüğü ve Mükerrer Kontrollerin (3x Mikser, 2x İndirme, 2x AI Chat) Tasfiyesi
- **Mimari Gerekçe:** `ShortsProductionStudio.tsx` içinde aynı ayarlar 2–3 farklı yerde tekrarlanmakta, bu da hem kullanıcıda kopukluk hissi yaratmakta hem de üst barı 12 farklı elemanla sıkıştırmaktadır.
- **Coder Ajanı Direktifi (`apps/desktop/src/components/channels/ShortsProductionStudio.tsx`):**
  1. **Üst Bar Sadeleştirmesi (`#L624-L685`):**
     - Üst bardaki mükerrer `SRT`, `Paket TXT` ve `WAV` indirme butonlarını (`#L638-L644`) kaldır (bu butonlar yalnızca `4. Ritim & İndir` sekmesinde kalacaktır).
     - Üst barda sol tarafta yalnızca `← Kanallara Dön`, `Kanal Adı / Proje Başlığı` ve `Durum Rozeti`; sağ tarafta ise `AI Asistan`, `540p | 1080p` seçici, `Dışa Aktar (Render)` ve `Sonucu Oynat` butonları yer alsın.
  2. **Tekil Ses & Mikser Merkezi (`#L850-L884`, `#L1256-L1292`, `#L1560-L1582`):**
     - Alt Timeline içindeki mükerrer `Mikser` butonunu ve açılır çekmecesini (`showAudioMixer` state'i ve `#L1560-L1582` arasındaki 3 slider bloğunu) tamamen kaldır.
     - Ses seçimi, TTS üretimi, `Şablon Müzik Seviyesi`, `ElevenLabs Ses Seviyesi`, `Oynatma Hızı` ve `Auto-Ducking` kontrollerinin tek merkezi `3. Altyazı & Ses` sekmesi olsun (`1. Senaryo` sekmesinde yalnızca hızlı `Seslendir (TTS)` tetikleyicisi kalsın).
  3. **Tekil AI Asistanı (`#L645-L648`, `#L886-L923`):**
     - `1. Senaryo` sekmesinin altındaki gömülü ikinci `AI Kurgu Danışmanı` sohbet kartını (`#L886-L923` ve ilgili `aiChatInput`/`aiChatReply`/`isAiChatLoading` yerel state'lerini) kaldır; üst bardaki `AI Asistan` butonu uygulamanın ana `HustlerAiWidget` panelini (`hustler:toggle-ai`) açıp kapatsın.
- **Tester Ajanı Doğrulama Kriterleri:**
  - `ShortsProductionStudio.tsx` içinde `showAudioMixer` ve gömülü ikinci AI chat state'lerinin tamamen kalktığını doğrula.
  - `pnpm --filter desktop exec tsc -b && pnpm --filter desktop test -- --run` -> `PASS`.

---

### GÖREV 5.3 — Sahne, Timeline ve 9:16 Tuval Tam Senkronizasyonu + `2. Sahne & FX` Öncelik Hiyerarşisi
- **Mimari Gerekçe:** Şu an `activeIdx` (9:16 önizlemeyi besleyen zaman bazlı indeks) ile `selectedSceneIdx` (sol paneli besleyen seçim indeksi) birbirinden kopuktur. Ayrıca `2. Sahne & FX` sekmesinde 22 adet Geçiş/Kamera Efekti butonu en üstte yer aldığı için kullanıcı en temel işlem olan **Sahne Medyası (`SlotMediaPicker`) ve Sahne Altyazısı** alanlarına ulaşmak için sürekli kaydırma yapmak zorunda kalmaktadır.
- **Coder Ajanı Direktifi (`apps/desktop/src/components/channels/ShortsProductionStudio.tsx`):**
  1. **Tam Senkron (`selectedSceneIdx` ↔ `activeIdx`):**
     - Kullanıcı alt Timeline üzerinde bir sahneye tıkladığında, zaman çubuğunu sürüklediğinde (`onPointerSeek`) veya sol panelden bir sahne seçtiğinde hem `selectedSceneIdx` hem de `time` (ilgili sahnenin başlangıç saniyesine) birlikte güncellensin.
     - Video oynatılıyorken (`playing === true`) `activeIdx` değiştikçe `selectedSceneIdx` de otomatik olarak `activeIdx` değerini takip etsin; video duraklatıldığında (`playing === false`) 9:16 önizleme her zaman `slots[selectedSceneIdx]` sahnesini göstersin.
  2. **`2. Sahne & FX` Sekmesi Öncelik Hiyerarşisi (`#L934-L1152`):**
     - Sekme 2'nin içindeki kontrol sırasını yukarıdan aşağıya şu şekilde yeniden diz:
       1. **Sahne Medyası & Kadraj (`SlotMediaPicker` + `Tam Doldur / Sığdır` + Bölünmüş Ekran seçici)** — En üstte, kaydırma yapmadan doğrudan görünür!
       2. **Sahne Altyazısı (`subtitle_text`) & AI Görsel Promptu (`visual_prompt` + `AI ile Yeniden Üret`)**.
       3. **Geçiş (`TRANSITIONS`) & Kamera Efekti (`MOTIONS`) & Orijinal Ses (`has_audio`)** — 22 adet açık buton ızgarası yerine yan yana **2 kompakt `<select>` açılır kutusu** (`Geçiş Efekti` ve `Kamera Hareketi`) + `Orijinal Sesi Koru` onay kutusu olarak tek bir kompakt kartta toplansın.
- **Tester Ajanı Doğrulama Kriterleri:**
  - `src/test/result-player.test.tsx` (veya `studio-helpers.test.ts`) içine sahne seçimi yapıldığında hem sol panelin hem 9:16 önizleme sahnesinin aynı sahneye senkronize olduğunu doğrulayan birim testi ekle ve çalıştır.
  - `pnpm --filter desktop exec tsc -b && pnpm --filter desktop test -- --run` -> `PASS`.

---

### GÖREV 5.4 — Engelsiz 9:16 WYSIWYG Önizleme Tuvali, Sürüklenebilir Altyazı ve Birleşik Timeline Transport Bar
- **Mimari Gerekçe:** 9:16 telefon önizlemesinin içindeki üst HUD rozetleri (`Geçiş: ... • Efekt: ...`) videoyu ve üst altyazıyı kapatmaktadır. Oynatma kontrolleri (`Başa Sar`, `Oynat`, `00:00`) ise Timeline'dan kopuk şekilde tuvalin altında havada asılı durmaktadır.
- **Coder Ajanı Direktifi (`apps/desktop/src/components/channels/ShortsProductionStudio.tsx`):**
  1. **Engelsiz 9:16 Tuval (`#L1396-L1462`):**
     - 9:16 video karesinin **içinde** yer alan `Sahne #X`, `Geçiş • Efekt • Kadraj` ve `Sığdır/Dolgu` rozetlerini (`#L1428-L1444`) video karesinin dışına, 9:16 telefon çerçevesinin hemen üstündeki ince bilgi şeridine (`h-7`) taşı. Video tuvali %100 temiz WYSIWYG kalsın.
  2. **Tuval Üzerinde Doğrudan Sürüklenebilir Altyazı (`yPct` Drag):**
     - 9:16 tuval üzerindeki altyazı katmanına (`#L1446-L1461`) `onPointerDown` / `onPointerMove` / `onPointerUp` ile dikey sürükleme desteği ekle: kullanıcı altyazıyı telefon ekranı üzerinde fareyle yukarı/aşağı sürüklediğinde `subtitleStyle.yPct` değeri (`Math.max(10, Math.min(90, ...))`) canlı güncellensin.
  3. **Birleşik Timeline Transport Bar (`#L1465-L1495`):**
     - Tuvalin altında havada asılı duran `Başa sar`, `Oynat/Duraklat` ve `00:00 / 00:15` kontrollerini (`#L1465-L1473`) kaldırıp doğrudan alt NLE Timeline'ın üst başlık çubuğunun (`#L1478-L1494`) orta/sol kısmına entegre et.
- **Tester Ajanı Doğrulama Kriterleri:**
  - `pnpm --filter desktop exec tsc -b && pnpm --filter desktop test -- --run` -> `PASS`.
  - `uv run python tools/security/static_audit.py && uv run python tools/bench/run_bench.py` -> `PASS`.

---

# HAFTA 6 (KRİTİK SEVİYE 2): SİSTEM DÜRÜSTLÜĞÜ (SIFIR SAHTE DOSYA) VE YEREL RUST MASAÜSTÜ KÖPRÜSÜ

### GÖREV 6.1 — Sahte 40-Bayt MP4 (`_DUMMY_MP4`) ve Sessiz Fallback'lerin Tasfiyesi
- **Mimari Gerekçe:** İndirme, yükleme veya FFmpeg başarısız olduğunda 40 baytlık bozuk MP4 yazıp `200 OK` dönmek `AGENTS.md` "sıfır sahte/mock veri" kuralını ihlal etmekte ve hatayı gizlemektedir.
- **Coder Ajanı Direktifi:**
  1. `services/core/hustler/api/routes/channels.py` (`#L695-L740`):
     - `_DUMMY_MP4` sabitini ve boş/hatalı durumda sahte MP4 yazan tüm blokları kaldır.
     - Boş dosya yüklemesinde `HTTPException(status_code=422, detail="Geçerli bir medya dosyası yüklenmedi.")`, `yt-dlp` klonlama hatasında `HTTPException(status_code=503, detail="Kaynak video indirilemedi.")` döndür.
  2. `services/core/hustler/api/routes/pipeline.py` (`#L700-L790`):
     - FFmpeg bulunamadığında veya hata verdiğinde sahte MP4 yazıp `COMPLETED` dönen blokları kaldır; deterministik `HTTPException(status_code=503, detail="FFmpeg motoru kullanılamıyor veya render başarısız oldu.")` fırlat.
  3. `apps/desktop/src/components/channels/ChannelsScreen.tsx` (`#L500-L610`, `#L910-L920`):
     - Klonlama/yükleme çöktüğünde `assets/video/hook.mp4` ile sahte şablon oluşturan fallback kodunu kaldır; hatayı `addToast` ile kullanıcıya net bir hata bildirimi olarak göster.
- **Tester Ajanı Doğrulama Kriterleri:**
  - `services/core/hustler/` altında `_DUMMY_MP4` aramasının `0` sonuç döndürdüğünü doğrula.
  - `uv run pytest tests/ -v` ve `uv run mypy --strict services/core/hustler/` -> `PASS`.

---

### GÖREV 6.2 — Saf Rust (`windows = "0.62"`) ile Yerel Dosya Aç, Farklı Kaydet ve Pano Komutları
- **Mimari Gerekçe:** Tauri tarafında `plugin:dialog`, `plugin:fs` ve `plugin:clipboard` kurulu olmadığı için dosya seçme/kaydetme ve pano çağrıları hata verip düşmektedir. Yeni paket eklemeden mevcut `windows = "0.62"` crate'i ile yerel Windows API köprüsü kurulacaktır.
- **Coder Ajanı Direktifi:**
  1. `apps/desktop/src-tauri/Cargo.toml`:
     - Mevcut `windows = { version = "0.62", features = [...] }` satırına gerekli Win32 özelliklerini (`Win32_UI_Shell`, `Win32_UI_Shell_Common`, `Win32_System_Com`, `Win32_System_DataExchange`, `Win32_System_Memory`) ekle (yeni crate ekleme!).
  2. `apps/desktop/src-tauri/src/lib.rs`:
     - `pick_media_file(extensions: Vec<String>) -> Result<Option<String>, String>`: Yerel dosya seçici açıp seçilen dosyanın mutlak yolunu döndüren Tauri komutu.
     - `save_output_file(source_path: String, suggested_name: String) -> Result<Option<String>, String>`: Yerel "Farklı Kaydet" penceresi açıp render edilen MP4/SRT/WAV dosyasını hedef yola `std::fs::copy` ile kopyalayan Tauri komutu.
     - `copy_text_native(text: String) -> Result<(), String>`: Yerel pano üzerinden metin kopyalayan Tauri komutu.
     - Her 3 komutu `tauri::generate_handler![...]` içine kaydet ve birim testlerini ekle.
- **Tester Ajanı Doğrulama Kriterleri:**
  - `cargo test --manifest-path apps/desktop/src-tauri/Cargo.toml --target-dir target/cargo-audit --lib` -> `PASS`.
  - `uv run python tools/security/static_audit.py` -> `PASS`.

---

### GÖREV 6.3 — Base64 RAM Yüklemesinin Kaldırılması ve Yerel Dosya/Pano Entegrasyonu
- **Mimari Gerekçe:** Büyük video dosyalarını `<input type="file">` + `FileReader.readAsDataURL` ile Base64'e çevirip RAM'e almak büyük videolarda bellek şişmesine yol açmaktadır.
- **Coder Ajanı Direktifi:**
  1. `apps/desktop/src/lib/ipc.ts` ve `apps/desktop/src/lib/clipboard.ts`:
     - `pickMediaFile`, `saveOutputFile` ve `copyTextNative` sarmalayıcılarını `invoke` üzerinden bağla (test ortamında güvenli fallback korunsun).
  2. `apps/desktop/src/components/channels/ChannelsScreen.tsx` ve `ShortsProductionStudio.tsx`:
     - Medya seçiminde `pickMediaFile` ile doğrudan yerel dosya yolu seçip backend'e yerel yol/stream olarak ilet; `ResultPlayerModal` içine `Bilgisayara Farklı Kaydet` (`saveOutputFile`) butonu ekle.
- **Tester Ajanı Doğrulama Kriterleri:**
  - `pnpm --filter desktop exec tsc -b && pnpm --filter desktop test -- --run` -> `PASS`.

---

# HAFTA 7 (KRİTİK SEVİYE 3): STÜDYO AYARLARI VE AI HAFIZASININ TAM SQLITE KALICILIĞI

### GÖREV 7.1 — Şablon Stüdyosu Ayarlarının (`audio_mix`, `mode`, `subtitle_style`, `auto_ducking`) SQLite Kalıcılığı
- **Mimari Gerekçe:** `updateActiveTemplate` şu an sunucuya yalnız başlık, süre ve sahneleri göndermekte; ses mikseri, altyazı stili ve çalışma modu yalnız `localStorage`'da tutulduğu için önbellek temizlendiğinde kaybolmaktadır.
- **Coder Ajanı Direktifi:**
  1. `services/core/hustler/db/schema.sql` ve `services/core/hustler/api/routes/channels.py`:
     - `channel_templates` tablosuna `mode`, `audio_mix_json`, `subtitle_style_json`, `has_original_audio`, `auto_ducking` sütunlarını (mevcut veritabanları için idempotent `ALTER TABLE` migrasyonu ile) ekle.
     - `GET` ve `PATCH /api/v1/channels/{channel_id}/templates/{template_id}` Pydantic modellerini bu alanları tam tipli okuyup yazacak şekilde genişlet (`reader = await self.db.get_reader()` / `await self.db.execute_write(...)` kurallarına tam uyumla).
  2. `apps/desktop/src/components/channels/ChannelsScreen.tsx` ve `ShortsProductionStudio.tsx`:
     - Stüdyodaki `audio_mix`, `mode`, `subtitle_style`, `has_original_audio`, `auto_ducking` değişikliklerini `updateActiveTemplate` üzerinden SQLite'a kaydet; `localStorage` yan-yama anahtarlarını (`hustler_tpl_extra_*`) kaldır.
- **Tester Ajanı Doğrulama Kriterleri:**
  - `tests/test_channels.py` içine şablonun `audio_mix` ve `subtitle_style` ayarlarının `PATCH` sonrası `GET` ile SQLite'dan birebir döndüğünü doğrulayan test ekle ve çalıştır.
  - `uv run mypy --strict services/core/hustler/ && pnpm --filter desktop exec tsc -b` -> `PASS`.

---

### GÖREV 7.2 — Kanal AI Özeti (`ai_summary`) ve AI Sohbet Geçmişinin SQLite Kalıcılığı
- **Coder Ajanı Direktifi:**
  1. `channels` tablosuna `ai_summary` ve `ai_chat_json` alanlarını idempotent migrasyonla ekle; `channelSlice.ts` ve `HustlerAiWidget.tsx` içindeki `localStorage` bağımlılığını kaldırıp backend API üzerinden kalıcı hale getir.
- **Tester Ajanı Doğrulama Kriterleri:**
  - `uv run pytest tests/test_channels.py -v && pnpm --filter desktop test -- --run` -> `PASS`.

---

# HAFTA 8 (KRİTİK SEVİYE 4): MONOLİT BÖLME, VARLIK DİYETİ VE GERÇEK 60SN SLA KANITI

### GÖREV 8.1 — Frontend & Backend Monolit Dosyalarının Modülerleştirilmesi
- **Coder Ajanı Direktifi:**
  1. `ShortsProductionStudio.tsx` (`1.591` satır) dosyasını `apps/desktop/src/components/channels/studio/` altında `StudioHeader.tsx`, `StudioSceneInspector.tsx`, `StudioPreviewStage.tsx` ve `StudioTimeline.tsx` alt bileşenlerine ayır (her dosya `< 450` satır).
  2. `ChannelsScreen.tsx` (`1.828` satır) içindeki serbest çalışma masası ve modal bileşenlerini alt dosyalara ayır.
  3. `services/core/hustler/api/routes/channels.py` (`1.764` satır) dosyasını sorumluluklarına göre alt modüllere böl (`lint.mccabe.max-complexity = 10` kuralına tam uyum).
- **Tester Ajanı Doğrulama Kriterleri:**
  - `uv run ruff check services/ tools/ --select C901 --config "lint.mccabe.max-complexity = 10"` -> `PASS`.
  - `pnpm --filter desktop exec tsc -b && pnpm --filter desktop test -- --run` -> `PASS`.

---

### GÖREV 8.2 — 6 MB Çift PNG Logo Optimizasyonu ve `mypy.ini` İç Modül Sıkılaştırması
- **Coder Ajanı Direktifi:**
  1. `apps/desktop/src/assets/` altındaki 3.05 MB'lık `HustlerLogo.png` ve `HustlerMark.png` dosyalarını tek bir optimize görsele (`< 50 KB`) indir.
  2. `mypy.ini` içindeki iç modül `disallow_any_explicit = False` muafiyetlerini temizleyerek tam tip güvenliğini sağla.
- **Tester Ajanı Doğrulama Kriterleri:**
  - `uv run mypy --strict services/core/hustler/` -> `0 hata`.
  - `dist/` çıktısında 3 MB'lık PNG kalmadığını doğrula.

---

### GÖREV 8.3 — Gerçek 30–60 Saniyelik Shorts Kurgusu ile 5 Koşuluk SLA Ölçümü ve Doküman Senkronu
- **Coder Ajanı Direktifi:**
  1. `tools/release/verify_v1_release.py` ve `tools/release/timed_runs_report.json` ölçümünü 6 sahneli, TTS sesli, 30–60 saniyelik gerçek `TimelineCompiler` Shorts üretimiyle çalıştır (`<= 900 sn` SLA).
  2. `AGENTS.md` (`Raw JS <= 500.0 KB` senkronu) ve `ARCHITECTURE_MAP.md` (Tek Stüdyo mimarisi ve yeni modül ağacı) belgelerini güncelle.
- **Tester Ajanı Doğrulama Kriterleri:**
  - `uv run python tools/release/verify_v1_release.py` -> `[PASSED] YAYINA HAZIR (5/5)`.
  - Tüm 9 derleyici, güvenlik, test ve bütçe kapısının %100 yeşil olduğunu doğrula.

---

# HAFTA 9 (ÜRETİM ÖNCESİ EKSİK KAPATMA PAKETİ): TARAYICI AÇMA KÖPRÜSÜ, PROTOTİP EŞİTLİĞİ VE ÇEKİLEN KANAL ADI

### GÖREV 9.1 — Saf Rust (`Win32 ShellExecuteW`) ile Harici Tarayıcı Açma Köprüsü (`open_external_url`)
- **Mimari Gerekçe:** `Tablolar` sekmesindeki `<a href={v.url} target="_blank">` bağlantısı Tauri v2 masaüstü kabuğunda (`tauri-plugin-opener` olmadığı için) kullanıcının varsayılan tarayıcısını güvenilir şekilde açmamaktadır. Yeni paket eklemeden mevcut `windows = "0.62"` crate'i ile harici YouTube bağlantıları işletim sistemi tarayıcısında açılacaktır.
- **Coder Ajanı Direktifi:**
  1. `apps/desktop/src-tauri/Cargo.toml`:
     - Mevcut `windows = { version = "0.62", features = [...] }` listesine `"Win32_UI_WindowsAndMessaging"` özelliğini ekle (`ShellExecuteW` ve `SW_SHOWNORMAL` için; yeni crate ekleme!).
  2. `apps/desktop/src-tauri/src/lib.rs`:
     - `validate_external_url(raw: &str) -> Result<String, String>`: Yalnızca `https://` şemalı, kontrol karakteri/boşluk içermeyen ve güvenilir YouTube alan adlarına (`youtube.com`, `www.youtube.com`, `m.youtube.com`, `youtu.be`, `music.youtube.com`, `studio.youtube.com`) giden URL'lere izin ver.
     - `ipc::open_external_url(url: String) -> Result<(), String>`: Windows'ta `ShellExecuteW` (`"open"`) ile bağlantıyı varsayılan sistem tarayıcısında başlat; `tauri::generate_handler![...]` içine ekle ve `validate_external_url` için Rust birim testi yaz.
  3. `apps/desktop/src/lib/securityGuard.ts` ve `apps/desktop/src/lib/ipc.ts`:
     - `ALLOWED_IPC_COMMANDS` kümesine `'open_external_url'` ekle (`static_audit.py` IPC eşleşmesi için).
     - `ipc.ts` içine `export async function openExternalUrl(url: string): Promise<void>` yaz: Tauri çalışma zamanında (`__TAURI_INTERNALS__`) `secureInvoke('open_external_url', { url })`, test/tarayıcı ortamında ise `window.open(url, '_blank', 'noopener,noreferrer')` çağır.
- **Tester Ajanı Doğrulama Kriterleri:**
  - `cargo test --manifest-path apps/desktop/src-tauri/Cargo.toml --target-dir target/cargo-audit --lib` -> `PASS`.
  - `uv run python tools/security/static_audit.py` -> `4/4 PASS`.

---

### GÖREV 9.2 — `Tablolar` ve `Prototip` Kartlarında Aynı Format ("İzle ↗" Tarayıcı Yönlendirmesi + "Şablon Çıkart")
- **Mimari Gerekçe:** `Tablolar` sekmesindeki `İzle ↗` tıklaması masaüstü tarayıcısını `openExternalUrl` ile açmalı; `Prototip` (`ProtoCard`) kartlarında ise `globalUrl` alanı hesaplanmasına rağmen hiç render edilmemekte ve `Şablon Çıkart` aksiyonu eksik kalmaktadır.
- **Coder Ajanı Direktifi:**
  1. `apps/desktop/src/components/channels/ChannelWorkspaceCards.tsx`:
     - `VideoPerformanceTable`: Satırdaki `<a href={v.url} target="_blank">` yerine `onClick={() => void openExternalUrl(v.url!)}` çağıran `İzle ↗` düğmesine çevir (hata durumunda `addToast` veya sessiz olmayan uyarı göster).
     - `ProtoCard`: Alt aksiyon çubuğuna `Tablolar` ile aynı formatta **`İzle ↗`** (`openExternalUrl(proto.globalUrl)`) ve Shorts formatındaki doğrudan video kartları (`isShort && onCloneAsTemplate && !proto.globalUrl.includes('results?search_query=')`) için **`Şablon Çıkart`** aksiyonunu ekle (`Şablon Seç & Stüdyoda Üret` ana aksiyonunun yanında).
  2. `apps/desktop/src/components/channels/ChannelPrototypesTab.tsx` ve `apps/desktop/src/components/channels/ChannelsScreen.tsx`:
     - `ChannelPrototypesTabProps` içine `onCloneAsTemplate?: (proto: ProtoItem) => void` prop'unu ekle ve `ChannelsScreen.tsx` üzerinden `studio.handleCloneTemplateFromUrl(proto.globalUrl, () => setActiveWorkspaceTab('templates'), proto.globalTitle)` işleyicisine bağla.
- **Tester Ajanı Doğrulama Kriterleri:**
  - `result-player.test.tsx` veya `channels-ipc.test.ts` içine hem `VideoPerformanceTable` hem `ProtoCard` üzerinde `İzle ↗` tıklamasının `openExternalUrl` (doğru YouTube Shorts/Video URL'si) ve `Shorts` kartında `Şablon Çıkart` aksiyonunu tetiklediğini doğrulayan Vitest testleri ekle.
  - `pnpm --filter desktop exec tsc -b && pnpm --filter desktop test -- --run` -> `PASS`.

---

### GÖREV 9.3 — `Prototip → Shorts` Ekranında Sabit `'Kanal'` Etiketi Yerine Çekilen Kanal Adının Gösterilmesi
- **Mimari Gerekçe:** `globalPrototypes.ts` içinde kanalın kendi Shorts/Videoları işlenirken `v.published_text || 'Kanal'` yazıldığı ve `_extract_tab_entries` (`channel_stats.py`) öğelere `channel_name` eklemediği için, Prototip ekranında `Shorts` filtresi seçildiğinde kaynak kanal adı yerine yalnızca `'Kanal'` görünmektedir. Benzer şekilde `ytsearch` (`discovery/service.py`) de `uploader_id` / `channel_url` handle bilgisini atlamaktadır.
- **Coder Ajanı Direktifi:**
  1. `services/core/hustler/services/channel_stats.py`:
     - `_extract_channel_sync` içinde temiz `effective_channel_name` üret (`info.get("channel") or info.get("uploader") or info.get("title")` ile `" - YouTube"` son ekini temizle; boşsa `base_url` içinden `@handle` / kanal slug'ını çıkar).
     - `_extract_tab_entries` içine `fallback_channel_name` parametresi ekle ve üretilen her `video`/`short` sözlüğüne `"channel_name": str(entry.get("channel") or entry.get("uploader") or entry.get("uploader_id") or fallback_channel_name or "").strip() or None` alanını yaz.
  2. `services/core/hustler/discovery/service.py`:
     - `_search_youtube_ytdlp_sync` içinde `channel_name` çözümlemesini `entry.get("channel") or entry.get("uploader") or entry.get("uploader_id")` ve gerekirse `channel_url`/`uploader_url` içindeki `@handle` parçasını alacak şekilde güçlendir.
  3. `apps/desktop/src/store/flowTypes.ts`, `apps/desktop/src/components/channels/globalPrototypes.ts` ve `apps/desktop/src/components/channels/ChannelWorkspaceCards.tsx`:
     - `RealVideoItem` arayüzüne `channel_name?: string | null` alanını ekle.
     - `GlobalViralPrototype` arayüzüne açık `sourceChannelName: string` alanını ekle; `deriveGlobalViralPrototypes` içinde sabit `'Kanal'` metnini tamamen kaldır (`own` öğelerde `v.channel_name || liveStats.channel_name || channelName`, niş/arama öğelerinde `bm.channel_name || i.channelName || 'YouTube Niş'`).
     - `ProtoCard` kartında her Shorts ve Video prototipinin üzerinde çekilen kanalın gerçek adını (`proto.sourceChannelName`) belirgin bir kanal etiketi/rozeti olarak göster.
- **Tester Ajanı Doğrulama Kriterleri:**
  - `tests/test_channels.py` veya `tests/test_discovery_service.py` içine Shorts tabından çekilen öğelerin `channel_name` taşıdığını doğrulayan birim testi ekle.
  - `apps/desktop/src/test/channels-store.test.ts` içine `liveStats.shorts` öğesinin `published_text` olmadan `deriveGlobalViralPrototypes` ile dönüştürüldüğünde `'Kanal'` yerine gerçek kanal adını (`sourceChannelName` ve `retentionBadge`) döndürdüğünü doğrulayan test ekle.
  - `uv run ruff check services/ tools/ --select C901 --config "lint.mccabe.max-complexity = 10" && uv run mypy --strict services/core/hustler/` -> `PASS`.
  - `pnpm --filter desktop exec tsc -b && pnpm --filter desktop test -- --run && uv run python tools/security/static_audit.py` -> `PASS`.
  - `pnpm --filter desktop build` ile `Raw JS <= 500.0 KB` ve `Gzip <= 150.0 KB` sınırlarının korunduğunu doğrula.

---

# HAFTA 10 (STÜDYO v2 MOTORU): 3-KANAL GERÇEK ZAMANLI SES, PRO ALTYAZI & SQLİTE ŞABLON DNA'SI

> **MİMARİ HEDEF (Onaylı Maket: `hustler_studio_v2_mockup`):**
> Çekilen veya oluşturulan bir Shorts şablonunun **sesini, arka plan müziğini (BGM), geçiş SFX'lerini, kelime-grubu/karaoke altyazısını, eski gömülü yazı maskesini ve sahne sürelerini** kullanıcının tam kontrolüne vermek; hem canlı 9:16 önizlemede hem `TimelineCompiler` renderında %100 gerçek zamanlı ve senkron çalıştırmak. (Ekstra API anahtarı zorunlu değildir.)

### GÖREV 10.1 — SQLite Veritabanı Genişletmesi (`channel_media_assets` + Şablon DNA/BGM) & `useChannelTemplates` Yaşam Döngüsü Sertleştirmesi
- **Mimari Gerekçe:** Bağımsız BGM, geçiş SFX'leri, genişletilmiş altyazı stilleri ve tersine mühendislik DNA'sı SQLite WAL üzerinde kalıcı olmalı; ayrıca paralel testte (`result-player.test.tsx:550`) yakalanan `useChannelTemplates.ts` unmount `saveTimerRef` sızıntısı ve ardışık güncelleme (`selectedShortsTemplate` closure) ezilmesi kalıcı olarak kapatılmalıdır.
- **Coder Ajanı Direktifi:**
  1. `services/core/hustler/storage/channels.py`:
     - `channel_templates` tablosuna idempotent `_migrate_columns` ile `bgm_path TEXT NOT NULL DEFAULT ''` ve `template_dna_json TEXT NOT NULL DEFAULT '{}'` sütunlarını ekle; `ChannelTemplate` dataclass (`bgm_path`, `template_dna`) + `to_dict()`, `create_template()`, `update_template()` ve `SELECT` sorgularına bağla.
     - `_parse_audio_mix` içine geri uyumlu yeni alanları ekle (`bgm`: 0..100 varsayılan `35`, `sfx`: 0..100 varsayılan `80`, `duck_level`: 0.1..0.8 varsayılan `0.2`, `suppress_vocals`: `bool`, `bgm_offset_sec`: `float`, `bgm_fade_in`: `float`, `bgm_fade_out`: `float`).
     - `_parse_subtitle_style` / yeni `_parse_template_dna` yardımcılarını strict tipli yaz (sıfır `Any` / sıfır `# type: ignore`).
     - Yeni ilişkisel tablo: `channel_media_assets` (`id TEXT PRIMARY KEY`, `channel_id TEXT NOT NULL`, `asset_kind TEXT NOT NULL`, `label TEXT NOT NULL`, `tags_json TEXT NOT NULL DEFAULT '[]'`, `file_path TEXT NOT NULL`, `duration_sec REAL NOT NULL DEFAULT 0.0`, `has_audio INTEGER NOT NULL DEFAULT 0`, `created_at REAL NOT NULL`) + `idx_assets_channel_kind` indeksi. `ChannelRepository` içinde `add_media_asset`, `list_media_assets`, `delete_media_asset` metotlarını yaz (`get_reader()` try/finally `close()`, `execute_write()` kurallarına tam uyum).
  2. `services/core/hustler/api/routes/channel_schemas.py` & `pipeline.py` (`StudioSubtitleStyle`):
     - `StudioSubtitleStyle` içine `words_per_cue: int = 1` (`0..4`), `active_color: str = ""`, `uppercase: bool = True`, `outline_px: int = 6`, `bg_alpha: int = 80`, `mask_source_caption: bool = False` alanlarını ekle.
     - `TemplateAudioMixPayload`, `TemplateSlotPayload` (`sfx`, `sfx_volume`, `media_offset_sec`), `TemplateCreateRequest`, `TemplateUpdateRequest` (`bgm_path`, `template_dna`) ve `TemplateTtsRequest` (`bgm_path`, `bgm_volume`, `sfx_volume`, `duck_level`, `suppress_vocals`, `bgm_offset_sec`, `bgm_fade_in`, `bgm_fade_out`, `mask_source_caption`) şemalarını güncelle.
  3. `apps/desktop/src/components/channels/useChannelTemplates.ts` & `apps/desktop/src/lib/ipc.ts`:
     - `useChannelTemplates.ts` içinde `useEffect(() => () => { if (saveTimerRef.current) clearTimeout(saveTimerRef.current) }, [])` temizliği ekle ve `updateActiveTemplate` içinde `selectedShortsTemplateRef.current` üzerinden art arda çağrıların önceki yamayı ezmesini engelle.
     - `ipc.ts` `openExternalUrl` fonksiyonunda tarayıcı/test dalında da `!/^https:\/\//i.test(clean)` güvenlik reddini uygula.
- **Tester Ajanı Doğrulama Kriterleri:**
  - `uv run ruff check services/ tools/ --select C901 --config "lint.mccabe.max-complexity = 10" && uv run mypy --strict services/core/hustler/` -> `PASS`.
  - `tests/test_channels.py` içine `bgm_path`, `template_dna`, genişletilmiş `subtitle_style`/`audio_mix` ve `channel_media_assets` CRUD testlerini ekle ve çalıştır.
  - `pnpm --filter desktop exec tsc -b && pnpm --filter desktop test -- --run src/test/result-player.test.tsx` -> `PASS`.

---

### GÖREV 10.2 — Pro `.ass` Altyazı Motoru (`AssDocument v2`) & Dahili Telifsiz SFX Üreticisi
- **Mimari Gerekçe:** Kullanıcı `1 Kelime (Hormozi)` dışında `2–3 Kelime` öbekleri veya `Tam Cümle` modunu seçebilmeli, aktif okunan kelimenin ayrı vurgulanmasını (`active_color`) kontrol edebilmeli ve ek indirme gerektirmeden tüm geçiş SFX'lerine (`Whoosh`, `Pop`, `Impact`, `Glitch`, `Riser`) anında erişebilmelidir.
- **Coder Ajanı Direktifi:**
  1. `services/core/hustler/generators/subtitle_generator.py`:
     - `SubtitleStyle` içine `words_per_cue`, `active_color`, `uppercase`, `outline_px`, `bg_alpha` ekle; `from_studio(...)` bu alanları ASS hex alfa (`bg_alpha` -> `&H{AA}000000&`), kontur ve karaoke rengine çevirsin.
     - `AssDocument.generate(words, style)`:
       - `words_per_cue == 1`: mevcut tek-kelime Hormozi akışı.
       - `words_per_cue in (2, 3)` veya `0` (cümle/pencere): `WordTiming[]` listesini grupla; grup penceresi boyunca tüm grup ekranda görünürken **yalnız o anda okunan kelime** `active_color` etiketiyle (`\c&H...&`) parlasın, diğer kelimeler `primary_color` ile gösterilsin (`uppercase=True` ise metin büyük harfe çevrilsin).
     - `word_timings_from_slots(slots)` yardımcı fonksiyonu ile kullanıcı bir sahnenin altyazısını elle güncellediğinde kelimelerin ilgili slotun `[start_sec, end_sec]` sınırlarına dağıtılmasını sağla.
  2. `services/core/hustler/generators/sfx_synthesizer.py` (yeni saf stdlib `wave` + `math` modülü — sıfır yeni paket!):
     - `ensure_sfx_pack(sfx_dir: Path = Path("assets/sfx")) -> dict[str, Path]`: Eksikse `whoosh.wav` (gürültü/frekans süpürme), `pop.wav`, `impact.wav`, `glitch.wav` ve `riser.wav` dosyalarını sentezleyip döndür.
     - `services/core/hustler/api/routes/channel_media.py`: `GET /api/v1/channels/sfx-pack` rotasıyla kullanılabilir SFX listesi ve yerel dosya yollarını sun.
- **Tester Ajanı Doğrulama Kriterleri:**
  - `AssDocument.generate` için `words_per_cue = 1, 2, 3, 0`, `active_color`, `uppercase` ve `bg_alpha` çıktısını doğrulayan birim testleri ekle.
  - `ensure_sfx_pack` için tüm 5 WAV dosyasının geçerli WAV başlığıyla üretildiğini doğrulayan birim testi ekle.
  - `uv run mypy --strict services/core/hustler/ && uv run ruff check services/ --select C901 --config "lint.mccabe.max-complexity = 10"` -> `PASS`.

---

### GÖREV 10.3 — 4-Katmanlı FFmpeg `TimelineCompiler` (BGM + Geçiş SFX + Vokal Bastırma + Eski Altyazı Maskesi)
- **Mimari Gerekçe:** Önizlemede ve dışa aktarımda BGM, geçiş SFX'leri, orijinal ses vokal filtresi ve Blueprint eski altyazı kapatma maskesi birebir FFmpeg filtergraph'ına derlenmelidir.
- **Coder Ajanı Direktifi (`services/core/hustler/generators/timeline_compiler.py` & `channel_render.py`):**
  1. `SlotClip` içine `sfx: str = "none"`, `sfx_volume: float = 0.8`, `media_offset_sec: float = 0.0` ekle. Video klip girişlerinde (`add_input`) video ve `media_offset_sec > 0` ise `-ss {media_offset_sec:.3f}` uygula.
  2. `AudioMixSpec` içine `bgm_path: str = ""`, `bgm_volume: float = 0.35`, `sfx_volume: float = 0.8`, `duck_level: float = 0.2`, `suppress_vocals: bool = False`, `bgm_offset_sec: float = 0.0`, `bgm_fade_in: float = 0.4`, `bgm_fade_out: float = 0.8` ekle.
  3. `_audio(...)` DAG güncellemesi:
     - `suppress_vocals=True` ise `[base_idx:a]` üzerine `pan=stereo|c0=c0-c1|c1=c1-c0,highpass=f=120` filtresi ekle.
     - `bgm_path` mevcut ve dosya diskte varsa döngülü giriş (`-stream_loop -1`) olarak ekle, fade-in/out uygula, varsa `[tpl]` ile `[bed]` olarak birleştirip `sidechaincompress` ile Voice Track geldiğinde `duck_level` hedefine bastır.
     - Slot sınırlarında (`start_sec > 0` ve `sfx != "none"`) `ensure_sfx_pack()` içinden gelen SFX dosyasını `adelay={ms}|{ms},volume={vol}` ile ekle (ducking dışı) ve son `amix` düğümüne bağla.
  4. Eski Altyazı Maskesi (`mask_source_caption: bool = False`, `caption_y_pct: int = 78`):
     - `Blueprint` modunda `mask_source_caption=True` ise `[bg]` üzerine `caption_y_pct` merkezli yarı-saydam koyu maske bandı (`drawbox=x=0:y=...:w=iw:h=ih*0.14:color=black@0.86:t=fill`) uygula, sonra `.ass` altyazıyı üstüne bas.
  5. `channel_render.py` içinde `_prepare_template_render` & `_build_template_cmd` güncellemelerini `slots` düzenlemeleri (elle değiştirilen altyazı metinleri dahil `.ass` senkronu), `bgm_path`, `sfx_pack` ve `mask_source_caption` ile tam bağla (`GraphValidator` + `C901 <= 10` uyumlu).
- **Tester Ajanı Doğrulama Kriterleri:**
  - `tests/test_timeline_compiler.py` içine BGM + Fade + Ducking, `adelay` SFX, `suppress_vocals` ve `mask_source_caption` testlerini ekle (AST derleme + gerçek FFmpeg render geçmeli).
  - `uv run pytest tests/test_timeline_compiler.py -v && uv run mypy --strict services/core/hustler/` -> `PASS`.

---

### GÖREV 10.4 — Tek Stüdyo v2 Ön Yüzü (Onaylı Maket): Pro Altyazı, 3-Kanal Gerçek Zamanlı Ses/SFX ve 5-Katmanlı Timeline
- **Mimari Gerekçe:** Kullanıcı [hustler_studio_v2_mockup](file:///C:/Users/Deniz/.gemini/antigravity/brain/c22bc4f8-9937-441e-aac1-33cc099ddb39/hustler_studio_v2_mockup_1794832926849.jpg) maketindeki tüm kontrolleri canlı önizlemede anlık görüp duyabilmelidir.
- **Coder Ajanı Direktifi (`apps/desktop/src/components/channels/` & `studio/`):**
  1. `channelTypes.ts` & `studioShared.tsx`: `SubtitleStyleConfig`, `ChannelShortsTemplate` (`bgmPath`, `templateDna`), `TemplateSlotItem` (`sfx`, `sfxVolume`, `mediaOffsetSec`) ve `AudioMix` (`bgm`, `sfx`, `duckLevel`, `suppressVocals`, `bgmOffsetSec`, `bgmFadeIn`, `bgmFadeOut`) tiplerini güncelle (`any` / `[key: string]: unknown` yasak!).
  2. `StudioStyleStatsTabs.tsx` (`3. Altyazı & Ses`):
     - **Pro Altyazı Stüdyosu:** `1 Kelime / 2-3 Kelime / Tam Cümle` butonları, `BÜYÜK HARF` kutucuğu, `Aktif Kelime Rengi` seçici, `Kontur Kalınlığı (px)` + `Kutu Opaklık (%)` kaydırıcıları ve **`Eski Altyazıyı Kapat (Maske Bandı)`** anahtarı.
     - **3-Kanal Gerçek Zamanlı Mikser:** `Konuşma (TTS)` seviye/hız, `Bağımsız BGM` (`pickMediaFile(['mp3','wav','m4a'])` ile ses seçme + seviye + Auto-Duck % + Kaldır), `Geçiş SFX` seviyesi & `Tüm Geçişlere Ata`, `Orijinal Şablon Sesi` + `Vokal Bastırıcı` onay kutusu.
  3. `StudioSceneInspector.tsx` (`2. Sahne & FX`): Her sahne için `Geçiş SFX` açılır listesi (`Yok / Whoosh / Pop / Impact / Glitch / Riser`) ve video medya için `Başlangıç Kırpma (sn)` alanı.
  4. `StudioPreviewStage.tsx` & `ShortsProductionStudio.tsx`:
     - **Gerçek Zamanlı Çok Kanallı Oynatım:** `<audio ref={bgmRef}>` (Auto-Ducking uygulanmış dinamik ses seviyesi ve `mix.speed` uyumu!) + sahne geçiş anında çalışan `sfxRef` çalar (`GET /api/v1/channels/sfx-pack` üzerinden yerel dosya URL'si).
     - **9:16 Tuval:** `maskSourceCaption` aktifse `yPct` hizasında yarı-saydam koyu maske bandı, çok-kelimeli öbekleme ve aktif kelime renk vurgusu (`activeColor`) canlı önizlenir.
  5. `StudioTimeline.tsx`:
     - Alt Timeline'ı maketteki **5 Katmanlı NLE Zaman Çizelgesine** yükselt: `Görsel`, `Geçiş / SFX` (SFX rozetli turuncu işaretçiler), `Altyazı`, `Konuşma (TTS)`, `BGM & SFX` katmanları.
     - Üst barda **`Sese Hizala`**, **`✂ Böl`** (aktif sahneyi ortadan bölüp yeni sahne ekler) ve seçili sahne için `-0.5s / +0.5s` süre uzatma/kısaltma kontrollerini ekle.
- **Tester Ajanı Doğrulama Kriterleri:**
  - `result-player.test.tsx` ve `studio-helpers.test.ts` içine Pro Altyazı ayarları (`wordsPerCue`, `maskSourceCaption`), BGM/SFX mikser güncellemeleri ve Timeline sahne bölme / `Sese Hizala` birim testlerini ekle.
  - `pnpm --filter desktop exec tsc -b && pnpm --filter desktop test -- --run && uv run python tools/security/static_audit.py` -> `PASS`.
  - `pnpm --filter desktop build` -> Raw JS `<= 500.0 KB`, Gzip `<= 150.0 KB`.

---

# HAFTA 11 (OTOPİLOT & TERSİNE MÜHENDİSLİK DNA'SI): PROTOTİPTEN TEK TIKLA ŞABLONA ÜZERİNE YAZMA

### GÖREV 11.1 — Gerçek Tersine Mühendislik DNA Çıkarımı (`deconstruct_template_video` v2)
- **Coder Ajanı Direktifi (`services/core/hustler/api/routes/channel_media.py`):**
  1. `deconstruct_template_video` (ve `from-url`) çalışırken `template_dna` çıkarımı yap: `avg_cut_sec`, `cuts_count`, transkriptten hesaplanan `wpm` (`words_per_cue` önerisi), `has_audio`, ve 3 örnek kareden Gemini Vision (anahtar tanımlıysa) veya deterministik Shorts safe-zone tahmininden `detected_caption_y_pct`, `caption_box_mode`, `has_burned_captions` üret.
  2. Klonlanan şablon veritabanına bu çıkarılan `template_dna` ve uyumlu `subtitle_style` (ve örnek `sfx` geçişleri) ile kaydedilsin.
- **Tester Ajanı Doğrulama Kriterleri:**
  - `tests/test_channels.py` içine URL/dosya klonlamada `template_dna` alanlarının doldurulduğunu ve Gemini anahtarı yokken deterministik fallback DNA üretildiğini doğrulayan test ekle.

---

### GÖREV 11.2 — Kanal Medya / B-Roll / BGM Havuzu (`channel_media_assets`) API ve Arayüzü
- **Coder Ajanı Direktifi:**
  1. `services/core/hustler/api/routes/channel_media.py`: `GET /api/v1/channels/{channel_id}/assets`, `POST /api/v1/channels/{channel_id}/assets` (yerel yol `source_path` + `asset_kind` + `label` + `tags`), `DELETE /api/v1/channels/{channel_id}/assets/{asset_id}` uç noktalarını ekle (`_validate_media_upload` yol/uzantı güvenlik kalkanıyla).
  2. `apps/desktop/src/components/channels/ChannelTemplatesTab.tsx` (veya hafif alt bileşen `ChannelMediaPoolCard.tsx`, `< 450` satır): Şablonlar sekmesinde kullanıcının kanalına tek tıkla B-Roll video/görsel ve BGM müzik ekleyip silebileceği **Kanal Medya & Müzik Havuzu** alanını oluştur.
- **Tester Ajanı Doğrulama Kriterleri:**
  - `tests/test_channels.py` ve `tsc -b` + `vitest` -> `PASS`.

---

### GÖREV 11.3 — Prototipten "Otopilot Üzerine Yazma" Orkestratörü & Opsiyonel Gemini AI Görsel Üretimi
- **Mimari Gerekçe:** Kullanıcı Prototip ekranında bir fikri (veya Shorts'u) seçtiğinde, beğendiği bir şablonu seçip tek tıkla senaryoyu, sahne promptlarını, seslendirmeyi, sahne sürelerini, BGM/SFX'i ve medya/görselleri otomatik üzerine yazarak **oynatılabilir hazır Stüdyo** elde etmelidir. (Ekstra Gemini API key zorunlu değildir; varsa opsiyonel AI görsel üretimi sunulur.)
- **Coder Ajanı Direktifi:**
  1. `services/core/hustler/api/routes/channel_autopilot.py` (yeni modüler rota; `channels.py` içine `include_router` ile bağla, `C901 <= 10`):
     - `POST /api/v1/channels/{channel_id}/autopilot` (`AutopilotRequest`: `topic`, `hook`, `source_url`, `template_id`, `mode`, `voice_id`, `bgm_asset_id`, `auto_assign_sfx`, `generate_images: bool = False`):
       1. `template_id` seçiliyse şablonun ritim, stil, BGM ve SFX ayarlarını kopyalayan yeni bir çalışma şablonu (veya `source_url` verilmiş + `clone_source=True` ise URL klon şablonu) oluşturur.
       2. Şablonun kesim sayısına ve sürelerine göre tüm sahneleri yeni `topic`/`hook` üzerine sıfırdan yazar (`_generate_mathematical_storyboard` / LLM).
       3. `TTS` üretir ve slot `start_sec`/`end_sec` sınırlarını gerçek konuşma süresine göre orantılı kalibre eder + `AssDocument` `.ass` dosyasını oluşturur.
       4. `broll` modunda boş slotları: önce `generate_images=True` ve `GEMINI_API_KEY` varsa opsiyonel Gemini Imagen API ile 9:16 PNG üreterek; yoksa `channel_media_assets` içindeki `broll_video`/`broll_image` havuzundan döndürerek (o da boşsa sahne başlığı + prompt özetli deterministik 9:16 koyu stüdyo kart PNG'si diske yazarak!) otomatik doldurur — böylece tek tık sonrası Render hemen hazırdır!
  2. `apps/desktop/src/components/channels/ChannelWorkspaceCards.tsx` (`ProtoCard`), `ChannelPrototypesTab.tsx` & `ChannelsScreen.tsx`:
     - `ProtoCard` üzerine **`Otopilot Üret`** düğmesi + temiz şablon/mod/BGM seçim modalı ekle (`GEMINI_API_KEY` varsa opsiyonel `"AI Görsel Üret"` kutucuğu göster, yoksa gizle/opsiyonel tut).
     - `main.py` ve `ARCHITECTURE_MAP.md` içine yeni modülü kaydet.
- **Tester Ajanı Doğrulama Kriterleri:**
  - `tests/test_channels.py` (veya `tests/test_autopilot.py`) içinde: API anahtarsız otopilot çağrısının şablon ritmi + TTS + kalibreli kesimler + havuz/kart medyası ile tam dolu şablon döndürdüğünü doğrula.
  - Tüm 9 derleyici, güvenlik (`static_audit.py`), test (`cargo test`, `pytest`, `vitest`), ve `vite build` + `run_bench.py` (`Raw JS <= 500.0 KB`, `Gzip <= 150.0 KB`) kapılarının %100 yeşil olduğunu doğrula.

---

# HAFTA 12 (TEKNİK BORÇ TASFİYESİ, HİJYEN VE CANLI TEST HAZIRLIĞI)

> **MİMARİ HEDEF:**
> Paketli yan sürecin (`hustler-sidecar`) Hafta 9–11 kodlarıyla güncellenmesi, kullanılmayan eski `flow_*` IPC yüzeyi ile boş klasörlerin tasfiyesi, `channel_media.py` (`563` satır) monolitinin `< 350` satıra bölünmesi ve kullanıcı canlı uygulama testine geçmeden önce tüm host test/yayın kapılarının tazelenmesi. (**Not:** Bu aşama sonunda `git commit` yapılmayacaktır.)

### GÖREV 12.1 — Sidecar Derleme Manifestosu (`build_sidecar.py`) & `.gitignore` Hijyeni
- **Mimari Gerekçe:** `apps/desktop/src-tauri/binaries/hustler-sidecar*.exe` dosyaları `13.11.2026` tarihinden kaldığı için paketli modda Hafta 9–11 rotalarını (`/autopilot`, `/assets`, `/sfx-pack`, DNA v2) içermez; ayrıca çalışma zamanında üretilen `assets/sfx/` dosyaları `.gitignore` dışında kaldığı için `git status` çıktısını kirletmektedir.
- **Coder Ajanı Direktifi:**
  1. `.gitignore` (`#L47-L49` civarı): Çalışma zamanında `ensure_sfx_pack()` tarafından üretilen `.wav` dosyaları için `assets/sfx/` girdisini ekle.
  2. `tools/build_sidecar.py` (`#L57-L67` `--hidden-import` listesi): Hafta 8–11 modüllerini ekle (`services.core.hustler.api.routes.channels`, `channel_schemas`, `channel_media`, `channel_storyboard`, `channel_render`, `channel_autopilot`, `services.core.hustler.storage.channels`, `services.core.hustler.services.channel_stats`, `channel_profile`, `channel_analytics`, `template_deconstructor`, `services.core.hustler.generators.timeline_compiler`, `subtitle_generator`, `sfx_synthesizer`, `ffmpeg_compiler`, `services.core.hustler.infrastructure.youtube_downloader`, `services.core.hustler.providers.transcript`).
  3. Host üzerinde `uv run python tools/build_sidecar.py` komutunu çalıştırarak `hustler-sidecar-x86_64-pc-windows-msvc.exe` ve `hustler-sidecar.exe` dosyalarını güncel kodla yeniden üret.

### GÖREV 12.2 — Ölü `flow_*` IPC Yüzeyi, Boş Klasörler ve `channel_media.py` Ayrıştırması
- **Mimari Gerekçe:** Frontend tüm çağrıları `proxy_request` üzerinden yaptığı için Rust/TS tarafındaki 11 eski `flow_*` komutu hiçbir bileşenden çağrılmamaktadır (`0` tüketici). Ayrıca `channel_media.py` (`563` satır) tersine mühendislik ve video analizi sorumluluklarını rota dosyasında taşımaktadır.
- **Coder Ajanı Direktifi:**
  1. **Boş Klasörler:** `apps/desktop/src/components/flow` ve `apps/desktop/src/components/templates` boş dizinlerini kaldır.
  2. **Kullanılmayan `flow_*` IPC Tasfiyesi:**
     - `apps/desktop/src-tauri/src/lib.rs`: `#L169-L301` (`flow_discovery_run` .. `flow_save_active_session`) fonksiyonlarını ve `#L1071-L1081` altındaki `tauri::generate_handler!` kayıtlarını kaldır.
     - `apps/desktop/src/lib/securityGuard.ts`: `#L170-L180` arasındaki `'flow_*'` girdilerini `ALLOWED_IPC_COMMANDS` kümesinden kaldır (`proxy_request`, `pick_media_file`, `save_output_file`, `copy_text_native`, `open_external_url`, `diagnostics_export_bundle`, `supervisor:*` ve `plugin:*` kalsın).
     - `apps/desktop/src/test/security.test.ts` (`#L150-L158`): Silinen `'flow_trigger_render'` ve `'flow_get_job_status'` yerine aktif komutları (`'proxy_request'`, `'pick_media_file'`, `'save_output_file'`, `'open_external_url'`) doğrulayacak şekilde güncelle.
  3. **`channel_media.py` Modülerleştirme (`563` -> `< 320` satır):**
     - Saf medya analizi/DNA v2 fonksiyonlarını (`_resolve_video_file`, `_probe_media_meta`, `_detect_scene_cuts`, `_slot_sfx_for_cut`, `_extract_sample_frames`, `_analyze_frames_vision`, `deconstruct_template_video_v2`, `deconstruct_template_video`, `default_template_slots`, `build_template_cues`) yeni `services/core/hustler/services/template_deconstructor.py` modülüne taşı (tam `--strict` tipli, `C901 <= 10`).
     - `channel_media.py` içinde `deconstruct_template_video`, `deconstruct_template_video_v2`, `default_template_slots`, `build_template_cues`, `_resolve_video_file` sembollerini geri uyumlu yeniden dışa aktar; `ARCHITECTURE_MAP.md` belgesine yeni modülü işle.
     - *(Bilinçli kapsam dışı: `pipeline.py` rotaları mevcut API/cancel/smoke testleri tarafından doğrudan kullanıldığı için bu turda bozulmadan korunur.)*

### GÖREV 12.3 — Host Kapıları, Canlı Sidecar Smoke ve Bayat Raporların Yenilenmesi
- **Tester Ajanı Doğrulama Kriterleri (Commit Öncesi Tüm Kapılar Yeşil Olmalı):**
  1. Rust: `cargo test --manifest-path apps/desktop/src-tauri/Cargo.toml --target-dir target/cargo-audit --lib` -> `PASS`.
  2. Python kalite & test: `uv run ruff check services/ tools/ --select C901 --config "lint.mccabe.max-complexity = 10"` + `uv run mypy --strict services/core/hustler/` + `uv run pytest tests/test_channels.py tests/test_template_render.py tests/test_timeline_compiler.py tests/test_subtitle_generator.py tests/test_security_gate.py -v` (ve tam `uv run pytest`) -> `PASS`.
  3. Frontend: `pnpm --filter desktop exec tsc -b && pnpm --filter desktop test -- --run && pnpm --filter desktop build` -> `PASS` (`Raw JS <= 500.0 KB`, `Gzip <= 150.0 KB`).
  4. Güvenlik, Benchmark & Canlı Yayın Kapıları:
     - `uv run python tools/security/static_audit.py` -> `4/4 PASS`
     - `uv run python tools/bench/run_bench.py` -> `all_passed: true`
     - `uv run python tools/release/live_sidecar_smoke.py` -> `PASS`
     - `uv run python tools/release/timed_runs.py && uv run python tools/release/verify_v1_release.py` -> `timed_runs_report.json` ve `release_verification.json` güncel tarihe tazelenir (`[PASSED] YAYINA HAZIR`).
  5. **Commit Yapma:** Kullanıcı `pnpm --filter desktop tauri dev` (veya yeni sidecar ile paketli uygulama) üzerinden canlı test yapıp eksik/düzeltme listesini bildirene kadar çalışma ağacını commit'lemeden temiz bırak.

---

# KALAN YOL HARİTASI ÖZETİ (HAFTA 13 → HAFTA 16)

| Sıra | Hafta | Kapsam | Durum |
| :--- | :--- | :--- | :--- |
| **AŞAMA 1** | **HAFTA 13** | Otopilot Tam Tasfiyesi (Uzun + Shorts) & Dış Kanallardan Gerçek Shorts Referansı | **BUGÜN YÜRÜTÜLECEK (İLK DİREKTİF)** |
| **AŞAMA 2** | **HAFTA 14** | Zaman Aralığı (`Son 1 Ay / Son 1 Yıl / Tümü`) Kökten Çözümü & Tam Metrik Senkronu | **BUGÜN YÜRÜTÜLECEK (HAFTA 13 SONRASI)** |
| **AŞAMA 3** | **HAFTA 15** | Gerçek Katmanlı Şablon Sökme (MP4 -> Temiz İskelet + Whisper/Stem Ayrımı) | Detaylı giriş sonrası plan netleştirilecek |
| **AŞAMA 4** | **HAFTA 16** | Üretim Stüdyosu (`Madde 4`) Tamir Paketi, Nihai E2E & Git Commit/Release | Kullanıcı stüdyo hata listesi sonrası |

---

# HAFTA 13 (AŞAMA 1): OTOPİLOT TASFİYESİ & BAŞKA KANALLARDAN GERÇEK SHORTS REFERANSLARI

> **MİMARİ HEDEF:**
> 1. Yanıltıcı/sahte kart üreten **Otopilot** özelliğini ve uzun video kartlarında çıkan Otopilot akışını sistemden tamamen kaldırmak (yalnız kullanışlı `ChannelMediaPoolCard` BGM/B-Roll havuz kütüphanesi korunur).
> 2. `Prototip -> Shorts` sekmesinde hedef kanalın kendi Shorts'larını doldurmak yerine, kanal adını sorgudan dışlayıp `#shorts` filtreli arama ile **başka rakip kanallardan** gerçek viral Shorts referansları sunmak.

### GÖREV 13.1 — Otopilot Özelliğinin Tam Tasfiyesi
- **Coder Ajanı Direktifi:**
  1. **Silinecek Dosyalar:** `services/core/hustler/api/routes/channel_autopilot.py` ve `apps/desktop/src/components/channels/ChannelAutopilotModal.tsx`.
  2. **Backend & Rust & Build Temizliği:**
     - `services/core/hustler/api/routes/channels.py`: `autopilot_router` importunu ve `router.include_router(autopilot_router)` satırını kaldır.
     - `services/core/hustler/api/routes/channel_schemas.py`: `AutopilotRequest` sınıfını kaldır.
     - `apps/desktop/src-tauri/src/lib.rs`: `resolve_route_timeout_secs` içinden `|| clean.ends_with("/autopilot")` koşulunu ve birim testindeki `/autopilot` satırını kaldır.
     - `tools/build_sidecar.py`: `--hidden-import services.core.hustler.api.routes.channel_autopilot` satırını kaldır.
  3. **Frontend & Hook Sadeleştirmesi:**
     - `apps/desktop/src/components/channels/useChannelAutopilotPool.ts` dosyasını `useChannelMediaPool.ts` adıyla sadeleştir: sadece `channelAssets`, `isPoolBusy`, `handleAddPoolAsset`, `handleDeletePoolAsset` kalsın; `AutopilotRunParams`, `isAutopiloting`, `geminiConfigured`, `handleRunAutopilot` tamamen silinsin (eski `useChannelAutopilotPool.ts` dosyasını kaldır).
     - `useChannelTemplates.ts`: `useChannelMediaPool` kullanacak şekilde güncelle.
     - `ChannelWorkspaceCards.tsx` (`ProtoCard`): `onAutopilot` prop'unu ve yeşil `Otopilot Üret` düğmesini tamamen kaldır (hem video hem Shorts kartlarından).
     - `ChannelPrototypesTab.tsx` ve `ChannelsScreen.tsx`: `onAutopilotProto`, `autopilotProto` state ve `<ChannelAutopilotModal ... />` kullanımını kaldır.
  4. **Test & Harita Senkronu:**
     - `tests/test_channels.py`: `test_hafta11_dna_v2_assets_api_and_autopilot_offline` testini `/autopilot` adımlarını temizleyerek DNA v2 + `/assets` havuzu testi olarak koru (`test_hafta11_dna_v2_and_assets_api`).
     - `apps/desktop/src/test/result-player.test.tsx`: `ChannelAutopilotModal` import ve assertions bloklarını temizle; `ChannelMediaPoolCard` testini koru.
     - `ARCHITECTURE_MAP.md`: Otopilot modül/bileşen kayıtlarını sil ve `useChannelMediaPool.ts` olarak güncelle.

### GÖREV 13.2 — Başka Kanallardan Gerçek Referans Shorts Önerisi (`Prototip -> Shorts`)
- **Coder Ajanı Direktifi:**
  1. `services/core/hustler/services/channel_stats.py`:
     - `infer_channel_niche_query`: corpus içine **`channel_name` ekleyen satırı sil** (`channel_name` ve `@handle` kelimelerini de stopword/exclude kümesine dahil et ki niş sorgusu hedef kanalın kendi adına kilitlenmesin; gerekirse `description` ve popüler video başlıklarından gerçek konu kelimelerini çıkarsın).
     - `_is_same_channel(entry_channel, target_channel_name, entry_id, own_ids)` yardımcısıyla hedef kanalın kendi videolarını ele; `_extract_channel_sync` içinde yalnız genel arama değil `_search_youtube_shorts_sync` çağrısı ile harici kanal Shorts referanslarını da `niche_benchmarks` havuzuna ekle (kendi videoları hariç!).
  2. `services/core/hustler/discovery/service.py`:
     - `_search_youtube_shorts_sync(topic: str, max_results: int = 14)` fonksiyonunu yaz (`ytsearch{limit * 2}:{clean_topic} #shorts` / Shorts filtreli arama sonuçlarından `duration <= 65` veya `/shorts/` URL'li öğeleri `format="short"` ve `url="https://www.youtube.com/shorts/{id}"` olarak döndürsün; `C901 <= 10`, sıfır `Any`).
  3. `apps/desktop/src/components/channels/globalPrototypes.ts` & `ChannelsScreen.tsx`:
     - `deriveGlobalViralPrototypes` içinde dış benchmark Shorts öğeleri (`nicheShorts`) mevcutsa, **hedef kanalın kendi `liveStats.shorts` listesini sonuçlara karıştırma** (kendi Shorts fallback'i yalnız harici `nicheShorts` tamamen boşken — ör. çevrimdışı birim testlerinde — devreye girsin); dış benchmark öğelerini `'Dış Referans'` etiketiyle sun.
     - `ChannelPrototypesTab.tsx` / `ChannelsScreen.tsx`: Kullanıcı `Prototip -> Shorts` sekmesinde üst arama kutusundan (`onResearch`) niş aradığında sorguya `#shorts` desteği ekle veya kısa formatları öncele (`channels.py` / `discovery.py` mevcut kontratı koruyarak).
- **Tester Ajanı Doğrulama Kriterleri:**
  - `tests/test_channels.py` & `tests/test_discovery_service.py`: `infer_channel_niche_query` çıktısının kanal adını içermediğini ve `_extract_channel_sync` dış `niche_benchmarks` içine yalnız rakip kanalların Shorts/Video öğelerini aldığını doğrulayan birim testleri ekle.
  - `apps/desktop/src/test/channels-store.test.ts`: `liveStats.niche_benchmarks` içinde dış `short` referansları varken `deriveGlobalViralPrototypes`'ın kanalın kendi Shorts'larını yerine doldurmadığını doğrulayan test ekle.
  - Tüm kapılar: `cargo test` + `ruff C901 <= 10` + `mypy --strict` + `pytest` + `tsc -b` + `vitest` + `vite build` (`<= 500 KB`) + `static_audit.py` + `uv run python tools/build_sidecar.py` -> `PASS` (**Commit YOK**).

---

# HAFTA 14 (AŞAMA 2): ZAMAN ARALIĞI (`SON 1 AY / SON 1 YIL / TÜMÜ`) KÖKTEN ÇÖZÜMÜ

> **MİMARİ HEDEF (Görev 13 PASS Sonrası Yürütülecek • COMMIT YOK):**
> YouTube `/videos` ve özellikle tarih vermeyen `/shorts` sekmeleri için gerçek takvim tarihi (`publish_date: YYYY-MM-DD` -> `days_ago`) çıkarımı yapmak; `Son 1 Ay` (`<= 30g`), `Son 1 Yıl` (`<= 365g`) ve `Tümü` filtrelerinin tarihi belirsiz eski videoları listeye sızdırmasını durdurmak; `Analiz`, `Tablolar` ve `Sol Panel` metriklerini seçili aralıkla %100 uyumlu kılmak.

### GÖREV 14.1 — Gerçek Yayın Tarihi Çıkarımı (`YYYY-MM-DD` / HTML Meta + SQLite/Memory Önbellek) & Kapsam Genişletme
- **Coder Ajanı Direktifi:**
  1. `services/core/hustler/services/channel_stats.py`:
     - `_extract_tab_entries`: `playlist_items` penceresini `"1:50"` yerine `"1:100"` yap (aktif kanallarda 1 yıllık aralığın kesilmesini önle). Ayrıca döndürülen her öğeye `"publish_date": str | None` (`YYYY-MM-DD`) alanını ekle.
     - `_parse_time_text_to_days`: `"yayında"`, `"streamed"`, `"az önce"`, `"just now"`, `"dün"`, `"yesterday"` ile Türkçe/İngilizce birim sınırlarını (`saat/sa`, `dk`, `gün`, `hafta/hf`, `ay`, `yıl`) eksiksiz kapsa.
     - `_fetch_video_publish_date_sync(video_id: str, is_short: bool)` ve paralel zenginleştirme (`_enrich_missing_dates(items, now_ts, limit=30)`): Yalnız `days_ago is None` olan (başta Shorts) öğeler için YouTube watch/shorts HTML'inden `"publishDate"\s*:\s*"(\d{4}-\d{2}-\d{2})"` veya `<meta itemprop="uploadDate" content="(\d{4}-\d{2}-\d{2})` tarihini çek, süreç-içi `_PUBLISH_DATE_CACHE: dict[str, str]` içinde sakla (`concurrent.futures.ThreadPoolExecutor(max_workers=6)`, `timeout=4s`), gerçek takvim farkından `days_ago` (`max(0, (today - dt).days)`) ve `_format_days_ago_text` hesapla. *(Not: Çevrimdışı/testte HTTP hata verirse sessizce `None` kalır, uydurma tarih atamaz!)*
     - **Hafta 13 Ek Koruma (`infer_channel_niche_query` `#L69-L70`):** `if not words:` fallback dalında `description` içindeki `_brand_exclude_tokens` kelimelerini de temizle.
  2. `apps/desktop/src/store/flowTypes.ts` (`RealVideoItem`): Opsiyonel `publish_date?: string | null` alanını ekle.

### GÖREV 14.2 — Dürüst Zaman Aralığı Filtresi, Tablo Sıralaması ve Tutarlı Metrikler
- **Coder Ajanı Direktifi:**
  1. `apps/desktop/src/components/channels/channelMetadata.ts`:
     - `inferVideoDaysAgo`: `item.publish_date` (`YYYY-MM-DD`) varsa öncelikle bugüne göre gerçek gün farkını hesapla; saat/dakika regex'inde `\bsa\.?\b` kelime sınırı kullan (`nisa` vb. yanlış eşleşmeyi önle).
     - `filterVideosByTimeRange(list, timeCategory)`: **Hatalı `if (!dated.some((d) => d.days != null)) return list` dalını kaldır!** `timeCategory === '1_month'` ise yalnız `d.days != null && d.days <= 30`, `'1_year'` ise yalnız `d.days != null && d.days <= 365` öğelerini döndür. Ayrıca `partitionVideosByTimeRange(list, timeCategory)` yardımcısı ile `{ visible, undatedCount, outOfRangeCount }` bilgisini döndür.
  2. `apps/desktop/src/components/channels/ChannelWorkspaceCards.tsx` (`VideoPerformanceTable` & `TimeFilterBar`):
     - `VideoPerformanceTable`: `sort === 'recent'` seçildiğinde listeyi gerçekten `inferVideoDaysAgo(a) - inferVideoDaysAgo(b)` (yeniden eskiye; tarihsizler en sona) sırala. `Tarih` hücresinde varsa `v.publish_date` / `v.published_text` / `days_ago` değerini tutarlı göster. `undatedCount > 0` ise ve aralık `'all'` değilse tablonun altında tek satırlık net bilgi notu göster (`"Tarihi doğrulanamayan X içerik bu aralık filtresi dışında tutuldu."`).
     - `TimeFilterBar`: Aktif aralığı özetleyen rozet ekle (`Son 30 Gün` / `Son 365 Gün` / `Tüm Çekilen Kayıtlar`) ve `filteredLong + filteredShort` eşleşen sayıyı göster.
  3. `apps/desktop/src/components/channels/ChannelsScreen.tsx` & `ChannelProfileSidebar.tsx`:
     - `Tablolar` boş mesajlarını `"Seçili zaman aralığında eşleşen video yok."` şeklinde netleştir.
     - `ChannelProfileSidebar` üzerindeki kanal geneli metriği `"Toplam (Tüm Zamanlar) / Seçili Aralık"` biçiminde açıkça etiketle; `Analiz` sekmesindeki tüm KPI ve grafiklerin yalnızca filtrelenmiş dönemden üretildiğini koru.
- **Tester Ajanı Doğrulama Kriterleri:**
  - `tests/test_channels.py`: `_parse_time_text_to_days` kalıpları (`Yayında: 3 gün önce`, `Streamed 2 weeks ago`, `dün`), `publishDate`/`uploadDate` HTML meta ayrıştırması ve `days_ago` hesabını doğrulayan test ekle.
  - `apps/desktop/src/test/channels-store.test.ts` & `result-player.test.tsx`: `filterVideosByTimeRange` içinde tüm öğeler tarihsiz (`days_ago: null, published_text: null`) olsa bile `'1_month'` ve `'1_year'` seçildiğinde `[]` döndüğünü (asla tüm listeyi sızdırmadığını!), `publish_date` ile doğru gün hesabı yapıldığını ve `VideoPerformanceTable` `'Son'` sıralamasının tarih sırasına göre dizdiğini doğrulayan testler ekle.
  - Tüm kapılar: `cargo test` + `ruff C901 <= 10` + `mypy --strict` + `pytest` (sync & mevcut tüm geçerli suite) + `tsc -b` + `vitest` + `vite build` (`<= 500 KB`) + `static_audit.py` + `uv run python tools/build_sidecar.py` + `run_bench.py` -> `PASS` (**Commit YOK**).

---

# HAFTA 15–16 (AŞAMA 3–4 — DETAYLI GİRİŞ SONRASI PLANLANACAK)

- **HAFTA 15 (Aşama 3 — Gerçek Katmanlı Şablon Sökme & Tam Kontrol):** Videoyu zemine yapıştırıp üstüne bant çekme ("üstüne basma") yerine MP4'ü katmanlara ayırma (`FFmpeg` kesim DNA'sı + temiz `broll` sahne iskeleti + opsiyonel Whisper kelime zamanlama / vokal-BGM ayrıştırma kararının netleştirilmesi).
- **HAFTA 16 (Aşama 4 — Üretim Stüdyosu Tamir Paketi & Nihai Yayın):** Kullanıcının ileteceği Stüdyo hata/eksik listesinin kapatılması, tam E2E canlı masaüstü testi, NSIS/MSI paket doğrulaması ve final `git commit`.
