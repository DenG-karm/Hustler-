# HUSTLER CORE — HAFTALIK MİMARİ YÜRÜTME PLANI (GÖREV 2.5 KAPANIŞ YAMASI + HAFTA 3)

> **BAŞ MİMAR KULLANIM PROTOKOLÜ (CODER & TESTER AJANLAR İÇİN KRİTİK UYARI):**
> 1. **ÖN KOŞUL (GIT COMMIT):** Başlamadan önce mevcut Hafta 1–2 değişikliklerini `git commit` ile kilitleyin; böylece her görevin `git diff --name-only` kapsam denetimi net çalışır.
> 2. **AYRI OTURUM & SIRALI TEKİL ADIM KURALI:** Coder ve Tester ajanlar (`Gemini 4 Hydrogen High/XHigh`) **farklı/bağımsız sohbet oturumlarında** çalıştırılmalıdır. Tüm görevleri tek mesajda topluca yapıştırmayın; sırasıyla ilerleyin:
>    - **`GÖREV 2.5` (Hafta 2 Kapanış Yaması — İLK ADIM)** -> **`GÖREV 3.1`** -> **`GÖREV 3.2`** -> **`GÖREV 3.3`** -> **`GÖREV 3.4`**
>    - Her adımda önce **CODER DİREKTİFİ** kutusunu Coder ajana verin; bittiğinde **TESTER DİREKTİFİ** kutusunu Tester ajana verip tüm kapılar `PASS` olmadan bir sonraki göreve geçmeyin.
> 3. **HAFTA ORTASI & HAFTA SONU DENETİMİ:** `GÖREV 3.2` sonrasında (Hafta Ortası) ve `GÖREV 3.4` sonrasında (Hafta Sonu) Baş Mimar'a gelerek kod, tasarım ve paket bütçesi denetimi yaptırın.

---

## TAMAMLANAN HAFTALAR DEFTERİ

| Hafta | Kapsam | Durum | Doğrulanan Kapılar |
| :--- | :--- | :--- | :--- |
| **HAFTA 1** | Masaüstü Çalışma Zamanı (`HUSTLER_DATA_DIR`), Tauri CSP `http://asset.localhost`, Asset Scope Daraltma, Path Traversal & `.ass` Sanitize, Boş `src` Temizliği | **TAMAMLANDI (BAŞ MİMAR ONAYLI)** | Ruff `C901 <= 10`, Mypy `--strict` 74/74, Statik Güvenlik 3/3, Cargo Test 2/2, TSC `-b`, Vitest 183/183 (`PASS`) |
| **HAFTA 2** | Birleşik Asenkron FFmpeg Render Motoru, GPU (`NVENC`/`AMF` -> `libx264`) Yedekleme, Canlı SSE İlerleme/İptal ve Rota Duyarlı IPC Timeout | **KAPANIŞ YAMASINDA (`GÖREV 2.5`)** | 9/9 Kapı `PASS`; erken SSE abonelik yarışı, eksik Vitest testleri ve `.gitignore` temizliği `GÖREV 2.5` ile kapatılıyor |
| **HAFTA 3** | Tekil İmza Tema Revizyonu (60-30-10: Beyaz `#F7F9FC` / Gece Mavisi `#0A192F` / Obsidyen Siyah `#07090E`), Serbest Masa Ergonomisi ve `<= 500 KB` Paket Kilidi | **AKTİF YÜRÜTMEDE** | `GÖREV 2.5` -> `GÖREV 3.1` -> `GÖREV 3.2` -> `GÖREV 3.3` -> `GÖREV 3.4` |

---

## KİLİTLENMİŞ ÜRÜN VE TASARIM ANAYASASI (TÜM HAFTALAR İÇİN GEÇERLİ)

- **Masa Düzeni:** Açılış ekranındaki **Serbest Sürüklenebilir Kanal Masası (`DraggableChannelCard`)** korunacaktır; kartların tuval dışına taşmasını önleyen üst sınır kilidi ve tek tıkla **"Masayı Hizala"** ergonomisi eklenecektir.
- **Tekil Tema Mimarisi:** Açık/Koyu çift tema geçişi **olmayacaktır**. Tek bir imza tasarım yapısı kullanılacak; atıl `.dark` CSS bloğu ve `dark:*` sınıfları tasfiye edilerek hem görsel bütünlük sağlanacak hem de JS/CSS paket boyutu düşürülecektir.
- **Resmi Renk Paleti (60-30-10 Kuralı):**
  - **%60 Ana Yüzeyler (Saf & Soğuk Beyaz):** `#F7F9FC` uygulama zemini, `#FFFFFF` kart yüzeyleri, `#E2E8F0` / `#CBD5E1` ince sınır çizgileri.
  - **%30 Birincil Kimlik & Etkileşim (Gece Mavisi / Koyu Lacivert):** `#0A192F` (hover: `#0F2544`) birincil aksiyon butonları, aktif sekme/seçim vurguları, başlık rozetleri ve odak halkaları (dağınık camgöbeği, mor, sarı, kırmızı karmaşası kaldırılacaktır).
  - **%10 Kontrast Sahne & Tipografi (Obsidyen Siyah):** `#07090E` keskin ana tipografi, **9:16 Video Önizleme Sahnesi** ve **NLE Zaman Çizelgesi** odak alanı.
