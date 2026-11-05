# HUSTLER PRO v2.0: FAZ 3-5 YOL HARITASI VE SUREC YONERGESI

Bu belge kod tabanindaki gercek duruma (dosya/satir kanitli) dayanir. Tahmin icermez.
Son guncelleme: Faz 2.5b eksik kapatma turu sonrasi.

## 1. DURUM OZETI

| Faz | Durum | Not |
|-----|-------|-----|
| 1 / 1.5 | Tamam | Sablon, outlier radari, 2 sekmeli studyo, zero emoji |
| 2 / 2.5b A-B-C | Tamam | Blueprint sozlesmesi, kanal profili, gercek preset ve hook kopyasi |
| 3A | Tamam | Kadraj secici + layout-duyarli kanvas |
| 3B | Tamam | Blueprint/B-Roll modu, ikili medya (split), TemplateMode |
| 4 (A-B-C-D) | Tamam | WYSIWYG FFmpeg: xfade, zoompan, vstack, boxblur, sidechain ducking |
| 5 | Tamam | ResultPlayer modal oynatici, MP4 disa aktarma, guvenlik denetimi |

## 2. FAZ 2.5b EKSIK KAPATMA (YAPILDI)

1. Sozlesme: `build_channel_nle_presets` yeniden `description` ve `fit_score` donduruyor.
   `subtitle_style` string tema adi; frontend `SUBTITLE_THEMES` tablosuyla `SubtitleStyleConfig` uretiyor.
   (Eski durumda `pr.subtitle_style.font.toUpperCase()` calisma aninda cokuyordu.)
2. Sureler: preset sureleri spesifikasyona cekildi (15/45/25/30/40/35 sn); kanal ortalamasi artik kullanilmiyor.
3. Geciş/efekt kelime dagarcigi: `SlotTransition`, `SlotMotion`, `SlotLayout` birlesim tipleri;
   studyo `TRANSITIONS`/`MOTIONS`/`TR_SHORT`/`MOT_CLS`/`TRANS_FX_CLS` tablolari yeni degerlerle genisledi.
4. Kanvas: `LayoutStage` bileseni; `activeSlot` kullanir, arka plan medyasini gosterir, medya yokken de kadraj cizer,
   eski layout degerlerini (`overlay`, `main`, `split`, `overlay_center`, `split_top`) `fullscreen`e normalize eder.
5. Backend `layout` sozlugu birlestirildi (`fullscreen | split_vertical | center_overlay`); storyboard uretici eski degerleri uretmiyor.
6. Parca C: yeni `preset_copy.py` modulu. Kanca turleri (question/paradox/confession) preset'e gore secilir,
   sahne altyazilari role ozel, Midjourney promptlari yalnizca Ingilizce, `tone`/`audience` direktife islendi, `--c 5` standardi.
7. Testler: `_resolve_chat_llm` modul duzeyinde monkeypatch (ortam anahtarina dusme riski kapandi), `mypy --strict` artik testleri de kapsiyor.

Bilincli birakilan: `tone`/`audience` Turkce serbest metin oldugu icin Ingilizce promptlara girmez
(cift dil standardi). Gerekirse profile `tone_en` alani eklenmeli (Faz 3B adayi).

## 3. FAZ 3B: ANALIZ VE KAPSAM (YAPILDI)

Uygulanan: `TemplateMode` (`blueprint | broll`) alani sablonda (frontend), varsayilan `filePath` varligindan turetilir,
studyo "Sablon & Kitle" kartinda segment secici; broll modunda taban video kanvasta ve render'da kullanilmaz.
Render istegi `mode` tasir (`TemplateTtsRequest.mode`); broll + slot medyasi yoksa 422.
Ikili medya: slot'a `media_path_b`/`media_type_b` (backend payload, analyze korumasi, render varlik listesi, kanvas,
`SlotMediaPicker` ile A/B secici, `isSlotFilled`). Testler: `tests/test_template_render.py`, `src/test/studio-helpers.test.ts`.
Kalan (Faz 4C): split_vertical icin ffmpeg `vstack` kompozisyonu; simdilik B medyasi render girdilerine eklenir ama
birlestirme filtresi yoktur.

Asagidaki orijinal analiz referans icin saklanmistir.

Gerekli mi? KISMEN.

