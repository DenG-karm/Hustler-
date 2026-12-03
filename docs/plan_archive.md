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

# HAFTA 15 (AŞAMA 3): GERÇEK ŞABLON ÇIKARTMA MOTORU & TAM ŞABLON KONTROLÜ

> **MİMARİ HEDEF (Görev 14 PASS Sonrası Yürütülecek • COMMIT YOK • 0 YENİ PAKET):**
> URL'den veya yerel MP4'ten çıkan şablonları rakip videonun üstüne basan (`blueprint`) kalıplardan çıkarıp temiz katmanlı `broll` iskeletine dönüştürmek; `youtube-transcript-api` zaman damgalarını + altyazısız videolarda mevcut `GROQ_API_KEY` (`whisper-large-v3-turbo`) ses dökümünü korumak; `GEMINI_API_KEY` Vision ile tam Stil/Sahne/Maske DNA'sını okumak; her sahnenin referans karesini diske çıkarıp Stüdyo içinde görünür, uygulanabilir DNA + Yanık Altyazı Maske + `.json` Şablon İçe/Dışa Aktarım kontrolü sunmak.

### GÖREV 15.1 — Zaman Damgalı Transkript, Groq Whisper STT & Genişletilmiş FFmpeg/Vision DNA Çıkartımı
- **Coder Ajanı Direktifi:**
  1. `services/core/hustler/providers/transcript.py`:
     - `TranscriptSegment(text: str, start_sec: float, duration_sec: float)` dataclass'ı ve `TranscriptResult.segments: list[TranscriptSegment]` alanını ekle (`TranscriptResult.text` mevcut kontratı %100 korunacak).
     - `_fetch_native_transcript_sync` içinde her altyazı satırının gerçek `start` ve `duration` değerlerini kaybetmeden `segments` listesine yaz.
     - Mevcut `httpx` + `ffmpeg` ile `transcribe_audio_with_groq(video_path: str, target_language: str = "tr") -> TranscriptResult` ekle (yeni paket kurmadan; `GROQ_API_KEY` yoksa veya hata verirse güvenli `requires_whisper=True` boş sonuç döndür). Ses dosyasını geçici `16kHz` mono düşük bitrate `.mp3` (`< 25 MB`) olarak çıkar, Groq `https://api.groq.com/openai/v1/audio/transcriptions` (`model="whisper-large-v3-turbo"`, `response_format="verbose_json"`, `timestamp_granularities[]="segment"`) endpointine gönder ve `finally` bloğunda geçici `.mp3` dosyasını sil.
  2. `services/core/hustler/services/template_deconstructor.py` *(ve 450 satır sınırı / `C901 <= 10` için gerekiyorsa `template_vision_dna.py`)*:
     - `_probe_media_meta`: `duration_sec`, `has_audio`, `width`, `height`, `fps` değerlerini döndür.
     - `sensitivity: str = "normal"` desteği ekle (`"high": 0.15`, `"normal": 0.22`, `"low": 0.35`); kesim sayısı yetersizse fade/durağan videolarda dengeli minimum ~2.0–3.0sn pencere dilimleme uygula.
     - Her sahne slotu için orta noktadan (`(start_sec + end_sec) / 2`) `cache_media/thumbs/{stem}_{slot_id}.jpg` göreli yoluna `ffmpeg` referans karesi (`scale=360:-1`) çıkart ve `slot["reference_frame"]` alanına yaz (`toSafeAssetUrl` Tauri uyumlu göreli yol).
     - `_analyze_frames_vision` (`GEMINI_API_KEY` varsa): `detected_caption_y_pct`, `caption_box_mode`, `has_burned_captions` alanlarına ek olarak `mask_y_pct`, `mask_height_pct`, `caption_font` (`impact|sans|serif|mono|pop`), `caption_color` (`#RRGGBB`), `caption_active_color`, `caption_uppercase`, `caption_outline_px`, `caption_bg_alpha`, `width`, `height`, `fps` ve sahne bazlı `scene_specs` (`layout`, `motion`, `prompt`) bilgisini `template_dna` içine çıkar; key yoksa veya ağ hatasında mevcut FFmpeg/heuristik fallback değerlerine güvenle düş.
     - `build_template_cues`: Yalnızca `"."` yerine `[.!?]` ve satır sonlarını böl; noktalama içermeyen transkriptlerde kelime bazlı (~6–8 kelime/cue) dengeli zaman dilimleri üret (asla tüm videoyu tek cue'ya yığma).
     - `align_transcript_to_slots(slots, segments, transcript_text, dur)`: Segment zaman damgaları varsa konuşmaları gerçek `[start_sec, end_sec]` kesişimine göre ilgili slotlara yerleştir; yalnız segment yoksa kelime oranlı dağılıma düş.
  3. `services/core/hustler/api/routes/channel_schemas.py`, `pipeline.py` & `services/core/hustler/generators/timeline_compiler.py`:
     - `TemplateSlotPayload`: Opsiyonel `reference_frame: Optional[str] = None` ekle.
     - `StudioSubtitleStyle` (`pipeline.py`) & `TimelineCompiler._apply_video_post`: Opsiyonel `mask_y_pct: Optional[int] = None` (`10..95`) ve `mask_height_pct: Optional[int] = None` (`5..35`) ekle; `mask_source_caption=True` iken `drawbox` bandı artık altyazı `yPct`'sine kilitli kalmak yerine varsa `mask_y_pct` ve `mask_height_pct` koordinatını kullansın (ayrıca hem `blueprint` hem `broll` veya referans klip kullanılan slotlarda maske düzgün uygulanabilsin).
     - `TemplateFromUrlRequest`: `mode: Literal["broll", "blueprint"] = "broll"`, `sensitivity: Literal["low", "normal", "high"] = "normal"`, `extract_audio_stt: bool = True` ekle.
  4. `services/core/hustler/api/routes/channel_media.py`:
     - `create_template_from_url`: Çıkarılan şablonu **varsayılan olarak `mode=payload.mode` (`"broll"` — Temiz İskelet!)** olarak oluştur (`base_video_path` referans amaçlı korunur ama varsayılan üretimde rakip videonun üstüne yazmaz). Altyazı yoksa ve `payload.extract_audio_stt` açıksa `transcribe_audio_with_groq` çağır; çıkarılan DNA değerlerinden ilk `subtitle_style` önerisini oluştur.
     - `create_channel_template`: Yerel video yüklendiğinde (`base_video_path`) `mode` verilmemişse yine `"broll"` varsayılanını kullan ve slotlar boşsa gerçek `deconstruct_template_video_v2` çıktısını (`duration_sec`, `slots`, `subtitle_style`, `narration_script`, `subtitle_cues`, `template_dna`) uygula (gerekirse `extract_audio_stt` ile yerel videonun sesinden transkript çıkar).

### GÖREV 15.2 — TTS / `.ass` Altyazı Zamanlama Bütünlüğü & Ses Süresi Geri Bildirimi
- **Coder Ajanı Direktifi:**
  1. `services/core/hustler/api/routes/channel_render.py`:
     - `_sync_slot_subtitles_to_ass`: Eğer `generate_audio` gerçek TTS kelime hizalaması (`ELEVENLABS_API_KEY` aktif veya üretilen `.ass` dosyasında gerçek kelime-zamanlı `Dialogue:` olayları) ürettiyse, slotlara göre düz bölüp gerçek TTS zamanlamasını **ezme!** Yalnızca yerel karakter-tahmin fallback modunda (`ELEVENLABS_API_KEY` yoksa) slot sınırlarına hizala.
     - `synthesize_template_voice` & `synthesize_and_render_template`: Ses sentezinden dönen gerçek `duration_seconds` değiştiyse slot sürelerini orantıla (`slots`, `duration_sec`, `subtitle_cues`), DB kaydını güncelle ve yanıtta güncel `template` + `duration_seconds` + `subtitle_cues` döndür.

### GÖREV 15.3 — Ön Yüz: Çıkartma Kontrolü, Görünür Şablon DNA Paneli, Maske & JSON Taşınabilirliği
- **Coder Ajanı Direktifi:**
  1. `apps/desktop/src/components/channels/channelTypes.ts`:
     - `TemplateDna` arayüzünü backend DNA alanlarıyla (`mask_y_pct`, `mask_height_pct`, `caption_font`, `caption_color`, `caption_active_color`, `caption_uppercase`, `caption_outline_px`, `caption_bg_alpha`, `width`, `height`, `fps`) genişlet; `TemplateSlotItem` içine `reference_frame?: string`, `SubtitleStyleConfig` içine `maskYPct?: number` ve `maskHeightPct?: number` ekle; `mapTpl` ve `toTemplateUpdatePayload` içinde çift yönlü eşle (`zero any`).
  2. `apps/desktop/src/components/channels/useChannelTemplates.ts` & `ChannelTemplatesTab.tsx`:
     - `createTemplateFromStored`: `uploadChannelMedia`'dan dönen gerçek `durationSec` ve `hasOriginalAudio` bilgisini gönder (hatalı sabit `duration_sec: 15` değerini kaldır), varsayılan `mode: 'broll'` ile kaydet.
     - `handleCloneTemplateFromUrl`: Sabit `duration_sec: 18` yerine kullanıcıdan gelen `mode`, `sensitivity`, `extract_audio_stt` seçeneklerini (`/from-url`) gönder.
     - `ChannelTemplatesTab.tsx`: URL ile şablon çıkartma alanında kompakt çıkartma seçenekleri (**Mod:** `Temiz İskelet [B-Roll]` / `Referans Katmanı [Blueprint]`, **Kesim Hassasiyeti:** `Düşük / Normal / Hızlı`, **Konuşma Çıkar:** `YT + Groq STT` aç/kapa) ve şablon `.json` **İçe/Dışa Aktar** butonları ekle (içe aktarmada mevcut `POST /api/v1/channels/{id}/templates` rotası kullanılır — yeni backend route / whitelist açılmaz; dış makineden gelen bozuk `media_path` yolları temizlenip kullanıcıya bilgilendirme verilir).
     - `handleSynthesizeVoice`: Sunucudan dönen güncel `audio_path` + `duration_seconds` + `slots` + `subtitle_cues` verisini şablon state'ine yaz.
  3. `apps/desktop/src/components/channels/studio/` (`StudioStatsTab.tsx`, `StudioStyleStatsTabs.tsx`, `StudioSceneInspector.tsx`, `StudioPreviewStage.tsx` — her dosya `< 450` satır kalacak şekilde gerekirse yeni küçük `StudioTemplateDnaCard.tsx` ayır):
     - **Görünür & Kontrol Edilebilir Şablon DNA Kartı:** Çıkarılan `templateDna` metriklerini (`Kesim`, `Ort. Kesim Sn`, `WPM`, `Çözünürlük / FPS`, `Yanık Altyazı Uyarısı`, `Tespit Edilen Altyazı Stili`) göster; **"DNA Stilini Uygula"** tek-tık butonuyla tespit edilen font/renk/aktif kelime/konum/kutu/maske ayarlarını aktif şablona uygula.
     - **Sahne Referans Karesi (`StudioSceneInspector.tsx`):** `curSlot.reference_frame` varsa her sahnenin altında referans kare önizlemesi ("Çıkartılan Kaynak Kare Referansı") göster.
     - **Bağımsız Yanık Altyazı Maske Kontrolü (`StudioStyleStatsTabs.tsx` & `StudioPreviewStage.tsx`):** `maskSourceCaption` açıkken **Maske Y% (`10..95`)** ve **Maske Yükseklik% (`5..35`)** kaydırıcılarını göster; önizleme katmanındaki karartma bandını `maskYPct ?? subStyle.yPct` ve `maskHeightPct ?? 14` değerleriyle birebir `timeline_compiler.py` çıktısına eşle.

### GÖREV 15.4 — Aşama 4 Öncesi Küçük Pürüzlerin Giderilmesi (Temiz Başlangıç)
- **Coder Ajanı Direktifi:**
  1. `services/core/hustler/providers/transcript.py`: `transcribe_audio_with_groq` içinde `os.environ.get("GROQ_API_KEY")` yerine `pipeline._resolve_env_key("GROQ_API_KEY")` kullan (sidecar dışından / `.env` üzerinden çalıştırıldığında da anahtarı okusun; dairesel import yok).
  2. `services/core/hustler/services/template_deconstructor.py`: `_extract_slot_reference_frame` dosya adına kaynak yoldan deterministik 6 haneli kısa hash eki ekle (`{safe_stem}_{uid}_{slot_id}.jpg`) ki aynı dosya adlı farklı videoların önizleme kareleri birbirini ezmesin.
  3. `services/core/hustler/api/routes/channel_render.py`: `_sync_slot_subtitles_to_ass` içinde yalnızca `os.environ.get("ELEVENLABS_API_KEY")` kontrolüne bakma — yalnız `has_real_alignment=True` iken (veya mevcut çoklu kelime `.ass` olayı varsa) slot hizalamasını atla ki ElevenLabs API hatasında yerel WAV fallback'e düşülürse sahne altyazıları doğru senkronlanabilsin.
  4. `services/core/hustler/api/routes/channel_schemas.py`, `channel_media.py`, `useChannelTemplates.ts` & `ChannelWorkspaceCards.tsx`:
     - `TemplateCreateRequest.base_video_path: str = ""` yap; `create_channel_template` içinde `not payload.base_video_path.strip() and not payload.slots` ise `422` döndür.
     - `handleImportTemplateJson`: Sahte `'imported_template.mp4'` yerine `base_video_path: ''` ve `mode: 'broll'` gönder (`StudioStatsTab` içindeki `Blueprint` düğmesi kendiliğinden güvenli devre dışı kalır).
     - `ShortsTemplateCard`: `!template.filePath || hasErr` iken gereksiz `<video src>` isteği yapmadan temiz başlık/süre placeholder kartını çiz; kart üstüne tek tık `onExportJson` butonu ekle (`ChannelTemplatesTab.tsx` içinde `activeTemplates[0]` zorunluluğu kalksın) ve `StudioStatsTab.tsx` ("Harici Edit Paketi") altına `.JSON Şablon İndir` butonu ekle.
  5. **Test & Sidecar:** İlgili unit testleri güncelle (`base_video_path=""` + slot ile `201` ve boş iken `422`, fallback `has_real_alignment=False` iken `_sync_slot_subtitles_to_ass`, kart/stüdyo `.json` export), `tools/build_sidecar.py` + tüm kapıları yeniden koştur (**Commit YOK**).
- **Tester Ajanı Doğrulama Kriterleri:**
  - `tests/test_channels.py` (veya yeni `tests/test_template_deconstructor.py`):
    - `TranscriptProvider`: `TranscriptSegment` zaman damgası okuma + `transcribe_audio_with_groq` (key yokken güvenli fallback & mock `httpx` JSON ile segment çıkarımı).
    - `template_deconstructor`: `align_transcript_to_slots` zaman aralığı kesişim eşlemesi, `build_template_cues` noktasız / `?` / `!` metin bölme, varsayılan `mode="broll"` davranışı.
    - `timeline_compiler` & `channel_render`: `mask_y_pct`/`mask_height_pct` `drawbox` filtresi ve `_sync_slot_subtitles_to_ass` gerçek alignment koruma testi.
  - `apps/desktop/src/test/`:
    - `TemplateDna` mapping, `StudioTemplateDnaCard` ("DNA Stilini Uygula"), `.json` export/import sterilizasyon testi ve `createTemplateFromStored` gerçek `durationSec` kullanımı testi.
  - Tüm kapılar: `cargo test` + `ruff C901 <= 10` + `mypy --strict` + `pytest` (sync & geçerli suite) + `tsc -b` + `vitest` + `vite build` (`<= 500 KB`) + `static_audit.py` + `uv run python tools/build_sidecar.py` + `run_bench.py` -> `PASS` (**Commit YOK**).

---

# HAFTA 16 (AŞAMA 4 — ÜRETİM STÜDYOSU TÜMLEŞİK TASARIM, VERİ AKIŞI & ÖNİZLEME ONARIMI)

> **MİMARİ HEDEF (Aşama 4 Faz 1 • COMMIT YOK • 0 YENİ PAKET):**
> Stüdyo önizleme (`Play`/`Seek`/slot videoları/boş `broll` sahneleri), ses (`TTS` önbellek zehirlenmesi, `440Hz` sahte bip, ElevenLabs zamanlama kaybı, çoklu `SFX` ses düşmesi, döngü/seek kopmaları), yıkıcı metin/sahne düzenleme (`Seslendirme Metni` ezmesi, sahne sil/ekle/taşı eksikliği, sahte `Sese Hizala`, debounced kaydetme yarışı), Medya Havuzu bağlantısı ve WYSIWYG maske/card/önbellek hatalarını backend'den frontend'e uçtan uca düzeltmek. Tüm dosyalar `< 450` satır (`ShortsProductionStudio.tsx` playback mantığı `useStudioPlayback.ts` dosyasına çıkarılır) ve JS bundle `<= 500.0 KB` sınırı içinde kalmalıdır.

### GÖREV 16.1 — Backend TTS, AudioCache & FFmpeg Render / WYSIWYG Bütünlüğü
- **Coder Ajanı Direktifi:**
  1. `services/core/hustler/infrastructure/audio_cache.py` & `services/core/hustler/api/routes/pipeline.py`:
     - `AudioCache`: Mevcut `get_or_fetch` ve `_generate_cache_key` test kontratını **bozmadan** `{cache_key}.timings.json` yan dosyası için `save_timings(text, voice_id, timings, duration_sec)` / `load_timings(text, voice_id)` yardımcıları ekle (`WordTiming` listesi + gerçek süre saklanır).
     - `pipeline.py` (`generate_audio`): `ELEVENLABS_API_KEY` okumasını `_resolve_env_key("ELEVENLABS_API_KEY")` ile yap; `tts_port` gerçek ses döndüremezse (anahtar yok veya API hata verirse) sentetik fallback dosyayı asla `.cache/audio` (`AudioCache`) içine yazma (`cache_audio/{script_id}_fallback.wav` olarak üret ki ileride API anahtarı eklenince önbellek zehirlenmesin!).
     - `_write_pcm_wav`: Süreyi `min(duration_sec, 5.0)` ile kesme ve kulak tırmalayan `440Hz` bip üretme; tam `duration_sec` süresince temiz sessiz PCM WAV (`0` genlik) yaz. `AudioCache` hit olduğunda `.timings.json` yan dosyasını yükleyip gerçek `word_timings`, `aligned_duration` ve `has_real_alignment=True` bilgisini koru; yanıta `tts_mode: "elevenlabs" | "fallback"` ve `tts_notice` ekle. Ayrıca `.mp3` çıktıyı zorla `.wav` uzantısına kopyalama (`script_target` uzantısını kaynağa göre `.mp3`/`.wav` tut).
  2. `services/core/hustler/api/routes/channel_render.py`:
     - `synthesize_template_voice` (`/tts`): Yanıtta `tts_mode` ve `tts_notice` döndür; `has_real_alignment=False` ise `_sync_slot_subtitles_to_ass` çalıştır (önizleme/render `.ass` uyumu).
     - `_prepare_template_render`: `out_rel` adını `renders/{tpl.id}_{int(time.time()*1000)}_reels.mp4` olarak versiyonla (`endswith("_reels.mp4")` korunur) ve aynı şablonun önceki `*_reels.mp4` dosyalarını güvenle sil — WebView2 `<video>` cache takılmasını kökten bitir.
  3. `services/core/hustler/generators/timeline_compiler.py`:
     - `_audio`: Çoklu `sfx_lbls` eklenirken `amix=inputs={1 + len(sfx_lbls)}` zayıflamasını lineer telafi etmek için `gain = float(1 + len(sfx_lbls))` kullan (`1 + N*0.2` ses düşmesini kaldır).
     - `_motion` & `_clip`: Yalnız `IMAGE_SUFFIXES` sabit görsellere `zoompan` uygula; video kliplere (`is_img=False`) gereksiz `zoompan` uygulayarak 1080p render'ı yavaşlatma (`scale/crop` + varsa `EQ_MAP`).
     - `_clip` (`center_overlay`): Cam kart üstünde `slot.motion` efektini koru.
  4. `services/core/hustler/api/routes/channel_storyboard.py`:
     - `analyze_channel_template`: Farklı `slot_count` (`8S/10S/12S`) seçildiğinde bile önceki slotlardaki atanmış `media_path`, `media_type`, `media_path_b`, `media_type_b` ve `reference_frame` alanlarını indeks bazlı koru (yalnız senaryo/direktif/prompt yenilensin).

### GÖREV 16.2 — Stüdyo Playback/Ses Senkronu, Yıkıcı Olmayan Düzenleme & Debounce Güvenliği
- **Coder Ajanı Direktifi:**
  1. **Yeni Modüler Hook (`apps/desktop/src/components/channels/studio/useStudioPlayback.ts`) + `ShortsProductionStudio.tsx` & `StudioPreviewStage.tsx` & `studioShared.tsx`:**
     - `SlotPreview`: `autoPlay muted loop` serbest döngüsünü kaldır. Aktif sahne `<video>` ref'ini Stüdyo'nun `isPlaying`, `time`, `slot.start_sec`, `slot.mediaOffsetSec` ve `mix.speed` değerlerine bağla (Play'de oynar, Pause'da durur, Timeline Seek'te `relTime` konumuna sarar; sessiz kalır).
     - Boş `broll` sahnelerinde `videoLoadError` siyah kutusu yerine `slot.reference_frame` varsa onu ("Referans Kare • Medya Bekleniyor" rozetiyle), yoksa temiz sahne kartını çiz.
     - Döngü & Seek düzeltmesi: Kısa TTS bitip döngü `0:00`'a dönünce `voiceRef.current.play()` tekrar tetiklensin; `bgmRef` seek'te `bgm.duration` biliniyorsa `% bgm.duration` kullanılsın; `audioPath` değişince `<audio>` elemanı `.load()` / `key` ile yenilensin.
     - `template.id` değiştiğinde `time = 0`, `isPlaying = false`, `selectedSceneIdx = 0`, `isResultOpen = false` sıfırlansın.
     - **Gerçek `Sese Hizala`:** `onAlignToAudio` sabit `duration` yerine `voiceRef.current?.duration` (geçerliyse) + yoksa `duration` kullanarak `slots`, `durationSec` ve `subtitleCues` sınırlarını hizalasın.
  2. **Yıkıcı Olmayan Senaryo & Tam Sahne Yönetimi (`ShortsProductionStudio.tsx`, `studioShared.tsx`, `StudioScriptTab.tsx`, `StudioSceneInspector.tsx`):**
     - `onNarrationScriptChange`: Yazarken slot altyazılarını `#1`'e yığıp diğerlerini silme; yalnızca `narrationScript` güncellensin. `StudioScriptTab` içine isteğe bağlı **"Metni Sahnelere Dağıt"** butonu ekle (`cues` ve slot sürelerine oranlı dağıtım).
     - `studioShared.tsx` + `StudioSceneInspector.tsx`: **`addSlotAfter` (+ Sahne Ekle)**, **`deleteSlotAt` (Sahne Sil — min 1 sahne)**, **`moveSlot` (↑ / ↓ Taşı)** ekle; `splitSlotAtMidpoint`, `resizeSlotDuration` ve yeni yardımcılar `subtitleCues` zamanlarını da senkron tutsun.
  3. **Kayıt Yarışı & Hata Yüzeyleme (`useChannelTemplates.ts`, `useTemplateRenderBridge.ts`, `ChannelsScreen.tsx`):**
     - `flushPendingTemplateSave` promise döndürsün (`await`); `handleRenderTemplate`, `handleAnalyzeTemplate` ve `handleSynthesizeVoice` çalışmadan önce bekleyen 400ms PATCH kaydını bekle (`await`) ki backend DB eski veriyi okumasın.
     - `handleAnalyzeTemplate`, `handleRegenerateSlot` ve `handleSynthesizeVoice` HTTP `>= 400` veya `catch` durumunda `addToast(parseProblemDetails(...))` ile hata bildirsin; `/tts` yanıtı `tts_mode === 'fallback'` ise kullanıcıyı uyarsın.
     - `ChannelsScreen.tsx` (`onBindTemplate`): Başka şablona geçerken eski `renderedOutputPath` / `audioPath` bulaşmasını temizle ve kalıcı kaydet.

### GÖREV 16.3 — Kanal Medya Havuzu Stüdyo Seçicisi, Timeline, WYSIWYG Maske & ResultPlayer
- **Coder Ajanı Direktifi:**
  1. **Stüdyo İçi Havuz Seçici (`ChannelsScreen.tsx`, `ShortsProductionStudio.tsx`, `StudioSceneInspector.tsx`, `StudioStyleStatsTabs.tsx` — `< 450` satır için gerekirse `StudioMediaPoolSelect.tsx` bileşeni):**
     - `studio.channelAssets` listesini Stüdyo'ya aktar; her sahne medya alanında kayıtlı `broll_video` / `broll_image` varlıklarından tek tıkla **"Havuzdan Seç"**, BGM alanında **"Havuzdan BGM"** hızlı seçimi sun.
  2. **WYSIWYG Maske, Timeline & Sonuç Oynatıcı (`StudioPreviewStage.tsx`, `StudioTimeline.tsx`, `StudioResultPlayer.tsx`):**
     - `StudioPreviewStage.tsx:216-222`: `maskSourceCaption` açıkken `bgMode === 'box'` arka plan kutusunu gizleme hatasını kaldır (FFmpeg ASS `BorderStyle=3` ile birebir eşleşsin).
     - `StudioTimeline.tsx`: Çoklu kesim rozetleri çakışmasın (yatay minimum genişlik / `overflow-x-auto` desteği), sahte `WAVE_BARS` yerine gerçek ses süresine orantılı doluluk + `tts_mode` durumu görünsün.
     - `StudioResultPlayer.tsx` & `useTemplateRenderBridge.ts`: `Dışa Aktar` öncesi `broll` modunda boş sahneler varsa net toast bilgilendirmesi ver (engelleme, ama uyar); `ResultPlayer` içinde cache-bust (`renderedAt`) uygula ve hata mesajını netleştir.
- **Tester Ajanı Doğrulama Kriterleri:**
  - Backend (`tests/test_audio_cache.py`, `tests/test_timeline_compiler.py`, `tests/test_template_render.py`, `tests/test_channels.py`):
    - `AudioCache` `.timings.json` okuma/yazma + `generate_audio` fallback dosyasını ElevenLabs cache'e yazmama + sessiz tam süreli WAV + `amix` lineer `gain` + video slotta `zoompan` atlanması + `analyze_channel_template` medya koruma + `_reels.mp4` versiyonlu çıktı testi.
  - Frontend (`apps/desktop/src/test/result-player.test.tsx` & `studio-helpers.test.ts`):
    - Sahne ekle/sil/taşı + `subtitleCues` senkronu, `onNarrationScriptChange` slot altyazısını ezmediği, `SlotPreview` timeline seek/pause, `maskSourceCaption` + `box` WYSIWYG görünürlüğü, `flushPendingTemplateSave` -> `render-job` sırası ve Havuzdan B-Roll seçimi testi.
  - Tüm kapılar: `cargo test` + `ruff C901 <= 10` + `mypy --strict` + `pytest` (sync & geçerli suite) + `tsc -b` + `vitest` + `vite build` (**`<= 500.0 KB` ham / `<= 150.0 KB` gzip zorunlu!**) + `static_audit.py` + `uv run python tools/build_sidecar.py` + `run_bench.py` -> `PASS` (**Commit YOK — kullanıcı ekran/Stüdyo doğrulaması sonrası commit**).

---

# ÜRETİM STÜDYOSU REVİZE

> **MİMARİ HEDEF (Haftalık numaralandırma yerine Aşama 1 -> 2 -> 3 modeli • COMMIT YOK • 0 YENİ PAKET):**
> Projenin vaat ettiği her özelliği eksiksiz çalıştıran, üst düzey UX sunan Üretim Stüdyosunu 3 temiz aşamada tamamlamak. Tüm dosyalar `< 450` satır ve JS bundle `<= 500.0 KB` (`<= 150.0 KB` gzip) sınırı içinde kalmalıdır.

## AŞAMA 1 — GÖRÜNÜRLÜK, ZAMAN ÇİZELGESİ & VERİ TEMİZLİĞİ

### AŞAMA 1.1 — Zaman Çizelgesi (NLE Timeline), Header & Sol Panel Görünürlük Onarımı
- **Coder Ajanı Direktifi:**
  1. `apps/desktop/src/components/channels/studio/StudioTimeline.tsx`:
     - **Çarpışmayan `Geçiş / SFX` Katmanı:** Slot bloğu içindeki metin (`{motionEffect}`) ile kesim noktası rozetinin (`TR_SHORT + sfx`) aynı koordinatta üst üste binmesini tamamen kaldır. Kesim rozetini yalnız kesim çizgisine (`z-10`) kompakt tek pill (`CUT` / `WHIP+who`) olarak koy; blok içindeki kamera hareketi etiketini sağa `pl-7` / sol boşluklu hizala veya kesim dar (`< 6%`) ise blok içi yazıyı gizleyip `title` tooltip'te göster (`%0` metin çarpışması).
     - **Okunabilir `Altyazı` Katmanı:** 16+ sahneli dar bloklarda metin taşmasını ve kelimelerin yan bloklarla yapışmasını önle (`px-1 overflow-hidden border-r`, çok dar cue bloklarında `#1`, `#2` kısa numara + `title={c.text}` tooltip).
     - **Varsayılan Ekrana Sığdır & Yakınlaştırma Kontrolü:** Sabit `slots.length * 96` (`1536px` sağdan kesilme) yerine varsayılan **"Sığdır"** görünümünde (`w-full`) tüm sahneleri ve `0s..duration` son zaman işaretini tek ekrana sığdır; transport bar yanına **"Sığdır | 2x Detay"** toggle düğmesi ekle (yatay kaydırma scroll'u altta kesilmeyecek `pb-2` boşluğuyla).
     - **Yapay Dalga Formu Temizliği:** `audioPath` yokken sahte `WAVE_BARS` basma; boş şerit üzerinde net yönlendirme (`"Konuşma yok — 'Seslendir (TTS)' kullanın"`) göster, sadece ses üretildiyse doluluk dalgasını çiz.
  2. `apps/desktop/src/components/channels/studio/StudioHeader.tsx`:
     - Yanıltıcı `${filledSlotsCount}/${slotsLength} Sahne` rozetini netleştir: **`${filledSlotsCount}/${slotsLength} Medya`** (tümü doluysa `${filledSlotsCount}/${slotsLength} Medya • Hazır`). Mevcut `studio-preview-hud` (`Sahne #2: Çözüm...`) test kontratı korunacak.
  3. `apps/desktop/src/components/channels/studio/StudioScriptTab.tsx`, `StudioSceneInspector.tsx` *(gerekirse sahne gridini `StudioSceneGrid.tsx` bileşenine ayırarak `< 450` satır sınırını koru!)*, `StudioStyleStatsTabs.tsx` & `ChannelsScreen.tsx`:
     - **B-Roll Sahte `Orijinal Ses Aktif` Onarımı:** `StudioScriptTab` içinde `Orijinal Ses Aktif` rozeti yalnızca `mode === 'blueprint' && hasOrigAudio` iken yeşil görünsün; `mode === 'broll'` iken **`B-Roll • Temiz İskelet`** rozetini göster. Aynı şekilde `StudioSceneInspector` ("Orijinal Sesi Koru") ve `StudioStyleStatsTabs` ("Şablon Sesi" / "Vokal Bastırıcı") kontrollerinde `mode === 'broll'` iken açıklayıcı ipucu/soluk durum ("Yalnız Blueprint modunda kaynak ses kullanılır") ver.
     - **Sahne Kartları & `↑↓` / Kadraj Buton Netliği:** `StudioSceneInspector` sahne kartlarında medya doluyken sağ üstte `{segDur}s` kaybolmasın — yeşil medya noktasını `#1` numarasının yanına al, sağ üstte daima `{segDur}s` dursun. Seçili sahne üst barındaki `↑` ve `↓` butonlarını yüksek kontrastlı ve rahat tıklanabilir yap (`Sil`, `← Önceki`, `Sonraki →` ile sıkışmasın). `LAYOUTS` etiketini kesilmeyecek biçimde sadeleştir (`Tam Ekran`, `Zıtlık Split`, `Cam Kart (Overlay)`).
     - **Shorts Fikir Sıralaması (`ChannelsScreen.tsx`):** `compatibleIdeas` listesinde mümkünse önce `format === 'short'` prototiplerini sırala (`[...shorts, ...others].slice(0, 12)`), `40:07 (Video 16:9)` uzun videolar Shorts fikirlerinin altına düşsün.

### AŞAMA 1.2 — Akıllı Kuyruk Kesim Bölücü, `[müzik]` Transkript Temizliği & Vision Maske Tutarlılığı
- **Coder Ajanı Direktifi:**
  1. `services/core/hustler/providers/transcript.py`:
     - `_clean_transcript_text(text: str) -> str` ekle: YouTube / Groq Whisper çıktılarındaki `[müzik]`, `[Music]`, `[alkış]`, `[applause]`, `[gülme]`, `[sfx]`, `(müzik)` vb. parantez içi gürültü etiketlerini temizle ve çift boşlukları teke indir.
     - Hem `_extract_groq_segments` (`segment.text` + `full_text`) hem `_fetch_native_transcript_sync` çıktılarında uygula; temizlik sonrası boş kalan segmentleri atla.
  2. `services/core/hustler/services/template_deconstructor.py`:
     - `_split_large_gaps` + `_supplement_even_cuts`: Yalnız toplam kesim sayısına (`duration // 4.5`) bakıp durma; kesimler belirli bir yarıda yığılıp sonda veya ortada **`> 6.0` saniye** boşluk bıraktıysa (`#16 = 22.2s` örneği!), o büyük boşluğu `~3.5s` aralıklı alt kesimlere otomatik böl (toplam en fazla `20` kesime kadar). `C901 <= 10` uyumu için küçük yardımcı fonksiyonla çöz.
  3. `services/core/hustler/services/template_vision_dna.py`:
     - `_merge_vision_payload`: Gemini Vision `has_burned_captions=True` ve `detected_caption_y_pct >= 50` döndüğünde, dönen `mask_y_pct` ile `detected_caption_y_pct` arasında `> 25` puanlık uçurum varsa (`mask_y_pct=10` gibi üst köşe sapması!), `mask_y_pct` değerini `detected_caption_y_pct` ile hizala; ayrıca `mask_height_pct` alt sınırını anlamlı bant kalınlığı (`max(8, min(35, ...))` — mevcut `tests/test_template_deconstructor.py` içindeki `mask_y_pct=72, mask_height_pct=16` kontratı korunur) olacak biçimde güvene al.
- **Tester Ajanı Doğrulama Kriterleri (Aşama 1):**
  - Backend (`tests/test_template_deconstructor.py`):
    - `_clean_transcript_text` ve `TranscriptProvider` / `_extract_groq_segments` içinde `[müzik]` / `[Music]` etiketlerinin temizlenip boş segmentlerin atlandığı testi.
    - `_supplement_even_cuts` içinde ilk 28 saniyede yoğun kesim olup sonda `22s` boşluk kaldığında bile kuyruğun `> 6s` parçalara bölünmediği testi.
    - `_merge_vision_payload` içinde `detected_caption_y_pct=72` iken sapan `mask_y_pct=10` çıktısının `72`'ye hizalandığı testi.
  - Frontend (`apps/desktop/src/test/result-player.test.tsx`):
    - `StudioTimeline` varsayılan Sığdır / `2x Detay` görünüm geçişi + `audioPath` yokken sahte `WAVE_BARS` `<rect>` çizilmediği testi.
    - `StudioHeader` `${filledSlotsCount}/${slotsLength} Medya` rozeti + `StudioScriptTab` `broll` modunda `B-Roll • Temiz İskelet` (ve yalnızca `blueprint + hasOriginalAudio` iken `Orijinal Ses Aktif`) testi.
  - Tüm kapılar: `cargo test` + `ruff C901 <= 10` + `mypy --strict` + `pytest` (sync & geçerli suite) + `tsc -b` + `vitest` + `vite build` (**`<= 500.0 KB` ham / `<= 150.0 KB` gzip zorunlu!**) + `static_audit.py` + `uv run python tools/build_sidecar.py` + `run_bench.py` -> `PASS` (**Commit YOK**).

---

## AŞAMA 2 — BİLGİ MİMARİSİ, WYSIWYG GERÇEKÇİLİĞİ & SAHNE/MEDYA KONTROLÜ

> **HEDEF (Aşama 1 PASS Sonrası • COMMIT YOK • 0 YENİ PAKET):**
> Sekmeler arası mükerrer kartları ve yanlış konumlandırılmış kontrolleri tek akıcı bilgi mimarisinde toplamak; Altyazı Kontur/Renk/Konum WYSIWYG uyumunu sağlamak; yatay medyada 9:16 kadraj odak seçimi (`cropX`) eklemek; Stüdyo içi Medya Havuzunu görünür ve doğrudan beslenebilir kılmak; `✂ Böl` ile akıllı metin bölmeyi tamamlamak. Tüm dosyalar `< 450` satır ve JS bundle `<= 500.0 KB` (`<= 150.0 KB` gzip) sınırı içinde kalmalıdır.

### AŞAMA 2.1 — Bilgi Mimarisi, Renk/Kontur/Odak WYSIWYG & B-Roll Netliği
- **Coder Ajanı Direktifi:**
  1. **Bilgi Mimarisi & Aşama 1 Kalan 2 Küçük Pürüz (`StudioStyleStatsTabs.tsx`, `StudioStatsTab.tsx`, `StudioHeader.tsx`, `ShortsProductionStudio.tsx`, `StudioSceneInspector.tsx`):**
     - `StudioStyleStatsTabs.tsx` (`3. Altyazı & Ses`): Üstteki mükerrer `StudioTemplateDnaCard` kartını kaldır (DNA kartı yalnız `4. Ritim & İndir` / `StudioStatsTab.tsx` içinde kalsın); `Tüm Geçişlere Ata` (`onAssignSfxAll`) düğmesini Ses Mikseri alt satırından kaldır.
     - `StudioHeader.tsx` & `StudioStatsTab.tsx` & `ShortsProductionStudio.tsx`: Şablon değiştirme `<select>` (`availableTemplates` / `onBindTemplate`) kontrolünü `4. Ritim & İndir` ("Şablon & Kitle") içinden **Stüdyo üst başlığına (`StudioHeader.tsx`)** kompakt seçici olarak taşı ki kullanıcı her sekmeden şablon değiştirebilsin.
     - `ShortsProductionStudio.tsx`: `StudioTimeline`'a aktarılan `hasOrigAudio` değerini `mode === 'blueprint' && hasOrigAudio` yap ki `broll` modunda Zaman Çizelgesi `Kaynak Ses: Kapalı` göstersin.
     - `StudioSceneInspector.tsx` (`432` satır — **`StudioSceneGrid.tsx` küçük bileşenine bölerek `< 370` satıra düşür!**): `onAssignSfxAll` ("Tüm SFX'lere Ata") düğmesini Geçiş / SFX alanının yanına taşı; `Orijinal Sesi Koru` kutusunu `props.mode === 'broll'` iken `disabled` + soluk açıklama ile kilitle; sahne başlık çubuğundaki `↑` / `↓` sıralama butonlarını yüksek kontrastlı (`font-bold text-[#0A192F]`) ve rahat tıklanabilir yap.
  2. **Altyazı Etiketleme & Gerçek Kontur WYSIWYG (`StudioStyleStatsTabs.tsx`, `StudioPreviewStage.tsx`):**
     - `StudioStyleStatsTabs.tsx`: Yan yana duran çift renk seçiciyi açıkça etiketle: **"Ana Metin"** (`color`) ve **"Aktif Kelime"** (`activeColor`); Dikey Y konum kaydırıcısına (ve `yPct` etiketine) net **"Dikey Konum"** etiketi ver. `Kalın Kontur / Şeffaf` butonuna basıldığında `outlinePx === 0` ise otomatik `outlinePx: 6` başlat.
     - `StudioPreviewStage.tsx`: `bgMode === 'outline'` iken `Math.max(2, outlinePx)` zorlamasını kaldır; `outlinePx === 0` ise `textShadow: undefined` çiz (`subtitle_generator.py` sıfır konturu ile birebir uyum!), `outlinePx > 0` iken dört yönlü keskin kontur gölgesi (`textShadow`) uygula.
  3. **Yatay Medyada 9:16 Kadraj Odak Noktası (`cropX`: Sol / Orta / Sağ) (`channelTypes.ts`, `studioShared.tsx`, `StudioSceneInspector.tsx`, `channel_schemas.py`, `channel_render.py`, `timeline_compiler.py`):**
     - `TemplateSlotItem` (`channelTypes.ts`) ve `TemplateSlotPayload` (`channel_schemas.py`) içine `cropX?: number = 50` (`0..100`) ekle; `SlotClip` (`timeline_compiler.py`) içine `crop_x: int = 50` taşı ve `_template_slot_clips` (`channel_render.py`) içinde geçir.
     - `StudioSceneInspector.tsx`: Yüklenen medyada `fitMode !== 'contain'` (`Dolgu`) aktifken kompakt **"Kadraj Odak: Sol (%15) | Orta (%50) | Sağ (%85)"** hızlı odak düğmelerini göster.
     - `SlotPreview` (`studioShared.tsx`): `fitMode === 'cover'` iken `style={{ objectPosition: `${cropX ?? 50}% 50%` }}` uygula (`LayoutStage` içindeki `slotMediaProps` ile bağla).
     - `TimelineCompiler._fit` (`timeline_compiler.py`): `fit_mode == "cover"` iken `crop_x == 50` durumda mevcut `crop={w}:{h}` çıktısını koru; `crop_x != 50` durumda **`crop={w}:{h}:(iw-ow)*{max(0,min(100,crop_x))/100:.2f}:(ih-oh)/2`** üret (`tests/test_timeline_compiler.py` mevcut kontratı bozulmaz!).

### AŞAMA 2.2 — Stüdyo İçi Medya Havuzu Akışı, Ses Rozeti & Akıllı `✂ Böl`
- **Coder Ajanı Direktifi:**
  1. **Stüdyo İçi Görünür Medya Havuzu (`StudioMediaPoolSelect.tsx`, `StudioSceneInspector.tsx`, `StudioStyleStatsTabs.tsx`, `ShortsProductionStudio.tsx`, `ChannelsScreen.tsx`):**
     - `StudioMediaPoolSelect.tsx`: `filtered.length === 0` iken `null` döndürme! Havuz boşsa kompakt yönlendirme (`"Havuzda uygun medya yok"`) + varsa `onAddPoolAsset` ("+ Havuza Ekle") tek tık butonu göster (`filtered.length > 0` iken mevcut `aria-label={placeholder}` `'Havuzdan Seç'` `<select>` kontratı korunur!).
     - `ShortsProductionStudio` & `StudioSceneGrid` (veya `2. Sahne & FX` üstü): Havuzda en az 1 `broll_video` / `broll_image` varsa **"Boş Sahneleri Doldur"** hızlı butonu ekle (boş sahnelere havuzdaki medyaları sırayla doldurur).
  2. **Tab 1'de Aktif Ses Görünürlüğü (`StudioScriptTab.tsx`, `ShortsProductionStudio.tsx`):**
     - `1. Senaryo` içindeki `"Seslendir (TTS)"` yanına seçili ses adını (`voices.find(...)` kısa ad) göster veya ses seçimi değiştirme sun ki 3. sekmeye geçmeden ses bilinsin.
  3. **Akıllı Metin Bölen `✂ Böl` (`studioSceneHelpers.ts`):**
     - `splitSlotAtMidpoint`: `cur.subtitle` doluysa aynı metni iki sahneye kopyalamak yerine kelimeleri ortadan iki yarıya böl (`left.subtitle` = ilk yarı, `right.subtitle` = ikinci yarı; tek kelimeyse yalnız `left`'te kalır).
- **Tester Ajanı Doğrulama Kriterleri (Aşama 2):**
  - Backend (`tests/test_timeline_compiler.py`, `tests/test_channels.py`):
    - `crop_x=85` ile `TimelineCompiler._fit` `crop=1080:1920:(iw-ow)*0.85:(ih-oh)/2` çıktısı (ve `crop_x=50` için klasik `crop=` uyumu) + FFmpeg dry-run veya gerçek görsel crop testi.
    - `TemplateSlotPayload` `cropX` yuvarlama/persist testi.
  - Frontend (`apps/desktop/src/test/result-player.test.tsx`, `studio-helpers.test.ts`):
    - `splitSlotAtMidpoint` kelimeleri ikiye bölme testi.
    - `StudioStyleStatsTabs` içinde `Ana Metin` / `Aktif Kelime` etiketleri, mükerrer DNA kartının kalktığı (`4. Ritim & İndir`'de kaldığı), `StudioPreviewStage` `outlinePx=0` sıfır kontur + `SlotPreview` `cropX=85` `objectPosition: 85% 50%`, `StudioMediaPoolSelect` boş havuz "+ Havuza Ekle" + dolu havuz `'Havuzdan Seç'` testi.
  - Tüm kapılar: `cargo test` + `ruff C901 <= 10` + `mypy --strict` + `pytest` (sync & geçerli suite) + `tsc -b` + `vitest` + `vite build` (**`<= 500.0 KB` ham / `<= 150.0 KB` gzip zorunlu!**) + `static_audit.py` + `uv run python tools/build_sidecar.py` + `run_bench.py` -> `PASS` (**Commit YOK**).

### AŞAMA 2.3 — Aşama 2 Güvenlik, Veri Koruma & UX Sertleştirme
- **Coder Ajanı Direktifi:**
  1. `services/core/hustler/generators/timeline_compiler.py` & `services/core/hustler/api/routes/channel_schemas.py`:
     - `clamp_crop_x(raw: object) -> int`: `math.isfinite(val)` kontrolü ve `OverflowError` yakalaması ekle (`NaN`, `inf`, `-inf`, `"inf"`, `bool`, geçersiz tiplerde güvenli `50` dönsün; asla 500 fırlatmasın).
     - `TemplateSlotPayload.__post_init__` (`channel_schemas.py`): Kendi yerel yuvarlaması yerine doğrudan `clamp_crop_x(self.cropX)` çağır (tek doğruluk kaynağı, dairesel import yok).
  2. `services/core/hustler/api/routes/channel_storyboard.py`:
     - `_generate_mathematical_storyboard`: Yeniden analizde önceki slottaki `cropX` değerini de koru (`"cropX": clamp_crop_x(prev_media.get("cropX", prev.get("cropX", 50)))`) ki kullanıcı odak ayarı silinmesin.
  3. `apps/desktop/src/components/channels/studio/StudioHeader.tsx` & `ShortsProductionStudio.tsx`:
     - Aktif şablon seçicisinde `!templateFilePath` koşulunu kaldır; `templateId` değeri `availableTemplates` içinde varsa (`.json` ile içe aktarılan `filePath: ''` B-Roll şablonları dahil!) doğrudan seçili göster (`!templateId || templateId.startsWith('free_') || !(availableTemplates || []).some((t) => t.id === templateId) ? '' : templateId`). Kullanılmayan `templateFilePath` prop'unu temizle.
  4. `apps/desktop/src/components/channels/studio/StudioMediaPoolSelect.tsx`:
     - `kinds` içinde hem `'broll_video'` hem `'broll_image'` varsa (`kinds.length > 1`), kullanıcı Stüdyo içinden havuza görsel de ekleyebilsin diye iki kompakt buton sun: **`+ Video`** (`onAddPoolAsset('broll_video')`) ve **`+ Görsel`** (`onAddPoolAsset('broll_image')`); tek tür (`['bgm']`) için **`+ Havuza Ekle`** / **`+`** (`onAddPoolAsset(kinds[0])`) kalsın.
- **Tester Ajanı Doğrulama Kriterleri (Aşama 2.3):**
  - Backend (`tests/test_timeline_compiler.py`, `tests/test_channels.py`):
    - `clamp_crop_x` ve `TemplateSlotPayload` için `NaN`, `inf`, `-inf`, `"inf"`, `True` -> `50` testleri.
    - `_generate_mathematical_storyboard` sync birim testi: `existing_slots` içindeki `cropX: 85` değerinin analiz sonrası korunduğunu doğrula (hem aynı slot sayısı hem farklı `slot_count` ile).
  - Frontend (`apps/desktop/src/test/result-player.test.tsx`):
    - `StudioHeader`: `filePath: ''` olup `availableTemplates` içinde kayıtlı şablonun seçili göründüğü testi.
    - `StudioMediaPoolSelect`: `['broll_video', 'broll_image']` için `+ Video` -> `'broll_video'`, `+ Görsel` -> `'broll_image'` ve `['bgm']` için `+ Havuza Ekle` -> `'bgm'` testi.
    - `fillEmptyScenes`: `split_vertical` sahnede mevcut `media_path` ezilmeden `media_path_b` doldurma testi.
  - Tüm kapılar: `cargo test` + `ruff C901 <= 10` + `mypy --strict` + `pytest` (sync & geçerli suite) + `tsc -b` + `vitest` + `vite build` (**`<= 500.0 KB` ham / `<= 150.0 KB` gzip zorunlu!**) + `static_audit.py` + `uv run python tools/build_sidecar.py` + `run_bench.py` -> `PASS` (**Commit YOK**).

---

## AŞAMA 3 — VAAT EDİLEN UÇTAN UCA AI ÜRETİM MOTORU (DOĞAL TÜRKÇE TTS & TEK-TIK AI GÖRSEL)

> **HEDEF (Aşama 2.3 PASS Sonrası • COMMIT YOK • TEK ONAYLI BACKEND PAKET İSTİSNASI: `edge-tts`):**
> ElevenLabs anahtarı yokken bile stüdyoda gerçek, doğal Türkçe Neural ses + kelime zamanlamalı `.ass` karaoke ve ses önizleme sunmak; her sahnenin `AI Görsel Promptu` üzerinden mevcut `GEMINI_API_KEY` (`httpx`) ile tek tıkla 9:16 görsel üretip doğrudan sahneye ve Kanal Medya Havuzuna bağlamak.
> **Sıkı Bütçe Uyarıları:** Frontend `package.json` ve `Cargo.toml` için **0 yeni paket** kuralı sürer; tüm dosyalar `< 450` satır ve JS bundle `<= 500.0 KB` (`<= 150.0 KB` gzip) sınırında kalmalıdır (mevcut `487.34 kB`, kalan ham marj `~12.66 kB` — UI eklemeleri ultra-kompakt yazılacak).

### AŞAMA 3.1 — Ücretsiz Doğal Türkçe Neural TTS (`edge-tts`), Kelime Zamanlaması & Ses Önizleme
- **Coder Ajanı Direktifi:**
  1. **Onaylı Tek Paket & Derleyici/Sidecar Yapılandırması (`services/core/pyproject.toml`, `mypy.ini`, `tools/build_sidecar.py`):**
     - `services/core/pyproject.toml` `dependencies` listesine `edge-tts>=7.0.0` ekle ve `uv sync` ile kilitle (yalnız backend istisnası; `apps/desktop/package.json` ve `Cargo.toml` dokunulmaz!).
     - `mypy.ini` satır 17'deki stub muafiyetine `edge_tts,edge_tts.*` ekle (sıfır `# type: ignore`, sıfır `Any`).
     - `tools/build_sidecar.py`: `--collect-all edge_tts`, `--collect-all aiohttp`, `--collect-all certifi` ve yeni modül `--hidden-import` kayıtlarını (`services.core.hustler.infrastructure.edge_tts_adapter`, `services.core.hustler.services.slot_image_generator`) ekle.
  2. **Yeni Adaptör (`services/core/hustler/infrastructure/edge_tts_adapter.py`, `< 180` satır):**
     - `EDGE_VOICES` kataloğu: `edge:tr-TR-EmelNeural` (*Emel — Ücretsiz Neural TR [Akıcı]*), `edge:tr-TR-AhmetNeural` (*Ahmet — Ücretsiz Neural TR [Derin]*), `edge:en-US-AriaNeural` (*Aria — Ücretsiz Neural EN*), `edge:en-US-AndrewNeural` (*Andrew — Ücretsiz Neural EN*).
     - `resolve_edge_voice(voice_id: str) -> str`: `edge:` önekliyse doğrudan sesi döndür; ElevenLabs voice_id ise uygun Türkçe/doğal Edge sesine eşle (örn. Adam/Antoni -> `tr-TR-AhmetNeural`, Rachel/Bella -> `tr-TR-EmelNeural`).
     - `EdgeTTSAdapter(TTSPort)`:
       - `edge_tts.Communicate(text, edge_voice, boundary="WordBoundary")` kullan (**`boundary="WordBoundary"` zorunlu!**).
       - `asyncio.wait_for(..., timeout=45.0)` korumasıyla `stream()` üzerinden `audio` baytlarını toplayıp `output_path` dosyasına yaz (boş ses döndüyse dosya yazmadan `ValueError` fırlat).
       - `WordBoundary` olaylarından 100-ns tick dönüşümüyle (`start_ms = offset // 10_000`, `end_ms = max(start_ms + 40, (offset + duration) // 10_000)`) gerçek `list[WordTiming]` üret.
  3. **3 Katmanlı Güvenli TTS Zinciri & Önizleme Rotası (`pipeline.py`, `channel_schemas.py`, `channel_media.py`, `channel_render.py`):**
     - `pipeline.py` (`_synthesize_tts_or_fallback` & `generate_audio`):
       - (1) `voice_id.startswith("edge:")` ise doğrudan `EdgeTTSAdapter` + `AudioCache` (`.mp3` + `.timings.json`) -> `tts_mode="edge_tts"`, `has_real_alignment=bool(word_timings)`.
       - (2) ElevenLabs sesi ve `ELEVENLABS_API_KEY` varsa önce `ElevenLabsAdapter` (`tts_mode="elevenlabs"`); anahtar yoksa veya ElevenLabs hata verirse otomatik `EdgeTTSAdapter`'a düş (`tts_mode="edge_tts"`, `tts_notice="Ücretsiz Neural TTS (Edge) ile seslendirildi."`).
       - (3) `EdgeTTSAdapter` da ağ/hizmet hatası verirse mevcut sessiz tam-süreli WAV fallback (`cache_audio/{script_id}_fallback.wav`, `AudioCache`'i zehirlemeden) devreye girer (`tts_mode="fallback"`).
     - `channel_schemas.py` & `channel_media.py`: `STUDIO_VOICES = [*EDGE_VOICES, *ELEVENLABS_VOICES]` olarak `/templates` listesinde döndür (`ELEVENLABS_VOICES` sembolü geriye dönük uyumluluk için korunur).
     - `POST /api/v1/channels/tts-preview` (`Depends(verify_token)`): Kısa örnek metin (varsayılan `"Merhaba, bu ses Hustler Shorts stüdyosu için hazırlandı."`, max 140 karakter) ile `AudioCache` üzerinden ses önizleme üretip `{audio_path, tts_mode, tts_notice}` döndürür (mevcut `/api/v1/channels` öneki `lib.rs` & `securityGuard.ts` beyaz listelerinde zaten izinli!).
  4. **Ön Yüz TTS Modu & Ses Önizleme (`channelTypes.ts`, `useChannelTemplates.ts`, `StudioStyleStatsTabs.tsx`, `StudioScriptTab.tsx`, `StudioTimeline.tsx`):**
     - `DEFAULT_VOICES` başına ücretsiz Türkçe Neural sesleri (`edge:tr-TR-EmelNeural`, `edge:tr-TR-AhmetNeural`) ekle; `ttsMode` tipini `'elevenlabs' | 'edge_tts' | 'fallback'` yap.
     - `edge_tts` için yeşil/cyan `Neural TTS Hazır` etiketi göster (`fallback` uyarı toast'u yalnız gerçekten sessiz fallback'e düşülürse çıksın).
     - `StudioStyleStatsTabs.tsx` ses seçici yanına küçük **`Dinle`** (`Durdur`) önizleme butonu ekle (`POST /api/v1/channels/tts-preview` -> yerel `<audio>` ile çalar).

### AŞAMA 3.2 — Sahne AI Promptundan Tek-Tık 9:16 Görsel Üretimi (`GEMINI_API_KEY` + `httpx`, 0 Yeni Paket)
- **Coder Ajanı Direktifi:**
  1. **Yeni Servis (`services/core/hustler/services/slot_image_generator.py`, `< 160` satır):**
     - `_clean_visual_prompt(prompt: str) -> str`: `--ar ...`, `--v ...`, `--style ...`, `--no ...` Midjourney bayraklarını temizle (varsa `--no` sonrası yasakları doğal İngilizce `"Avoid: ..."` cümlesine çevir).
     - `generate_slot_image_gemini(channel_id: str, slot_id: str, prompt: str) -> tuple[str, str]`:
       - `_resolve_env_key("GEMINI_API_KEY")` yoksa sahte PNG yazma, net `RuntimeError("GEMINI_API_KEY tanımlı değil")` fırlat.
       - Mevcut `httpx.AsyncClient(timeout=60.0)` ile `("gemini-3.1-flash-image-preview", "gemini-2.5-flash-image")` modellerini sırayla dene (`POST https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent`, `headers={"x-goog-api-key": api_key}`, `generationConfig={"responseModalities": ["TEXT", "IMAGE"], "imageConfig": {"aspectRatio": "9:16"}}`).
       - Yanıttaki `inlineData` / `inline_data` base64 görselini çöz, boyut (`100 byte .. 15 MB`) ve dosya başlığı (`PNG`/`JPEG`/`WEBP` magic bytes) doğrulamasından geçir, `assets/channel_media/{safe_ch}/ai_{safe_slot}_{ms}.{ext}` göreli yoluna yaz ve `(rel_path, used_model)` döndür.
  2. **Backend Route & Rust Timeout (`channel_schemas.py`, `channel_storyboard.py` veya `channel_media.py` `< 450` satır, `apps/desktop/src-tauri/src/lib.rs`):**
     - `SlotImageGenerateRequest(slot_index: int, prompt: str = "", zone: Literal["a", "b"] = "a", save_to_pool: bool = True)`.
     - `POST /api/v1/channels/{channel_id}/templates/{template_id}/generate-slot-image` (`Depends(verify_token)`): `GEMINI_API_KEY` eksik/ağ hatasında `503` (RFC 7807 `detail`), geçersiz slot indeksinde `400`/`404`; başarılıysa `media_path` (`media_type="image"`) veya `zone=="b"` ise `media_path_b` (`media_type_b="image"`) alanını güncelleyip DB'ye kaydeder ve `save_to_pool=True` ise `repo.create_media_asset(..., asset_kind="broll_image")` ile Kanal Medya Havuzuna ekler. Yanıt: `{"template", "slot_index", "image_path", "asset", "model"}`.
     - `apps/desktop/src-tauri/src/lib.rs`: `resolve_route_timeout_secs` içine `clean.ends_with("/generate-slot-image") || clean.ends_with("/tts-preview")` (`180s`) ekle ve Rust `test_resolve_route_timeout_secs` testini güncelle.
  3. **Ön Yüz Tek-Tık AI Görsel Üret (`useChannelMediaPool.ts`, `useChannelTemplates.ts`, `ChannelsScreen.tsx`, `ShortsProductionStudio.tsx`, `StudioSceneInspector.tsx`):**
     - `useChannelMediaPool.ts`: `prependPoolAsset(asset)` ekle ki üretilen AI görseli havuza anında yansısın.
     - `useChannelTemplates.ts`: `handleGenerateSlotImage(slotIdx, prompt, zone)` — önce `await flushPendingTemplateSave()`, sonra `/generate-slot-image` çağırır, şablon + havuzu günceller, hata durumunda `failToast('Görsel Üretilemedi', ...)` gösterir.
     - `StudioSceneInspector.tsx`: `AI Görsel / Video Promptu` alanında kompakt **`AI Görsel Üret`** butonu (`isGeneratingSlotImage` durumuyla) ekle; tıklanınca mevcut slot promptuyla 9:16 görsel üretip sahneye yerleştirsin.
- **Tester Ajanı Doğrulama Kriterleri (Aşama 3):**
  - Backend (`tests/test_edge_tts_and_image.py` — sync ağırlıklı + mock `httpx` / mock `edge_tts` stream testleri!):
    - `EdgeTTSAdapter`: mock `Communicate(boundary="WordBoundary")` stream'inden `.mp3` yazımı + `100ns` tick -> `WordTiming(start_ms, end_ms)` doğruluğu + boş audio stream'de dosya yazmadan hata fırlatma + ElevenLabs key yokken `generate_audio` -> `tts_mode="edge_tts"` ve Edge de hata verirse sessiz WAV `tts_mode="fallback"` (AudioCache zehirlenmez!) testi.
    - `slot_image_generator`: `_clean_visual_prompt` bayrak temizliği, `GEMINI_API_KEY` yokken sahte dosya yazmadan hata, mock Gemini `inlineData` PNG yanıtıyla gerçek dosya yazımı + geçersiz magic bytes reddi + ilk model 404 iken ikinci modele fallback testi.
  - Rust (`apps/desktop/src-tauri/src/lib.rs`): `resolve_route_timeout_secs` için `/generate-slot-image` ve `/tts-preview` `180s` testi.
  - Frontend (`apps/desktop/src/test/result-player.test.tsx`):
    - `edge_tts` modunda `Neural TTS Hazır` etiketi (ve `fallback` uyarısının çıkmaması), `Dinle` önizleme butonu `/api/v1/channels/tts-preview` çağrısı, `AI Görsel Üret` butonu `flushPendingTemplateSave` -> `/generate-slot-image` çağrısı ve dönen görselin slota/havuza işlenmesi testi.
  - Tüm kapılar: `cargo test` + `ruff C901 <= 10` + `mypy --strict` + `pytest` (sync & geçerli suite) + `tsc -b` + `vitest` + `vite build` (**`<= 500.0 KB` ham / `<= 150.0 KB` gzip zorunlu!**) + `static_audit.py` + `uv run python tools/build_sidecar.py` + `run_bench.py` -> `PASS` (**Commit YOK — Aşama 3 canlı test + kapanış sonrası commit**).

---

## AŞAMA 4 — CANVAS-FIRST & SÜRÜKLENEBİLİR PRO-NLE STÜDYO, KISAYOL/UNDO & ŞABLON ÇIKART HIZLANDIRMA

> **HEDEF (Aşama 3 PASS Sonrası • COMMIT YOK • 0 YENİ PAKET):**
> Sol paneldeki 4 sekmeli form yığınını 2 temiz çekmeceye indirip tüm sahne/medya/altyazı/geçiş/ses ayarlarını doğrudan **Telefon Sahnesi + Zaman Çizelgesi bağlamsal sağ-tık / kesim-düğümü popover'larına** taşımak; **sürüklenebilir alt NLE panel + dinamik satır ölçekleme + cetvel/zoom/filmstrip/trim/drag-reorder** ile okunabilirliği ve formatı pro-NLE seviyesine çıkarmak; merkezi **Undo/Redo (`Ctrl+Z`) + Klavye Kısayolları** eklemek; `Şablon Çıkart` hızlandırması + tek-buton yükleniyor ibaresi ve Aşama 3 mini sertleştirmelerini tamamlamak.
> **Kapsam Dışı (Kullanıcı Kararı):** Safe-Zone kılavuzu ve boş sahne hayalet butonları EKLENMEYECEK.
> **Sıkı Bütçe & Kalite Kapıları:** **0 yeni paket** (`package.json`, `Cargo.toml`, `pyproject.toml` dokunulmaz!). Tüm kod dosyaları `< 450` satır, `C901 <= 10`, `mypy --strict`, `tsc -b` sıfır hata, JS bundle **`<= 500.0 KB` ham / `<= 150.0 KB` gzip** zorunlu (`global.css` CSS Diyeti ile `~20-25 KB` ham JS boşluğu açılacak).

### AŞAMA 4.1 — CSS Diyeti, Sürüklenebilir İkili Panel, 2-Sekmeli Sade Çekmece, Undo/Kısayol & 4 Yüzeyli Popover
- **Coder Ajanı Direktifi:**
  1. **CSS Diyeti (`apps/desktop/src/styles/global.css`, `studioShared.tsx`, `channelTypes.ts`):**
     - `global.css` içinde `@layer components` altına sık tekrarlanan uzun Tailwind sınıf kümelerini semantik sınıflar olarak taşı (`.st-card`, `.st-box`, `.st-btn-pri`, `.st-btn-sec`, `.st-inp`, `.st-lbl`, `.st-tblock`, `.st-pop`, `.ch-card`, `.ch-btn-dark`, `.ch-inp` vb. — 60-30-10 tokenları `#F7F9FC`, `#FFFFFF`, `#0A192F`, `#07090E` korunur).
     - `studioShared.tsx` ve `channelTypes.ts` içindeki `CARD`, `BOX`, `BTN_PRI`, `BTN_SEC`, `INP`, `LBL`, `T_BLOCK`, `CARD_CLS`, `BTN_DARK`, `INP_CLS` sabitlerini bu kısa sınıflara yönlendirerek JS bundle'dan en az `~15-25 KB` ham ağırlık boşalt.
  2. **Merkezi Undo / Redo & NLE Klavye Kısayolları (Yeni Saf Hook'lar — `0 yeni paket`):**
     - `apps/desktop/src/components/channels/studio/useStudioUndo.ts` (`< 110` satır): `onUpdate(patch)` çağrılarını saran en fazla `30` adımlı geçmiş yığını (`slots`, `subtitleStyle`, `subtitleCues`, `narrationScript`, `audioMix`, `durationSec`, `autoDucking`, `bgmPath`, `voiceId`, `mode` anlık görüntüsü; metin/slider akışı için `350ms` birleştirme; `template.id` değiştiğinde yığın temizlenir). `{ updateWithUndo, undo, redo, canUndo, canRedo }` döndürür.
     - `apps/desktop/src/components/channels/studio/useStudioShortcuts.ts` (`< 110` satır): Odak `input`, `textarea`, `select` veya `contentEditable` içindeyken tetiklenmez (yalnız `Escape` her zaman açık popover'ı kapatır): `Space` (oynat/duraklat), `Ctrl/Cmd+Z` (geri al), `Ctrl/Cmd+Shift+Z` / `Ctrl/Cmd+Y` (yinele), `ArrowLeft` / `ArrowRight` (önceki/sonraki sahne; `Shift` basılıysa `-1s` / `+1s` sar), `KeyS` (seçili sahneyi böl), `Delete` / `Backspace` (seçili sahneyi sil), `[` / `]` (`-0.5s` / `+0.5s`), `Home` (başa sar), `?` (kısayol rehberini aç/kapa).
     - `StudioHeader.tsx`: Üst çubuğa kompakt `↶` (`Geri Al (Ctrl+Z)`), `↷` (`Yinele (Ctrl+Shift+Z)`) ve `?` (`Klavye Kısayolları`) düğmeleri ekle.
  3. **Sürüklenebilir İkili Panel, 2-Sekmeli Sade Çekmece & Akışkan 9:16 Sahne (`ShortsProductionStudio.tsx`, `useStudioPlayback.ts`, `StudioSceneInspector.tsx`, `StudioPreviewStage.tsx`):**
     - **Sol Çekmece:** `panelWidth` varsayılanını `300px` (`260px..460px`, `localStorage` anahtarı `hustler_studio_left_w`) yap; sağ kenarda `⋮` dikey ayırıcı ve tek-tık gizle/aç korunsun. Sekmeleri 4'ten **2 temiz sekmeye** indir: **`Senaryo & Sahneler`** (`StudioScriptTab` + kompakt `StudioSceneGrid` + `Boş Sahneleri Doldur` + seçili sahne AI prompt & `✦ AI Görsel Üret` kompakt satırı) ve **`Ritim & İndir`** (`StudioStatsTab` + `StudioTemplateDnaCard`). Mükerrer altyazı/geçiş/mikser form yığınlarını sol panelden kaldır (`StudioStyleStatsTabs.tsx` kullanılmıyorsa sil veya yalnız ses önizleme yardımcısına indir).
     - **Alt Timeline Dikey Ayırıcı:** `ShortsProductionStudio.tsx` + `useStudioPlayback.ts` içine `timelineHeight` (`170px..520px`, varsayılan `235px`, `localStorage` anahtarı `hustler_studio_tl_h`) ve `StudioPreviewStage` ile `StudioTimeline` arasına belirgin `cursor-ns-resize` yatay ayırıcı bar (`↕` tutamaç, çift tık `235px` sıfırlama) ekle.
     - **Akışkan 9:16 Sahne (`StudioPreviewStage.tsx`):** Sabit `max-h-[calc(100vh-14.5rem)]` kilidini kaldır; `flex-1 min-h-0` konteyneri içinde `h-full max-h-full aspect-[9/16]` kullanarak alt panel büyüyüp küçüldükçe telefon önizlemesinin kırpılmadan ölçeklenmesini sağla.
  4. **4 Yüzeyli Bağlamsal Sağ-Tık & Tık Popover Sistemi (`StudioContextPopover.tsx` `< 340` satır + `StudioPreviewStage.tsx` + `StudioTimeline.tsx`):**
     - Tek merkezi `popover: StudioPopoverState | null` (`kind: 'media' | 'subtitle' | 'cut' | 'clip' | 'audio' | 'shortcuts'`); aynı anda yalnız **1** popover açılır, `clampPopoverPos` ile viewport dışına taşmaz, dış tık ve `Escape` ile kapanır; sağ-tık yüzeylerinde `e.preventDefault()` ile WebView2 varsayılan menüsü engellenir.
     - **Telefon Görseli (`onContextMenu`, `split_vertical` modda tıklanan Y konumuna göre üst yarı `zone: 'a'`, alt yarı `zone: 'b'`):** `Medya Değiştir`, `Havuzdan Seç` (`StudioMediaPoolSelect`), `✦ AI Görsel Üret`, `Kadraj (Tam 9:16 | 50/50 Split | Cam Kart)`, `Dolgu / Sığdır`, `Odak (Sol %15 | Orta %50 | Sağ %85)`, `Medyayı Kaldır`.
     - **Telefon Altyazısı (`onContextMenu` + hover `✎` düğmesi + `onDoubleClick` inline metin düzenleme):** Popover'da `Kelime/Ekran (1 / 2-3 / Tam)`, `Font`, `Boyut`, `Ana Metin` + `Aktif Kelime` rengi, `Kutu / Kontur`, `Kontur (px)` / `Kutu Opaklık`, `Kaynak Altyazı Maskesi` (+ `Maske Y` / `Kalınlık`). **Çift tıkla** seçili sahnenin altyazı metnini telefon üstünde inline düzenle (`Enter` kaydet, `Esc` iptal).
     - **Timeline `⚡` Kesim Düğümü (Sol/Sağ Tık):** Hemen kesimin üstünde `Geçiş Tipi`, `Geçiş SFX`, `Kamera Hareketi (Motion)`, `Tüm Geçişlere Ata`, `Tüm Sahnelere Uygula`.
     - **Timeline Klipler & Ses Şeritleri:**
       - `Görsel` klibe sağ tık: `✂ Ortadan Böl`, `+ Sonrasına Sahne Ekle`, `Medya Değiştir`, `✦ AI Görsel Üret`, `Orijinal Sesi Koru` (Blueprint'te aktif, B-Roll'de soluk/disabled), `-0.5s / +0.5s`, `Sahneyi Sil`.
       - `Konuşma` veya `Müzik` şeridine sağ tık (ve şerit başı `⚙` ikonu): **Inline Ses Mikseri & TTS Popover** (`Aktif Ses` + `Dinle/Durdur` önizleme + hata/fallback uyarısı, `Seslendir (TTS)`, `Sese Hizala`, `BGM Seç` / `Havuzdan Seç`, `Auto-Ducking` toggle, `Konuşma / Müzik / SFX / Şablon Sesi / Hız` slider'ları).

### AŞAMA 4.2 — Pro-NLE Timeline (Cetvel, Zoom, Filmstrip, Edge-Trim & Drag-Reorder), Şablon Çıkart Hızlandırma & Mini Sertleştirme
- **Coder Ajanı Direktifi:**
  1. **Pro-NLE Okunabilir Timeline (`StudioTimeline.tsx` `< 360` satır, `studioSceneHelpers.ts`, `useStudioPlayback.ts`):**
     - **Dinamik Satır Ölçekleme:** `timelineHeight` değiştikçe 5 şeridin yükseklikleri orantılı büyür/küçülür (ör. kompakt `170px` -> dar satırlar, genişletilmiş `360px+` -> `48px+` görsel şerit, büyüyen dalga formu ve rahat okunan altyazı blokları; taşma varsa `overflow-y-auto`).
     - **Zaman Cetveli & Sürekli Zoom (`1x–4x`):** Şeritlerin üstüne tıklanabilir `0s · 5s · 10s...` zaman cetveli ekle. Transport barında `Sığdır` düğmesi + sürekli Zoom kaydırıcısı (`1x..4x`, `−` / `+`) + timeline üzerinde `Ctrl+Wheel` zoom desteği sun (`onPointerSeek` yatay zoom genişliğini doğru okur).
     - **Filmstrip Mini Önizleme & Şerit Mute/Göz:** `Görsel` kliplerinde `media_path` (görsel uzantılı) veya `reference_frame` varsa `opacity-35 object-cover` arka plan önizlemesi göster. Şerit başlarına `Altyazı` görünürlük gözü (`hideSubtitles` -> önizlemede altyazıyı geçici gizler) ve `Konuşma` / `Müzik` için tek-tık `Mute` (`mutedTracks` -> `useStudioPlayback` sesini `0` yapar) düğmeleri ekle.
     - **Doğrudan Kenardan Süre Çekme (Edge Trim) & Sürükle-Bırak Sıralama:**
       - `studioSceneHelpers.ts`: Saf `reorderSlot(slots, fromIdx, toIdx)` fonksiyonunu ekle (`retimeSlotsSequential` ile süreleri kesintisiz hizalar).
       - Her `Görsel` klibinin sağ kenarında `cursor-ew-resize` tutamacı: sürüklerken canlı süre rozeti gösterir, bırakınca mevcut `resizeSlotDuration` ile sahne süresini günceller.
       - `Görsel` kliplerde HTML5 `draggable` / `onDragOver` / `onDrop` ile sahneler arası sürükle-bırak sıralama (`reorderSlot` + `alignCuesToSlots`).
  2. **`Şablon Çıkart` Paralelleştirme & Tek-Buton Yükleniyor İbaresi:**
     - `services/core/hustler/services/template_deconstructor.py`: `deconstruct_template_video` içindeki `_extract_slot_reference_frame` döngüsünü ve `_extract_sample_frames` kare çıkarımını `concurrent.futures.ThreadPoolExecutor(max_workers=4)` ile paralelleştir (slot sırası birebir korunur; `vfile is None` iken thread pool açılmaz; `deconstruct_template_video_v2` içinde `_probe_media_meta` fazladan çağrısını önle).
     - `useChannelTemplates.ts`, `ChannelsScreen.tsx`, `ChannelPrototypesTab.tsx`, `ChannelWorkspaceCards.tsx`: `cloningUrl: string | null` state'i ekle (`handleCloneTemplateFromUrl` başında `setCloningUrl(cleanUrl)`, `finally`'de `setCloningUrl(null)`). `VideoPerformanceTable` ve `ProtoCard` içindeki `Şablon Çıkart` butonlarında **yalnız tıklanan URL ile eşleşen buton** dönen spinner + `"Çıkarılıyor..."` göstersin, diğer `Şablon Çıkart` butonları işlem sürerken `disabled` olsun.
  3. **Aşama 3 Mini Sertleştirme (Güvenlik & WebView2 Uyumluluğu):**
     - `services/core/hustler/api/routes/pipeline.py`: `generate_audio` dönüşündeki `"audio_path"` değerini `.cache/audio/...` nokta-klasörü yerine zaten kopyalanmış `script_audio.as_posix()` (`cache_audio/{script_id}.{ext}`) olarak döndür (`preview_tts_voice` de otomatik aynı temiz yolu alır).
     - `services/core/hustler/services/slot_image_generator.py` & `services/core/hustler/api/routes/channel_media.py`: `safe_ch` ve `safe_slot` temizliğinde nokta karakterini kaldır (`re.sub(r"[^a-zA-Z0-9_-]", "_", ...)` -> `".."` traversal engeli).
     - Ses önizleme (`Dinle`) hatasında veya `tts_mode === 'fallback'` durumunda sessizce yutmak yerine kullanıcıya kısa durum uyarısı göster.
- **Tester Ajanı Doğrulama Kriterleri (Aşama 4):**
  - Backend (`tests/test_edge_tts_and_image.py`, `tests/test_template_deconstructor.py`):
    - `slot_image_generator` / `_channel_media_dir` içinde `"../escape"` gibi `channel_id` girdilerinin `assets/channel_media` dışına taşamadığı testi.
    - `generate_audio` yanıtındaki `audio_path`'in `cache_audio/` altında (`..` ve `.cache` içermeden) döndüğü testi.
    - Paralel `_extract_slot_reference_frame` / `deconstruct_template_video` çağrısının slot sırasını bozmadığı sync testi.
  - Frontend (`apps/desktop/src/test/result-player.test.tsx`, `apps/desktop/src/test/studio-helpers.test.ts`):
    - Eski 4-sekme seçicilerini (`2. Sahne & FX`, `3. Altyazı & Ses`) yeni 2-sekme (`Senaryo & Sahneler`, `Ritim & İndir`) + Bağlamsal Popover kontratına temizce güncelle; tüm işlevsel garantiler korunsun.
    - Yeni testler: `useStudioUndo` (`Ctrl+Z` / `Ctrl+Shift+Z` geri al & yinele), `useStudioShortcuts` (`Space`, `S`, `Delete`, `Escape` + input odaktayken tetiklenmeme), Telefon sağ-tık `Sahne Medyası` (Split A/B dahil) + Altyazı sağ-tık `Altyazı Ayarları` + Altyazı çift-tık inline düzenleme, Timeline `⚡` kesim popover'ı + `Konuşma`/`Müzik` ses mikseri popover'ı, `reorderSlot` birim testi, `Şablon Çıkart` yalnız tıklanan butonda `"Çıkarılıyor..."` + diğer butonların `disabled` olması testi.
  - Tüm kapılar: `cargo test` + `ruff C901 <= 10` + `mypy --strict` + `pytest` (sync & geçerli suite) + `tsc -b` + `vitest` + `vite build` (**`<= 500.0 KB` ham / `<= 150.0 KB` gzip zorunlu!**) + `static_audit.py` + `uv run python tools/build_sidecar.py` + `run_bench.py` -> `PASS` (**Commit YOK — Canlı test & kullanıcı onayı sonrası commit**).

---

## AŞAMA 5 — STÜDYO KALİTESİ SESLENDİRME, CANLI GPU GEÇİŞ/EFEKT ÖNİZLEME & SAĞ-TIK `SIĞDIR` FORMATI

> **HEDEF (Aşama 4 PASS Sonrası • COMMIT YOK • 0 YENİ PAKET):**
> 1) Acemi/monoton seslendirmeyi **Gemini 2.5 Flash Native TTS (`gemini-2.5-flash-preview-tts`, mevcut `GEMINI_API_KEY` + `httpx`) + Edge TTS Pro Ton/Tempo Profilleri + FFmpeg Broadcast Voice Mastering (`EQ + kompresör + -14 LUFS`)** ile gerçek stüdyo seviyesine çıkarmak;
> 2) Referans videodan **gerçek kesim geçişi (`fade_black` / `whip` / `zoom` / `cut`), SFX ve per-slot efekt/altyazı DNA'sını** çekmek ve **önizleme ekranında gerçek GPU `@keyframes` + çift-katmanlı A→B geçiş + anında canlı efekt/SFX testi** sunmak;
> 3) HUD ve Timeline çubuğundaki `Sığdır` butonlarını kaldırıp tamamen **sağ-tık bağlamsal panel** düzenine almak.
> **Sıkı Bütçe & Kalite Kapıları:** **0 yeni paket** (`package.json`, `Cargo.toml`, `pyproject.toml` dokunulmaz!). Tüm kod dosyaları `< 450` satır (`channel_render.py` şu an `443` satır — büyütülmez!), `C901 <= 10`, `mypy --strict`, `tsc -b` sıfır hata, JS bundle **`<= 500.0 KB` ham / `<= 150.0 KB` gzip** zorunlu (`global.css` `@keyframes` + mini CSS diyetiyle bundle marjı korunur).

### AŞAMA 5.1 — Pro Stüdyo Seslendirmesi (Gemini Native TTS + Edge Pro Profiller + FFmpeg Broadcast Mastering)
- **Coder Ajanı Direktifi:**
  1. **Yeni Servis `services/core/hustler/services/voice_mastering.py` (`< 130` satır):**
     - `VOICE_STYLE_PRESETS`: `shorts_energetic` (*Enerjik Shorts*: Gemini direktifi + Edge `rate="+14%"`, `pitch="+2Hz"`), `documentary_deep` (*Derin Belgesel*: Gemini direktifi + Edge `rate="+4%"`, `pitch="-3Hz"`), `news_fast` (*Hızlı Analiz*: Gemini direktifi + Edge `rate="+18%"`, `pitch="+0Hz"`), `story_calm` (*Sıcak Hikâye*: Gemini direktifi + Edge `rate="+6%"`, `pitch="-1Hz"`).
     - `master_voice_file(input_path: Path, output_path: Path, trim_silence: bool = True) -> bool`:
       - Mevcut `ffmpeg` ile yayın ses zinciri: `highpass=f=85`, `equalizer=f=180:t=q:w=1.2:g=2.2`, `equalizer=f=3200:t=q:w=1.4:g=2.8`, `acompressor=threshold=-18dB:ratio=3:attack=8:release=120:makeup=2`, `loudnorm=I=-14:TP=-1.5:LRA=7`. `trim_silence=True` iken (Gemini TTS) ölü sessizlikleri sıkılaştıran `silenceremove` eklenir; `EdgeTTSAdapter` gerçek `WordBoundary` zamanlamalarını bozmamak için `trim_silence=False` ile çağırır. `ffmpeg` yoksa/hata verirse güvenli `False` döner, kaynak dosya korunur.
     - `probe_audio_duration_sec(audio_path: Path) -> float`: `wave` stdlib (`.wav`) veya `ffprobe` ile gerçek süreyi döndürür.
     - `estimate_word_timings_for_duration(text: str, duration_sec: float) -> list[WordTiming]`: Metin kelimelerini karakter + noktalama duraklama ağırlığına göre gerçek süreye kilitler.
  2. **Yeni Adaptör `services/core/hustler/infrastructure/gemini_tts_adapter.py` (`< 190` satır):**
     - `GEMINI_VOICES`: `gemini:Kore:shorts_energetic` (*Kore — Gemini Stüdyo TR [Enerjik Shorts]*), `gemini:Charon:documentary_deep` (*Charon — Gemini Stüdyo TR [Derin Belgesel]*), `gemini:Puck:news_fast` (*Puck — Gemini Stüdyo TR [Hızlı Analiz]*), `gemini:Fenrir:documentary_deep` (*Fenrir — Gemini Stüdyo TR [Güçlü Erkek]*), `gemini:Aoede:story_calm` (*Aoede — Gemini Stüdyo TR [Sıcak Hikâye]*).
     - `parse_gemini_voice(voice_id: str) -> tuple[str, str]`: `(voice_name, style_key)` ayrıştırır (beyaz liste dışı sesler `"Kore"` / `"shorts_energetic"` varsayılanına düşer).
     - `GeminiTTSAdapter(TTSPort)`: Mevcut `GEMINI_API_KEY` + `httpx.AsyncClient(timeout=60.0)` ile `POST https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent` (`headers={"x-goog-api-key": api_key}`, `generationConfig={"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice_name}}}}`).
     - Yanıttaki `inlineData` (`audio/L16;codec=pcm;rate=24000` veya WAV/MP3) baytlarını çözer; ham PCM ise stdlib `wave` ile `24kHz / 16-bit / mono` `.wav` yazar, ardından `master_voice_file(..., trim_silence=True)` ile işleyip `output_path` dosyasına kaydeder (boş/geçersiz yanıt -> `ValueError`). Gerçek süreyi ölçüp `estimate_word_timings_for_duration` ile `list[WordTiming]` döndürür.
  3. **Edge TTS Pro Profilleri (`services/core/hustler/infrastructure/edge_tts_adapter.py`, `< 150` satır):**
     - `EDGE_VOICES` etiketlerini netleştir (`edge:tr-TR-EmelNeural@shorts_energetic`, `edge:tr-TR-AhmetNeural@documentary_deep`, + geriye uyumlu `edge:tr-TR-EmelNeural` / `edge:tr-TR-AhmetNeural` kimlikleri varsayılan `+12%` akıcı tempo kullanır).
     - `edge_tts.Communicate(clean_text, edge_voice, rate=rate, pitch=pitch, boundary="WordBoundary")` ile sentezleyip `master_voice_file(..., trim_silence=False)` uygula (kelime zamanlamaları bozulmadan yayın tonu elde edilir!).
  4. **4 Katmanlı TTS Zinciri & Sidecar (`pipeline.py`, `channel_schemas.py`, `channelTypes.ts`, `StudioScriptTab.tsx`, `StudioTimeline.tsx`, `tools/build_sidecar.py`):**
     - `STUDIO_VOICES = [*GEMINI_VOICES, *EDGE_VOICES, *ELEVENLABS_VOICES]` (`channel_schemas.py`) ve frontend `DEFAULT_VOICES` başına Gemini Stüdyo TR seslerini ekle.
     - `pipeline.py` (`_synthesize_tts_or_fallback`): `voice_id.startswith("gemini:")` ise `GEMINI_API_KEY` ile önce `GeminiTTSAdapter` (`tts_mode="gemini_tts"`, `tts_notice="Gemini Stüdyo TTS + Broadcast Mastering ile seslendirildi."`); anahtar yok veya API hatası varsa otomatik `EdgeTTSAdapter` (Pro + Mastering, `tts_mode="edge_tts"`) -> son çare sessiz WAV (`tts_mode="fallback"`).
     - Frontend `TtsMode`: `'elevenlabs' | 'gemini_tts' | 'edge_tts' | 'fallback'` (`gemini_tts` -> `Stüdyo TTS Hazır` rozeti).
     - `tools/build_sidecar.py`: `--hidden-import services.core.hustler.infrastructure.gemini_tts_adapter` ve `services.core.hustler.services.voice_mastering` ekle.

### AŞAMA 5.2 — Gerçek Kesim/Efekt Çekimi, Canlı GPU Önizleme Kontrolü & Sağ-Tık `Sığdır` Formatı
- **Coder Ajanı Direktifi:**
  1. **Gerçek Video Kesim, Geçiş & Altyazı DNA Çekimi (`template_deconstructor.py`, `template_vision_dna.py`):**
     - `template_deconstructor.py`:
       - `_detect_cut_transition(video_file: Path, cut_sec: float) -> tuple[str, str]`: Her kesim sınırında (`cut_sec - 0.12s` / `cut_sec + 0.12s`) FFmpeg `signalstats` (`YAVG` karanlık dip -> `("fade_black", "riser")`; yüksek hareket/fark -> `("whip", "whoosh")`; belirgin kontrast/ölçek sıçraması -> `("zoom", "impact")`; düz kesim -> `("cut", "none")`) analizi yap (`ThreadPoolExecutor(max_workers=4)`, `ffmpeg` yoksa güvenli mevcut dönüşümlü değerlere düş).
       - `_extract_sample_frames` / `deconstruct_template_video_v2`: Sabit 3 kare yerine mevcut slot `reference_frame` dosyalarından en fazla **6 temsilci kare** (ekstra FFmpeg çalıştırmadan!) okuyup Gemini Vision'a gönder (yoksa mevcut 3 kare yedeği).
     - `template_vision_dna.py`:
       - `analyze_frames_vision_v2` promptuna ve `_clean_scene_specs` doğrulamasına **`transition`** (`cut | crossfade | fade_black | whip | whip_left | whip_right | zoom | pop | slide_up`) ve **`sfx`** (`none | whoosh | pop | impact | glitch | riser`) alanlarını ekle; `_apply_vision_specs_to_slots` bu değerleri slotlara uygulasın.
  2. **Canlı GPU `@keyframes` Geçiş/Efekt Önizlemesi & Sahne Üstü Kontrol (`global.css`, `studioShared.tsx`, `StudioPreviewStage.tsx`, `ShortsProductionStudio.tsx`, `StudioContextPopover.tsx`):**
     - `apps/desktop/src/styles/global.css`: Gerçek GPU `@keyframes` geçiş sınıfları (`.st-tr-whip`, `.st-tr-whip-left`, `.st-tr-whip-right`, `.st-tr-zoom`, `.st-tr-pop`, `.st-tr-slide-up`, `.st-tr-crossfade`, `.st-tr-fade-black`) ve sürekli kamera hareketi sınıfları (`.st-mot-zoom-in`, `.st-mot-zoom-out`, `.st-mot-pulse`, `.st-mot-push-in`, `.st-mot-pull-out`, `.st-mot-slow-zoom`, `.st-mot-slide-left`, `.st-mot-slide-right`, `.st-mot-parallax`, `.st-mot-hud-scan`, `.st-mot-hud-glow`) tanımla; `studioShared.tsx` içindeki `TRANS_FX_CLS` ve `MOT_CLS` bu kısa CSS sınıflarını kullansın (JS küçülür).
     - `StudioPreviewStage.tsx` & `ShortsProductionStudio.tsx`:
       - `prevSlot` (önceki sahne) + `fxReplayNonce` (canlı efekt tetikleyici) + `onTestFx(idx)` ekle: Geçiş anında (`0..0.38s` veya `fxReplayNonce` tetiklendiğinde) altta `prevSlot` görünürken üstte yeni sahne gerçek `@keyframes` geçişiyle oynasın!
       - Kullanıcı `cut` popover'ından geçiş/efekt/SFX değiştirdiğinde, **`▶ Efekti Test Et`** bastığında veya Timeline'da `⚡` kesim düğümüne tıkladığında **`triggerFxPreview(idx)`** çalışsın: o sahneyi seçsin, duraklatılmışken bile geçiş + kamera hareketini önizlemede **1 kez canlı oynatsın** ve sahnede `sfx` varsa `sfxRef` üzerinden önizleme sesini anında çalsın!
       - **HUD `Sığdır` Temizliği & Canlı Kontrol:** Telefon üstü HUD'dan ayrı `Dolgu / Sığdır` butonunu kaldır (`Dolgu / Sığdır` yalnız Telefon sağ-tık `Sahne Medyası` panelinde kalır!). HUD içindeki `GEÇİŞ • EFEKT • KADRAJ` özetini tıklanabilir buton yap (tıklayınca o sahnenin `Geçiş & Efekt` popover'ını açar) + yanına minik **`▶`** (`Efekti Test Et`) butonu koy.
       - `StudioContextPopover.tsx`: `media` paneline hızlı **`Geçiş & Efekt Ayarla ▸`** geçiş düğmesi; `cut` paneline **`▶ Önizlemede Test Et`** düğmesi ekle.
  3. **Timeline `Sığdır` Sağ-Tık Menüsü (`StudioTimeline.tsx`, `StudioContextPopover.tsx`, `ShortsProductionStudio.tsx`):**
     - `StudioTimeline.tsx`: Transport barındaki sabit **`Sığdır`** butonunu kaldır (Zoom `−` / slider / `+` + `Ctrl+Wheel` kalır). Timeline cetveline (`timeline-ruler`) veya transport/boşluğa **sağ-tık** yapınca `StudioContextPopover` içinde **`timeline` (Görünüm & Ölçek)** paneli açılsın: **`Ekrana Sığdır (1x)`**, **`1.5x Detay`**, **`2x Detay`**, **`3x Makro`**, **`Panel Yüksekliğini Sıfırla`**.
     - `StudioTimeline.tsx`: `timeline-cut-${idx}` (`⚡`) tıklandığında `onSelectScene(idx)` + `onTriggerFxPreview(idx)` çağırarak sahneyi ve geçişi önizlemede anında göster.
- **Tester Ajanı Doğrulama Kriterleri (Aşama 5):**
  - Backend (`tests/test_edge_tts_and_image.py`, `tests/test_template_deconstructor.py`):
    - `GeminiTTSAdapter`: mock Gemini `inlineData` 24kHz PCM yanıtından gerçek `.wav`/mastered çıktı yazımı + `estimate_word_timings_for_duration` kelime zamanlaması + `GEMINI_API_KEY` yokken/hata verince `EdgeTTSAdapter` fallback testi.
    - `voice_mastering`: `VOICE_STYLE_PRESETS` çözümleme, `estimate_word_timings_for_duration` doğrulama ve `master_voice_file` FFmpeg filtre zinciri (mock subprocess argüman doğrulaması + `ffmpeg` yokken güvenli `False`).
    - `template_deconstructor` & `template_vision_dna`: `_detect_cut_transition` karanlık kare -> `fade_black` + `_merge_vision_payload` `scene_specs` içindeki `transition` / `sfx` temizliği ve slotlara uygulanması sync testleri.
  - Frontend (`apps/desktop/src/test/result-player.test.tsx`):
    - `gemini_tts` modunda `Stüdyo TTS Hazır` etiketi ve `DEFAULT_VOICES` içinde Gemini Stüdyo seslerinin görünmesi.
    - HUD'da ayrı `Dolgu/Sığdır` ve Timeline transport'ta ayrı `Sığdır` butonunun olmadığı; telefon sağ-tık `Sahne Medyası` panelinde `Dolgu`/`Sığdır`, Timeline cetvel sağ-tıkta `Ekrana Sığdır (1x)` / `Panel Yüksekliğini Sıfırla` çalıştığı testi.
    - HUD `GEÇİŞ • EFEKT` tıklama veya `⚡` tıklama ile `cut` popover'ın açıldığı, geçiş değişiminde veya `▶ Önizlemede Test Et` ile önizlemede `.st-tr-*` / `.st-mot-*` canlı animasyon sınıfının ve `fxReplayNonce` güncellemesinin tetiklendiği testi.
  - Tüm kapılar: `cargo test` + `ruff C901 <= 10` + `mypy --strict` + `pytest` (sync & geçerli suite) + `tsc -b` + `vitest` + `vite build` (**`<= 500.0 KB` ham / `<= 150.0 KB` gzip zorunlu!**) + `static_audit.py` + `uv run python tools/build_sidecar.py` + `run_bench.py` -> `PASS` (**Commit YOK — Canlı test & kullanıcı onayı sonrası commit**).

---

## AŞAMA 6 — WIDESCREEN YATAY 2×2 BENTO STÜDYO, %100 TAM-GENİŞLİK NLE TIMELINE & GPU ANİMASYON DÜZELTMESİ

> **HEDEF (Aşama 5 PASS Sonrası • COMMIT YOK • 0 YENİ PAKET):**
> Onaylanan widescreen prototipe (`hustler_studio_horizontal_bento_prototype`) göre sol paneldeki 4 dikey kartı **yatay 2×2 Bento ızgarasına** alıp dikey scroll'u ortadan kaldırmak; 9:16 telefon önizlemesini üst-sağ sahneye konumlandırmak; alttaki 5 katmanlı NLE Zaman Çizelgesi ve `↕` ayırıcısını **pencerenin %100 uçtan uca tam genişliğine** çıkarmak; Aşama 5 denetiminde yakalanan 2 küçük canlı-önizleme hatasını (CSS `animation` çakışması + Blueprint video seek sıfırlaması) kapatmak.
> **Sıkı Bütçe & Kalite Kapıları:** **0 yeni paket**, tüm dosyalar `< 450` satır, `tsc -b` sıfır hata, `vitest` tam PASS, JS bundle **`<= 500.0 KB` ham / `<= 150.0 KB` gzip** zorunlu (`493.74 kB` -> gereksiz mükerrer JSX temizlenerek `<= 495 KB` korunacak).

### AŞAMA 6.1 — Tam-Genişlik Alt Dock İskeleti, Yatay 2×2 Bento & 2 Canlı-Önizleme Düzeltmesi
- **Coder Ajanı Direktifi:**
  1. **Üst-Alt İskelet Tersine Çevirme (`apps/desktop/src/components/channels/ShortsProductionStudio.tsx`):**
     - Mevcut `Row( LeftPanel, Column( PreviewStage, Resizer↕, Timeline ) )` yerleşimini **`Column( Row( LeftHorizontalBento, PreviewStage ), Resizer↕ (w-full), Timeline (w-full) )`** yapısına geçir.
     - Böylece `studio-timeline-resizer` (`↕`) ve `StudioTimeline` uçtan uca `%100` pencere genişliğinde çalışır; 16+ sahne +%35 daha geniş ve okunaklı görünür.
  2. **Yatay Bento Genişliği & Güvenli Sahne Koruması (`useStudioPlayback.ts`, `StudioSceneInspector.tsx`, `StudioScriptTab.tsx`, `StudioStatsTab.tsx`):**
     - `useStudioPlayback.ts`: Yeni `localStorage` anahtarı `hustler_studio_bento_w` (varsayılan `680px`, sürükleme aralığı `340px..960px` — eski `300px` dar sütun değerini ezmeden yeni varsayılanla açılır).
     - `StudioSceneInspector.tsx`:
       - `<aside>` genişliğinde `style={{ width: `${panelWidth}px`, maxWidth: '68%' }}` kullan ki dar pencerede bile sağdaki 9:16 telefon sahnesine her zaman en az `%32` (`min-w-[300px]`) alan kalsın.
       - Üst kontrol çubuğunu tek kompakt satır yap: Sol `Senaryo & Sahneler | Ritim & İndir` (`#0A192F` aktif sekme) + orta özet hapı (`{duration}s • {slots.length} Kesim • {modeRozet}`) + sağ `◀` gizle tuşu (`StudioScriptTab` üstündeki mükerrer özet kutusunu kaldır!).
       - `Senaryo & Sahneler` gövdesini `data-testid="studio-bento-grid"` ile **`grid grid-cols-1 xl:grid-cols-2 gap-3 items-stretch`** yap:
         - **1. Satır Sol:** `Viral Konu & Fikir` kartı (`StudioScriptTab` içinden doğrudan grid hücresi olarak akacak şekilde `<div className="contents">`).
         - **1. Satır Sağ:** `Seslendirme Metni` kartı (`Stüdyo TTS Hazır` + ses seçici + `Dağıt` + `Seslendir (TTS)` tek satırda taşmadan hizalanır).
         - **2. Satır Sol:** `StudioSceneGrid` (`SAHNE, KESİM & GEÇİŞ` + `+ Sahne` + `Boş Sahneleri Doldur` + `4` sütunlu kompakt sahne karoları).
         - **2. Satır Sağ:** Seçili sahne kartı (`#N Etiket`, `↑ ↓ Sil`, revize notu + `AI ile Yeniden Üret`, `AI Görsel Prompt` + `✦ AI Görsel Üret` + `Kopyala`).
       - `Ritim & İndir` sekmesi (`StudioStatsTab.tsx`): Aynı geniş alanda `grid grid-cols-1 xl:grid-cols-2 gap-3 items-start` ile DNA + Şablon/Kitle sol sütunda, Ritim Analizi + Harici Edit Paketi sağ sütunda yatay hizalanır.
     - `StudioPreviewStage.tsx`: Üst-sağ alanda `flex-1 min-w-[300px] min-h-0` ile tam yükseklikte ortalanır.
  3. **Aşama 5 Denetiminde Yakalanan 2 Kritik Canlı-Önizleme Düzeltmesi (`StudioPreviewStage.tsx`, `useStudioPlayback.ts`):**
     - **CSS `animation` Çakışması (Geçiş + Hareket):** `StudioPreviewStage.tsx` içinde `.st-tr-*` ve `.st-mot-*` aynı `<div>` üzerinde olduğu için `global.css` kaskadında `.st-mot-*` tek `animation` özelliğini ezip geçiş animasyonunu iptal ediyordu. İki iç içe `<div>` kullan: dış `div` (`data-testid="studio-fx-stage"`, `key={fxReplayNonce}`) yalnız `${transitionBurstClass}`, iç `div` (`data-testid="studio-mot-stage"`) yalnız `${motionClass}` taşısın (iki GPU animasyonu birbirini ezmeden birlikte oynar!).
     - **Blueprint `▶ Efekti Test Et` Zaman Koruması:** `key={fxReplayNonce}` `<video>` öğesini yenilediğinde `handleVideoLoadedData` (`useStudioPlayback.ts`) `timeRef.current > 0.05 ? timeRef.current : 0.05` konumuna sarsın ki ilerideki bir sahnede efekt test ederken referans video `0.05s` başına zıplamasın.
- **Tester Ajanı Doğrulama Kriterleri (Aşama 6):**
  - Frontend (`apps/desktop/src/test/result-player.test.tsx`):
    - `studio-bento-grid` (`xl:grid-cols-2`) ile 4 ana kartın (`Viral Konu & Fikir`, `Seslendirme Metni`, `Sahne, Kesim & Geçiş`, `AI Görsel Prompt`) yatay bento konteynerinde bulunduğu ve `studio-timeline-resizer` ile `StudioTimeline`'ın tam genişlikte kök konteynerde render edildiği testi.
    - `studio-fx-stage` üzerinde yalnız `.st-tr-*` ve içteki `studio-mot-stage` üzerinde `.st-mot-*` bulunduğu (CSS `animation` çakışmasızlığı) testi.
    - Mevcut tüm 191+ Vitest testinin sıfır regresyonla geçmesi.
  - Tüm kapılar: `tsc -b` + `vitest` + `vite build` (**`<= 500.0 KB` ham / `<= 150.0 KB` gzip zorunlu!**) + `static_audit.py` + `cargo test` + `ruff` + `mypy --strict` -> `PASS` (**Commit YOK — Canlı test & kullanıcı onayı sonrası commit**).

---

## AŞAMA 7 — TEKİL KOYU SİNEMA STÜDYOSU & CANLI HATA TEMİZLİĞİ (`7.1` → `7.2`)

> **HEDEF (Aşama 6 PASS Sonrası • COMMIT YOK • 0 YENİ PAKET):**
> Canlı testte yakalanan `DISCOVERY_DEGRADED` ve AI taslak çöp metin hatalarını kökten kapatıp (`7.1`), Üretim Stüdyosunu onaylanan **Tekil Koyu Sinema Stüdyosu** prototipine (`hustler_studio_dark_cinema_prototype_final` — `48px` İkon Rail + Tek Odak Panel + Çentiksiz 9:16 Monitör + `sticky` Çarpışmasız Timeline) dönüştürmek (`7.2`).
> **Sıkı Bütçe & Kalite Kapıları:** **0 yeni paket**, tüm dosyalar `< 450` satır, `C901 <= 10`, `mypy --strict`, `tsc -b`, `vitest`, JS bundle **`<= 500.0 KB` ham / `<= 150.0 KB` gzip** (`StudioSceneGrid.tsx` silinip koyu stiller `global.css`'e alınarak JS boyutu `<= 492 KB`'ye düşürülecek).

### AŞAMA 7.1 — `DISCOVERY_DEGRADED` Kök Çözümü, LLM Hata Şeffaflığı, Temiz Fallback & Sağ-Üst Toast
- **Coder Ajanı Direktifi:**
  1. **Discovery Sorgu Normalizasyonu & Kanarya Sertleştirme (`services/core/hustler/discovery/service.py`, `services/core/hustler/api/routes/discovery.py`):**
     - `service.py`: `_normalize_search_query(topic: str) -> str` ekle — `#shorts`, `#psychology` gibi tüm `#hashtag`'leri, parantez/ayraçları temizle ve uzun video başlıklarını (`88` karakter gibi) en fazla **5–6 anlamlı anahtar kelimeye** indirge (`<= 60` karakter).
     - `_search_youtube_shorts_sync`: Temizlenen sorguyla `shorts_only=True` arama `0` sonuç verirse hemen `DEGRADED`'a düşmeden önce genel `_search_youtube_ytdlp_sync` yedeğini dene; yalnızca gerçek ağ/çıkarıcı hatasında `fallback_discovery` tetiklensin.
     - `discovery.py`: `_canary_requires_fallback` `timeout_sec` değerini `2.0` -> `5.0` yap (soğuk başlangıçta sahte `DEGRADED` engeli).
  2. **LLM Hata Nedeni & Temiz Kısa Türkçe Fallback (`services/core/hustler/api/routes/channel_storyboard.py`):**
     - `_clean_topic_for_script(topic: str) -> str`: Konudan `#hashtag`, URL ve parantez gürültüsünü temizle (`<= 65` karakter).
     - `_slot_subtitle_by_role`: 16 sahnenin tamamına aynı uzun İngilizce başlığı tekrar yapıştırıp `325 kelime / 7.08 kel/sn` üretmeyi bitir; her sahne için `seg_dur` ile orantılı kısa, çarpıcı, doğal Türkçe cümleler (`~2.2 kel/sn`) üret (konuyu yalnız kanca ve kapanışta temiz hâliyle kullan).
     - `analyze_channel_template`: LLM hata verdiğinde (`except Exception as e`) kısa kök nedeni özetle (`429 / Kota`, `API Anahtarı`, `Zaman Aşımı`, `Bağlantı`) ve `ai_notice` içinde açıkça göster (ör. `"Yapay zeka yanıt veremedi (Kota/429), temiz taslak kurguya dönüldü."`).
  3. **Sağ-Üst Konumlu & Otomatik Kapanan Toast (`apps/desktop/src/components/ui/ToastContainer.tsx`):**
     - `fixed bottom-9 right-4` konumunu **`fixed top-14 right-4`** yap (asla alttaki NLE Zaman Çizelgesini örtmesin!).
     - Yeni gelen bilgilendirme/uyarı toast'ları (`status === 200` veya `DISCOVERY_DEGRADED` / `WARNING`) için `6000ms` otomatik kapanma zamanlayıcısı ekle (manuel `×` kapatma korunur).
- **Tester Ajanı Doğrulama Kriterleri (Aşama 7.1):**
  - Backend (`tests/test_template_deconstructor.py`, `tests/test_channels.py`):
    - `_normalize_search_query` uzun hashtag'li başlığı temiz 5-6 kelimeye indirger; `_generate_mathematical_storyboard` 16 sahneli 45 sn şablonda `#shorts` gürültüsü içermez ve makul kelime hızında (`<= 3.0 kel/sn`) temiz Türkçe üretir.
  - Frontend (`apps/desktop/src/test/result-player.test.tsx`):
    - `ToastContainer` `top-14 right-4` sınıfıyla render olur ve `DISCOVERY_DEGRADED` toast'u manuel kapatma + zamanlayıcıyla temizlenir.
  - Tüm kapılar: `ruff C901 <= 10` + `mypy --strict` + `pytest` (sync) + `tsc -b` + `vitest` + `vite build` (`<= 500.0 KB` / `<= 150.0 KB`) + `static_audit.py` + `uv run python tools/build_sidecar.py` -> `PASS`.

### AŞAMA 7.2 — Tekil Koyu Sinema Stüdyosu (`48px` İkon Rail, Tek Odak Panel, Çentiksiz 9:16 & Sticky Timeline)
- **Coder Ajanı Direktifi:**
  1. **Koyu Sinema Stüdyosu CSS Sistemi (`apps/desktop/src/styles/global.css`):**
     - `.st-cinema` kök kapsamı altında tekil sakin koyu tema sınıflarını tanımla: `#0A0D13` sahne zemini (gürültülü ızgara yok), `#111622` paneller/header, `#0D111A` ikon rail & timeline dock, `#161C2A` input/kart içi, `#1E2638` ince `1px` çizgiler, `#F8FAFC` / `#94A3B8` tipografi ve koyu cam `.st-pop` bağlamsal menü yüzeyi. (Ana uygulama sayfaları mevcut `60-30-10` açık temasını korur; yalnızca tam-ekran `ShortsProductionStudio` `.st-cinema` koyu montaj odası olarak açılır!)
  2. **Minimal `44px` Koyu Header (`StudioHeader.tsx`):**
     - Yüksek kontrastlı beyaz **`Dışa Aktar`** birincil CTA (`bg-white text-[#0A0D13]`), koyu pill şablon seçici (`availableTemplates` içinde klonlanmış/seçili şablon doğru adla görünür, `Serbest Kurgu` yanlış düşmez!), `↶ ↷ ?`, `540p | 1080p`, emerald `X/Y Medya` rozeti.
  3. **`48px` Sol İkon Rail + Aynı Anda Yalnız 1 Sade Panel (`ShortsProductionStudio.tsx`, `StudioSceneInspector.tsx`, `StudioScriptTab.tsx`, `StudioStatsTab.tsx`, `useStudioPlayback.ts`):**
     - Mükerrer **`StudioSceneGrid.tsx` dosyasını kaldır** (sahne seçimi doğrudan tam-genişlik Timeline `Görsel` şeridinden yapılır — sıfır tekrar, `~3-5 KB` JS tasarrufu!).
     - Sol en kenarda `48px` dikey ikon çubuğu (`data-testid="studio-icon-rail"`): **`Senaryo`** (`script`), **`Sahne`** (`scene`), **`Havuz`** (`pool`), **`Paket`** (`stats`).
     - Sağında tek ferah odak çekmecesi (`varsayılan 310px`, `260px..440px`, `hustler_studio_rail_w`, aktif ikona veya `‹` basınca tamamen gizlenir):
       - **`Senaryo`:** Kompakt konu girişi + `AI Kurgu Üret` + ferah Türkçe senaryo kutusu + alt tek satırda ses seçici (`Kore Stüdyo TR ▾`), `▶` önizleme, `Seslendir (TTS)`, `Dağıt`. (`Viral Tara` & fikirler küçük açılır/kapanır şerit olur, ekranı boğmaz.)
       - **`Sahne`:** Seçili sahne başlığı (çift `#16` yok!), `↑ ↓ Sil`, revize notu + `AI ile Yeniden Üret`, `AI Görsel Prompt` + `✦ AI Görsel Üret` + `Kopyala`.
       - **`Havuz`:** Kanal Medya Havuzu (`StudioMediaPoolSelect` + `+ Video` / `+ Görsel` + tek-tık `Boş Sahneleri Doldur` + aktif sahneye tek-tık ata).
       - **`Paket`:** `StudioTemplateDnaCard`, Ritim Analizi, Mod (`Blueprint/B-Roll`), `.SRT/.TXT/.JSON/.WAV` indirme.
  4. **Çentiksiz 9:16 Monitör & Koyu Cam Sağ-Tık Menüsü (`StudioPreviewStage.tsx`, `StudioContextPopover.tsx`):**
     - Sahte siyah iPhone çentiğini (`Dynamic Island`) **kaldır**; modern `16px` yuvarlatılmış, ince `1px #27324A` çerçeveli saf 9:16 sinema monitörü yap.
     - `Referans Kare • Medya Bekleniyor` etiketini üst-sol köşeye sakin yarı-saydam rozet olarak al; HUD başlığındaki çift `#16: #16` tekrarını temizle (`slot.label` zaten `#` ile başlıyorsa önüne tekrar `#N:` koyma!).
     - `StudioContextPopover.tsx`: Koyu cam tema + `Sahne Medyası` menüsüne doğrudan **`Altyazı Ayarları ▸`** ve **`Geçiş & Efekt ▸`** geçiş düğmeleri ekle.
  5. **Sabit (`sticky`) Etiketli & Çarpışmasız NLE Timeline (`StudioTimeline.tsx`):**
     - Sol `88px` etiket + `M / 👁 / ⚙` hücrelerine **`sticky left-0 z-30 bg-[#0D111A] border-r border-[#1E2638]`** uygula (`4x` zoom'da sağa kaydırıldığında etiketler ve Mute/Göz/Mikser tuşları asla ekrandan kaybolmasın!).
     - `Geçiş / SFX` şeridinde klip içi metne `pl-3.5` boşluk ver ki kesim çizgisindeki sarı `⚡` düğümleri harfleri ezmesin.
- **Tester Ajanı Doğrulama Kriterleri (Aşama 7.2):**
  - Frontend (`apps/desktop/src/test/result-player.test.tsx`):
    - `studio-icon-rail` (`Senaryo`, `Sahne`, `Havuz`, `Paket`) tek panel geçişi + aktif ikona tekrar tıklayınca çekmece gizleme, `StudioPreviewStage` çentiksiz monitör + tekil `#16` HUD başlığı, `StudioTimeline` sticky etiket hücreleri, koyu cam popover + mevcut Undo/Kısayol/GPU animasyon testleri tam PASS.
  - Tüm kapılar: `tsc -b` + `vitest` + `vite build` (**`<= 500.0 KB` ham / `<= 150.0 KB` gzip zorunlu!**) + `static_audit.py` + `cargo test` + `ruff` + `mypy --strict` -> `PASS`.

---

## AŞAMA 8 — HUSTLER AI ASİSTAN (YAPISAL, SİSTEMATİK & AKICI SOHBET DENEYİMİ)

> **HEDEF (Aşama 7.2 PASS Sonrası • COMMIT YOK • 0 YENİ PAKET):**
> AI sohbetin tek parça, düz gri duvar metni ("lop diye") düşen ve göz yoran yapısını kökten düzeltmek: yapısal bölümleme (`###` başlık, kalın vurgu, temiz maddeler, kod/prompt kutuları), varsayılan **`Kısa & Net` ↔ `Detaylı`** mod, akıcı kademeli gösterim (smooth reveal), otomatik kaydırma, mesaj kopyalama ve bağlamsal takip önerileri (`followups`).
> *(Not: Sıfır-CMD kurulum paketi, masaüstü kısayolu ve GitHub Release dağıtımı kullanıcı isteğiyle en sona ertelendi.)*
> **Sıkı Bütçe & Kalite Kapıları:** **0 yeni paket**, tüm dosyalar `< 450` satır, `C901 <= 10`, `mypy --strict`, `tsc -b`, `vitest`, JS bundle **`<= 500.0 KB` ham / `<= 150.0 KB` gzip** zorunlu.

### AŞAMA 8.1 — Backend Sistematik Yanıt Protokolü, Güncel Stüdyo Bilgisi & Takip Önerileri
- **Coder Ajanı Direktifi:**
  1. `services/core/hustler/api/routes/pipeline.py`:
     - `AssistantChatRequest` içine `detail_level: Literal["concise", "detailed"] = "concise"` ekle.
     - `HUSTLER_SYSTEM_KNOWLEDGE`: Eski 6-adımlı metni güncel **Tek Stüdyo** (Koyu Sinema Stüdyosu, B-Roll/Blueprint, Gemini Stüdyo TTS + Edge Pro + Broadcast Mastering, 9:16 AI Görsel Üret, Sağ-Tık Popover'lar, NLE Timeline) mimarisiyle güncelle.
     - **Sistematik & Yormayan Format Kuralı:** `concise` modda en fazla `120-150` kelime ve kesin 3 kısa bölüm (`### Özet`, `### Aksiyonlar` — en fazla 3-4 madde `- **Başlık:** ...`, `### Sonraki Adım`); `detailed` modda en fazla `300` kelime ve yine kısa başlık + madde yapısı zorunlu olsun.
     - `_sanitize_assistant_reply`: `**kalın**`, `### başlık` ve `` `kod` `` yapılarını **silme** (yalnızca satır başı `* ` işaretlerini `- ` yap ve aşırı boş satırları teke indir).
     - `assistant_chat` yanıtına bağlama göre 2-3 kısa takip aksiyonu (`followups: list[str]`) ekle (örn. aktif sekmeye/soruya göre `"3 Kanca Öner"`, `"Ritim Analizi Yap"`, `"Görsel Prompt Yaz"`).

### AŞAMA 8.2 — Frontend Yapısal Mesaj Renderer, Kademeli Akış & Modern Sohbet UX
- **Coder Ajanı Direktifi:**
  1. **Yeni Saf Renderer `apps/desktop/src/components/assistant/AiMessageRenderer.tsx` (`< 140` satır, `0 yeni paket`):**
     - `### Başlık`, `- **Vurgu:** açıklama`, numaralı liste (`1. ...`), satır içi `` `kod` `` ve üç-tırnak kod/prompt bloğunu (tek-tık **Kopyala** butonuyla) temiz, okunaklı bloklara dönüştür.
     - Uzun (`> 10` satır) yanıtlarda okunabilirliği korumak için opsiyonel kompakt aç/kapa veya temiz bölüm boşlukları sun.
  2. **Akıcı & Yormayan Sohbet Deneyimi (`apps/desktop/src/components/assistant/HustlerAiWidget.tsx`, `< 420` satır):**
     - **Kademeli Gösterim (Smooth Reveal):** Yeni gelen AI yanıtı tek seferde lop diye düşmek yerine akıcı kelime/parça akışıyla (`~20ms` aralık, balona tıklayınca anında tümünü göster) ekrana gelsin; geçmişten yüklenen eski mesajlar anında statik görünsün.
     - **Otomatik Aşağı Kaydırma (`messagesEndRef`):** Yeni mesaj ve akış sırasında sohbet alanı yumuşakça alta kaysın.
     - **Kontroller:** Başlıkta **`Kısa | Detaylı`** yanıt modu seçici (varsayılan `Kısa`), her AI mesajında tek-tık **`Kopyala`** butonu, son AI yanıtının altında backend'den gelen bağlamsal **`followups`** takip hapları.
     - Tek satırlık `<input>` yerine çok satırlı `<textarea>` (`Enter` gönder, `Shift+Enter` yeni satır).
- **Tester Ajanı Doğrulama Kriterleri (Aşama 8):**
  - Backend (`tests/test_api_pipeline.py`): `_sanitize_assistant_reply` `###` ve `**kalın**` yapısını korur, `* ` maddesini `- ` yapar; `POST /api/v1/pipeline/chat` `detail_level="concise"` kabul eder ve `followups` döndürür.
  - Frontend (`apps/desktop/src/test/result-player.test.tsx`): `AiMessageRenderer` başlık (`h4`/`strong`), madde listesi ve kopyala butonunu render eder; `HustlerAiWidget` `Kısa | Detaylı` seçicisini isteğe (`detail_level`) aktarır, `Shift+Enter` göndermeden satır ekler, `Enter` gönderir ve `followups` haplarını gösterir.
  - Tüm kapılar: `ruff C901 <= 10` + `mypy --strict` + `pytest` (sync) + `tsc -b` + `vitest` + `vite build` (**`<= 500.0 KB` ham / `<= 150.0 KB` gzip zorunlu!**) + `static_audit.py` + `uv run python tools/build_sidecar.py` -> `PASS`.

---

## AŞAMA 9 — AYDINLIK SİSTEM STÜDYOSU (BEYAZ TEMA), GENİŞ SOL PANEL & SADE ÜST BAR

> **HEDEF (Aşama 8 PASS Sonrası • COMMIT YOK • 0 YENİ PAKET):**
> Stüdyodaki koyu lacivert `.st-cinema` ayrışmasını kaldırarak tüm üretim stüdyosunu ana uygulamanın **Aydınlık 60-30-10 Beyaz Sistem Temasına (`#F7F9FC` zemin, `#FFFFFF` yüzeyler, `#E2E8F0` kenarlık, `#0A192F` aksiyonlar)** geçirmek (yalnızca 9:16 monitör içi sinematik `#07090E` kalır); sol odak çekmecesini genişletmek; üst bar ve monitör HUD kalabalığını sertçe temizlemek; tekrar eden Tailwind sınıflarını `global.css` içine taşıyarak JS bundle bütçesinde nefes alanı (`< 492 KB` ham / `< 146 KB` gzip) açmak.
> **Sıkı Bütçe & Kalite Kapıları:** **0 yeni paket**, tüm dosyalar `< 450` satır, `tsc -b`, `vitest`, `vite build` (**`<= 500.0 KB` ham / `<= 150.0 KB` gzip zorunlu!**), `static_audit.py` -> `PASS`.

### AŞAMA 9.1 — Beyaz Sistem Teması (`global.css` + Studio + Timeline) & `Hustler AI` Uyum
- **Coder Ajanı Direktifi:**
  1. `apps/desktop/src/styles/global.css`:
     - `.st-cinema` koyu lacivert arka plan bloğunu ve `body:has(.st-cinema) .ai-dock` koyu override bloğunu **kaldır** -> yerine temiz beyaz sistem teması (`.st-studio`) kur:
       - Zemin / sahne: `#F7F9FC` (ince nokta ızgara veya düz temiz zemin)
       - Header / İkon Rail / Çekmece / Kartlar / Timeline: `#FFFFFF` (ikincil kutular `#F7F9FC`, kenarlık `#E2E8F0`, ana metin `#07090E`, ikincil metin `#64748B`)
       - Birincil buton (`.st-cta`, `.st-btn-pri`): `#0A192F` (beyaz yazı); İkincil buton (`.st-btn-sec`): `#FFFFFF` + `#CBD5E1` kenarlık + `#0A192F` yazı.
       - Aktif ikon rail (`.st-rail-on`): `#EEF2F6` zemin + sol `2px` `#0A192F` çizgi + `#0A192F` yazı.
       - Sağ-tık Popover (`.st-pop`): temiz aydınlık cam (`rgba(255,255,255,0.97)`, `#CBD5E1` kenarlık, yumuşak gölge).
       - **9:16 Video Monitörü (`.st-phone`):** İçi koyu sinematik `#07090E`, dışında zarif ince `#CBD5E1` çerçeve ve yumuşak gölge (`rounded-2xl`, çentiksiz).
     - `StudioTimeline.tsx`, `StudioSceneInspector.tsx`, `StudioScriptTab.tsx`, `StudioPreviewStage.tsx`, `StudioContextPopover.tsx`, `StudioStatsTab.tsx`, `StudioHeader.tsx`:
       - Koyu hardcode sınıfları (`bg-[#0A0D13]`, `bg-[#0D111A]`, `bg-[#111622]`, `bg-[#161C2A]`, `border-[#1E2638]`, `text-slate-100/200/300`) kaldırıp beyaz sistem tema sınıflarına (`.st-*` + `#FFFFFF` / `#F7F9FC` / `#E2E8F0` / `#07090E` / `#0A192F`) çevir.
       - Timeline klipleri: Görsel klipleri temiz beyaz/açık gri kenarlıklı (`bg-white border-[#CBD5E1] text-[#07090E]`), seçili klip `ring-2 ring-[#0A192F]`; thumbnail olan kliplerde üstte/solda okunaklı yarı saydam koyu etiket rozeti; sticky sol etiket hücresi `bg-[#F7F9FC] border-r border-[#E2E8F0] text-[#475569]`.
       - `HustlerAiWidget.tsx`: `.ai-dock` artık beyaz temayla birebir uyumlu olduğu için ekstra koyu mod gerekmez.

### AŞAMA 9.2 — Geniş Sol Çekmece, Ultra-Sade Üst Bar & İnsan Dili HUD
- **Coder Ajanı Direktifi:**
  1. **Geniş & Rahat Sol Çekmece (`useStudioPlayback.ts` + `StudioSceneInspector.tsx`):**
     - `LEFT_W_KEY = 'hustler_studio_rail_w_v2'`, `DEFAULT_RAIL_W = 380`, aralık `340..560` (eski dar `localStorage` değerleri temizlenir).
     - Çekmece üst başlığındaki teknik jargon rozetini (`B-Roll • Temiz İsk... • 5.3s`) kaldır -> yalnızca sade sekme adı (`Senaryo`, `Sahne`, `Havuz`, `Paket`) + kapat (`<`) butonu kalsın.
  2. **Sert Üst Bar Sadeleştirmesi (`StudioHeader.tsx`):**
     - **Sol Grup (Yalnızca 2 öğe):** `< Geri` + tek **Şablon/Proje Seçici** (`select` dropdown). Aynı başlığı tekrar yazan `channelName / title` uzun yazısını ve üst bardaki tekrarlayan `8/8 Medya • Hazır` rozetini **kaldır** (medya/ses durumu zaten timeline sağ üstünde mevcut).
     - **Sağ Grup (Yalnızca 4 temiz öğe):** `↶ ↷` (Geri Al / Yinele) + `AI Asistan` + `540p / 1080p` kalite seçici + `Dışa Aktar` (render bitince `Sonucu Oynat`). `?` kısayol butonunu header'dan kaldır (`?` klavye tuşu kısayol penceresini açmaya devam etsin).
  3. **İnsan Dili Önizleme HUD (`StudioPreviewStage.tsx`):**
     - Uzun teknik enum satırını (`Sahne #1 Kanca / Giriş (0-0.9s) • ZOOM • ZOOM_IN • FULLSCREEN ▶`) kaldır -> yerine tek satır temiz hap yaz:
       - **`Sahne #1 (0.9s)`** + **`▶ Efekt`** (tıklanınca geçiş/efekt popover açılır veya efekt test edilir).
  4. **JS Bundle Bütçe Diyeti:**
     - Tekrar eden uzun Tailwind dizilerini `global.css` `.st-*` sınıflarına çekerek ham JS boyutunu mümkün olduğunca düşür (`<= 500.0 KB` ham / `<= 150.0 KB` gzip zorunlu, hedef `< 492 KB`).
- **Tester Ajanı Doğrulama Kriterleri (Aşama 9):**
  - `apps/desktop/src/test/result-player.test.tsx`: Beyaz sistem stüdyosu (`.st-studio`, `.st-cinema` yok), geniş çekmece varsayılan `380px`, sadeleştirilmiş header (çift başlık yok, `?` butonu yok), sade insan dili HUD (`ZOOM_IN`/`FULLSCREEN` ham enum yok) + mevcut tüm 195 test tam PASS.
  - Tüm kapılar: `tsc -b` + `vitest` + `vite build` (**`<= 500.0 KB` ham / `<= 150.0 KB` gzip**) + `static_audit.py` -> `PASS`.

---

## AŞAMA 10 — GERÇEK SÜRÜKLE-BIRAK NLE TIMELINE MOTORU (TAM KONTROL)

> **HEDEF (Aşama 9 PASS Sonrası • COMMIT YOK • 0 YENİ PAKET):**
> Tauri v2 Windows WebView2'de native OLE drop hedefinin HTML5 `draggable` olaylarını yutması nedeniyle çalışmayan sürükle-bırak yapısını tamamen kaldırıp; saf **Pointer Events (`onPointerDown/Move/Up`)** tabanlı klip sıralama, görünür sol+sağ kırpma tutacakları, **Havuz -> Timeline** ve **Windows Klasörü -> Timeline** medya aktarımı, Altyazı/BGM doğrudan sürükleme ve temiz filmstrip etiketlerini kurmak.
> **Sıkı Bütçe & Kalite Kapıları:** **0 yeni paket**, tüm dosyalar `< 450` satır (`useChannelTemplates.ts` `435` satırda — büyütme, mevcut `uploadChannelMedia`'yı prop olarak geçir!), JS bundle **`<= 500.0 KB` ham / `<= 150.0 KB` gzip** (mevcut `491.74 kB` / `146.27 kB`), `tsc -b`, `vitest`, `static_audit.py` -> `PASS`.

### AŞAMA 10.1 — Saf Pointer Sürükle-Bırak, Sol+Sağ Kırpma & Havuz/Dosya Aktarımı
- **Coder Ajanı Direktifi:**
  1. `apps/desktop/src/components/channels/studio/studioSceneHelpers.ts`:
     - `trimSlotLeft(slots, idx, deltaSec)` ekle (sol kenardan süreyi değiştirir, min `0.5s`, ardışık zamanları `retimeSlotsSequential` ile korur).
     - `insertMediaSlotAt(slots, insertIdx, media_path, media_type, label?)` ekle (iki sahne arasına veya sona medya atanmış yeni `2.5s` sahne ekler ve zamanları hizalar).
     - `cleanSlotBadge(slot, idx)`: `broll_image_Ekran_g_r_nt_s...` ham dosya adı kirliliği yerine temiz `#1 Kanca` sahne adını döndürsün (medya varsa küçük `VİDEO`/`GÖRSEL` rozetiyle).
  2. **Yeni Hook `apps/desktop/src/components/channels/studio/useTimelineDrag.ts` (`< 195` satır):**
     - HTML5 `draggable` / `onDragStart` / `onDrop` yapısını **tamamen kaldır**.
     - **Pointer Klip Taşıma:** Klip üzerinde `onPointerDown` (`e.stopPropagation()`, `5px` eşik: `< 5px` tıklama `onSelectScene(idx)`, `>= 5px` sürükleme taşıma başlatır) -> `window` `pointermove` / `pointerup` ile `[data-slot-idx]` hedefini bul, dikey mavi düşme çizgisi (`data-testid="timeline-drop-indicator"`) ve yüzen hayalet rozet göster, bırakınca `onReorderScene(fromIdx, toIdx)` çağır.
     - **Havuz -> Timeline Pointer Aktarımı:** Sol `Havuz` (`StudioSceneInspector.tsx`) kartlarından (`data-testid="pool-assign-${a.id}"`) `onPointerDown` ile sürükleme başlatılabilsin:
       - Bir sahne klibinin ortasına (`%20..%80`) bırakılırsa o sahnenin medyasını değiştir (`ring-2 ring-sky-500` vurgu).
       - İki sahne birleşim kenarına (`<%20` veya `>%80`) bırakılırsa `insertMediaSlotAt` ile araya yeni sahne olarak ekle!
       - `< 5px` normal tıklama mevcut "Aktif Sahneye Ata" işlevini korusun.
  3. **Windows Klasörü -> Stüdyo Doğrudan Dosya Bırakma (`apps/desktop/src/lib/ipc.ts` + `ChannelsScreen.tsx` + `ShortsProductionStudio.tsx`):**
     - `ipc.ts`: `@tauri-apps/api/webview` içinden `getCurrentWebview().onDragDropEvent` kullanan güvenli `listenNativeFileDrop(cb)` yardımcısı ekle (`'__TAURI_INTERNALS__' in window` kontrolüyle; test ortamında no-op unlisten döner, `0` ağ çağrısı).
     - Kullanıcı Windows'tan `.png/.jpg/.jpeg/.webp/.mp4/.mov/.webm` dosyasını timeline klibi (`[data-slot-idx]`) veya 9:16 monitör üstüne bıraktığında mevcut `studio.uploadChannelMedia(path)` (`ChannelsScreen.tsx` üzerinden prop olarak geçir, `useChannelTemplates.ts`'i şişirme!) ile `$APPLOCALDATA`'ya yükleyip ilgili sahneye ata; `.mp3/.wav/.m4a` bırakılırsa `bgmPath` olarak ata.

### AŞAMA 10.2 — Görünür Sol+Sağ Trim, Altyazı & BGM Sürükleme ve Temiz Filmstrip (`StudioTimeline.tsx`)
- **Coder Ajanı Direktifi:**
  1. **Görünür Çift Yönlü Kırpma Tutacakları:**
     - Her görsel klipte görünür **sol (`data-testid="timeline-trim-left-${idx}"`)** ve **sağ (`data-testid="timeline-trim-${idx}"`)** kırpma tutacakları (seçili klipte ve hover'da belirgin dikey tutacak çizgisi + sürüklerken canlı `2.4s` süre etiketi, Pointer Events tabanlı).
  2. **Temiz Filmstrip Görünümü:**
     - Klipte uzun ham dosya ismi yerine `cleanSlotBadge` (`#1 Kanca`) + medya yüklüyse sağda küçük `VİDEO` / `GÖRSEL` etiketi göster; tam dosya adını `title` ipucunda tut.
  3. **Altyazı & BGM Doğrudan Sürükleme Kontrolü:**
     - **Altyazı Şeridi:** Altyazı bloğuna tıklayınca ilgili sahneyi seç, sağ kenar tutacağı (`data-testid="timeline-cue-trim-${idx}"`) ile bitiş süresini uzat/kısalt, çift tıklayınca altyazı düzenleme/popover aç.
     - **BGM & SFX Şeridi (`data-testid="timeline-bgm-track"`):** BGM çubuğu üzerinde yatay pointer sürükleme ile `mix.bgm_offset_sec` (`0..60s`, `0.5s` adım) değerini canlı kaydır ve şeritte `Ofset: +X.Xs` rozetini göster.
- **Tester Ajanı Doğrulama Kriterleri (Aşama 10):**
  - `apps/desktop/src/test/studio-helpers.test.ts`: `trimSlotLeft`, `insertMediaSlotAt` ve `cleanSlotBadge` birim testleri.
  - `apps/desktop/src/test/result-player.test.tsx`:
    - Pointer tabanlı klip sürükle-bırak sıralama (`pointerDown -> pointerMove -> pointerUp` + `timeline-drop-indicator`),
    - Sol + sağ kırpma tutacakları (`timeline-trim-left-0` ve `timeline-trim-0`),
    - Havuz kartından (`pool-assign-...`) timeline klibine pointer sürükle-bırak ile medya atama ve kenara bırakınca yeni sahne ekleme,
    - Temiz filmstrip etiketi (`broll_image_Ekran_...` ham dosya adı klip metninde görünmez) ve BGM ofset sürükleme -> tam PASS.
  - Tüm kapılar: `tsc -b` + `vitest` (tüm 17 dosya) + `vite build` (**`<= 500.0 KB` ham / `<= 150.0 KB` gzip zorunlu!**) + `static_audit.py` -> `PASS`.

---

## AŞAMA 11 — GERÇEK VİDEO SÖKÜM & SAHNE BAZLI TAM KONTROL (DECONSTRUCTOR V2)

> **HEDEF (Aşama 10 PASS Sonrası • COMMIT YOK • 0 YENİ PAKET):**
> Yüklenen veya URL'den çekilen bir videonun stüdyoda sadece donuk fotoğraf karesi (`reference_frame.jpg`) ve `media_path: ""` boş slot olarak kalma sorununu kökten çözmek:
> 1. Her sahneyi kaynak videonun **gerçek oynatılabilir, sıralanabilir, bölünebilir ve kırpılabilir video dilimine (`media_path = base_video_path`, `mediaOffsetSec`, `source_start_sec`, `source_end_sec`)** bağlamak,
> 2. `GROQ_API_KEY` olmasa bile **Gemini 2.5 Flash Ses + Görsel Transkript Sökümü** ile videodaki konuşmayı ve gömülü yazıları zaman damgalı düzenlenebilir sahne altyazılarına aktarmak + mevcut şablonlar için **`Videoyu Yeniden Sök`** uç noktası eklemek,
> 3. Her sahnede **Zoom (`scale %100–%220`), Yatay/Dikey Konum (`cropX / cropY %0–%100`), Hız (`clipSpeed 0.5x–2.0x`), Kırpma (`mediaOffsetSec`), Sahne Sesi (`clipVolume %0–%150`) ve Altyazı** tam kontrolünü hem 9:16 canlı önizlemede hem FFmpeg `TimelineCompiler` render hattında birebir çalıştırmak,
> 4. **Zorunlu JS Bütçe Diyeti:** Mevcut ham JS `499.71 kB` (`500.0 KB` tavanına `0.29 kB` uzaklıkta!) olduğu için tekrar eden uzun Tailwind dizilerini `global.css` içine taşıyarak ham JS'yi **`<= 493 KB`** seviyesine indirmek.
> **Sıkı Bütçe & Kalite Kapıları:** **0 yeni paket**, tüm dosyalar `< 450` satır (`template_deconstructor.py` `437`, `channel_render.py` `443`, `useChannelTemplates.ts` `435` — satır tavanına dikkat!), `C901 <= 10`, `mypy --strict`, `pytest` (sync), `tsc -b`, `vitest`, `vite build` (**`<= 500.0 KB` ham / `<= 150.0 KB` gzip**), `cargo test`, `static_audit.py`, `build_sidecar.py` -> `PASS`.

### AŞAMA 11.1 — Backend Gerçek Klip Dilimleme, Gemini Transkript Sökümü & FFmpeg Sahne Transformları
- **Coder Ajanı Direktifi:**
  1. **Gerçek Klip Dilimleme (`services/core/hustler/services/template_deconstructor.py`, `< 450` satır):**
     - `_build_slot_item` içinde gerçek video dosyası (`vfile is not None`) mevcutsa:
       - `media_type = "video"`, `media_path = vfile.as_posix()`, `mediaOffsetSec = round(start_t, 2)`,
       - `source_start_sec = round(start_t, 2)`, `source_end_sec = round(end_t, 2)`,
       - `scale = 100`, `cropX = 50`, `cropY = 50`, `clipSpeed = 1.0`, `clipVolume = 100`.
     - Böylece video eklendiği anda tüm sahneler gerçek video klibi olarak oynar, sıralanır, kırpılır ve render edilir (`media_path: ""` boş slot kalmaz).
  2. **Yeni Modül `services/core/hustler/services/video_transcriber.py` (`< 160` satır, `0 yeni paket`):**
     - `extract_video_transcript(video_path: str, target_language: str = "tr") -> tuple[str, list[TranscriptSegment]]`:
       - Önce `GEMINI_API_KEY` varsa FFmpeg ile videodan hafif mono `16kHz` MP3/WAV (`<= 60s`) çıkarıp `gemini-2.5-flash:generateContent` (`inline_data` ses) ile JSON zaman damgalı segmentleri (`[{"start_sec": float, "end_sec": float, "text": str}]`) ve konuşma/ekran metnini sök.
       - Gemini yoksa veya boş dönerse mevcut `transcribe_audio_with_groq` yedeğine düş.
     - `channel_media.py` içinde hem `POST /templates` hem `POST /templates/from-url` akışlarını `extract_video_transcript` ile besle; ayrıca mevcut şablonları tek tıkla yeniden sökmek için **`POST /channels/{channel_id}/templates/{template_id}/deconstruct`** uç noktasını ekle (`apps/desktop/src-tauri/src/lib.rs` `resolve_route_timeout_secs` içine `|| clean.ends_with("/deconstruct")` ekle -> `180s`).
  3. **Şema & FFmpeg Render Desteği (`channel_schemas.py` + `timeline_compiler.py` + `channel_render.py`):**
     - `TemplateSlotPayload` ve `SlotClip`: `source_start_sec: float = 0.0`, `source_end_sec: float = 0.0`, `scale: int = 100` (`100..220`), `cropY: int = 50` (`0..100`), `clipSpeed: float = 1.0` (`0.5..2.0`), `clipVolume: int = 100` (`0..150`) alanlarını ve güvenli clamp doğrulayıcılarını ekle.
     - `TimelineCompiler` (`< 450` satır, `C901 <= 10`):
       - `_fit`: `scale > 100` yakınlaştırmasını ve hem `crop_x` hem `crop_y` odak kırpmasını uygula (`(iw-ow)*(cx/100)` ve `(ih-oh)*(cy/100)`).
       - `_clip` / `add_input`: `clip_speed != 1.0` olduğunda girdi süresini `length * clip_speed` okuyup video akışına `setpts=PTS/{clip_speed:.3f}` uygula.
       - `channel_render.py` (`< 450` satır!): `_template_slot_clips` içinde yeni alanları `SlotClip`'e aktar.

### AŞAMA 11.2 — Frontend Sahne Tam Kontrol Denetçisi, Jilet Bölme (`✂ Böl`) & JS Bütçe Diyeti
- **Coder Ajanı Direktifi:**
  1. **ZORUNLU ÖN ADIM — JS Bütçe Diyeti (`<= 493 KB` hedefi):**
     - `StudioContextPopover.tsx`, `ChannelTemplatesTab.tsx`, `ChannelWorkspaceCards.tsx` ve `ChannelProfileSidebar.tsx` içindeki tekrar eden uzun Tailwind sınıf dizilerini `apps/desktop/src/styles/global.css` içine kısa `.st-*` / `.ch-*` sınıfları olarak taşıyarak en az **`8–10 kB` ham JS** boşalt.
  2. **Gerçek Jilet Bölme & Kaynak Klibe Dönüş (`studioSceneHelpers.ts` + `channelTypes.ts`):**
     - `TemplateSlotItem` içine `source_start_sec?: number`, `source_end_sec?: number`, `scale?: number`, `cropY?: number`, `clipSpeed?: number`, `clipVolume?: number` ekle (`mapTpl` içinde koru).
     - `splitSlotAtMidpoint`: Bölünen sahnede `media_path` doluysa ve `media_type === 'video'` ise sağ parçanın `media_path` değerini silme — koru ve `mediaOffsetSec` değerini `(cur.mediaOffsetSec ?? 0) + (mid - cur.start_sec) * (cur.clipSpeed ?? 1)` olarak ilerlet!
  3. **Yeni Bileşen `apps/desktop/src/components/channels/studio/StudioSceneControls.tsx` (`< 165` satır) + `StudioSceneInspector.tsx` (`Sahne` Sekmesi):**
     - Seçili sahne için tam kontrol kartı:
       - **Kaynak & Söküm Satırı:** Kaynak video varsa **`⟳ Videoyu Yeniden Sök`** butonu (`/deconstruct` çağırır); özel medya atanmışsa ve şablonun `filePath` kaynağı varsa tek-tık **`↺ Kaynak Klibe Dön`** (`media_path: template.filePath`, `media_type: 'video'`, `mediaOffsetSec: slot.source_start_sec ?? slot.start_sec`).
       - **Zaman & Hız:** `Klip Başlangıcı (In sn)` (`mediaOffsetSec`), **`Hız (0.5x – 2.0x)`** (`clipSpeed`).
       - **Kadraj & Zoom:** **`Zoom (%100 – %220)`** (`scale`), **`Yatay X (%0 – %100)`** (`cropX`), **`Dikey Y (%0 – %100)`** (`cropY`) + tek-tık `Sıfırla`.
       - **Ses & Altyazı:** **`Sahne Sesi (%0 – %150)`** (`clipVolume` + `keepTemplateAudio`) ve doğrudan **`Sahne Altyazısı`** `<textarea>` (değiştiğinde sahne altyazısını ve `subtitleCues`'u anında günceller).
  4. **Canlı 9:16 WYSIWYG Önizleme (`studioShared.tsx` `SlotPreview` + `StudioPreviewStage.tsx`):**
     - `SlotPreview`: `scale`, `cropX`, `cropY`, `clipSpeed`, `clipVolume` prop'larını al; CSS `objectPosition: '${cropX}% ${cropY}%'`, `transform: scale > 100 ? 'scale(${scale/100})' : undefined`, `<video>` üzerinde `playbackRate = speed * clipSpeed` ve `muted / volume` uygula!
- **Tester Ajanı Doğrulama Kriterleri (Aşama 11):**
  - Backend (`tests/test_template_deconstructor.py` & `tests/test_timeline_compiler.py`):
    - Gerçek video sökümünde `slots[i]["media_path"]` kaynak videoya bağlanır ve `mediaOffsetSec == start_sec`, `source_start_sec`, `source_end_sec` atanır,
    - `video_transcriber.py` Gemini JSON yanıtını parse edip `TranscriptSegment` listesine çevirir,
    - `TimelineCompiler` `scale=140`, `crop_x=25`, `crop_y=75`, `clip_speed=1.5` ile geçerli FFmpeg filtresi derler ve gerçek render alır.
  - Frontend (`apps/desktop/src/test/studio-helpers.test.ts` & `result-player.test.tsx`):
    - Video sahnesi `splitSlotAtMidpoint` ile bölündüğünde sağ parça `media_path`'i korur ve `mediaOffsetSec` kesim süresi kadar ilerler,
    - `Sahne` sekmesinde `StudioSceneControls` (`Zoom`, `Hız`, `Yatay X`, `Dikey Y`, `Sahne Sesi`, `Sahne Altyazısı`, `↺ Kaynak Klibe Dön`, `⟳ Videoyu Yeniden Sök`) çalışır ve `SlotPreview` stil/oranlarını günceller.
  - Tüm kapılar: `ruff C901 <= 10` + `mypy --strict` + `pytest` (sync) + `cargo test --lib` + `tsc -b` + `vitest` + `vite build` (**`<= 500.0 KB` ham / `<= 150.0 KB` gzip zorunlu!**) + `static_audit.py` + `uv run python tools/build_sidecar.py` -> `PASS`.

---

## AŞAMA 12 — HUSTLER AI MODEL SEÇİCİ (`AUTO` YÖNLENDİRİCİ), GÖRÜNMEZ SINIRLAR & GENİŞ SOL PANEL

> **HEDEF (Aşama 11 PASS Sonrası • COMMIT YOK • 0 YENİ PAKET):**
> 1. `Hustler AI` başlığında dar alanda kırılan ve `Hustler AI` yazısını `"Hustl..."` diye ezen yeşil `"Gemini 2.5"` rozetini tamamen kaldırıp yerine eldeki modelleri seçtiren temiz **`Auto ▾` Model Seçici** + fareyle `Auto` üzerinde bekleyince sistemin nasıl yönlendirme yaptığını anlatan özet bilgi kutusu (hover tooltip) kurmak,
> 2. Stüdyo ve AI çekmecesindeki görünür büyütme ikonlarını (`↕` ve gri hap çizgileri) tamamen kaldırıp fare sınır çizgisine geldiğinde otomatik algılayan görünmez `8px` sınır bölgelerine çevirmek + Stüdyo sol panelini **`820px` (`64vw`)** genişletilebilir yapmak,
> 3. `SESLENDİRME METNİ` kutusuna sızan `"SleepNomad • 200:02 (Video 16:9)"` meta verisini kökten temizlemek.
> **Sıkı Bütçe & Kalite Kapıları:** **0 yeni paket**, tüm dosyalar `< 450` satır (`HustlerAiWidget.tsx` `< 435` satır, `useChannelTemplates.ts` `435` satır — şişirme!), `C901 <= 10`, `mypy --strict`, `pytest` (sync), `tsc -b`, `vitest`, `run_bench.py` (**`<= 500.0 KB` ham / `<= 150.0 KB` gzip**), `static_audit.py`, `build_sidecar.py` -> `PASS`.

### AŞAMA 12.1 — Backend Akıllı Model Yönlendirici (`Auto` / `Fast` / `Deep` / `Groq` / `Local`) & Hook Temizliği
- **Coder Ajanı Direktifi:**
  1. **Yeni Modül `services/core/hustler/services/assistant_router.py` (`< 135` satır, `C901 <= 10`):**
     - `ModelMode = Literal["auto", "fast", "deep", "groq", "local"]`.
     - `select_auto_target(message: str, detail_level: str) -> Literal["fast", "deep"]`: `detail_level == "detailed"`, mesaj uzunluğu `>= 140` karakter veya derin analiz anahtar kelimeleri (`strateji`, `analiz`, `senaryo`, `kanca`, `kurgu`, `karşılaştır`, `neden`, `plan`, `formül`) varsa `"deep"` (`gemini-2.5-pro`), aksi halde `"fast"` (`gemini-2.5-flash`) seçer.
     - `execute_routed_chat(prompt, model_mode, detail_level, message, gemini_key, groq_key, local_reply_fn)`:
       - `"local"` -> doğrudan yerel SQLite analizör yanıtını döner (`routed_mode="local"`).
       - `"groq"` -> `GROQ_API_KEY` varsa `llama-3.3-70b-versatile` çalıştırır; hata/eksiklikte `fast` -> `local` yedeğine düşer.
       - `"deep"` -> `GEMINI_API_KEY` varsa `gemini-2.5-pro` çalıştırır; kota/ağ hatasında otomatik `gemini-2.5-flash` -> `groq` -> `local` zincirine düşer.
       - `"fast"` -> `gemini-2.5-flash` -> `groq` -> `local`.
       - `"auto"` -> `select_auto_target` sonucuna göre `deep` veya `fast` çalıştırır ve hata/kota anında kesintisiz alt katmana düşer; yanıtta `routed_mode` döner.
  2. `services/core/hustler/infrastructure/llm_port.py` + `services/core/hustler/api/routes/pipeline.py`:
     - `llm_port.py`: Eski `llama3-8b-8192` yerine güncel `llama-3.3-70b-versatile` kullan; `LLMPort.generate_text(prompt, model_override: str | None = None)` desteği ekle.
     - `pipeline.py`: `AssistantChatRequest` içine `model_mode: Literal["auto", "fast", "deep", "groq", "local"] = "auto"` ekle ve `assistant_chat` uç noktasını `execute_routed_chat` ile bağla (`routed_mode` + `available_modes` döndür).
  3. **Hook Meta Sızıntısı Temizliği (`services/core/hustler/discovery/service.py#L98`):**
     - `_entry_to_search_item` içinde `hook` alanına `"Kanal • 200:02 (Video 16:9)"` meta metni YAZMA; temiz içerik özeti/başlık kancası ata (kanal adı ve süre zaten `channel_name` ve `duration_text` alanlarında mevcuttur).

### AŞAMA 12.2 — Frontend Temiz Model Seçici (`Auto` Hover Özeti), Görünmez Sınırlar & `820px` Sol Panel
- **Coder Ajanı Direktifi:**
  1. **`Hustler AI` Başlığı & Model Seçici (`HustlerAiWidget.tsx` `< 435` satır + `ipc.ts` + `global.css`):**
     - Sabit yeşil `"Gemini 2.5"` rozetini **tamamen kaldır**; `Hustler AI` başlığı `whitespace-nowrap` ile tek satırda tam görünsün (`+ Yeni` dar panelde sade `+` ikonu/kompakt buton olsun).
     - Başlığa marka ismi kalabalığı yapmayan şık **`Auto ▾` Model Seçici** (`data-testid="ai-model-picker"`) ekle:
       - Seçenekler: `Auto` (Varsayılan), `Hızlı Yanıt`, `Derin Analiz`, `Ultra Hızlı`, `Yerel Analizör`.
       - **Hover Açıklaması (`data-testid="ai-auto-tooltip"`):** Fare `Auto` seçicisi veya `Auto` seçeneği üzerinde `~300ms` durduğunda açılan temiz bilgi kutusu:
         *"Auto Modu: Kısa soruları düşük gecikmeli hızlı motora, senaryo/strateji ve kurgu analizlerini yüksek muhakemeli derin modele yönlendirir; kota veya gecikme anında otomatik yedek motora geçer."*
  2. **Görünmez Boyutlandırma Çizgileri (`ShortsProductionStudio.tsx`, `StudioSceneInspector.tsx`, `HustlerAiWidget.tsx`, `global.css`):**
     - `ShortsProductionStudio.tsx`: Timeline üstündeki görünür `<span>↕</span>` ikonunu ve kalın şeridi **kaldır** -> yalnızca `1px` sınır çizgisi ve üzerinde görünmez `8px` yakalama alanı (`cursor-ns-resize`) kalsın.
     - `StudioSceneInspector.tsx` & `HustlerAiWidget.tsx`: Kenarlardaki görünür gri hap çizgilerini (`w-0.5 h-6` / `h-8`) **kaldır** -> yalnızca görünmez `8px` yakalama alanı (`cursor-col-resize` / `cursor-ew-resize`) kalsın; fare üzerine gelince otomatik imleç değişsin, çift tıklayınca varsayılan genişliğe sıfırlansın.
  3. **Daha Geniş Sol Panel (`useStudioPlayback.ts` + `StudioSceneInspector.tsx`) & Senaryo Temizliği:**
     - `useStudioPlayback.ts`: `LEFT_W_KEY = 'hustler_studio_rail_w_v3'`, `DEFAULT_RAIL_W = 420`, üst sınır `820` (`Math.min(820, window.innerWidth - 360)` ile 9:16 sahneye en az `320px` koru) ve `resetLeftWidth` ekle.
     - `StudioSceneInspector.tsx`: `maxWidth: '48%'` daraltmasını **`maxWidth: '64vw'`** yap.
     - `StudioScriptTab.tsx` & `useChannelTemplates.ts`: Fikir tıklandığında veya URL klonlandığında `(Video 16:9)` / `(Shorts 9:16)` meta kalıntılarının `topic` veya `narrationScript` içine girmesini engelle.
- **Tester Ajanı Doğrulama Kriterleri (Aşama 12):**
  - Backend (`tests/test_api_pipeline.py` — sync birim testi de ekle!): `select_auto_target` kısa soruda `"fast"`, detaylı/strateji sorusunda `"deep"` seçer; `_entry_to_search_item` `hook` alanında `(Video 16:9)` / `(Shorts 9:16)` meta gürültüsü üretmez.
  - Frontend (`result-player.test.tsx`): `HustlerAiWidget` içinde `"Gemini 2.5"` rozeti görünmez, `ai-model-picker` (`Auto`, `Derin Analiz` vb.) seçimi `model_mode` olarak isteğe gider ve `Auto` hover açıklaması açılır; `studio-timeline-resizer` içinde `↕` metni bulunmaz ve sol çekmece `420px` varsayılan / `820px` üst sınırla büyütülebilir.
  - Tüm kapılar: `ruff` (`C901 <= 10` & genel) + `mypy --strict` + `pytest` (sync) + `tsc -b` + `vitest` + `run_bench.py` (**`<= 500.0 KB` ham / `<= 150.0 KB` gzip**) + `static_audit.py` + `build_sidecar.py` -> `PASS`.

---

## AŞAMA 13 — GERÇEK GEÇİŞ & ALTYAZI METRİK SÖKÜM MOTORU V3 + SAHNE KOPYALA/YAPIŞTIR + VERİ GÜDÜMLÜ KANAL NLE KALIPLARI

> **HEDEF:** (1) Çekilen/yüklenen şablonların geçişlerini (yönlü hareket, tür, geçiş süresi, kesim anı ses piki SFX, geçiş dağılımı, min/ort/maks kesim hızı) ve gerçek altyazı metriklerini (STT segmentlerinden gerçek WPM, CPS, kare başı kelime, ort. altyazı kalma süresi + Vision OCR/renk/konum/kontur/kutu/maske ölçüleri) eksiksiz söküp Stüdyo'da göstermek, tek tıkla uygulamak ve **"Kanalımın Varsayılan Stil DNA'sı"** olarak kaydedebilmek; (2) Zaman çizelgesinde sahne **Kopyala (`Ctrl+C`) / Yapıştır (`Ctrl+V`) / Çoğalt (`Ctrl+D` + `⧉ Çoğalt`) + `+ Sahne`** akışını eksiksiz açmak; (3) "Şablon Çıkart" sekmesindeki sabit süreli (`3 kesim/15sn`, `6 kesim/40sn`), `%30 UYUM` dolgu kartlarını ve Türkçe cümle içine ham İngilizce video başlığı gömen yapay kalıpları kaldırıp **kanalın gerçek Shorts metriklerine dayalı NLE kurgu kalıplarına** dönüştürmek.

- **Aşama 13.1 (Backend — `template_dna_metrics.py` + `template_deconstructor.py` + `channel_nle_presets.py` + `channel_profile.py` + `preset_copy.py` + `channel_media.py`):**
  1. **Yeni `services/core/hustler/services/template_dna_metrics.py` (`< 185` satır, `C901 <= 10`, sıfır yeni paket):**
     - **Kesim Penceresi Yönlü Geçiş & SFX Analizörü (`analyze_cut_transitions`):** Her sahne kesim noktasında (`cut_sec ± 0.18s`) FFmpeg `signalstats` + sol/sağ/üst/alt kadran parlaklık/fark kayması ve `astats` ses RMS tepe noktası analiziyle gerçek geçiş türünü (`whip_left`, `whip_right`, `slide_up`, `zoom`, `fade_black`, `crossfade`, `cut`), geçiş süresini (`transition_duration_sec`: `0.08..0.45s`) ve kesim anındaki gerçek ses efektini (`whoosh`, `pop`, `impact`, `riser`, `none`) çıkarır.
     - **Gerçek Altyazı & Ritim Metrikleri (`compute_real_dna_metrics`):** Sabit `155/135 WPM` formülünü kaldırır; çıkarılan `TranscriptSegment` dizisinden gerçek `wpm` (dakikadaki kelime), `cps` (saniyedeki karakter), `words_per_cue` (kare başı ort. kelime), `avg_cue_duration_sec` (altyazı ekranda kalma süresi) ile kesim dizisinden `min_cut_sec`, `avg_cut_sec`, `max_cut_sec`, `dominant_transition`, `transition_counts` (`dict[str, int]`) ve `pacing_label` hesaplar; Vision OCR katmanıyla (`font_preset`, `position`, `y_percent`, `primary_color`, `highlight_color`, `box_opacity`, `outline_px`, `karaoke_mode`, `source_caption_mask`) birleştirir.
     - `template_deconstructor.py` (`< 450` satır kalacak!) ve `channel_media.py` (`from-url` & `deconstruct` uçları): STT `segments` çıktısını doğrudan `compute_real_dna_metrics(...)` içine besleyerek `template_dna` ve her slotun `transition` / `sfx` alanlarını gerçek ölçümlerle günceller.
  2. **Kanal Varsayılan Stil DNA'sı Kaydı (`channel_profile.py` + `channels.py`):**
     - `ChannelProfile` veri modeline `default_style_dna: Optional[dict[str, object]] = None` ekle (mevcut JSON profil sütununda sıfır SQLite şema göçü riskiyle saklanır).
     - `POST /api/v1/channels/{channel_id}/style-dna` (`Depends(verify_token)`): Seçili şablonun `subtitle_style`, `dominant_transition`, `transition_sequence`, `avg_cut_sec`, `sfx_pattern` verilerini kanalın kalıcı `default_style_dna` alanı olarak kaydeder ve güncel profili döner (Aşama 14'teki %100 özgün kanal Shorts üreticisi doğrudan bu DNA'yı kullanacak!).
  3. **Veri Güdümlü Kanal NLE Kalıpları (`services/core/hustler/services/channel_nle_presets.py` `< 195` satır + `preset_copy.py`):**
     - `channel_profile.py` içindeki şişkin sabit kalıp mantığını `channel_nle_presets.py` dosyasına taşı (`channel_profile.py` `647` satırdan `< 430` satıra düşecek!).
     - Sabit `15sn / 3 kesim` ve `40sn / 6 kesim` değerlerini sil: Kanalın `profile.avg_short_duration_sec` (`18..42s` aralığına normalize) verisini baz al; gerçek viral Shorts ritmine uygun (`1.6..2.0s` kanca + `2.2..2.9s` gövde -> örn. `22sn = 9 sahne`, `34sn = 13 sahne`) dinamik kesim dizisi üret.
     - Kök/alt-dizge eşleşmesi ekle (`"kıyaslama"` <-> `"kıyaslama odaklı"` eşleşmeme hatasını düzelt); `%55` altı uyumsuz dolgu kartlarını (`%30 UYUM`) asla listeleme; eşik altı kalırsa kalıbı kanalın kendi niş/ton/etiketlerine göre dinamik uyarlayıp gerçek uyum skoruyla sun.
     - `preset_copy.py`: Türkçe yer tutucu altyazıların ortasına ham İngilizce YouTube video başlığı (`"Codex vs. Claude Code..."`) enjekte eden mantığı kaldır; kanalın Türkçe niş etiketleriyle (`niche_tags` / `primary_niche`) doğal, akıcı Türkçe kurgu iskeleti üret ve eğer kanalın `default_style_dna` kaydı varsa kalıplara otomatik uygula.
- **Aşama 13.2 (Frontend — Sahne Kopyala/Yapıştır/Çoğalt + Tam Metrikli `StudioTemplateDnaCard` + JS Bütçe Korunumu):**
  1. **JS Bütçe Korunumu (`DraggableChannelCard.tsx` + `App.tsx` -> `global.css`):**
     - Yeni özellik eklemeden önce `DraggableChannelCard.tsx` ve `App.tsx` içindeki tekrarlı uzun Tailwind sınıf dizgilerini `global.css` altında kısa `.ch-*` yardımcı sınıflarına taşıyarak `~2–3 KB` JS bütçesi aç (`run_bench.py` Gzip `<= 145 KB` bandında güvende kalsın).
  2. **Sahne Kopyala / Yapıştır / Çoğalt & `+ Sahne` (`studioSceneHelpers.ts`, `useStudioShortcuts.ts`, `StudioTimeline.tsx`, `StudioContextPopover.tsx`, `ShortsProductionStudio.tsx`):**
     - `studioSceneHelpers.ts`: `duplicateSlotAfter(slots, insertAfterIdx, sourceSlot)` ve `createBlankSlotAfter(slots, insertAfterIdx, defaultStyle?)` yardımcılarını ekle; tüm medya (`media_path`, `media_type`, `mediaOffsetSec`), kadraj (`scale`, `cropX`, `cropY`), hız/ses (`clipSpeed`, `clipVolume`), geçiş/hareket/SFX ve altyazı alanlarını klonlayıp sahne zamanlarını (`start_sec` / `end_sec`) ardışık yeniden hesapla ve Undo yığınına tek adımda yaz.
     - `useStudioShortcuts.ts`: Metin kutusu odaklı değilken `Ctrl+C` / `Cmd+C` (seçili sahneyi panoya kopyala + kısa bildirim), `Ctrl+V` / `Cmd+V` (kopyalanan sahneyi seçili sahnenin arkasına yapıştır), `Ctrl+D` / `Cmd+D` (seçili sahneyi anında çoğalt; tarayıcı yer imi kısayolunu `preventDefault()` ile engelle).
     - `StudioTimeline.tsx` & `StudioContextPopover.tsx`: Zaman çizelgesi üst araç çubuğuna (`✂ Böl` yanına) **`⧉ Çoğalt`** (`data-testid="timeline-dup-btn"`) ve **`+ Sahne`** (`data-testid="timeline-add-btn"`) butonlarını ekle; sahne sağ-tık menüsüne (`kind === 'clip'`) **`Kopyala`**, **`Yapıştır`** ve **`Çoğalt`** aksiyonlarını bağla.
  3. **Tam Metrikli `StudioTemplateDnaCard.tsx` (`< 165` satır) & Kanal Stil DNA Kaydı (`ipc.ts`):**
     - Stüdyo sol çekmecesindeki DNA kartında hem **Geçiş Metriklerini** (`transition_counts` dağılım rozetleri örn. `3× WHIP • 2× ZOOM • 4× CUT`, `Min/Ort/Maks` kesim süresi, baskın SFX) hem **Altyazı Metriklerini** (`WPM`, `CPS`, `Kelime/Kare`, `Ort. Süre`, `Font`, canlı renk kutucuklarıyla `Ana Renk` & `Karaoke Rengi`, `Dikey Y%`, `Kutu %` / `Kontur px`) net bir ızgarada göster.
     - Aksiyon butonları: **`Tüm DNA'yı Uygula`** (altyazı stili + geçiş/SFX dizisini tüm sahnelere uygular), **`Altyazı Stilini Uygula`**, **`Geçiş Ritmini Uygula`** ve **`★ Kanal Stilim Yap`** (`data-testid="save-channel-dna-btn"` -> `POST /api/v1/channels/{id}/style-dna` çağrısıyla kanalın varsayılan stili olarak kaydeder + bildirim gösterir).
- **Tester Ajanı Doğrulama Kriterleri (Aşama 13):**
  - Backend (`tests/test_api_pipeline.py` — sync testler): `compute_real_dna_metrics` gerçek `TranscriptSegment` dizisinden doğru `wpm`, `cps`, `words_per_cue`, `avg_cue_duration_sec` ve `transition_counts` üretir; `POST /api/v1/channels/{id}/style-dna` kanal profiline `default_style_dna` yazar; `build_channel_nle_presets` asla `%30` uyumsuz kalıp veya ham İngilizce video başlığı içeren Türkçe altyazı üretmez ve sahne sayısını Shorts temposuna (`>= 7` sahne) göre kurar.
  - Frontend (`result-player.test.tsx`): Zaman çizelgesinde `timeline-dup-btn` (`⧉ Çoğalt`), `timeline-add-btn` (`+ Sahne`) ve `Ctrl+C` / `Ctrl+V` / `Ctrl+D` kısayolları sahne sayısını artırıp zamanları ardışık günceller ve `Ctrl+Z` ile geri alınır; `StudioTemplateDnaCard` gerçek `WPM`/`CPS`/geçiş dağılımını ve `save-channel-dna-btn` aksiyonunu çalıştırır.
  - Tüm kapılar: Her dosya `< 450` satır, `ruff` (`C901 <= 10` & genel) + `mypy --strict` + `pytest` (sync) + `tsc -b` + `vitest` + `run_bench.py` (**`<= 500.0 KB` ham / `<= 150.0 KB` gzip**) + `static_audit.py` + `build_sidecar.py` -> `PASS`.

---

## AŞAMA 14 — DIŞ-KANAL İZLENME/BEĞENİ EŞİKLİ PROTOTİP MOTORU & %100 ÖZGÜN KANAL SHORTS ÜRETİCİSİ

> **HEDEF:** Prototip sekmesinden kendi kanalımızın videolarını %100 çıkarıp (`yt-dlp` `extract_flat` Shorts düşürme hatasını da düzelterek) yalnızca nişimizle ilintili **başka kanallardan belirli izlenme + beğeni barajını geçmiş** viral içerik fikirlerini çekmek; tek tıkla kaynak videoyu/sesi asla kopyalamadan yalnızca konsept açısını alıp **kendi kanalımızın Stil DNA'sı (kendi AI altyazımız + kendi geçiş ritmimiz + kendi medya havuzumuz/AI görsellerimiz)** ile %100 özgün hazır Shorts projesi üretmek.

- **Aşama 14.1 (Backend — `external_prototypes.py` + `original_shorts_builder.py` + `discovery/service.py` + `discovery.py` + `channel_stats.py` + `channels.py` + `lib.rs`):**
  1. **Dış-Kanal Shorts Keşif Düzeltmesi & İzlenme/Beğeni Zenginleştirici (`discovery/service.py` + yeni `services/core/hustler/discovery/external_prototypes.py` `< 220` satır):**
     - `discovery/service.py`: `_entry_to_search_item(..., trust_shorts_shelf: bool = False)` içinde YouTube Shorts rafından (`sp=EgIYAQ%3D%3D`) `extract_flat=True` ile dönen `duration=None` (`0`) ve `watch?v=` girdilerinin yanlışlıkla elenmesi hatasını düzelt; `like_count` alanını modele taşı.
     - `external_prototypes.py` (`< 220` satır, `C901 <= 10`):
       - Kendi kanalımızı (`channel_id`, `channel_name`, `@handle`, `own_video_ids`) %100 dışlayan `_is_same_channel` filtresini uygula; kendi kanalımızın hiçbir videosu benchmark/prototip havuzuna giremez.
       - `enrich_and_filter_external_prototypes(...)`: En güçlü dış adaylar için `ThreadPoolExecutor(max_workers=6)` (`skip_download=True`, `socket_timeout=6`) ile gerçek `view_count`, `like_count`, `duration` ve `channel_name` bilgilerini tamamla; `shorts_only=True` iken `> 65sn` olanları ele; `min_views` (varsayılan `10_000`) ve `min_likes` (varsayılan `250`) barajlarını uygula.
       - `channel_stats.py` (`611` satırdan `< 450` satıra indir — tarih/zenginleştirme yardımcılarını `services/core/hustler/services/channel_video_enricher.py` `< 185` satır içine ayır!) ve `POST /api/v1/discovery/run` (`channel_id` verildiğinde aktif kanalı dışla + `min_views` / `min_likes` parametrelerini destekle) uçlarını bu motora bağla.
  2. **Tek Tıkla `%100 Özgün Kanal Shorts` Üreticisi (`services/core/hustler/services/original_shorts_builder.py` `< 215` satır + `POST /api/v1/channels/{channel_id}/prototypes/create-original`):**
     - **Sıfır Kopya / %100 Özgünlük Kontratı:** Dış videoyu ASLA indirmez veya kesmez (`base_video_path = ""`, `mode = "broll"`, `has_original_audio = False`); kaynak videonun başlığını veya metnini birebir kopyalamaz.
     - Yalnızca prototipin **konu/merak açısını** (`prototype_title`, `prototype_hook`, `source_channel`) alır; kanalımızın **`ChannelProfile`** kimliği (`niche_label`, `content_style`, `tone`, `audience`, `visual_subject_en`) ve kayıtlı **`profile.default_style_dna`** (yoksa kanalın en yüksek uyumlu NLE kalıbı) ile birleştirir:
       - Kanalımızın kendi kesim ritmine (`avg_cut_sec`, `transition_sequence`, `sfx_pattern`) göre `8..13` sahneli zaman çizelgesi kurar.
       - Kanalımızın kendi **altyazı stilini** (`subtitle_style`: font, ana renk, karaoke rengi, Y%, kutu/kontur, kelime/kare) doğrudan şablona yazar.
       - LLM ile (bağlı değilse temiz Türkçe niş kurgu motoruyla) **%100 özgün Türkçe seslendirme metni**, sahne bazlı **AI altyazılar (`subtitle_cues`)** ve kanal estetiğimize uygun **9:16 AI görsel promptları** üretir.
       - Kanalımızın yerel **Medya Havuzunda** (`broll_video` / `broll_image` ve `bgm`) uygun varlıklar varsa sahnelere ve arka plan müziğine otomatik dağıtır (`pool_matched_slots`), boş kalan sahneleri tek tık AI görsel / havuz seçimine hazır bırakır.
     - `apps/desktop/src-tauri/src/lib.rs`: `resolve_route_timeout_secs` içine `clean.ends_with("/prototypes/create-original")` (`180` sn) ekle.
- **Aşama 14.2 (Frontend — JS Bütçe Sadeleştirmesi + Dış-Kanal Eşikli `ChannelPrototypesTab` + Tek-Tık Özgün Üretim):**
  1. **JS Bütçe Korunumu (İlk Adım — `global.css`):**
     - Gzip şu an `144.9 KB / 150.0 KB` sınırında olduğu için yeni kod eklemeden önce `ChannelPrototypesTab.tsx`, `ChannelTemplatesTab.tsx`, `ChannelProfileSidebar.tsx` ve `ChannelsScreen.tsx` (`< 410` satıra insin!) içindeki tekrarlı uzun Tailwind sınıflarını `global.css` altında kısa `.ch-*` sınıflarına taşıyarak `~3 KB` ham JS bütçesi aç.
  2. **Sıfır Kendi-Kanal Karışımı (`globalPrototypes.ts` & `flowTypes.ts`):**
     - `deriveGlobalViralPrototypes` içinden `liveStats.shorts` ve `liveStats.videos` (`'Kanal İçeriği'`) geri-düşüşünü **%100 sil** ve kaynak kanal adı kendi kanalımızla eşleşen kayıtları filtrele.
     - `GlobalViralPrototype` ve `VideoIdea` tiplerine `viewCount`, `likeCount` ve `likesFormatted` (`"9.4K Beğeni"`) ekle.
  3. **İzlenme/Beğeni Baraj Filtresi & `✦ Kanalım İçin Özgün Üret` (`ChannelPrototypesTab.tsx`, `ChannelWorkspaceCards.tsx`, `ChannelsScreen.tsx`, `ipc.ts`):**
     - `ChannelPrototypesTab.tsx`: Üst filtre çubuğuna **`data-testid="proto-threshold-picker"`** (`10K+ İzl / 250+ Beğ`, `50K+ İzl / 1K+ Beğ`, `100K+ İzl / 2.5K+ Beğ`, `Tümü`) seçicisini ekle; hem mevcut listeyi filtrelesin hem `Ara` tetiklendiğinde backend'e `min_views` ve `min_likes` göndersin.
     - `ProtoCard`: Dış kanal adı + **İzlenme + Beğeni + Süre** rozetlerini net göster; ana aksiyon butonunu **`✦ Kanalım İçin Özgün Üret`** (`data-testid="create-original-short-btn"`) yap -> `POST /api/v1/channels/{id}/prototypes/create-original` çağrısıyla üretilen %100 özgün, kanal DNA'lı şablonu doğrudan `ShortsProductionStudio` içinde aç!
- **Tester Ajanı Doğrulama Kriterleri (Aşama 14):**
  - Backend (`tests/test_api_pipeline.py` — sync testler): `_entry_to_search_item(..., trust_shorts_shelf=True)` `duration=None` Shorts raf öğelerini düşürmez; `enrich_and_filter_external_prototypes` kendi kanalımıza ait videoları %100 eler ve `min_views`/`min_likes` barajını uygular; `POST /api/v1/channels/{id}/prototypes/create-original` `base_video_path == ""` olan, kanalın `default_style_dna` altyazı/geçiş stilini ve özgün Türkçe senaryoyu taşıyan şablon üretir.
  - Frontend (`result-player.test.tsx` / `channels-store.test.ts`): `deriveGlobalViralPrototypes` kendi kanalımızın `liveStats.shorts`/`videos` kayıtlarını asla listelemez; `proto-threshold-picker` ve `create-original-short-btn` (`✦ Kanalım İçin Özgün Üret`) yeni özgün şablonu oluşturup Stüdyo'da açar.
  - Tüm kapılar: Düzenlenen/oluşturulan her dosya `< 450` satır, `ruff` (`C901 <= 10` & genel) + `mypy --strict` + `pytest` (sync) + `tsc -b` + `vitest` + `run_bench.py` (**`<= 500.0 KB` ham / `<= 150.0 KB` gzip**) + `static_audit.py` + `cargo check` (Rust `lib.rs` zaman aşımı eklendiği için) + `build_sidecar.py` -> `PASS`.

---

## AŞAMA 15 — GERÇEK YANIK ALTYAZI TESPİTİ / SÖKÜMÜ (`DELOGO` & OCR), SOL PANEL ALTYAZI STÜDYOSU & TABLO AKSİYON SABİTLEMESİ

> **HEDEF:** (1) Şablon videonun içindeki gömülü ("yanık") altyazının gerçek dikey/yatay konumunu (`yPct`, `xPct`, `wPct`, `hPct`), yazı tipini (`font`), kutu/kontur modunu (`outline` vs `box`), büyük/küçük harf durumunu (`uppercase`), renklerini ve ekran metnini (Vision OCR + çevrimdışı piksel bant dedektörü ile) sabit `%80 Kutu` varsayılanına düşmeden doğru tespit etmek; (2) Kaynak videodaki eski gömülü altyazıyı siyah şerit yerine **FFmpeg `delogo` (akıllı piksel silme) veya yumuşak bulanıklaştırma (`boxblur`)** ile temizleyip çift-altyazı çakışmasını bitirmek; (3) Sol Stüdyo rayına doğrudan **`Altyazı`** sekmesi ekleyerek tüm yazı tipi, boyut, renk, kontur, konum, Türkçe büyük harf (`İ/I`) ve kare kare altyazı listesini tek yerden kontrol ettirmek; (4) Kanal tablolarında sağa taşarak kaybolan **`Şablon Çıkart`** aksiyonunu sabitleyip görünür kılmak.

- **Aşama 15.1 (Backend — `caption_band_detector.py` + `template_vision_dna.py` + `template_deconstructor.py` + `timeline_compiler.py` + `subtitle_generator.py`):**
  1. **Çevrimdışı Piksel Bant Dedektörü & Hızlı Vision OCR (`services/core/hustler/services/caption_band_detector.py` `< 185` satır, `C901 <= 10`):**
     - `detect_burned_caption_band(frames: list[bytes]) -> dict[str, object]`: Gemini API erişilemez veya zaman aşımına uğrasa bile örneklenen karelerde (`ffmpeg` PPM/ham RGB veya luma/satürasyon şerit taramasıyla `y=%20..%88` aralığında) yüksek kontrastlı siyah konturlu sarı/beyaz/camgöbeği metin bandını bulur: gerçek `detected_caption_y_pct` (örn. merkezdeki `"Friedrich"` için `~48`, alttaki için `~78`), `mask_x_pct`, `mask_w_pct`, `mask_y_pct`, `mask_height_pct`, gerçek `caption_box_mode` (`"outline"` vs `"box"` — arka plan koyu dikdörtgen yoksa ASLA `"box"` seçmez!), baskın metin rengi (`#FFE600` / `#FFFFFF`) ve `has_burned_captions` döndürür.
     - `template_vision_dna.py`: Sabit `y_pct=80, caption_box_mode="box"` varsayılanını kaldırıp taban olarak `detect_burned_caption_band(frames)` çıktısını kullan! Gemini `2.5-flash` çağrısına `generationConfig={"thinkingConfig": {"thinkingBudget": 0}, "responseMimeType": "application/json"}` ve `timeout=18.0` ekle (düşünme gecikmesi yüzünden 12 sn'de düşmesini engelle); ayrıca Gemini'den sahne bazlı ekranda görünen yanık altyazı metinlerini (`ocr_captions: list[str]`), `caption_size` (`sm|md|lg|xl`), `caption_uppercase` (`"Friedrich"` -> `False`!) ve tam kutu koordinatlarını (`mask_x_pct`, `mask_w_pct`, `mask_y_pct`, `mask_height_pct`) al.
     - `template_deconstructor.py`: Eğer ses transkripti boşsa veya sessiz/müzikli Shorts ise Vision `ocr_captions` dizisini sahne `subtitle` ve `subtitle_cues` olarak otomatik doldur; `has_burned_captions=True` tespit edildiğinde `sub_style["mask_source_caption"] = True`, `sub_style["mask_mode"] = "delogo"` ve `sub_style["yPct"] = detected_caption_y_pct` olarak otomatik ayarla ki kaynak yazı silinip yeni altyazı tam doğru yere ve doğru fontla (`outline` / `uppercase` uyumlu) otursun!
  2. **FFmpeg `delogo` / `blur` Yanık Altyazı Silici (`timeline_compiler.py` `< 445` satır!):**
     - `timeline_compiler.py` şu an `448` satır olduğu için maske/silici filtre üretimini `caption_band_detector.py` içindeki `build_caption_cleanup_filter(mix, width, height) -> str` fonksiyonuna taşı (`timeline_compiler.py` `< 440` satıra düşsün!).
     - `mask_mode`: `"delogo"` (varsayılan — FFmpeg `delogo=x=...:y=...:w=...:h=...` ile siyah şerit koymadan kaynak yazıyı çevre piksellerle siler!), `"blur"` (bölgesel `crop` + `boxblur=18:2` + `overlay`), `"box"` (klasik yarı saydam bant) veya `"none"`.
  3. **Türkçe Büyük Harf (`İ` / `I`) Düzeltmesi (`subtitle_generator.py`):**
     - `.upper()` çağrısının Türkçe `"için"` kelimesini `"IÇIN"` yapması hatasını `tr_upper(text)` (`text.replace("i", "İ").replace("ı", "I").upper()`) ile düzelt.
- **Aşama 15.2 (Frontend — Sol Panel `Altyazı` Sekmesi + Paylaşımlı `<StudioSubtitleEditor />` + Canlı Yanık Yazı Silici + Tablo `Şablon Çıkart`):**
  1. **Paylaşımlı `<StudioSubtitleEditor />` ile Sıfır JS Şişmesi (`StudioSubtitleEditor.tsx` `< 155` satır):**
     - `StudioContextPopover.tsx` içindeki `popover.kind === 'subtitle'` kontrol bloğunu ayrı `StudioSubtitleEditor.tsx` bileşenine çıkarıp hem sağ-tık menüsünde hem yeni sol çekmece **`Altyazı`** sekmesinde ortak kullan (`StudioContextPopover.tsx` `~50` satır küçülür, net JS artışı neredeyse sıfır kalır!).
     - Sol ikon rayına (`StudioSceneInspector.tsx` `RAIL_ITEMS`) **`['captions', 'Altyazı', 'type']`** (veya mevcut ikon setinden uygun ikon) sekmesini ekle:
       - Üstte **Sökülen Altyazı Özeti & "Videodan Altyazıyı Sök"** butonu (`onDeconstructVideo`).
       - Tam Tipografi & Stil kontrolleri: Yazı Tipi (`Hormozi Impact`, `Modern Sans`, `Sinematik Serif`, `Mono`, `Pop Bold`), Boyut (`S / M / L / XL`), Kelime Gruplama (`1 Kelime`, `2-3 Kelime`, `Tam Cümle`), `Türkçe BÜYÜK HARF` anahtarı, Ana Renk & Karaoke Vurgu Rengi, Arka Plan Modu (`Kalın Kontur / Şeffaf` vs `Yarı Saydam Kutu`), `Dikey Konum %Y`, `Kontur px`, `Kutu Opaklık %`.
       - **Kaynak Yanık Altyazı Sökücü (`maskMode`):** `Kapalı` / **`Akıllı Sil (Delogo)`** / `Bulanıklaştır (Blur)` / `Koyu Şerit` seçicisi + `X%`, `Genişlik %`, `Y%`, `Yükseklik %` ince ayar sürgüleri (9:16 önizlemede `delogo`/`blur` seçiliyken siyah kutu yerine yumuşak `backdrop-blur-md` temizleme katmanı göster!).
       - Altta **Sahne / Zamanlı Altyazı Listesi (`cues` / `slots`):** Her sahnenin altyazısını doğrudan listeden düzenleme ve tıklayınca o saniyeye gitme!
  2. **Önizlemede Türkçe Büyük Harf & Tek-Altyazı Tutarlılığı (`StudioPreviewStage.tsx`):**
     - CSS `uppercase` yerine `uppercase ? text.toLocaleUpperCase('tr-TR') : text` uygula (`"TAŞIMAMAK IÇIN"` -> `"TAŞIMAMAK İÇİN"`).
  3. **Tablo Görünümünde `Şablon Çıkart` Butonunun Kaybolmasını Düzelt (`ChannelWorkspaceCards.tsx` & `ChannelsScreen.tsx`):**
     - `VideoPerformanceTable`: Sağda AI çekmecesi açıkken bile `Link / Aksiyon` sütununun yatay taşmayla ekran dışına itilmemesi için başlık sütununu esnek daralt (`max-w-[180px] xl:max-w-xs truncate`), aksiyon hücresini `whitespace-nowrap sticky right-0 bg-white/95` yap ve `ChannelsScreen.tsx` içinde hem `Shorts Videoları` hem `Uzun Videolar` tablolarında `Şablon Çıkart` aksiyonunun kesintisiz görünmesini sağla.
- **Tester Ajanı Doğrulama Kriterleri (Aşama 15):**
  - Backend (`tests/test_api_pipeline.py` / `tests/test_template_deconstructor.py` — sync testler): `detect_burned_caption_band` orta bölgede (`y ~ %48`) konturlu sarı yazı içeren örnek karede `detected_caption_y_pct` değerini `%40..%56` aralığında ve `caption_box_mode == "outline"` olarak bulur (`%80` sabit kutuya düşmez); `build_caption_cleanup_filter` `mask_mode="delogo"` iken geçerli `delogo=x=...:y=...:w=...:h=...` filtresi üretir; `tr_upper("taşımamak için") == "TAŞIMAMAK İÇİN"` döner.
  - Frontend (`result-player.test.tsx`): Sol Stüdyo rayında `Altyazı` sekmesi açılır, yazı tipi / kontur / `Akıllı Sil (Delogo)` / sahne altyazı metni doğrudan buradan değiştirilip değiştirilip kaydedilir; önizlemede Türkçe `"için"` -> `"İÇİN"` olarak çizilir; `VideoPerformanceTable` içinde `Şablon Çıkart` butonu görünür ve tıklanabilir durumdadır.
  - Tüm kapılar: Her dosya `< 450` satır, `ruff` (`C901 <= 10` & genel) + `mypy --strict` + `pytest` (sync) + `tsc -b` + `vitest` + `run_bench.py` (**`<= 500.0 KB` ham / `<= 150.0 KB` gzip**) + `static_audit.py` + `build_sidecar.py` -> `PASS`.

---

## AŞAMA 16 — MİLİSANİYELİK SES-ALTYAZI OKUMA SENKRONU (WORD-TIMING KARAOKE + 60FPS SES SAATİ + AKUSTİK DURAKLAMA HİZALAMA)

> **HEDEF:** Ses ile altyazının birbirinden kopuk ilerlemesini %100 bitirip **sesin her kelimeyi tam okuduğu milisaniyede altyazının o kelimeyi okuması / vurgulaması** ("ses altyazıyı okuyor gibi olmak zorundadır") standardını hem canlı Stüdyo önizlemesinde hem FFmpeg `.mp4` çıktısında kurmak.

- **Aşama 16.1 (Backend — Akustik Zarf Kelime Hizalama + Gerçek `WordTiming` Cues + Taze `.ass` Derlemesi):**
  1. **Akustik Ses Zarfı (Speech-Island) Kelime Hizalayıcı (`services/core/hustler/services/voice_mastering.py` `< 220` satır, `C901 <= 10`):**
     - `align_words_to_audio_envelope(text: str, audio_path: Path, fallback_dur: float) -> list[WordTiming]`: Üretilen `.wav`/`.mp3` ses dosyasını 20ms pencerelerle (`wave` veya `ffmpeg -f s16le -ar 16000 -ac 1`) tarayarak gerçek konuşma enerjisi adacıklarını (baştaki nefes boşluğunu, virgül/nokta duraklamalarını `>= 110ms` ve sondaki sessiz kuyruğu) tespit eder; kelimeleri sessiz boşluklara taşırmadan yalnızca gerçek konuşulan akustik bölgelere hece/karakter ağırlığıyla oturtur.
     - `GeminiTTSAdapter` (`gemini_tts_adapter.py`): Kör doğrusal harf bölmesi yerine `align_words_to_audio_envelope(clean_text, out_file, measured_dur)` çağırır.
     - `EdgeTTSAdapter` & `pipeline.py` (`_try_tts_with_cache`): Mastering sonrası gerçek ses süresini (`probe_audio_duration_sec`) esas alır ve `WordBoundary` zamanlarını gerçek ses süresiyle senkronlar.
  2. **Gerçek Kelime Zamanlamalarının (`words: [{w, s, e}]`) Ön Yüze Taşınması & Stale `.ass` Düzeltmesi (`pipeline.py` + `subtitle_generator.py` + `channel_render.py` + `video_transcriber.py`):**
     - `subtitle_generator.py` (`< 245` satır): `cues_from_word_timings(words: list[WordTiming], words_per_cue: int = 2) -> list[dict[str, object]]` ekle; her `cue` içine gerçek konuşma başlangıç/bitişini (`start_sec`, `end_sec`) ve kelime dizisini (`"words": [{"w": ..., "s": ..., "e": ...}]`) koy (sessiz nefes aralarında altyazı ekranda asılı kalmaz!).
     - `pipeline.py` (`generate_audio`): Yanıta `"word_timings"` ve `"subtitle_cues": cues_from_word_timings(...)` ekle.
     - `channel_render.py` (`synthesize_template_voice` & `_prepare_template_render`):
       - KÖK HATA DÜZELTMESİ: `synthesize_template_voice` içindeki kaba `build_template_cues(narration, dur)` çağrısını kaldırıp doğrudan `generate_audio`'dan gelen gerçek `word_timings` tabanlı `subtitle_cues` dizisini kaydet ve `new_slots` altyazılarını gerçek konuşma zamanlarına hizala!
       - `_prepare_template_render` / `_sync_slot_subtitles_to_ass`: Diskte eski `.ass` var diye kullanıcının yeni `subtitle_style` veya kelime/kare (`words_per_cue`) ayarını atlayan hatayı düzelt; her render'da güncel `subtitle_style` ve gerçek `word_timings` ile `.ass` dosyasını yeniden üret!
     - `caption_band_detector.py`: `mode == "blur"` seçildiğinde `delogo` yerine gerçek bölgesel bulanıklaştırma/yumuşatma uygula; `video_transcriber.py` içinde STT istemini nefes/duraklama bazlı kısa öbekler (`0.05s` hassasiyet) üretecek şekilde keskinleştir ve her segment için kelime zamanlarını (`words`) doldur.
- **Aşama 16.2 (Frontend — JS Bütçe Korunumu + 60fps Donanım Ses Saati + Kelime-Kelime Canlı Okuma Vurgusu):**
  1. **JS Bütçe Korunumu (İlk Adım — `global.css`):**
     - Ham JS şu an `492.8 KB / 500.0 KB` (`Gzip: 146.7 KB / 150.0 KB`). Yeni kod eklemeden önce `StudioStatsTab.tsx`, `StudioScriptTab.tsx`, `StudioResultPlayer.tsx` ve `HustlerAiWidget.tsx` içindeki tekrarlı uzun Tailwind sınıflarını `global.css` altında kısa `.st-*` sınıflarına taşıyarak `~4 KB` ham JS alanı aç (`Ham <= 490 KB`, `Gzip <= 146 KB` hedefi).
  2. **60fps Donanım Ses Saati Kilidi (`useStudioPlayback.ts`):**
     - KÖK HATA DÜZELTMESİ: `setInterval(..., 100)` ile `+0.1s` sayan ve sesten kopan sayacı kaldır! `requestAnimationFrame` döngüsü kur: `voiceRef.current` üzerinde aktif ses çalıyorsa (`template.audioPath && !voiceRef.current.paused`) zaman çizelgesi saatini doğrudan **`voiceRef.current.currentTime`** donanım saatinden oku (`~16ms` hassasiyet, sıfır kayma!); ses bittiğinde başa sar. Yalnızca aktif ses/video akışı yokken `performance.now()` deltası kullan.
  3. **Kelime-Kelime Okuma & Canlı Karaoke Vurgusu (`studioShared.tsx` + `StudioPreviewStage.tsx` + `channelTypes.ts`):**
     - `StudioSharedCue` ve `subtitleCues` tipine `words?: { w: string; s: number; e: number }[]` ekle.
     - `groupCueWordsForPreview`: `cue.words` mevcutsa `(time - s) / (e - s)` doğrusal tahmini yerine **tam o milisaniyede okunan gerçek kelimeyi (`w.s <= time < w.e`)** seç!
     - `StudioPreviewStage.tsx`: Aktif okunan kelime (`idx === cueGroup.activeWordIdx`) üzerinde hem vurgu rengi (`activeColor` ana renkle aynıysa hafif parlak beyaz/sarı kontrast veya alt vurgu) hem yumuşak mikro-ölçek (`data-active-word="true"`, `inline-block scale-105`) uygula ki izleyici sesin her kelimeyi tek tek okuduğunu gözle görsün!
- **Tester Ajanı Doğrulama Kriterleri (Aşama 16):**
  - Backend (`tests/test_api_pipeline.py` — sync testler): `align_words_to_audio_envelope` başında `0.4s` sessizlik ve ortasında `0.35s` duraklama olan gerçek WAV dosyasında ilk kelimeyi `>= 350ms` civarında başlatır ve duraklama boşluğuna kelime koymaz; `cues_from_word_timings` her cue içine milisaniye uyumlu `words: [{w, s, e}]` yazar; `POST /channels/{id}/templates/{tid}/tts` gerçek `words` zamanlamalı `subtitle_cues` döner.
  - Frontend (`result-player.test.tsx`): `groupCueWordsForPreview` doğrusal bölme yerine `cue.words` zaman damgalarına (`s`/`e`) göre aktif kelimeyi (`data-active-word="true"`) tam okuma anında değiştirir; `useStudioPlayback` ses çalarken `voiceRef.current.currentTime` saatine kilitlenir.
  - Tüm kapılar: Her dosya `< 450` satır, `ruff` (`C901 <= 10` & genel) + `mypy --strict` + `pytest` (sync) + `tsc -b` + `vitest` + `run_bench.py` (**`<= 500.0 KB` ham / `<= 150.0 KB` gzip**) + `static_audit.py` + `build_sidecar.py` -> `PASS`.

---

## AŞAMA 17 — GEÇİŞ SES EFEKTİ (SFX) TAM TEMİZLİĞİ + SIFIR-DROP (ZERO-JANK) STÜDYO OYNATICI MOTORU & GRAPHIFY ENTEGRASYONU

> **HEDEF:** (1) Shorts Üretim Stüdyosundaki ve render hattındaki rahatsız edici yapay geçiş ses efektlerini (`whoosh`, `pop`, `impact`, `riser`, `glitch`) hem canlı önizlemeden hem arka uç şablon/render üretiminden tamamen kaldırmak; (2) Stüdyo oynatıcısında kare düşmesine (`drop` / takılma) yol açan saniyede 120 kez `<video>.play()` + H.264 keyframe seek bombardımanını, sahne geçişinde aynı anda açılan çoklu `<video>` çözücülerini ve tüm Stüdyo ağacının her karede yeniden çizilmesini bitirip yağ gibi akıcı oynatma sağlamak; (3) `.gitignore` ve `AGENTS.md` dosyalarını `Graphify` (`graphify-out/`) ile tam uyumlu hale getirmek.

- **Aşama 17.1 (Backend & Yapılandırma — Geçiş SFX Kaldırma + `.gitignore` `Graphify` Uyumu):**
  1. **Yapay Geçiş SFX Üretimi ve Karıştırmasının Kaldırılması:**
     - `template_deconstructor.py`, `template_dna_metrics.py`, `channel_nle_presets.py`, `original_shorts_builder.py`, `channel_storyboard.py`: Sahne kesimlerine otomatik `whoosh` / `pop` / `impact` / `riser` atanmasını kaldır; varsayılan her zaman `"none"` olsun.
     - `timeline_compiler.py`: Render sırasında sahne geçişlerine sentetik `.wav` SFX karıştıran `_add_sfx_branches` çağrısını devre dışı bırak / temizle (yalnızca konuşma sesi + orijinal klip sesi + BGM temiz şekilde mikslensin; bozuk/yapay geçiş gürültüsü MP4 çıktısına da girmesin!).
  2. **`Graphify` & Çalışma Ağacı Hijyeni (`.gitignore` + `AGENTS.md`):**
     - `.gitignore`: `graphify-out/`, `.graphify/`, `graph.json`, `graph.html`, `GRAPH_REPORT.md` ve `cache_media/` dizinlerini ekle.
     - `AGENTS.md`: Eğer `graphify-out/GRAPH_REPORT.md` veya `graphify-out/graph.json` mevcutsa CLI ajanının tüm repoyu taramak yerine önce bu graf özetini kullanmasını belirten tek satırlık kural ekle.
- **Aşama 17.2 (Frontend — Geçiş SFX Arayüz/Ses Temizliği + Sıfır-Drop Donanım Video/UI Oynatıcısı):**
  1. **Stüdyodan Geçiş SFX Ses Oynatıcısı ve Kontrollerini Kaldır (~3 KB JS Tasarrufu!):**
     - `useStudioPlayback.ts`, `StudioPreviewStage.tsx`, `ShortsProductionStudio.tsx`, `UseChannelTemplates.ts`: `<audio ref={sfxRef} />`, `playSlotSfx`, sahne geçişinde `.src` değiştirip WASAPI ses oturumunu kilitleyen `useEffect` bloğunu ve `/api/v1/channels/sfx-pack` ağ çağrısını tamamen kaldır!
     - `StudioTimeline.tsx`, `StudioContextPopover.tsx`, `StudioTemplateDnaCard.tsx`, `studioSceneHelpers.ts`: Geçiş katmanındaki/menülerdeki `Geçiş SFX` seçicisini, `SFX` mikser sürgüsünü ve `splitSlotAtMidpoint` içindeki `sfx: 'pop'` atamasını kaldır (`Geçiş` katmanı yalnızca temiz görsel geçiş + kamera hareketini göstersin).
  2. **Sıfır-Drop (`Zero-Jank`) `<SlotPreview>` & Tekil Video Çözücü Mimarisi (`studioShared.tsx` + `StudioPreviewStage.tsx`):**
     - **KÖK DROP HATASI #1 (`SlotPreview` — `studioShared.tsx`):** `useEffect` bağımlılık dizisinden `timelineTime` değişkenini ÇIKAR! Oynatma sırasında (`isPlaying === true`) her `8ms`'de `v.play()` ve `v.currentTime = target` çağırmayı KES! Video yalnızca **(a)** sahne/kaynak değiştiğinde (`u`, `slotStartSec`, `mediaOffsetSec`), **(b)** `isPlaying` durumu değiştiğinde veya **(c)** kullanıcı zaman çizelgesinden elle sarma yaptığında (`seekNonce` prop'u ile) konumlanıp doğal donanım saatiyle kesintisiz aksın!
     - **KÖK DROP HATASI #2 (Çoklu `<video>` Çözücü Patlaması — `StudioPreviewStage.tsx` & `studioShared.tsx`):**
       - `studio-prev-slot-layer` katmanında ikinci bir `<video>` çözücüsü yaratmak yerine önceki sahnenin hafif `reference_frame` görselini (veya tek katman CSS geçişini) kullan; `fitMode === 'contain'` arka planında ikinci `<video>` yaratmayı kaldır (bulanık arka planı `reference_frame` veya koyu yüzeyle çiz); `baseVideoPath` boşken arka plan `<video ref={videoRef}>` kaynağını yükleme.
     - **KÖK DROP HATASI #3 (120Hz Tüm Ağaç Yeniden Çizimi — `useStudioPlayback.ts` + `React.memo`):**
       - `useStudioPlayback.ts`: `setTime` eşiğini `0.008s` (`120Hz`) yerine akıcı `0.033s` (`30fps` — insan gözü ve kelime vurgusu için ideal `33ms` çözünürlük!) yap; `StudioSceneInspector` ve `StudioHeader` bileşenlerini `memo(...)` ile sar ki oynatma esnasında sol çekmece ve üst bar her karede boşuna yeniden çizilmesin!
- **Tester Ajanı Doğrulama Kriterleri (Aşama 17):**
  - Backend (`tests/test_timeline_compiler.py` / `tests/test_template_deconstructor.py`): Şablon sökümü, NLE kalıpları ve `TimelineCompiler` sahne geçişlerine yapay SFX (`whoosh`/`pop`) eklemez (`sfx == "none"`).
  - Frontend (`result-player.test.tsx`): Stüdyoda `<audio>` geçiş SFX oynatıcısı ve `Geçiş SFX` menüsü bulunmaz; `SlotPreview` oynatma sırasında her zaman adımında `HTMLMediaElement.play()` / `currentTime` seek bombardımanı yapmaz (yalnızca sahne değişimi ve manuel `seek` anında konumlanır); mevcut kelime-kelime ses-altyazı senkronu aynen korunur.
  - Tüm kapılar: Her dosya `< 450` satır, `ruff` (`C901 <= 10` & genel) + `mypy --strict` + `pytest` (sync) + `tsc -b` + `vitest` + `run_bench.py` (**`<= 500.0 KB` ham / `<= 150.0 KB` gzip** — SFX temizliğiyle boyut daha da düşecek!) + `static_audit.py` + `build_sidecar.py` -> `PASS`.
- **Aşama 17.3 (Denetim Bulguları & Kapatma — 2 Kırık Regresyon Testi + Ardışık Dilim H.264 Decoder Flush Koruması + Ölü SFX Kodu Temizliği):**
  1. **Kırık Regresyon Testlerinin Düzeltilmesi (`FAIL` -> `PASS`):**
     - `apps/desktop/src/test/studio-helpers.test.ts` (`#L58-L66`): `splitSlotAtMidpoint` testindeki eski `expect(out[1].sfx).toBe('pop')` beklentisini `expect(out[1].sfx).toBe('none')` olarak güncelle (`vitest run` tüm 17 test dosyasında `0` hata vermeli).
     - `tests/test_channels.py` (`#L1145` — `test_hafta11_dna_v2_and_assets_api`): Eski `assert any(s.get("sfx") and s.get("sfx") != "none" for s in ref_tpl["slots"][1:])` beklentisini `assert all(s.get("sfx") == "none" for s in ref_tpl["slots"])` olarak güncelle (`pytest tests/test_channels.py` `46/46 PASS` olmalı).
  2. **Ardışık Video Dilimlerinde Sıfır H.264 Decoder Flush (`apps/desktop/src/components/channels/studio/studioShared.tsx` — `SlotPreview`):**
     - Videodan sökülen şablonlarda ardışık sahneler (`0..2.4s` `mediaOffsetSec=0` -> `2.4..5.0s` `mediaOffsetSec=2.4`) aynı kaynak videoyu (`u`) paylaşır. Sahne sınırında `v.currentTime` zaten `~2.41s` iken koşulsuz `v.currentTime = target` ataması yapmak WebView2 H.264 çözücüsünü her kesimde sıfırlayıp GOP keyframe'den tekrar çözdürür (`100–200ms` mikro-takılma).
     - `SlotPreview` içinde `lastSeekVerRef` ile manuel sarmayı (`force = seekVersion !== lastSeekVerRef.current || !isPlaying`) ayırt et: `seekToTarget(v, relSec, force)` yalnızca `force || v.readyState < 1 || Math.abs(v.currentTime - target) > 0.18` olduğunda `v.currentTime = target` atasın; ayrıca `<video>` üzerine `onLoadedMetadata` ekleyerek yeni klip (`u`) yüklendiğinde `mediaOffsetSec > 0` ise anında konumlanıp oynatmayı sürdürsün. `result-player.test.tsx` içinde ardışık dilim geçişinde (`v.readyState = 4`, `Math.abs(currentTime - target) < 0.05`) `currentTime` ataması yapılmadığını, sahne sırası değiştiğinde (`mediaOffsetSec = 9`) veya `seekVersion` arttığında anında seek yapıldığını doğrula.
  3. **Ölü SFX Derleyici Kodunun Silinmesi (`services/core/hustler/generators/timeline_compiler.py`):**
     - Çağrılmayan `_add_sfx_branches` metodunu, kullanılmayan `ensure_sfx_pack` importunu ve `_audio` içindeki erişilemeyen `sfx_lbls` `amix` dalını silerek dosyayı `440` satırdan `~414` satıra indir; `build_sidecar.py` ile ikiliyi tazele.
- **Aşama 17.4 (Derin Çalışma Zamanı & Kod Kalitesi Denetimi — Kırık `React.memo`, 30Hz `playbackRate` Yazımı ve Ses Sonrası Play/Seek Hatası):**
  1. **Kırık `StudioSceneInspector` `React.memo` Kalkanının Onarılması (`useTimelineDrag.ts` + `ShortsProductionStudio.tsx`):**
     - `useTimelineDrag.ts` (`#L92-L180`): `consumeJustDragged`, `startClipDrag` ve `startPoolDrag` fonksiyonları `useCallback` içinde olmadığı için her `32ms` oynatma adımında yeni referans üretip `StudioSceneInspector`'ın `memo(...)` korumasını %100 deliyor (sol çekmece saniyede 30 kez boşuna yeniden çiziliyor). `runSession`, `consumeJustDragged`, `startClipDrag` ve `startPoolDrag` fonksiyonlarını referans-sabit (`useCallback(..., [])` + `opts.timelineRef` yerine `latestRef.current.timelineRef`) hale getir; `StudioSceneInspectorProps` içindeki hiç okunmayan ölü `activeIdx` prop'unu da kaldır ki sahne değişimlerinde dahi gereksiz prop farkı oluşmasın.
  2. **30Hz `playbackRate` / `volume` DOM Yazımının Kesilmesi (`ShortsProductionStudio.tsx`):**
     - `ShortsProductionStudio.tsx` (`#L54`): `const mix: AudioMix = { ...DEFAULT_MIX, ...template.audioMix }` her karede yeni nesne ürettiği için `useStudioPlayback.ts` (`#L159-L170`) içindeki ses/hız `useEffect` bloğu saniyede 30 kez çalışıp medya elemanlarına tekrar tekrar `playbackRate` ve `volume` yazıyor. `mix` değerini `useMemo(() => ({ ...DEFAULT_MIX, ...template.audioMix }), [template.audioMix])` içine al.
  3. **Ses Süresinden Uzun Şablonlarda `0:00`'a Zıplama, Geri Sarmada Ses Susması ve İlk Oynatmada BGM Ofset Hatası (`useStudioPlayback.ts`):**
     - **Hata A (Sondaki sahnelerde `0:00`'a ışınlanma):** `voice.wav` (`10s`) şablon süresinden (`15s`) kısayken kullanıcı `12s`'ye sarıp Oynat'a bastığında `voiceRef.current.play()` sonlanmış (`currentTime >= duration`) ses üzerinde çağrıldığı için tarayıcı sesi `0.0s`'ye sıfırlıyor ve `tick()` oynatma çubuğunu `12s`'den anında `0:00`'a geri atıyor! `togglePlay` içinde yalnızca `voiceRef.current` varsa ve `(!Number.isFinite(vd) || vd <= 0 || timeRef.current < vd - 0.05)` ise `voiceRef` konumlandırılıp `.play()` çağrılsın; aksi halde `voiceRef` duraklatılmış kalsın ki `10s..15s` arası sahneler kesintisiz oynasın.
     - **Hata B (Oynarken geri sarmada sesin suskun kalması):** Ses `10s`'de doğal olarak bitip `paused = true` olduktan sonra oynatma sürerken (`isPlaying === true`) kullanıcı `2s`'ye geri sardığında (`seek(2)`), `next < vd - 0.05` ise `voiceRef.current.play()` çağrılarak ses yeniden başlatılsın; `next >= vd - 0.05` ise `voiceRef.current.pause()` çağrılsın.
     - **Hata C (İlk oynatmada BGM ofsetinin yok sayılması):** `togglePlay` oynatmayı başlatırken `bgmRef.current` duraklatılmışsa `.play()` öncesinde `timeRef.current + (mix.bgm_offset_sec ?? 0)` (mod `bgm.duration`) konumuna hizalasın.
  4. **`SlotPreview` Farklı Dosya (`u`) vs Ardışık Dilim Ayrımı (`studioShared.tsx`):**
     - `lastUrlRef = useRef(u)` ekle: `[isVid, u, slotStartSec, mediaOffsetSec, seekVersion]` efektinde `const urlChanged = u !== lastUrlRef.current; lastUrlRef.current = u; seekToTarget(v, relRef.current, manual || urlChanged || !isPlaying)`. Böylece farklı bir video dosyasına geçildiğinde her zaman hedef saniyeye konumlanılır, aynı videonun ardışık dilimlerinde ise H.264 çözücü sıfırlanmaz.
  5. **Zorunlu Kanıt Testleri (`result-player.test.tsx`):**
     - `<React.Profiler>` ile oynatma sırasında aynı sahne içinde `time` ilerlerken (`0.1s` -> `0.5s` -> `1.2s`) `StudioSceneInspector` bileşeninin **0 kez** yeniden çizildiğini kanıtla.
     - `durationSec = 10` ve `voiceRef.duration = 6` iken kullanıcı `8.0s` noktasına sarıp Oynat'a bastığında oynatma çubuğunun `0:00`'a zıplamadığını ve oynarken `2.0s`'ye geri sarıldığında `voiceRef.play()` çağrıldığını doğrula.

---


---

## AŞAMA 18 — SIFIR-CMD PENCERESİ KALKANI (`CREATE_NO_WINDOW`) + NLE MASTER RENDER / SIDECHAIN `APAD` / ALTYAZI TAM EŞLİĞİ & SIDECAR SERTLEŞTİRMESİ

> **HEDEF:** Canlı Stüdyo önizlemesini ve masaüstü çalışma zamanını kusursuz ticari ürün seviyesine taşımak: (1) Windows masaüstü çalışmasında şablon sökme, ses işleme ve render sırasında ekranda peş peşe yanıp sönen siyah `ffmpeg.exe` / `ffprobe.exe` / `yt-dlp.exe` CMD pencerelerini %100 yok etmek; (2) **"Dışa Aktar"** (`render` / `render-job`) sırasında kullanıcının zaman çizelgesinde kurguladığı sahne sürelerinin (`tpl.slots`), hazır ses kaydının (`tpl.audio_path`) ve ince ayarlı altyazı/kelime zamanlamalarının (`tpl.subtitle_cues`) ezilmesini önleyip canlı önizleme ile MP4 çıktısını birebir eşitlemek; (3) konuşma sesi şablon süresinden önce bittiğinde FFmpeg `sidechaincompress` filtresinin BGM'i erken susturup videonun sonunu sağır bırakma hatasını `apad` ile çözmek; (4) `tools/build_sidecar.py` ve `tauri.conf.json` paketleme ayarlarını tek tık Windows kurulumuna tam hazır hale getirmek.

- **Aşama 18.1 (Windows Sıfır-CMD Alt Süreç Kalkanı & Sidecar Paket Sertleştirmesi):**
  1. **Merkezi `CREATE_NO_WINDOW` Alt Süreç Kalkanı (`services/core/hustler/infrastructure/win_proc.py`):**
     - `WIN_NO_WINDOW: int = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0` sabitini ve hafif `win_popen_kwargs() -> dict[str, int]` yardımcısını oluştur.
     - Arka uçtaki konsol alt süreç çağrılarına (`template_deconstructor.py`, `template_dna_metrics.py`, `caption_band_detector.py`, `voice_mastering.py`, `video_transcriber.py`, `providers/transcript.py`, `generators/timeline_compiler.py`, `api/routes/channel_render.py`, `infrastructure/youtube_downloader.py`, `infrastructure/hardware.py`, `diagnostics/doctor.py`) `**win_popen_kwargs()` (`creationflags=WIN_NO_WINDOW`) ekle ki masaüstü uygulamasında **tek bir siyah CMD penceresi dahi** açılmasın!
  2. **PyInstaller `--noconsole` & Eksiksiz `--hidden-import` (`tools/build_sidecar.py` + `apps/desktop/src-tauri/tauri.conf.json`):**
     - `tools/build_sidecar.py`: `--noconsole` ekle ve son aşamalarda eklenen tüm iç modülleri (`services.core.hustler.infrastructure.win_proc`, `services.core.hustler.services.video_transcriber`, `services.core.hustler.services.preset_copy`, `services.core.hustler.services.template_render_prep`, `services.core.hustler.generators.timeline_audio`, `services.core.hustler.tasks.scheduler`, `services.core.hustler.api.routes.diagnostics`) `--hidden-import` listesine dahil et.
     - `apps/desktop/src-tauri/tauri.conf.json`: `"productName": "Hustler Shorts"` yap ve `"nsis"` bloğuna `"installMode": "currentUser"` ekle (kullanıcı izni / UAC takılması olmadan masaüstü & başlat menüsü kısayolu kurulumu).
- **Aşama 18.2 (NLE Master Timeline Koruma, Hazır Ses Yeniden Kullanımı, `subtitle_cues` -> `.ass` Eşliği & FFmpeg Sidechain `apad`):**
  1. **Modüler Render Hazırlayıcı (`services/core/hustler/services/template_render_prep.py` — `channel_render.py` `< 320` satıra inecek):**
     - `channel_render.py` (`437` satır) içindeki render hazırlık ve `.ass` senkron yardımcılarını `template_render_prep.py` içine taşıyarak her iki dosyayı da `< 320` satırda tut.
     - **Hazır Sesin Korunması (Sıfır Çift TTS & Sıfır Ses Kayması):** `_prepare_template_render` içinde eğer `tpl.audio_path` diskte mevcutsa (`Path(tpl.audio_path).is_file()`), `narration == tpl.narration_script.strip()` ve `voice_id == tpl.voice_id.strip()` ise tekrar `generate_audio` çağırma — mevcut masterlanmış sesi ve `tpl.subtitle_cues` zamanlamalarını doğrudan kullan! Yalnızca ses dosyası yoksa veya metin/ses kimliği değiştiyse yeni TTS üret.
     - **NLE Sahne Kurgusunun Ezilmemesi:** `POST /render` ve `POST /render-job` sırasında kullanıcının zaman çizelgesinde kurguladığı `tpl.slots` başlangıç/bitiş saniyelerini **ASLA** `_scale_slots_to_duration` ile ses süresine sıkıştırıp bozma! Render süresi her zaman zaman çizelgesinin gerçek sonu (`total_sec = max(c.end_sec for c in clips)`) olsun.
     - **Canlı Altyazı İnce Ayarının (`subtitle_cues`) `.ass` Çıktısına Birebir Yansıması:** `.ass` üretilirken eğer `cues` içinde `words: [{w, s, e}]` varsa kelime zamanlamalarını (kullanıcı `cue.start_sec` / `cue.end_sec` tutamacını kaydırdıysa o aralığa orantılayarak) doğrudan `WordTiming` listesine çevir; `words` yoksa `cues` zaman aralıklarını kullan ve güncel sahne/cue metinleriyle `.ass` dosyasını her render'da taze üret!
  2. **FFmpeg Sidechain Ducking Erken Susma Hatasının Çözümü (`services/core/hustler/generators/timeline_compiler.py`):**
     - Konuşma sesi (`voice.wav`, örn. `10s`) video süresinden (`total_sec`, örn. `15s`) kısa olduğunda `_mix_bed_and_voice` içindeki `sidechaincompress` yan zincir (`[vsc]`) EOF olduğu anda (`10s`) tüm ses çıkışını kesip `10s..15s` arasında BGM'i tamamen susturuyor!
     - `_mix_bed_and_voice` içinde `voice_chain` sonuna `,apad=whole_dur={total_sec:.3f}` ekle ki konuşma bittikten sonra yan zincir sıfır genlikli sessizlik üretsin, `sidechaincompress` baskıyı bırakıp BGM'i `10s..15s` arasında doğal ses seviyesine geri yükseltsin ve sonda `afade=out` ile temiz kapatsın!
- **Tester Ajanı Doğrulama Kriterleri (Aşama 18):**
  - `tests/test_timeline_compiler.py` (Gerçek FFmpeg + PCM RMS testi!): `4.0s` BGM + `1.5s` konuşma sesi + `mix.duck=True` ile derlenen `4.0s` MP4 dosyasında `2.5s..3.5s` aralığındaki ses RMS enerjisinin `> 500` olduğunu (yani konuşma bittikten sonra BGM'in kesilmeyip çalmaya devam ettiğini!) kanıtla.
  - `tests/test_template_render.py`: (a) `tpl.audio_path` mevcut ve metin/ses değişmemişken `/render-job` çağrıldığında `generate_audio` yeniden çağrılmaz ve `15s` olarak kurgulanmış `tpl.slots` süreleri `10s` sese sıkıştırılmaz (`total_sec == 15.0`); (b) `subtitle_cues` üzerindeki kelime/süre düzenlemeleri üretilen `.ass` dosyasına birebir yansır; (c) Windows ortamında `win_popen_kwargs()` `CREATE_NO_WINDOW` döndürür.
  - Derlenmiş `hustler-sidecar.exe` gerçek loopback `/health` yoklamasından geçer; tüm kapılar (`< 450` satır, `ruff C901 <= 10`, `mypy --strict`, `pytest`, `tsc -b`, `vitest`, `run_bench.py` `<= 500 KB / <= 150 KB`, `static_audit.py`) `PASS` olur.


## AŞAMA 19 — GERÇEK ŞABLON SÖKÜMÜ (KAYNAK SES & BGM AYRIŞTIRMA + HASSAS ALTYAZI DNA / SIFIR ÇİFT-ALTYAZI + CANLI ELEVENLABS KONTROLÜ) [TAMAMLANDI - %100 PASS]
- **Tarih:** `2026-11-26`
- **Özet:**
  - `template_audio_extractor.py` (`157` satır): `win_popen_kwargs()` ile gerçek `_source.wav` ve stereo yan-kanal vokal-bastırılmış `_bgm.wav` sökümü + `audio_profile` (`rms_db`, `peak_db`, `speech_ratio`, `estimated_pitch_band`, `recommended_voice_style`); `channel_media.py` tüm şablon akışlarına bağlandı; `asset_state_machine.py` & `slot_validator.py` eski `ffprobe` çağrıları `CREATE_NO_WINDOW` kalkanına alındı.
  - `caption_band_detector.py` (`217` satır) & `template_vision_dna.py` (`206` satır): 7 ticari renk, bant yüksekliği/font/kontur tahmini, `+6%` dikey güvenlik payı ve `detected_caption_y_pct == mask_y_pct` kilidi; `StudioPreviewStage.tsx` opak/bulanık `delogo`/`blur`/`box` örtücüsü + `StudioSubtitleEditor.tsx` tek-tık `Maskeyi Altyazıya Hizala`.
  - `elevenlabs_voices.py` (`125` satır): Canlı `GET /v1/voices` (klonlu sesler üstte, 5 dk TTL) + `ElevenLabsVoiceSettings` (`model_id`, `stability`, `similarity_boost`, `style`, `speed`, `use_speaker_boost`); `GET /api/v1/channels/elevenlabs/voices`; `AudioCache` + `template_render_prep.py` + `channel_render.py` ayar bazlı hazır ses yeniden kullanımı (sıfır çift TTS); `channelTypes.ts` `template_dna.voice_settings` kalıcı gidiş-dönüş; `StudioScriptTab.tsx` + `StudioContextPopover.tsx` canlı önizleme & ayar paneli.
- **Doğrulama:** `ruff C901 <= 10` PASS, `mypy --strict` (`99` dosya) PASS, `tsc -b` PASS, `static_audit.py` `4/4 PASS`, `pytest` `114/114` + revize `45/45` PASS, `vitest` `54/54` (`result-player` + `stage19`) PASS, `run_bench.py` `7/7 PASS` (`Ham: 497.4 KB / 500.0 KB`, `Gzip: 148.2 KB / 150.0 KB`), `hustler-sidecar.exe` (`54.24 MB`) loopback `/health` `200 {"status":"ok"}`.


## AŞAMA 20 — NLE ZAMAN ÇİZELGESİ PRO REVİZYONU [TAMAMLANDI - %100 PASS]
- **Tarih:** `2026-11-27`
- **Özet:**
  - `useTimelineViewport.ts` (`121` satır): `scrollRef` ile oynatmada otomatik yatay takip (*Auto-Follow Playhead*, `%85` eşik + başa sarma takibi + `Takip` toggle), tutulabilir imleç (`timeline-playhead-handle`) + sağ/sol `48px` kenar otomatik kaydırma (*Edge Auto-Scroll*) + fare tekerleğiyle akıcı yatay pan (`Ctrl/Meta + Tekerlek` zoom).
  - `useTimelineDrag.ts` (`194` satır) & `useStudioPlayback.ts` (`299` satır): Klip/havuz sürüklemede kenar kaydırma ve `DEFAULT_TL_H = 264` ile 5. katman (BGM) dikey kesilme giderimi.
  - `StudioTimeline.tsx` (`372` satır) & `StudioContextPopover.tsx` (`299` satır): Kalabalık üst çubuk butonları kaldırıldı; sade `[⏮] [▶/❚❚] [süre] [⋮ İşlemler]` + düzenli **Sahne / Zaman Çizelgesi** sağ-tık menüsü; zoom-duyarlı dinamik cetvel (`1s/2s/5s/10s`); sade `CUT` etiketi; kenar kırpmada imlece manyetik yapışma (`<= 0.18s`).
  - `studioSceneHelpers.ts` (`339` satır): `splitSlotAtTime` ile playhead saniyesinden hassas video bölme (`mediaOffsetSec` & `source_start_sec` kaydırmalı, oranlı kelime bölme).
  - `template_audio_extractor.py` (`200` satır) & `channel_render.py` (`309` satır): Gerçek PCM16 RMS `compute_audio_waveform_peaks` (`64` bar) söküm ve TTS sentezinde `waveform_peaks` kaydı + `StudioTimeline` gerçek dalga formu çizimi.
  - `timeline.css` (`58` satır, `global.css` `@import` + bileşen CSS diyeti): Bundle `Ham: 498.2 KB / 500.0 KB`, `Gzip: 149.0 KB / 150.0 KB`.
- **Doğrulama:** `ruff C901 <= 10` PASS, `mypy --strict` (`99` dosya) PASS, `tsc -b` PASS, `static_audit.py` `4/4 PASS`, `pytest` `46/46 PASS`, `vitest` `59/59` + `13/13` (`72/72`) PASS, `run_bench.py` `7/7 PASS`, `hustler-sidecar.exe` (`54.24 MB`, `13:12:31`) loopback `/health` `200 {"status":"ok"}`.


## AŞAMA 21A — KANAL SADELEŞTİRME (3 SEKME), STITCH-UYARLI İKİ EKRANLI UX & KALICI SQLITE KANAL ÖNBELLEĞİ [TAMAMLANDI - %100 PASS]
- **Tarih:** `2026-11-27`
- **Özet:**
  - Kanal ekranı sadeleştirildi: Kanal Masaları korundu; `Prototip` ve `Şablonlar` sekmeleri kaldırılıp tek kompakt 44px üst şeritte **`Analitik` | `Tablolar` | `Üretim Stüdyosu`** 3-sekmeli yapıya geçildi; `ChannelProfileSidebar` üst 2-sütunlu tam genişlik kimlik şeridine (`ch-hero-grid`) alındı.
  - Ekran 1 (`ChannelStudioHub.tsx` `280` satır): Google Stitch uyarlaması (sol `Projelerim | Formatlarım` + gerçek 9:16 mini önizleme + kayıtlı formatlar, ortalanmış `54rem` Hero Prompt Kartı + açılır `+ Referansla Başla` popover, altta boşluksuz 2-yarılı sonsuz döngü marquee + `>= 10K` viral eleme + `hover`'da başlık ve sessiz `youtube-nocookie` canlı video önizlemesi).
  - Ekran 2 (`StudioStitchCanvas.tsx` `241` satır & `StudioStitchChat.tsx` `151` satır): Sol yüzer AI Yönetmen sohbet + seçili video bağlam çipi + hızlı komut çipleri, orta noktalı sonsuz tuval (`Ctrl+Wheel` zoom, pan, Format DNA kartı, `286×508px` / NLE açıkken `208×370px` canlı 9:16 Shorts kartı + mavi odak köşeleri + tıklanabilir Sahne Akışı kartı), sağ dikey ikonlu araç çubuğu ve **`✂ Özelleştir (NLE)`** ile alttan açılan 5 katmanlı Pro NLE çekmecesi.
  - Kalıcı SQLite kanal istatistik önbelleği (`storage/channels.py` `live_stats_json` + `channels.py` `_merge_live_stats` + `channelSlice.ts` 30 dk sessiz arka plan artımlı senkron): kanal açılışında `< 5ms` anında yükleme.
  - Bütçe güncellemesi (`tools/bench/budgets.json` & `AGENTS.md`): `Ham 560.0 KB / Gzip 170.0 KB`.
- **Doğrulama:** `ruff C901 <= 10` PASS, `mypy --strict` (`99` dosya) PASS, `tsc -b` PASS, `static_audit.py` `4/4 PASS`, `pytest` `31/31 PASS` (`test_channels` + `test_stage21a_cache` + `test_stage20`), `vitest` `75/75 PASS` (`6` dosya), `run_bench.py` `7/7 PASS` (`Ham: 503.6 KB / 560.0 KB`, `Gzip: 149.9 KB / 170.0 KB`), `hustler-sidecar.exe` (`54.25 MB`, `15:28:37`) loopback `/health` `200 {"status":"ok"}`.


## AŞAMA 21B — REÇETE ÇEKİRDEĞİ & BLUEPRINT EMEKLİLİĞİ (`2026-11-27` — `%100 PASS`)
- **Blueprint Emekliliği:** `TimelineCompiler` (`timeline_compiler.py`) ve `template_render_prep.py` içinden `_blueprint` ve `plan.base_idx` kaynak-MP4 ses dalları tamamen kaldırıldı; tek üretim yolu `broll` oldu (`add_broll_clip_audio` kullanıcının kendi B-Roll/oyun klip sesi için korundu). `base_video` verilse bile FFmpeg `-i` girdilerine girmiyor (`base_in_cmd=False`, sessiz TTS ile kullanıcı B-Roll ses RMS `1618.6`).
- **Veri Göçü & Kaynak Ses Temizliği:** `channel_schemas.py` (`mode="blueprint" -> "broll"` normalize), `storage/channels.py` (`init_table` `UPDATE channel_templates SET mode='broll' WHERE mode='blueprint'`), `channel_media.py` (sökülen `extracted_audio_path`/`extracted_bgm_path` otomatik bağlanmıyor; yalnızca analiz `audio_profile` + `waveform_peaks` reçetede tutuluyor).
- **Format Reçetesi & `/instantiate`:** Yeni `services/core/hustler/services/format_recipe.py` (`230` satır: `build_format_recipe`, `instantiate_recipe`, kısa sürede yüksek sahneli reçete için `_downsample_recipe_items` koruması — 14 sahne -> 5s ölçeklemede `10` geçerli slot, `0` bozuk aralık) ve `services/core/hustler/api/routes/channel_recipe.py` (`60` satır: `POST /api/v1/channels/{id}/templates/{tid}/instantiate`, `Depends(verify_token)`). `tools/build_sidecar.py` hidden-import listesi güncellendi.
- **Stitch UI Bağlantısı:** `StudioPreviewStage.tsx` kaynak `<video>` katmanı ve `Orijinal Sesi Koru` / `Şablon Sesi` kontrolleri kaldırıldı; `ChannelStudioHub.tsx` `Formatlarım` -> `Bu Formatla Başlat` ve `ChannelsScreen.tsx` Ekran 1 prompt kutusu format seçicisi doğrudan `POST .../instantiate` çağırarak eski kaynak MP4/slot/STT sızıntısı olmadan temiz iskeletle Ekran 2'yi açıyor; `StudioStitchCanvas.tsx` ve `StudioTemplateDnaCard.tsx` gerçek `FORMAT REÇETESİ` özetini gösteriyor.
- **Doğrulanan Kapılar:** `ruff C901 <= 10` PASS | `mypy --strict` (`101` dosya) PASS | `tsc -b` 0 hata | `static_audit.py` `4/4 PASS` | `pytest` `102/102` (revize sonrası hedefli `42/42`) PASS | `vitest` `79/79` (revize sonrası hedefli `4/4`) PASS | `run_bench.py` `7/7 PASS` (`Ham: 504.5 KB / 560.0 KB`, `Gzip: 150.2 KB / 170.0 KB`) | `hustler-sidecar.exe` (`54.26 MB`) canlı `/health 200` + `POST .../instantiate 200` doğrulandı.


## AŞAMA 22 — ÇOK AŞAMALI OTONOM ÜRETİM HATTI (`2026-11-28` — `%100 PASS`)
- **Evrensel Web Araştırma (`web_researcher.py` `148` satır):** Mevcut `GEMINI_API_KEY` + `httpx` ile `gemini-2.5-flash` `tools=[{"google_search": {}}]` çağrısı; `ResearchPack(summary, facts, sources, provider)` kontratı, yalnızca `groundingMetadata.groundingChunks[].web` içinden doğrulanmış `https://` kaynakları çıkarır, anahtar/ağ yokken `offline_fallback` ve `sources=[]` döner (uydurma URL yok, %100 niş-bağımsız).
- **5 Adımlı Otonom Üretim Motoru (`autonomous_producer.py` `323` satır):** `JobRepository` + `EventBroker` (`produce.progress`) ile sıralı 5 adım: (1) Brief & Reçete (`instantiate_recipe`, `base_video_path=""`, `mode="broll"`), (2) Web Araştırma (`mode!="fast"`), (3) Süre-Bütçeli Senarist (WPM + beat rolleri + deterministik yedek), (4) Yönetmen (9:16 İngilizce sinematik `prompt`, Türkçe `directive`, `motionEffect`, `transition`, `layout`, `subtitle`), (5) Ses & Akustik Hizalama (`generate_audio`, özel reçete `subtitle_style` korunarak `.ass` senkronu, 64-bar `waveform_peaks`; TTS hata verirse senaryo/sahneler korunarak `COMPLETED` + `production_warnings`).
- **API & Sidecar (`channel_produce.py` `104` satır):** `POST /api/v1/channels/{channel_id}/produce` ve `GET /api/v1/channels/{channel_id}/produce/{job_id}` (`Depends(verify_token)`); `channels.py` bağlantısı + `tools/build_sidecar.py` hidden-import güncellemeleri.
- **Canlı Ekran 1 → Ekran 2 AI Yönetmen (`useProduceJob.ts` `99`, `StudioStitchChat.tsx` `235`, `ChannelsScreen.tsx` `371`):** Prompt gönderilince anında Ekran 2 açılır; hem `EventBroker` gerçek `evt.event === 'produce.progress'` akışını hem `GET .../produce/{job_id}` yedek yoklamasını dinler; üretim sürerken 5 adımlı canlı kontrol listesi + sohbet `isBusy` kilidi, tamamlanınca `KAYNAKLAR` kartı (YouTube -> harici açma, YouTube dışı kaynaklar -> K-709 sınırını koruyarak `copyTextNative` + toast).
- **Doğrulanan Kapılar:** `ruff C901 <= 10` PASS | `mypy --strict` (`104` dosya) PASS | `tsc -b` 0 hata | `static_audit.py` `4/4 PASS` | `pytest` `8/8` (regresyon `36/36`) PASS | `vitest` `6/6` (regresyon `11/11`) PASS | `run_bench.py` `7/7 PASS` (`Ham: 508.7 KB / 560.0 KB`, `Gzip: 151.5 KB / 170.0 KB`) | `hustler-sidecar.exe` (`54.28 MB`, `13:29:48`) canlı `/health 200` + `POST /produce -> COMPLETED` doğrulandı.


---

## AŞAMA 23 — EVRENSEL (NİŞ-BAĞIMSIZ) GÖRSEL KAYNAK KATMANI (HAVUZ + VERİ KARTI + PEXELS + AI GÖRSEL)

> **HEDEF (Mimari Karar §4):** Otonom üretim hattı artık boş siyah sahneler bırakmaz; hangi nişte olursa olsun (%100 niş-bağımsız, sıfır nişe özel API, sıfır yeni paket) her sahneye 4 katmanlı evrensel öncelik zinciriyle gerçek görsel/video atar:
> 1. **Kanal Medya Havuzu** (`channel_media_assets` — video/görsel etiket eşleştirme + uzun kliplerde çakışmasız akıllı `mediaOffsetSec` dilimleme)
> 2. **Genel Amaçlı Veri / Karşılaştırma Kartı** (senaryoda veya araştırma bulgularında gerçek sayı/yüzde/oran/karşılaştırma varsa FFmpeg `drawbox`+`drawtext` + `win_popen_kwargs()` ile 1080×1920 9:16 PNG kart üretir — sıfır Pillow/yeni paket)
> 3. **Opsiyonel Pexels 9:16 Stok Video** (`PEXELS_API_KEY` varsa `httpx` ile dikey HD stok video indirip `cache_media/pexels/` altında önbellekler; anahtar yoksa sessizce atlar)
> 4. **AI Görsel** (mevcut `generate_slot_image_gemini` — havuz/kart/stok karşılamadığında ve `GEMINI_API_KEY` varsa; `fast` modda sadece kanca sahnesiyle sınırlı)

- **Aşama 23.1 (FFmpeg 9:16 Veri / Karşılaştırma Kartı — `services/core/hustler/services/data_card_renderer.py`, `< 180` satır):**
  1. `extract_metric_callout(subtitle: str, facts: list[str]) -> tuple[str, str, str] | None`: Metinden gerçek sayısal vurguyu (`%40`, `15 mK`, `2.5x`, `100K`, `2026`, `A vs B` vb.) ayıklar; sayısal veri yoksa `None` döner (asla sayı uydurmaz).
  2. `render_data_card_png(channel_id: str, slot_id: str, metric: str, headline: str, subline: str) -> str`: FFmpeg `lavfi` (`color=c=0x0A192F:s=1080x1920` + koyu kart kutuları + vurgulu camgöbeği/altın şerit + anti-aliased `drawtext`, Windows `win_popen_kwargs()`, `-frames:v 1`) ile `assets/channels/{channel_id}/cards/{slot_id}_{ts}.png` üretir ve geçerli PNG magic-byte doğrular.

- **Aşama 23.2 (Opsiyonel Pexels Dikey Video İstemcisi — `services/core/hustler/services/pexels_client.py`, `< 150` satır):**
  1. `fetch_pexels_vertical_video(query: str, channel_id: str, slot_id: str, *, api_key: str | None = None) -> str | None`: `PEXELS_API_KEY` yoksa anında `None` döner.
  2. `https://api.pexels.com/videos/search?query=...&orientation=portrait&per_page=5` (`Authorization: <key>`) çağrısıyla dikey (`height >= width`, `<= 1920`) MP4 seçip `cache_media/pexels/` altına indirir; aynı sorgu önbellekte varsa tekrar indirmez; HTTP/ağ hatasında çökmeden `None` döner.

- **Aşama 23.3 (4 Katmanlı Evrensel Varlık Çözümleyici — `services/core/hustler/services/visual_asset_resolver.py`, `< 260` satır):**
  1. `resolve_slots_visuals(channel_id, slots, assets, *, facts, mode, allow_ai_images=True) -> tuple[list[dict[str, object]], dict[str, int]]`:
     - **Katman 1 (Havuz):** `broll_video` / `broll_image` varlıklarını sahne kelimeleriyle (`subtitle` + `prompt` + `tags` + `label`) skorlar; uzun videolarda aynı dosyanın ardışık sahnelerde aynı saniyesini tekrarlamamak için `mediaOffsetSec` kaydırır (süre taşmasını `duration_sec - slot_len` ile korur). `visual_source="pool"`.
     - **Katman 2 (Veri Kartı):** `beat_role in {"proof", "context", "twist"}` veya sahnede net sayı/yüzde varsa ve en fazla video başına 2 kart sınırı aşılmadıysa `render_data_card_png` üretir. `visual_source="data_card"`.
     - **Katman 3 (Pexels Stok Video):** `PEXELS_API_KEY` varsa sahnenin İngilizce `prompt` anahtar kelimeleriyle `fetch_pexels_vertical_video` çağırır (`media_type="video"`, `visual_source="pexels"`).
     - **Katman 4 (AI Görsel):** `allow_ai_images` ve `GEMINI_API_KEY` varsa (`fast` modda yalnız kanca sahnesi, `balanced`/`deep` modda boş kalan sahneler, max 4 sahne bütçe koruması) `generate_slot_image_gemini` çağırır (`visual_source="ai_image"`).
     - Art arda `> 2` aynı `visual_source` olmaması için çeşitlilik dengesi uygular; dönen özet sayaçları (`{"pool": ..., "data_card": ..., "pexels": ..., "ai_image": ...}`) `template_dna["visual_summary"]` içine kaydedilir.

- **Aşama 23.4 (Üretim Hattı, API, Ayarlar & Ekran 2 Entegrasyonu):**
  1. `autonomous_producer.py` (mevcut `323` satır -> `< 380` satır): Adım 4 (`Yönetmen`) sonrasında havuz + `resolve_slots_visuals` çağırarak boş sahneleri otomatik doldurur ve `template_dna["visual_summary"]` kaydeder.
  2. `channel_produce.py` (mevcut `104` satır -> `< 155` satır): `POST /api/v1/channels/{channel_id}/templates/{template_id}/auto-fill-media` (`Depends(verify_token)`) — mevcut herhangi bir taslakta boş sahneleri tek tıkla 4 katmanlı çözümleyiciyle doldurup güncel şablon + `visual_summary` döndürür.
  3. `channel_schemas.py` (`SystemConfigUpdateRequest`) + `channels.py` (`GET/POST /system/config`) + `App.tsx` (`298` satır): opsiyonel `pexels_api_key` (`PEXELS_API_KEY`) maskeli okuma/kaydetme desteği ekle.
  4. `StudioStitchCanvas.tsx` (`257` satır) & `StudioStitchChat.tsx` (`235` satır): Sahne Akışı satırlarında kısa görsel kaynak etiketi (`Havuz` / `Veri Kartı` / `Pexels` / `AI`) + Ekran 2'de tek tık **"Görselleri Doldur"** aksiyonu (`POST .../auto-fill-media`) ve `visual_summary` özeti.
  5. `tools/build_sidecar.py`: `--hidden-import` listesine `data_card_renderer`, `pexels_client`, `visual_asset_resolver` ekle.

- **Tester Doğrulama Kriterleri (Aşama 23):**
  - `tests/test_stage23.py` (gerçek FFmpeg!):
    1. `render_data_card_png` gerçek FFmpeg ile `1080x1920` geçerli PNG dosyası üretir (PNG magic bytes + `ffprobe` boyut doğrulaması).
    2. `visual_asset_resolver`: uzun havuz videosunu (`20s`) 3 sahneye farklı `mediaOffsetSec` değerleriyle böler; sayısal sahneye gerçek veri kartı üretir; mock Pexels yanıtıyla dikey MP4 bağlar (`PEXELS_API_KEY=""` iken atlar); boş sahneye mock AI görsel düşer.
    3. `POST /api/v1/channels/{id}/produce` ve `POST .../auto-fill-media` (`401`/`200`) sonunda `slots` medya yollarıyla dolar ve `template_dna["visual_summary"]` kaydedilir.
    4. `GET/POST /api/v1/channels/system/config` `pexels_api_key` maskeli saklar.
  - `apps/desktop/src/test/stage23.test.tsx`: Ekran 2 Sahne Akışı görsel kaynak rozetlerini (`Havuz`, `Veri Kartı`, `Pexels`) gösterir ve `Görselleri Doldur` butonu `POST .../auto-fill-media` çağırıp şablonu günceller.
  - **Tüm Zorunlu Kapılar:** Tüm dosyalar `< 450` satır, `ruff C901 <= 10`, `mypy --strict`, `pytest`, `tsc -b`, `vitest`, `static_audit.py` (`4/4`), `run_bench.py` (`Ham <= 560.0 KB`, `Gzip <= 170.0 KB`), yeni `dist` + yeniden derlenmiş `hustler-sidecar.exe` `/health 200` PASS.

> **Kapanış (2026-11-30):** %100 PASS (FFmpeg 1080x1920 PNG + ffprobe, pytest 12/12, vitest 8/8, ruff/mypy 108/tsc/static_audit 4/4, run_bench 7/7 511.5/152.3 KB, hustler-sidecar.exe 54.30 MB /health 200).



---

## AŞAMA 24 — STÜDYO UX/AVATAR ONARIMI + 6 EKSENLİ ELEŞTİRMEN + SOHBETTEN ANLIK DÜZENLEME (SPEC YAMASI)

> **HEDEF (Mimari Karar K4 & K5 + Kullanıcı UX Denetimi):**
> 1. **Stüdyo UX & Avatar Acil Onarımı (24.0):** Kanal profil görsellerinin kaybolması (`deskImgFailed`/`imgFailed` kilitlenmesi + `merge_live_stats` üzerine `None` yazması + eksik `referrerPolicy="no-referrer"`), `Üretim Stüdyosu` sekmesinde `Shorts 9:16` üretirken `İlham mı lazım?` şeridine uzun videoların karışması ve `scale(1.38)` kırpması + sol `Projelerim` listesinde boş `9:16` kutusu sorunları tek seferde çözülür.
> 2. **6 Eksenli Eleştirmen Rubriği (24.1):** Her otonom taslak 6 eksende (Kanca, Tempo, Görsel Alaka, Reçete Sadakati, Doğruluk, Döngü — her biri `0–100`) puanlanır; eşik altı (`< 85`, `fast` hariç) otomatik 2. geçişle iyileştirilir ve skor + somut bulgular `template_dna["critic"]` içine yazılır.
> 3. **Sohbetten Anlık Spec Yaması (24.2–24.3):** Sol `AI Yönetmen` sohbet kutusu artık tüm projeyi baştan yazmak (`onAnalyze`) yerine `POST /api/v1/channels/{channel_id}/templates/{template_id}/chat-edit` çağırır; *"3. sahneyi komik yap"*, *"kancayı güçlendir"*, *"altyazıyı büyüt"* gibi komutlarla **yalnızca hedeflenen sahne/stili** yamalar, diğer sahnelere dokunmaz, gerçek **"Neler değişti?"** listesi döndürür ve Stüdyo Undo geçmişine işlenir.

- **Aşama 24.0 (Stüdyo Kategori Ayrımı, Kapak Netliği & Kanal Avatar Kalıcılığı):**
  1. `services/core/hustler/services/channel_stats.py` (`merge_live_stats`): `new_data.get("avatar_url")` boş/`None` ise `old_data.get("avatar_url")` korunur; geçerli kanal profil fotoğrafı tazeleme sırasında asla silinmez.
  2. `apps/desktop/src/components/channels/ChannelProfileSidebar.tsx` & `DraggableChannelCard.tsx`: `deskImgFailed` / `imgFailed` boolean kilidi yerine `failedUrl: string | null` (`imgFailed = failedUrl === effectiveAvatarUrl`) kullanılır; böylece `unavatar.io` ilk anda 429/404 verse bile saniyeler sonra gelen gerçek YouTube `liveStats.avatar_url` anında yüklenir. Tüm kanal avatar `<img>` etiketlerine `referrerPolicy="no-referrer"` eklenir.
  3. `apps/desktop/src/components/channels/ChannelStudioHub.tsx` & `apps/desktop/src/styles/timeline.css`:
     - Stüdyo format kategorisi netleştirilir: `Shorts 9:16` (aktif üretim) | `Uzun Video 16:9` (yalnızca ilham/önizleme — üretim "Yakında" uyarılı kilitli).
     - `Shorts 9:16` seçiliyken `İlham mı lazım?` şeridi **yalnızca `p.format === 'short'`** olan dikey Shorts videolarını gösterir (uzun videolar asla karışmaz). `Uzun Video 16:9` sekmesine geçildiğinde yatay `16:9` ilham kartları kendi oranıyla gösterilir.
     - `.ch-st-insp-img` üzerindeki aşırı `transform: scale(1.38)` kaldırılır (temiz `object-cover`, `scale(1.03)`), alt başlık/format rozeti (`SHORTS` / `VİDEO`) her zaman okunaklı görünür ve seçilen ilham kartı belirgin mavi çerçeve (`ring-2 border-[#2563EB]`) alır.
     - Sol `Projelerim` listesinde `9:16` boş kutusu yerine: görsel slot varsa `<img>`, video slot varsa `<video preload="metadata" muted>` ilk kare önizlemesi, yoksa ilk sahne numarası + görsel kaynak (`Havuz`/`Veri Kartı`/`Pexels`/`AI`) veya `Hazır`/`Taslak` durum rozeti gösterilir.

- **Aşama 24.1 (6 Eksenli Eleştirmen Motoru — `services/core/hustler/services/short_critic.py`, `< 220` satır):**
  1. `evaluate_short_draft(slots, narration, recipe, research_facts, visual_summary) -> dict[str, object]`:
     - **6 Eksen (`0–100`):** `hook` (ilk cümle `<= 12` kelime + ilk sahne `<= 3.5s` + merak/soru/zıtlık), `pacing` (WPM reçete hedefine yakınlık + sahne süreleri `1.5–4.5s` dengesi), `visual_relevance` (medya doluluk oranı + arka arkaya `<= 2` aynı `visual_source`), `recipe_fidelity` (beat sayısı & kesim ritmi sapması), `accuracy` (araştırma bulguları varsa sayısal çelişki olmaması / kaynak varlığı), `loop` (son sahnenin kapanış/döngü bağlantısı).
     - Çıktı: `{"overall": int, "passed": bool, "pass_threshold": 85, "axes": {...}, "issues": list[str], "revision_count": int}`.
  2. `autonomous_producer.py` (mevcut `329` satır -> `< 390` satır): Adım 4 (`Yönetmen`) sonrasında `evaluate_short_draft` çalıştırılır; `overall < 85` ve `spec.mode != "fast"` ise `issues` listesiyle **1 kez otomatik 2. geçiş** (senaryo/sahneleri iyileştirme + tekrar görsel çözümleme + yeniden puanlama) yapılır; `dna["critic"]` kaydedilir.

- **Aşama 24.2 (Sohbetten Anlık Spec Yaması — `services/core/hustler/services/spec_patcher.py`, `< 220` satır & `channel_produce.py`, `< 220` satır):**
  1. `apply_chat_edit_patch(tpl, instruction, mode, niche_label, request) -> tuple[dict[str, object], list[str], list[int]]`:
     - Komuttaki hedefleri ayrıştırır: sahne numarası (`"3. sahne"`, `"sahne 2"`, `"ilk sahne"`, `"son sahne"`, `"kanca"`), stil komutları (`"altyazıyı büyüt/küçült/beyaz/sarı"`, `"daha tempolu"`, `"kısalt/uzat"`).
     - Yalnızca hedef sahne(ler)in `subtitle`/`prompt`/`motionEffect`/`transition` veya `subtitle_style` alanlarını (LLM veya deterministik yedek ile) yamalar; **hedeflenmeyen sahnelere kesinlikle dokunmaz**.
     - Değişen sahne varsa görsel özetini korur, `evaluate_short_draft` ile güncel Eleştirmen skorunu hesaplar ve insan okunaklı `changes: list[str]` (*"Neler değişti?"*) + `touched_slots: list[int]` döndürür.
  2. `channel_produce.py`: `POST /api/v1/channels/{channel_id}/templates/{template_id}/chat-edit` (`Depends(verify_token)`, `ensure_template` korumalı) -> `{"template": ..., "changes": [...], "touched_slots": [...], "critic": {...}}`.

- **Aşama 24.3 (Ekran 2 Sohbet Yaması, Eleştirmen Kartı & `ChannelsScreen` İnceltme):**
  1. Yeni `apps/desktop/src/components/channels/studio/useStudioActions.ts` (`< 110` satır): `onAutoFillMedia` ve yeni `onChatEdit(instruction, mode)` köprülerini `ChannelsScreen.tsx`'ten çıkarır (`ChannelsScreen.tsx` `418` -> `< 380` satır!).
  2. `ShortsProductionStudio.tsx` & `StudioStitchCanvas.tsx` & `StudioStitchChat.tsx`:
     - `onChatEdit` sonucu gelen güncel `slots`/`subtitleStyle`/`narrationScript`/`templateDna` `onUpdate(...)` üzerinden uygulanır -> **Undo (`Ctrl+Z`) geçmişine otomatik işlenir!**
     - `StudioStitchChat.tsx` sol panelinde **Eleştirmen Skoru** rozeti (`88/100` + 6 eksen açılır özeti) ve sohbet cevabında gerçek `changes` (*"Neler değişti?"*) maddeleri gösterilir.
  3. `tools/build_sidecar.py`: `--hidden-import` listesine `short_critic` ve `spec_patcher` ekle.

- **Etki Haritası & Kırılacak Test Beklentileri:**
  - `apps/desktop/src/test/stage21a.test.tsx` (satır `155–168`): `ChannelStudioHub` ilham kartında alt başlık her zaman görünür yapılacaksa satır `167` (`expect(...).toHaveClass('opacity-0')`) yeni görünürlük sözleşmesine göre güncellenir; `10K+ Viral` ve `hqdefault.jpg` beklentileri korunur.

- **Tester Doğrulama Kriterleri (Aşama 24):**
  - `tests/test_stage24.py`:
    1. `merge_live_stats` `new_data["avatar_url"] = None` iken eski geçerli `avatar_url`'yi korur.
    2. `evaluate_short_draft` 6 eksenin tamamını (`0–100`) hesaplar; zayıf taslakta `< 85` dönüp `autonomous_producer` içinde otomatik 2. geçişi tetikler ve `template_dna["critic"]` kaydeder.
    3. `POST /api/v1/channels/{id}/templates/{tpl_id}/chat-edit` (`401`/`200`): *"2. sahneyi daha komik yap"* komutunda yalnızca `slots[1]` değişir, `slots[0]` ve `slots[2]` birebir aynı kalır, `changes` ve güncel `critic` döner; *"altyazıyı büyüt"* komutunda `subtitle_style["size"]` büyür.
  - `apps/desktop/src/test/stage24.test.tsx`:
    1. `ChannelProfileSidebar`: ilk avatar URL'si `error` verse bile `liveStats.avatar_url` sonradan geldiğinde yeni `<img>` tekrar yüklenir (`referrerPolicy="no-referrer"`).
    2. `ChannelStudioHub`: `Shorts 9:16` modunda `İlham mı lazım?` yalnızca `format: 'short'` kartlarını gösterir (uzun videoları eler); `Projelerim` kartında durum/kaynak bilgisi görünür.
    3. Ekran 2 `StudioStitchChat`: *"2. sahneyi komik yap"* gönderilince `POST .../chat-edit` çağrılır, dönen `changes` (*"Neler değişti?"*) ve Eleştirmen skoru görünür, `Geri Al` (`Undo`) ile önceki sahneye dönülür.
  - **Tüm Zorunlu Kapılar:** Tüm dosyalar `< 450` satır, `ruff C901 <= 10`, `mypy --strict`, `pytest`, `tsc -b`, `vitest`, `static_audit.py` (`4/4`), `run_bench.py` (`Ham <= 560.0 KB`, `Gzip <= 170.0 KB`), yeni `dist` + yeniden derlenmiş `hustler-sidecar.exe` `/health 200` PASS.

> **Kapanış (2026-12-01):** %100 PASS (pytest 15/15, vitest 11/11, ruff/mypy 110/tsc/static_audit 4/4, run_bench 7/7 516.3/153.6 KB, hustler-sidecar.exe 54.32 MB /health 200 + /chat-edit 200).



---

## AŞAMA 25 — KANAL OTOMASYONU (PERİYODİK BRİEF + İÇ ZAMANLAYICI + TASLAK BİLDİRİMİ)

> **HEDEF (Mimari Karar §8 — Aşama 25):** Her kanal için periyodik bir üretim brief'i tanımlanır (*"Her gün 09:00'da nişimin güncel gelişmesini 35 sn Shorts taslağına çevir"*). Uygulama açıkken arka plan zamanlayıcısı vakti gelen kanallarda mevcut 5 adımlı otonom üretim hattını (`Brief -> Araştırma -> Senarist -> Yönetmen -> Görsel -> Eleştirmen -> Ses`) otomatik çalıştırır, hazır taslağı SQLite'a kaydeder ve kullanıcıya SSE + rozet ile **Taslak Hazır** bildirimi sunar. Sıfır yeni paket, tüm yeni rotalar mevcut `/api/v1/channels` beyaz listesi altında.

- **Aşama 25.1 (Kalıcı SQLite Otomasyon Deposu — `services/core/hustler/storage/channel_automations.py`, `< 190` satır):**
  1. `channel_automations` tablosu (`channel_id TEXT PRIMARY KEY`, `enabled INTEGER`, `brief_prompt TEXT`, `cadence TEXT` (`daily` | `weekly` | `interval_hours`), `run_hour INTEGER`, `run_minute INTEGER`, `interval_hours INTEGER`, `template_id TEXT`, `duration_sec REAL`, `mode TEXT`, `generate_audio INTEGER`, `last_run_at REAL`, `next_run_at REAL`, `last_template_id TEXT`, `last_status TEXT`, `last_error TEXT`, `unread_draft_count INTEGER`, `updated_at REAL`).
  2. `compute_next_run_at(cadence, run_hour, run_minute, interval_hours, now_ts=None) -> float`: stdlib `datetime` ile bir sonraki çalışma zaman damgasını deterministik hesaplar.
  3. `ChannelAutomationRepository(db)`: `init_table()`, `get(channel_id)`, `upsert(...)`, `list_due(now_ts)`, `mark_run_result(...)`, `ack_unread(channel_id)` — tüm okumalar `get_reader()` + `try/finally: close()`, tüm yazmalar `execute_write()`.

- **Aşama 25.2 (Arka Plan Zamanlayıcı & `lifespan` Entegrasyonu — `services/core/hustler/services/channel_automation.py`, `< 190` satır):**
  1. `trigger_channel_automation(app, rule, *, now_ts=None) -> dict[str, object]`: Kanalı yükler, `create_initial_produce_template` + `run_autonomous_produce` hattını (gerçek `JobRepository` + `EventBroker`) çalıştırır; bittiğinde `mark_run_result` ile `last_template_id`, `last_run_at`, yeni `next_run_at` ve `unread_draft_count += 1` yazar; `EventBroker` üzerinden `automation.draft_ready` (`channel_id`, `channel_name`, `template_id`, `title`, `unread_draft_count`) yayınlar.
  2. `run_due_automations(app, now_ts=None) -> list[dict[str, object]]`: `list_due(now_ts)` kayıtlarını sırayla çalıştırır; aynı kanal için eşzamanlı çift tetiklemeyi bellek içi kilitle engeller.
  3. `automation_loop(app, tick_sec=60)`: `services/core/hustler/main.py` `lifespan` içine `automation_repo.init_table()` + arka plan görevi olarak bağlanır (kapanışta güvenle `cancel()` + `await` edilir; `PYTEST_CURRENT_TEST` varken döngü uyku yükü oluşturmaz).

- **Aşama 25.3 (API Rotaları & Sidecar Derleme — `services/core/hustler/api/routes/channel_automation.py`, `< 140` satır):**
  1. `channels.py` içine `include_router(automation_router)` bağlanır (tüm uçlar `Depends(verify_token)` + mevcut `/api/v1/channels` beyaz listesinde):
     - `GET /api/v1/channels/{channel_id}/automation`
     - `PUT /api/v1/channels/{channel_id}/automation`
     - `POST /api/v1/channels/{channel_id}/automation/run-now`
     - `POST /api/v1/channels/{channel_id}/automation/ack`
  2. `tools/build_sidecar.py`: `--hidden-import` listesine `services.core.hustler.storage.channel_automations`, `services.core.hustler.services.channel_automation`, `services.core.hustler.api.routes.channel_automation` ekle.

- **Aşama 25.4 (Stüdyo Otomasyon Çekmecesi & Taslak Hazır Bildirimi):**
  1. Yeni `apps/desktop/src/components/channels/studio/StudioAutomationDrawer.tsx` (`< 170` satır):
     - Aç/Kapa (`enabled`), periyodik brief metni, sıklık seçici (`Günlük` / `Haftalık` / `Her X Saatte`), saat/dakika veya saat aralığı, format reçetesi seçici, süre, üretim modu (`Dengeli`/`Hızlı`/`Derin`), **"Kaydet"**, **"Şimdi Çalıştır"** ve son üretilen taslağı anında Ekran 2'de açan **"Son Taslağı Aç →"** butonu + sonraki çalışma zamanı özeti.
  2. `ChannelStudioHub.tsx` (`357` -> `< 395` satır): Üst başlığa **`Otomasyon`** butonu (aktifse yeşil nokta, `unread_draft_count > 0` ise sayı rozeti) eklenir; tıklandığında `StudioAutomationDrawer` açılır ve okunmamış sayaç `POST .../automation/ack` ile sıfırlanır.
  3. `ChannelsScreen.tsx` (`374` -> `< 400` satır) & `useStudioActions.ts`: `EventBridge` üzerinden `automation.draft_ready` olayı geldiğinde `addToast({ title: 'Otomatik Taslak Hazır', ... })` gösterir ve ilgili kanalın şablon listesini günceller.

- **Tester Doğrulama Kriterleri (Aşama 25):**
  - `tests/test_stage25.py`:
    1. `compute_next_run_at` `daily`, `weekly` ve `interval_hours` modlarında doğru gelecek zaman damgasını üretir.
    2. `GET`/`PUT /api/v1/channels/{id}/automation` (`401`/`200`) kuralı SQLite'ta kalıcı saklar; `POST .../run-now` gerçek üretim hattıyla yeni taslak oluşturur, `unread_draft_count == 1` yapar ve `automation.draft_ready` SSE olayı yayınlar; `POST .../ack` sayacı `0` yapar.
    3. `run_due_automations` zamanı geçmiş (`next_run_at <= now`) kuralı otomatik çalıştırıp `next_run_at`'ı ileri taşır, zamanı gelmemiş kurala dokunmaz.
  - `apps/desktop/src/test/stage25.test.tsx`:
    1. `Üretim Stüdyosu` girişinde `Otomasyon` butonu okunmamış taslak rozetini gösterir; tıklandığında `StudioAutomationDrawer` açılır ve `POST .../automation/ack` çağrılır.
    2. Brief + sıklık girip **Kaydet**'e basılınca `PUT .../automation`, **Şimdi Çalıştır**'a basılınca `POST .../automation/run-now` çağrılır ve **Son Taslağı Aç** taslağı Ekran 2'de açar.
    3. `automation.draft_ready` SSE olayı geldiğinde toast bildirimi görünür.
  - **Tüm Zorunlu Kapılar:** Tüm dosyalar `< 450` satır, `ruff C901 <= 10`, `mypy --strict`, `pytest`, `tsc -b`, `vitest`, `static_audit.py` (`4/4`), `run_bench.py` (`Ham <= 560.0 KB`, `Gzip <= 170.0 KB`), yeni `dist` + yeniden derlenmiş `hustler-sidecar.exe` `/health 200` PASS.

> **Kapanış (2026-12-01):** %100 PASS (pytest 18/18, vitest 12/12, ruff/mypy 113/tsc/static_audit 4/4, run_bench 7/7 523.7/155.4 KB, hustler-sidecar.exe 54.33 MB /health 200 + /automation PUT/GET/ack 200).