- **Paket Bütçesi Kilidi:** Raw JS `<= 500.0 KB` (`512,000` bayt), Gzip `<= 150.0 KB` (`153,600` bayt) — `GÖREV 3.4` sonunda `budgets.json`, `run_bench.py` ve `test_bench.py` bu sınıra kilitlenecektir.

---

## GÖREV 2.5 (ÖNCE BU ÇALIŞTIRILACAK) — Hafta 2 Kapanış Yaması: Kalıcı SSE Aboneliği (Erken Olay Yarışı Çözümü), Eksik Vitest Testleri ve `.gitignore` Temizliği

### [KOPYALA -> CODER AJANA VER] — GÖREV 2.5 CODER DİREKTİFİ

```text
ROL: Hustler Core Kıdemli TypeScript / React Geliştiricisi.
AGENTS.md KURALLARI:
- Sohbet/açıklama yazma; yalnızca kod değişikliğini uygula ve doğrulama çıktısını paylaş.
- YENİ PAKET EKLEME. Sıfır `any`, sıfır `@ts-ignore`, sıfır polling.
- Yalnızca aşağıda listelenen 3 dosyaya dokun (ve proje kökündeki izlenmeyen geçici `cache_audio/` dizinini sil).

YALNIZCA DOKUNULACAK DOSYALAR:
1. .gitignore
2. apps/desktop/src/components/channels/ChannelsScreen.tsx
3. apps/desktop/src/test/result-player.test.tsx

UYGULANACAK KESİN DEĞİŞİKLİKLER:

1) .gitignore:
- Dosya sonuna test/çalışma zamanı geçici medya çıktı dizinlerini ekle:
  cache_audio/
  renders/
- Proje kök dizininde izlenmeyen geçici `cache_audio` klasörü varsa temizle.

2) apps/desktop/src/components/channels/ChannelsScreen.tsx (satır ~685-799):
- SORUN: `getEventBridge().onEvent` aboneliği şu an `useEffect(..., [activeRenderJobId])` içinde yalnızca HTTP 202 yanıtı döndükten sonra açılıyor. Çok hızlı tamamlanan veya anında hata veren renderlarda `job_completed` / `job_failed` olayı abonelik kurulmadan önce yayınlanırsa olay kaçıyor ve `isRenderingTpl` takılı kalıyor.
- ÇÖZÜM:
  a) `activeRenderJobIdRef = useRef<string | null>(null)`, `isRenderingTplRef = useRef<boolean>(false)` ve `selectedTemplateIdRef = useRef<string | null>(null)` tanımla; her render'da güncel tut (`activeRenderJobIdRef.current = activeRenderJobId`, `isRenderingTplRef.current = isRenderingTpl`, `selectedTemplateIdRef.current = selectedShortsTemplate?.id ?? null`).
  b) `useEffect` bağımlılık dizisini `[activeRenderJobId]` yerine `[]` yap; yani `ChannelsScreen` mount olduğunda `getEventBridge().onEvent(...)` aboneliğini BİR KEZ kalıcı olarak başlat ve yalnızca bileşen unmount olduğunda `unlisten?.()` çağır.
  c) `onEvent` geri çağrısı içinde olayın aktif şablon render işine ait olup olmadığını şu yardımcıyla doğrula:
     `const matchesActiveJob = (jobId: string, evt: unknown): boolean => {`
     `  if (activeRenderJobIdRef.current) return jobId === activeRenderJobIdRef.current`
     `  if (!isRenderingTplRef.current || !selectedTemplateIdRef.current) return false`
     `  const tplId = (evt as { template_id?: string }).template_id`
     `  return Boolean(tplId && tplId === selectedTemplateIdRef.current)`
     `}`
     Böylece olay HTTP 202 yanıtından önce gelse bile (`activeRenderJobIdRef.current` henüz `null` iken) `template_id` üzerinden yakalanır ve hiçbir olay kaçmaz!
  d) `resetRenderState` içinde `activeRenderJobIdRef.current = null` ve `isRenderingTplRef.current = false` değerlerini senkron olarak da sıfırla; `handleRenderTemplate` başında `isRenderingTplRef.current = true` ve `b.job_id` geldiğinde `activeRenderJobIdRef.current = b.job_id` değerini senkron ata.

3) apps/desktop/src/test/result-player.test.tsx:
- Mevcut 5 testi koru.
- `canlı render ilerlemesi %64 gösterir ve İptal butonu onCancelRender tetikler` testine `renderProfile="FINAL"` ve `onRenderProfileChange={noop}` prop'larını da vererek `isRendering={true}` iken kalite seçici butonlarının devre dışı (`expect(screen.getByText('540p Taslak')).toBeDisabled()` ve `expect(screen.getByText('1080p HD')).toBeDisabled()`) olduğunu doğrula.
- Dosya sonuna yeni bir `describe('ChannelsScreen /render-job ve SSE entegrasyonu', () => { ... })` bloğu ekle (`setIpcClient`, `resetIpcClient`, `setEventBridge`, `resetEventBridge`, `useFlowStore` kullanarak, sıfır `any` ile):
  - `useFlowStore` içine 1 kanal (`id: 'ch_1'`) ve `activeChannelId: 'ch_1'` yükle; `proxyRequest` mock'unda `GET /api/v1/channels/ch_1/templates` çağrısına 1 şablon (`id: 'tpl_1'`, `title: 'Test Şablonu'`) döndür.
  - Şablonu stüdyoda aç, `Dışa Aktar` butonuna tıkla:
    1. `POST /api/v1/channels/ch_1/templates/tpl_1/render-job` isteğinin `profile: 'FINAL'` ile çağrıldığını doğrula (`{ status: 202, body: { job_id: 'job_99', status: 'RENDERING', progress: 5 } }` döndür).
    2. Sahte `EventBridge` üzerinden `{ type: 'job_progress', job_id: 'job_99', progress: 55, step: 'Kareler işleniyor: %55' }` yayınla ve `studio-render-progress` içinde `%55` göründüğünü doğrula.
    3. `studio-cancel-render` (`İptal`) butonuna tıklandığında `POST /api/v1/jobs/job_99/cancel` çağrıldığını doğrula; ayrıca `{ type: 'job_completed', job_id: 'job_99', output_path: 'renders/tpl_1_reels.mp4' }` senaryosunda sonuç oynatıcının (`result-player`) açıldığını doğrula.

BİTTİĞİNDE ÇALIŞTIRILACAK ZORUNLU KAPI KOMUTLARI:
- pnpm --filter desktop exec tsc -b
- pnpm --filter desktop test -- --run src/test/result-player.test.tsx
- uv run python tools/security/static_audit.py
```