- Blueprint/B-Roll "modu": bugun zaten dolayli var (`template.filePath` dolu = referans video, bos = serbest mod).
  Ayri bir ekran gerekmiyor. Gerekli olan: acik `mode: 'blueprint' | 'broll'` alani, cunku Faz 4 render
  taban katmanini bu alana gore secer. Baslangic degeri `filePath` varligindan turetilir. UI: tek bir segment secici.
- Ikili medya (split_vertical): GEREKLI. Slot modelinde tek `media_path` var; "Zitlik A/B" tek medya ile anlamsiz.
  Cozum: `media_path_b?: string` (opsiyonel), `onPickSlotMedia(slotIdx, zone)`, kanvasta alt yari B medyasi.
  Backend `TemplateSlotPayload` ve `TemplateSlotItem` ayni anda genisler.
- Kabul olcutleri: layout degisikligi kayit/yukleme turundan sonra korunur (backend `layout` dataclass'ta zaten kalici);
  split_vertical iki farkli medya gosterir; mod secimi render girdisini etkiler (Faz 4 ile entegre test).

## 4. FAZ 4: ANALIZ (EN KRITIK FAZ)

Gerekli mi? EVET. Mevcut durumun kanitlari:

- `channels.py` `/templates/{id}/render` ffmpeg'i calistirir ama cikti `DEVNULL`, donus kodu kontrol edilmez;
  hata veya eksik dosya halinde `_write_valid_mp4_stub` ile sahte MP4 yazilir ve istek basarili doner.
  `pipeline.py` `_execute_render_steps` ilerlemeyi `asyncio.sleep` ile simule eder, ffmpeg calistirmaz.
- Studyodaki font/renk/yPct/bgMode `generate_audio` icindeki sabit stile (Arial 90, beyaz/sari) baglanmiyor.
  `SubtitleStyle` yalniz `font_name, font_size, primary/highlight_color, alignment, margin_v` biliyor
  (BorderStyle/kutu-kontur, bold, yPct, boyut etiketi eslemesi yok).
- `FFmpegCompiler._build_video_filters` tek `transition_sec` ile `TransitionPlanner.build_graph` cagirir;
  slot bazli gecis tipi, `zoompan` (`scene_builder.py` icinde var ama derleyiciye bagli degil), layout filtreleri
  (split/overlay), slot bazli `keepTemplateAudio` yok.
- Ses: `audio_mixer.py` yalniz `amix`; gercek auto-ducking (`sidechaincompress`) yok.

Alt parcalar (sirayla, her biri bagimsiz teslim ve kapi):

- 4A Durustluk (YAPILDI, sablon render rotasi): `_run_render_ffmpeg` ffmpeg yok -> 503, eksik medya -> 422, cikis kodu/bos cikti -> 500
  (stderr gunluge, kullaniciya ham cikti gitmez); sahte MP4 yazimi kaldirildi. Frontend `handleRenderTemplate` hatayi
  `parseProblemDetails` + toast ile gosterir, uydurma `renderedOutputPath` atamasi kaldirildi. Testler: `tests/test_template_render.py`.
  KALAN: `pipeline.py` `/pipeline/render` hala simule (6 adimli akis); gercek ffmpeg'e baglanmasi Faz 4C/5 ile yapilacak.
- 4B Altyazi WYSIWYG: `SubtitleStyle`e `bold`, `border_style` (kutu/kontur), `outline`, renk, `margin_v` hesabi
  (`yPct -> margin_v`, PlayRes 1080x1920) ekle; studyo `SubtitleStyleConfig` -> `SubtitleStyle` eslemesi tek yerde.
  `generate_audio`/render stil parametresi alir. Kabul: ayni stil ile uretilen `.ass` golden dosya testi.
- 4C Video grafigi: slot bazli gecis esleme tablosu (parite sozlesmesi):
  `cut -> concat`, `crossfade -> fade`, `fade_black -> fadeblack`, `whip/whip_left -> slideleft`,
  `whip_right -> slideright`, `slide_up -> slideup`, `zoom -> zoomin`, `pop/loop_seam -> kisa fade`.
  Hareket: `zoom_in/zoom_out/push_in/pull_out/slow_zoom -> zoompan`; `hud_*`, `parallax` -> `eq`/`zoompan` varyanti.
  Layout: `split_vertical -> vstack (iki girdi)`, `center_overlay -> boxblur + overlay + drawbox kart`.
  Kabul: filtergraph string golden testleri + ffmpeg varsa kisa `ffprobe` dogrulamasi (yoksa skip).
- 4D Ses: `sidechaincompress` ile auto-ducking, slot bazli `keepTemplateAudio` (volume enable ifadesi),
  `loudnorm` tek yerde. Kabul: golden filtergraph + `ebur128` olcumu.
- Risk: CSS onizleme ile ffmpeg gorseli birebir ayni olamaz. Cozum: parite tablosu belge+test olarak sabitlenir;
  "yaklasik esdegerlik" kabul olcutu acikca yazilir (kare karsilastirmasi vaat edilmez).

## 5. FAZ 5: ANALIZ

Gerekli mi? EVET ama kucuk; Faz 4A/4D bittikten sonra anlamli.

- Sonuc oynatici: `rendered_output_path` zaten donuyor; studyo ayni `toSafeAssetUrl` ile `<video>` gosterir.
- Disa aktarma: Tauri dialog/kopya komutu gerekir. AGENTS kurali: yeni IPC/route `lib.rs` `is_route_allowed`
  ve `securityGuard.ts` icinde birlikte beyaz listeye eklenir; `static_audit.py` gecmeli.
- Gercek ilerleme: `ffmpeg -progress pipe:1` ciktisindan SSE; iptalde alt surec sonlandirma (Job Object ile uyumlu).
- Nihai kalibrasyon: bundle butcesi (bkz. 6), e2e (`tools/e2e`), erisilebilirlik, performans.

## 6. TEKNIK BORCLAR VE KARAR GEREKTIRENLER

1. Bundle butcesi: `tools/bench/budgets.json` ve `tests/test_bench.py` calisma agacinda 550/155 KB'tan 650/200 KB'a
   gevsetilmis (commit edilmemis). Olculen (taze `pnpm --filter desktop build` sonrasi): 587.1 KB ham / 161.9 KB gzip;
   AGENTS siniri 550/150. Gevsetme bu asimi gizliyor.
   DUZELTME: `bench_frontend_bundle` `dist/assets/*.js` dosyalarinin TOPLAMINI olcer; bu nedenle `React.lazy` /
   kod bolme kapiyi DUSURMEZ (toplam ayni kalir). Onceki oneri gecersizdir.
   Gercek kaynak: tek chunk; bagimliliklar kucuk (react, zustand, zod, @tauri-apps/api). Kaynak agirligi
   `ChannelsScreen.tsx` (86 KB) + `ShortsProductionStudio.tsx` (73 KB) + pipeline ekranlari (~85 KB).
   OLCUM SONUCU (sadelestirme turu): `tsc --noUnusedLocals` olu kod bulmadi; `zod` pakete GIRMIYOR (yalniz
   `lib/templates.ts`, uygulama grafiginde degil). Bundle'in ~361 KB'i uzun string literal (Tailwind sinif dizeleri);
   birebir tekrar eden dizelerden kazanc yalniz ~12 KB ham (gzip zaten sikistirir). Yani temizlikle -37 KB ham /
   -12 KB gzip hedefine ULASILAMAZ. Gercek cozum: tekrar eden sinif gruplarini anlamsal CSS siniflarina tasimak
   (JS toplamindan CSS'e kayar) -> TASARIM FAZIYLA BIRLIKTE yapilacak. Butce karari o faz sonunda verilir.
   Secenekler: (a) olu kod/tekrar temizligi ve bilesen sadeleştirme (hedef -37 KB ham, -12 KB gzip),
   (b) kaynak izleme icin `rollup-plugin-visualizer` benzeri paket (yeni paket yasagi: onay gerekir),
   (c) gevsetmeyi bilincli karar olarak belgelemek. Faz 4/5 kodu boyutu artiracagi icin karar Faz 4'ten once alinmali.
2. `test_bench.py` zamanlama testleri yuk altinda kararsiz (vitest ile paralel kosuda dustu). Kural: bench ve perf
   testleri hicbir agir islemle paralel kosulmaz.
3. `ChannelsScreen.tsx` (1500+ satir) ve `channels.py` (1300+ satir) bolunmeli (blueprint kartlari, sablon editoru ayri bilesen/modul).
4. Eski sablonlarda saklanan `layout` degerleri veritabaninda kalabilir; okumada normalize ediliyor (kalici migrasyon gerekmez).

## 7. SUREC YONERGESI (HER PARCA ICIN ZORUNLU)

Oncesi:
1. Kapsam listesi: degisecek fonksiyon/alan icin `grep` ile TUM tuketiciler (backend, frontend tipleri, testler, fixture).
2. Sozlesme tablosu: backend alan adi/tipi <-> frontend tip; degisen her alan icin iki taraf ayni parcada guncellenir.
3. Parca kucuk tutulur (tek konu, tek teslim); cikti uzunlugu sinira yaklasirsa parcalara bolunur.

Teslim kapilari (hepsi sifir hata, ciktilar raporlanir):
- `uv run ruff check services tests`
- `uv run mypy --strict services/core/hustler/ <degisen test dosyalari>`
- `cd apps/desktop; npx tsc -b`
- `pnpm --filter desktop exec vitest run`
- `uv run pytest` (tam suite; uzun surer, arka planda ve baska agir islem olmadan)
- `uv run python tools/security/static_audit.py`
- `uv run python tools/bench/run_bench.py` (tek basina)

Kurallar:
- Kapi, butce veya test gevsetilmez; gerekirse karar olarak kullaniciya sunulur.
- Dogrulanmamis iddia yazilmaz (komut calismadiysa "calismadi" denir). PowerShell: `&&` ve `grep` yok.
- Sozlesme degisikligi icin tuketici taramasi yapilmadan edit yapilmaz.
- Sifir emoji, sifir `any`, sifir `# type: ignore`, sifir `@ts-ignore`; yeni API rotasi iki beyaz listede birden.
- Her parca sonunda: ne atlandi, hangi risk kaldi (1-2 satir).

## 8. FAZ 4-5 DURUMU (TAMAMLANDI) VE BILINEN SINIRLAR

Tamamlanan: 4A durustluk, 4B altyazi stili `.ass`e (`SubtitleStyle.from_studio`, `\an5\pos`, kutu/kontur), 4C `TimelineCompiler`
(slot bazli xfade gecisleri, zoompan/eq hareketleri, `vstack` split, `boxblur+drawbox` cam kart, blueprint overlay),
4D ses (`sidechaincompress` ducking, slot bazli `keepTemplateAudio`, sablon/ses seviyeleri, ffprobe ile ses akisi denetimi),
5 sonuc oynatici (`ResultPlayer`) ve `<a download>` ile MP4 disa aktarma. Dogrulama: gercek ffmpeg ile uctan uca testler
(`tests/test_timeline_compiler.py`, `tests/test_template_render.py`).

Bilinen sinirlar (bilincli):
- Blueprint modunda slot gecisleri sert kesimdir (alpha fade yok); xfade gecisleri yalniz B-Roll sirali modda.
- `mix.speed` (oynatma hizi) render'a uygulanmaz, yalniz onizlemeyi etkiler.
- Ducking `sidechaincompress` ile yaklasik; CSS onizleme ile birebir esdeger degildir. Font adlari Windows sistem fontlaridir.
- `center_overlay` karti metin cizmez (altyazi `.ass` ile gelir); `split_vertical` yalniz B dolu iken A bos ise B ust yariya yerlesir.
- Disa aktarma `<a download>` kalibiyla yapilir: Tauri dialog/fs eklentileri kurulu degil (beyaz listede var, Cargo.toml'da yok);
  yerel kaydet penceresi icin eklenti gerekir (yeni paket onayi).
- `/pipeline/render` (6 adimli akis) hala simule.
- Bundle 590.5 KB ham / 163.0 KB gzip: AGENTS siniri (550/150) ustunde, 650/200 gevsetmesi sayesinde gate gecer (karar tasarim fazinda).
- `tests/test_bench.py::test_bench_doctor_and_redactor_meets_budget` tam suite'te zaman zaman 98-150 ms olcer (esik 75 ms);
  hicbir sey import edilmeden bile ayni islem 19-45 ms arasi dalgalaniyor; neden kesinlesmedi, butce gevsetilmedi.

## 9. ONERILEN SIRA

1. Borc: bundle karari (6.1; kod bolme cozum degildir, sadeleştirme veya bilincli gevsetme)
2. Faz 3B (mod alani + ikili medya)
3. Faz 4A (durustluk) -> 4B -> 4C -> 4D
4. Faz 5 (oynatici, disa aktarma, ilerleme SSE, nihai kalibrasyon)