### [KOPYALA -> TESTER AJANA VER] — GÖREV 2.5 TESTER DİREKTİFİ

```text
GÖREV 2.5 DOĞRULAMA KRİTERLERİ:
1. `git status --short` çıktısında `?? cache_audio/` kalmadığını ve bu görevde yalnızca `.gitignore`, `apps/desktop/src/components/channels/ChannelsScreen.tsx` ve `apps/desktop/src/test/result-player.test.tsx` dosyalarının değiştiğini doğrula.
2. `ChannelsScreen.tsx` içinde `getEventBridge().onEvent` aboneliğinin `useEffect(..., [])` ile bileşen ömrü boyunca kalıcı kurulduğunu ve `matchesActiveJob` ile hem `job_id` hem erken `template_id` eşleşmesini yaptığını kontrol et.
3. `result-player.test.tsx` içinde hem `toBeDisabled()` kontrolünün hem de `ChannelsScreen` `/render-job` + SSE (`job_progress`, `job_completed`, `cancel`) entegrasyon testinin bulunduğunu doğrula.
4. Şu 3 komutu çalıştır ve sıfır hatayla geçtiğini raporla:
   - pnpm --filter desktop exec tsc -b
   - pnpm --filter desktop test -- --run
   - uv run python tools/security/static_audit.py
```

---

## GÖREV 3.1 — Tekil İmza Tema Mimarisi (60-30-10: Beyaz `#F7F9FC` / Gece Mavisi `#0A192F` / Obsidyen Siyah `#07090E`), Küresel CSS Tasfiyesi ve `App.tsx` Paket Temizliği

*(Ön Koşul: GÖREV 2.5 Tester tarafından YEŞİL onaylanmış olmalıdır.)*

### [KOPYALA -> CODER AJANA VER] — GÖREV 3.1 CODER DİREKTİFİ

```text
ROL: Hustler Core Kıdemli UI/UX Mimar & TypeScript Geliştiricisi.
AGENTS.md KURALLARI:
- Sohbet/açıklama yazma; yalnızca kod değişikliğini uygula ve doğrulama çıktısını paylaş.
- YENİ PAKET EKLEME. Sıfır `any`, sıfır `@ts-ignore`.
- Yalnızca aşağıda listelenen 3 dosyaya dokun.

YALNIZCA DOKUNULACAK DOSYALAR:
1. apps/desktop/src/styles/global.css
2. apps/desktop/tailwind.config.ts
3. apps/desktop/src/App.tsx

UYGULANACAK KESİN DEĞİŞİKLİKLER:

1) apps/desktop/src/styles/global.css:
- Satır 74–122 arasındaki `.dark { ... }` bloğunu TAMAMEN SİL (Uygulama tekil tema mimarisine geçmiştir; çift tema yoktur).
- `:root` içindeki renk değişkenlerini Kilitlenmiş 60-30-10 Tasarım Anayasasına göre güncelle:
  - %60 Saf & Soğuk Beyaz Yüzeyler:
    `--color-bg-app: #F7F9FC;`
    `--color-bg-surface: #FFFFFF;`
    `--color-bg-surface-hover: #F1F5F9;`
    `--color-bg-elevated: #FFFFFF;`
    `--color-border-subtle: #E2E8F0;`
    `--color-border-default: #CBD5E1;`
    `--color-border-strong: #94A3B8;`
  - %30 Gece Mavisi (Midnight Blue) Birincil Kimlik & Etkileşim:
    `--color-primary: #0A192F;`
    `--color-primary-hover: #0F2544;`
    `--color-primary-fg: #FFFFFF;`
    `--color-secondary: #EEF2F6;`
    `--color-secondary-hover: #E2E8F0;`
    `--color-secondary-fg: #0A192F;`
    `--color-accent: #E2E8F0;`
    `--color-accent-hover: #CBD5E1;`
    `--color-accent-fg: #07090E;`
    `--color-focus-ring: rgba(10, 25, 47, 0.22);`
  - %10 Obsidyen Siyah Tipografi & Sahne Kontrastı:
    `--color-text-primary: #07090E;`
    `--color-text-secondary: #334155;`
    `--color-text-muted: #64748B;`
    `--color-stage-obsidian: #07090E;`
  - Telemetri & Izgara:
    `--color-destructive: #DC2626;`
    `--color-destructive-hover: #B91C1C;`
    `--color-destructive-fg: #FFFFFF;`
    `--color-success: #059669;`
    `--color-warning: #D97706;`
    `--grid-dot-color: rgba(10, 25, 47, 0.06);`
    `--grid-line-color: rgba(10, 25, 47, 0.045);`

2) apps/desktop/tailwind.config.ts:
- `theme.extend.colors` içine imza renk jetonlarını ekle (mevcut jetonları koru):
  `navy: { DEFAULT: '#0A192F', hover: '#0F2544', soft: '#1E3A5F' },`
  `obsidian: '#07090E',`

3) apps/desktop/src/App.tsx:
- PAKET OPTİMİZASYONU (KRİTİK): Satır 9'daki `import { TemplateManager } from './components/templates/TemplateManager'` içe aktarımını ve satır 202–203'teki erişilemeyen `) : activeTab === 'templates' ? (<div className="flex-1 overflow-y-auto"><TemplateManager /></div>` dalını KALDIR (`TemplateManager.tsx` ve `lib/templates.ts` dosyalarına DOKUNMA; birim testleri onları doğrudan import etmeye devam edecektir. Bu değişiklik tek başına üretim paketinden ~160 KB ölü `zod` + `TemplateManager` yükünü düşürür).
- `App.tsx` içindeki TÜM `dark:*` sınıflarını temizle ve 60-30-10 paletini uygula:
  - Kök kapsayıcı (`data-testid="app-root"`): `bg-[#F7F9FC] text-[#07090E]`
  - Üst `<header>`: `bg-white border-b border-[#E2E8F0]`
  - Birincil aksiyon butonları (`Kanallara Dön`, `Ayarları Kaydet ve Motorları Güncelle`): `bg-[#0A192F] hover:bg-[#0F2544] text-white` (eski `bg-cyan-600` sınıfını kaldır)
  - Girdi (`input`) odak çerçevesi: `focus:border-[#0A192F]`
  - Tüm `data-testid` (`app-root`, `connection-status-indicator`, `home-nav-btn`) ve `aria-label` özniteliklerini birebir koru.

BİTTİĞİNDE ÇALIŞTIRILACAK ZORUNLU KAPI KOMUTLARI:
- pnpm --filter desktop exec tsc -b
- pnpm --filter desktop test -- --run src/theme/ThemeContext.test.tsx src/test/events-resilience.test.tsx src/test/flow-e2e.test.tsx src/test/template-manager.test.ts
- pnpm --filter desktop build
```

### [KOPYALA -> TESTER AJANA VER] — GÖREV 3.1 TESTER DİREKTİFİ

```text
GÖREV 3.1 DOĞRULAMA KRİTERLERİ:
1. `git diff --name-only` ile bu adımda YALNIZCA `apps/desktop/src/styles/global.css`, `apps/desktop/tailwind.config.ts` ve `apps/desktop/src/App.tsx` dosyalarının değiştiğini doğrula.
2. `global.css` içinde `.dark` bloğunun kalmadığını, `--color-primary: #0A192F;`, `--color-bg-app: #F7F9FC;`, `--color-text-primary: #07090E;` değerlerinin tanımlandığını doğrula.
3. `App.tsx` içinde hiçbir `dark:` sınıfının ve `TemplateManager` import'unun kalmadığını kontrol et.
4. Şu komutları çalıştır ve tümünün geçtiğini raporla:
   - pnpm --filter desktop exec tsc -b
   - pnpm --filter desktop test -- --run
   - pnpm --filter desktop build
```

---
                                                      ##BURDA KALINDI!! 3.2 GÖREVİNDEN DEVAM ET!!!
## GÖREV 3.2 — Serbest Sürüklenebilir Kanal Masası (`DraggableChannelCard`) Ergonomisi ve `ChannelsScreen` + `HustlerAiWidget` 60-30-10 Tasarım Revizyonu

*(Ön Koşul: GÖREV 3.1 Tester tarafından YEŞİL onaylanmış olmalıdır.)*

### [KOPYALA -> CODER AJANA VER] — GÖREV 3.2 CODER DİREKTİFİ

```text
ROL: Hustler Core Kıdemli Frontend & Masaüstü Arayüz Geliştiricisi.
AGENTS.md KURALLARI:
- Sohbet/açıklama yazma; yalnızca kod değişikliğini uygula ve doğrulama çıktısını paylaş.
- YENİ PAKET EKLEME. Sıfır `any`, sıfır `@ts-ignore`.
- Serbest sürüklenebilir masa (`DraggableChannelCard`) mimarisini KORU; yalnızca sınır ergonomisini ve 60-30-10 renk paletini uygula.
- Yalnızca aşağıda listelenen 3 dosyaya dokun.

YALNIZCA DOKUNULACAK DOSYALAR:
1. apps/desktop/src/components/channels/DraggableChannelCard.tsx
2. apps/desktop/src/components/channels/ChannelsScreen.tsx
3. apps/desktop/src/components/assistant/HustlerAiWidget.tsx

UYGULANACAK KESİN DEĞİŞİKLİKLER:

1) apps/desktop/src/components/channels/DraggableChannelCard.tsx:
- SÜRÜKLENEBİLİR MASA SINIR GÜVENLİĞİ (`handleMouseMove`, satır ~60-66):
  Kartların ekran dışına sürüklenip kaybolmasını önlemek için üst sınır (clamp) ekle:
  `const parent = cardRef.current?.parentElement`
  `const maxX = parent && parent.clientWidth > 380 ? parent.clientWidth - 372 : 2200`
  `const maxY = parent && parent.clientHeight > 280 ? parent.clientHeight - 260 : 1200`
  `latestX = Math.min(maxX, Math.max(12, originX + deltaX))`
  `latestY = Math.min(maxY, Math.max(12, originY + deltaY))`
- Dosyadaki TÜM `dark:*` sınıflarını kaldır ve 60-30-10 (Beyaz `#FFFFFF` / Gece Mavisi `#0A192F` / Obsidyen `#07090E`) paletini uygula:
  - Kart gövdesi: `w-[360px] bg-white border border-[#E2E8F0] rounded-2xl p-5 select-none` (sürüklenirken `ring-2 ring-[#0A192F]/20 shadow-2xl`).
  - Kanal başlığı: `text-[#07090E]`, kanal URL bağlantısı: `text-[#0A192F] hover:underline`.
  - 4'lü metrik kutusu (`Abone`, `Araştırma`, `Senaryo`, `Viral`): Dağınık kırmızı/yeşil/sarı gökkuşağı renklerini kaldır; zemin `bg-[#F7F9FC] border border-[#E2E8F0]`, etiketler `text-slate-500`, rakamlar `text-[#07090E]` ve `Viral` skoru `text-[#0A192F]`.
  - `Masayı Aç →` birincil butonu: `px-3.5 py-1.5 rounded-xl text-xs font-semibold bg-[#0A192F] hover:bg-[#0F2544] text-white cursor-pointer`.
  - Mevcut tüm prop'ları, `data-testid={`channel-card-${channel.id}`}` ve `aria-label="Kanalı Sil"` özniteliklerini koru.

2) apps/desktop/src/components/channels/ChannelsScreen.tsx:
- Dosyadaki TÜM `dark:*` sınıflarını temizle.
- Üstteki ortak stil sabitlerini (satır ~35-51) 60-30-10 tasarım sistemine kilitle:
  - `B_SEP = 'border-[#E2E8F0]'`
  - `B_BOX = 'border-[#E2E8F0]'`
  - `BG_CARD = 'bg-white'`
  - `TXT_MAIN = 'text-[#07090E]'`
  - `BADGE_BLUE = 'bg-[#0A192F]/10 text-[#0A192F] border-[#0A192F]/20'`
  - `BADGE_CYAN = 'bg-[#0F2544]/10 text-[#0F2544] border-[#0F2544]/20'`
  - `TAB_BLUE = 'border-[#0A192F] text-[#0A192F] bg-[#0A192F]/5'`
  - `TAB_CYAN = 'border-[#0A192F] text-[#0A192F] bg-[#0A192F]/5'`
  - `INP_CLS = 'w-full px-3 py-2 rounded-xl bg-white border border-[#CBD5E1] text-xs text-[#07090E] placeholder-slate-400 focus:border-[#0A192F] focus:outline-none'`
  - `BTN_DARK = 'w-full py-2 px-3 rounded-xl text-xs font-semibold bg-[#0A192F] hover:bg-[#0F2544] text-white shadow-xs cursor-pointer inline-flex items-center justify-center gap-1.5'`
- Dosya içindeki dağınık `bg-cyan-*`, `text-cyan-*`, `bg-violet-*`, `bg-zinc-900` birincil aksiyon ve sekme vurgularını `#0A192F` / `#0F2544` (Gece Mavisi) ve `#07090E` (Obsidyen Siyah) ile hizala.
- SERBEST MASA HİZALAMA ERGONOMİSİ (`channels-canvas`, satır ~1735):
  Sağ üstteki `+ Yeni Kanal` butonunun hemen soluna, dağınık sürüklenmiş kartları tek tıkla varsayılan düzenli ızgaraya geri hizalayan ikincil buton ekle:
  `<button type="button" data-testid="reset-desk-positions-btn" onClick={() => setPositions({})} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-white border border-[#CBD5E1] text-[#0A192F] hover:bg-[#F1F5F9] shadow-2xs cursor-pointer"><span>Masayı Hizala</span></button>`

3) apps/desktop/src/components/assistant/HustlerAiWidget.tsx:
- Dosyadaki TÜM `dark:*` sınıflarını temizle; çekmece yüzeyini `#FFFFFF`, sınırları `#E2E8F0`, birincil gönder/aksiyon butonlarını ve kullanıcı mesaj balonunu `#0A192F` (`Gece Mavisi`, `text-white`), metinleri `#07090E` yap.

BİTTİĞİNDE ÇALIŞTIRILACAK ZORUNLU KAPI KOMUTLARI:
- pnpm --filter desktop exec tsc -b
- pnpm --filter desktop test -- --run
```

### [KOPYALA -> TESTER AJANA VER] — GÖREV 3.2 TESTER DİREKTİFİ

```text
GÖREV 3.2 DOĞRULAMA KRİTERLERİ:
1. `git diff --name-only` ile bu görevde YALNIZCA `DraggableChannelCard.tsx`, `ChannelsScreen.tsx` ve `HustlerAiWidget.tsx` dosyalarının değiştiğini doğrula.
2. Bu 3 dosyada tek bir `dark:` sınıfının bile kalmadığını (`Select-String -Pattern "dark:"` çıktısının 0 eşleşme verdiğini) doğrula.
3. `DraggableChannelCard.tsx` içinde `maxX` / `maxY` üst sınır kilidinin ve `ChannelsScreen.tsx` içinde `data-testid="reset-desk-positions-btn"` (`Masayı Hizala`) butonunun bulunduğunu kontrol et.
4. Şu 2 komutu çalıştır ve sıfır hatayla geçtiğini raporla:
   - pnpm --filter desktop exec tsc -b
   - pnpm --filter desktop test -- --run
```

---

## GÖREV 3.3 — Shorts Üretim Stüdyosu (`ShortsProductionStudio`) ve `StatusBar` 60-30-10 Sinematik Tasarım Revizyonu

*(Ön Koşul: GÖREV 3.2 Tester tarafından YEŞİL onaylanmış olmalıdır.)*

### [KOPYALA -> CODER AJANA VER] — GÖREV 3.3 CODER DİREKTİFİ

```text
ROL: Hustler Core Kıdemli Video NLE Stüdyo Arayüz Geliştiricisi.
AGENTS.md KURALLARI:
- Sohbet/açıklama yazma; yalnızca kod değişikliğini uygula ve doğrulama çıktısını paylaş.
- YENİ PAKET EKLEME. Sıfır `any`, sıfır `@ts-ignore`.
- Yalnızca aşağıda listelenen 2 dosyaya dokun.

YALNIZCA DOKUNULACAK DOSYALAR:
1. apps/desktop/src/components/channels/ShortsProductionStudio.tsx
2. apps/desktop/src/components/ui/StatusBar/StatusBar.tsx

UYGULANACAK KESİN DEĞİŞİKLİKLER:

1) apps/desktop/src/components/channels/ShortsProductionStudio.tsx:
- Dosyadaki TÜM `dark:*` sınıflarını temizle.
- 60-30-10 Sinematik NLE Stüdyo Hiyerarşisini uygula:
  a) %60 Sol Denetçi (Inspector) & Üst Bar (`#F7F9FC` / `#FFFFFF` / `#E2E8F0`):
     - `BORDER = 'border border-[#E2E8F0]'`
     - `BG_CARD = 'bg-white'`
     - `TXT_MAIN = 'text-[#07090E]'`
     - `ACT = 'bg-white text-[#07090E]'`
     - `BOX = 'p-2 rounded-lg border border-[#E2E8F0] bg-[#F7F9FC]'`
     - `INP = 'w-full px-3 py-1.5 rounded-xl bg-white border border-[#CBD5E1] text-xs text-[#07090E] placeholder-slate-400 focus:border-[#0A192F] focus:outline-none'`
     - `BTN_SEC = 'px-2.5 py-1 rounded-xl text-xs font-medium border border-[#E2E8F0] bg-white text-[#07090E] hover:bg-[#F1F5F9] cursor-pointer inline-flex items-center gap-1'`
     - Sol `<aside>` panel zemini: `bg-[#F7F9FC] border-r border-[#E2E8F0]`.
  b) %30 Gece Mavisi (`#0A192F` / `#0F2544`) Birincil Kontroller & Aktif Seçimler:
     - `BTN_PRI = 'py-1.5 rounded-xl text-xs font-semibold bg-[#0A192F] hover:bg-[#0F2544] text-white disabled:opacity-50 cursor-pointer'`
     - `ACT_CYAN = 'border-[#0A192F] bg-[#0A192F]/10 text-[#0A192F] ring-1 ring-[#0A192F] font-semibold'` (eski camgöbeği vurguları Gece Mavisi yap)
     - `SUB_BTN = (sel: boolean) => (sel ? 'bg-[#0A192F] text-white border border-[#0A192F] font-bold' : 'border border-[#E2E8F0] text-slate-600')`
     - Canlı render ilerleme çubuğu dolgu rengi (`studio-render-progress` içindeki bar): `bg-[#0A192F]`.
  c) %10 Obsidyen Siyah (`#07090E`) 9:16 Video Önizleme Sahnesi ve NLE Zaman Çizelgesi Odak Alanı:
     - Orta 9:16 telefon önizleme çerçevesi ve alt çok-kanallı NLE Zaman Çizelgesi (Timeline) odak alanını yüksek kontrastlı Obsidyen Siyah (`bg-[#07090E] text-white border-[#1E293B]`) olarak koru/keskinleştir; böylece beyaz/gece mavisi çalışma masası içinde video sahnesi sinematik odak noktası olsun.
- Mevcut tüm `data-testid` (`shorts-production-studio`, `result-player`, `studio-render-profile`, `studio-render-progress`, `studio-cancel-render`), `role="dialog"` ve prop sözleşmelerini %100 koru.

2) apps/desktop/src/components/ui/StatusBar/StatusBar.tsx:
- Dosyadaki TÜM `dark:*` sınıflarını temizle; alt durum çubuğunu `bg-white border-t border-[#E2E8F0] text-[#07090E]` yap, Tanılama dışa aktarma butonunu `#0A192F` vurguyla hizala.

BİTTİĞİNDE ÇALIŞTIRILACAK ZORUNLU KAPI KOMUTLARI:
- pnpm --filter desktop exec tsc -b
- pnpm --filter desktop test -- --run
```

### [KOPYALA -> TESTER AJANA VER] — GÖREV 3.3 TESTER DİREKTİFİ

```text
GÖREV 3.3 DOĞRULAMA KRİTERLERİ:
1. `git diff --name-only` ile bu görevde YALNIZCA `ShortsProductionStudio.tsx` ve `StatusBar.tsx` dosyalarının değiştiğini doğrula.
2. Her iki dosyada da `dark:` sınıfının kalmadığını (`Select-String -Pattern "dark:"` çıktısının 0 eşleşme verdiğini) doğrula.
3. Şu 2 komutu çalıştır ve sıfır hatayla geçtiğini raporla:
   - pnpm --filter desktop exec tsc -b
   - pnpm --filter desktop test -- --run
```

---

## GÖREV 3.4 — Kalan Arayüz Bileşenlerinde `dark:*` Tasfiyesi ve Paket Bütçesi Kilidi (`<= 500.0 KB` Raw / `<= 150.0 KB` Gzip)

*(Ön Koşul: GÖREV 3.3 Tester tarafından YEŞİL onaylanmış olmalıdır.)*

### [KOPYALA -> CODER AJANA VER] — GÖREV 3.4 CODER DİREKTİFİ

```text
ROL: Hustler Core Kıdemli Performans & Derleme Mühendisi.
AGENTS.md VE GEMINI.md KURALLARI:
- Sohbet/açıklama yazma; yalnızca kod değişikliğini uygula ve doğrulama çıktısını paylaş.
- YENİ PAKET EKLEME. Sıfır `Any`, sıfır `# type: ignore`.
- Paket Bütçesi Anayasa Kilidi: Raw JS `<= 500.0 KB` (`512,000` bayt), Gzip `<= 150.0 KB` (`153,600` bayt).
- Yalnızca aşağıda listelenen 3 dosyaya dokun.

YALNIZCA DOKUNULACAK DOSYALAR:
1. tools/bench/budgets.json
2. tools/bench/run_bench.py
3. tests/test_bench.py

UYGULANACAK KESİN DEĞİŞİKLİKLER:

1) tools/bench/budgets.json (satır 37-45):
- `"production_bundle_js"` bütçesini GEMINI.md ve Kilitlenmiş Tasarım Anayasası hedefine kilitle:
  - `"max_raw_size_kb": 500.0`
  - `"max_raw_size_bytes": 512000`
  - `"max_gzip_size_kb": 150.0`
  - `"max_gzip_size_bytes": 153600`

2) tools/bench/run_bench.py (satır ~462-472):
- `bench_frontend_bundle` fonksiyonunun varsayılan parametrelerini `max_raw_kb: float = 500.0` ve `max_gzip_kb: float = 150.0` olarak güncelle.

3) tests/test_bench.py (satır ~72-84):
- `test_bench_frontend_bundle_meets_budget` testini yeni anayasal sınırlara güncelle:
  - `res_raw, res_gz = bench_frontend_bundle(repo_root=repo_root, max_raw_kb=500.0, max_gzip_kb=150.0)`
  - `assert res_raw.budget_ms == 500.0` ve `assert res_raw.measured_ms <= 500.0`
  - `assert res_gz.budget_ms == 150.0` ve `assert res_gz.measured_ms <= 150.0`

BİTTİĞİNDE ÇALIŞTIRILACAK ZORUNLU KAPI KOMUTLARI:
- pnpm --filter desktop build
- uv run ruff check services/ tools/ --select C901 --config "lint.mccabe.max-complexity = 10"
- uv run python tools/bench/run_bench.py
- uv run pytest tests/test_bench.py
```

### [KOPYALA -> TESTER AJANA VER] — GÖREV 3.4 VE HAFTA 3 KAPANIŞ TESTER DİREKTİFİ

```text
GÖREV 3.4 VE HAFTA 3 KAPANIŞ DOĞRULAMA KRİTERLERİ:
1. `git diff --name-only` ile Görev 3.4 kapsamında YALNIZCA `tools/bench/budgets.json`, `tools/bench/run_bench.py` ve `tests/test_bench.py` dosyalarının değiştiğini doğrula.
2. `budgets.json` içinde `max_raw_size_kb: 500.0` ve `max_gzip_size_kb: 150.0` değerlerinin kilitlendiğini kontrol et.
3. Hafta 3 tam kapanış kapılarını sırasıyla çalıştır ve tüm çıktıları (özellikle `run_bench.py` içindeki Ham KB ve Gzip KB ölçümlerini) raporla:
   - pnpm --filter desktop exec tsc -b
   - pnpm --filter desktop test -- --run
   - pnpm --filter desktop build
   - uv run ruff check services/ tools/ --select C901 --config "lint.mccabe.max-complexity = 10"
   - uv run mypy --strict services/core/hustler/
   - uv run python tools/security/static_audit.py
   - uv run python tools/bench/run_bench.py
   - uv run pytest tests/test_bench.py
```
