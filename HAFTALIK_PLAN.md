# HUSTLER — AKTİF AŞAMA PLANI

> **Özet Durum:** STATE.md | **Mimari Karar Belgesi:** docs/mimari_prompt_to_short.md | **Tamamlanan Aşamalar (1–25) Arşivi:** docs/plan_archive.md (bu arşivi taramayın).

## TÜM CİLALAMA PAKETLERİ TAMAMLANDI (`Cilalama 1A–1J`, `2`, `3`, `4`, `5`, `6`, `7`, `8` — `%100 PASS`)

- **Cilalama 1A–1J:** Global ABD/Avrupa `100K+` v4 ilham motoru (gerçek beğeni/etkileşim + `₹`/TR/Hintçe/TEDx kalkanı) + tüm manuel `Yenile` butonlarının kaldırılması + butonsuz artımlı arka plan senkronu & SSE (`channel.live_stats_updated`).
- **Cilalama 2:** %100 AI-First çok turlu Yönetmen sohbeti (`POST /studio-chat`, 8 tur geçmiş, sıfır sabit regex).
- **Cilalama 3:** Sıfır karanlık/sessiz video garantisi (`render_scene_card_png` + TTS yedek zinciri + dürüst Eleştirmen rubriği + 429 şeffaf uyarı).
- **Cilalama 4:** Ticari kalitede Ekran 2 tasarımı (`#1 #1` çift numara & boş `9:16` kardeş kart temizliği, entegre Format Reçetesi hapı, katlanabilir `KAYNAKLAR` özeti, ortalanmış sıfır-çakışmalı sahne kartı, 429 devre kesici).
- **Cilalama 5:** Gerçek ajantik Stüdyo Yönetmeni (`produce`, `edit`, `fill_media`, `clone_reference` Ekran 2 gerçek yürütme bağlantıları, `"Google Stitch"` sızıntı temizliği, sıfır halüsinasyon & sıfır "metin modeliyim" reddi).
- **Cilalama 6:** Çerçevesiz sinematik `9:16` önizleme (`st-stitch-corner`/beyaz kutu kaldırıldı, koyu cam hover HUD), 4-metrikli ilham modalı (`İzlenme/Beğeni/Süre/Viral Skor`, tekrarlı başlık temizliği), `7–9` sahneli hızlı Türkçe Shorts ritmi.
- **Cilalama 7:** Ekran 1 `StudioDirectorTray` tamamen kaldırılıp doğrudan Ekran 2 AI Yönetmen akışına bağlandı (`ChannelStudioHub.tsx` `408` satır); `StudioInspirationModal.tsx` hem 9:16 hem 16:9 için beyaz 60-30-10 tasarıma geçirildi + stüdyo UI ve LLM promptunda **0 emoji** sağlandı; `YouTubeDownloader` in-process `yt_dlp.YoutubeDL` ile derlenmiş `hustler-sidecar.exe` içinde %100 çalışır hale getirildi (`penguinz0` Short `26.2s`, `8` sahne); `wikimedia_client.py` silinip yerine gerçek 720p MP4 video B-roll motoru (`yt_broll_client.py`) bağlandı (`Silent Hill 2 Remake` `8/8` gerçek HD video, `41.5s`, `87/100`).
- **Cilalama 8:** Zeki ve konuşkan AI Yönetmen (robotik `'Neler değişti?'` + `'Mevcut kurgu korundu'` ezmesi kaldırıldı, `sRes.reply` her zaman korunuyor, `_format_canvas_context` görsel/prompt bağlamını görüyor, boş iskeletlerde körlemesine `edit` engellendi, `spec_patcher.py` stil değişikliği yoksa tüm sahneleri LLM ile güncelliyor) + konuya kilitli `topic_hint` / `search_query` B-Roll koruması (`"video fikri"` gibi jenerik taslaklarda rastgele YouTube videosu indirme tamamen engellendi, `openPromptInStudio` `narrationScript: ''`).
- **Adım 1 (Mühürleme Hazırlığı — `%100 PASS`):** `ColdStartSplash` ve tüm eski grafiti `HustlerLogo.png` artıkları kaldırıldı; kalıcı SQLite `template_dna.chat_history` sohbet geçmişi eklendi; sağdaki global `HustlerAiWidget` varsayılan kapalı + Ekran 2'de otomatik kapanır hale getirildi; Ayarlar ekranı güncel TTS/Gemini 2.5 metinlerine çekildi; özel 60-30-10 Hustler Shorts marka ikon seti üretildi; kök dizin çöp dosyaları temizlenip `.gitignore` sıkılaştırıldı (`529.1 / 560.0 KB`).

- **Adım 2 (Shorts Çekirdeği — `%100 PASS`):** 12 canlı doğrulanan sinematik ElevenLabs sesi (`Brian` varsayılan + ifadeci `stability=0.38, style=0.45, speed=1.05`, `studioVoices.ts`), hash'li `audio_path` ile tarayıcı ses önbelleği bug'ı giderildi, sohbetten metin/ses düzenlenince otomatik TTS + kelime senkronu + slot süre kilidi (`6.04s / 6.0s`) bağlandı, `replace_fallback_cards=True` ile yedek `Veri Kartı` sahneleri gerçek HD B-Roll MP4 kliplerle değiştiriliyor ve AI Yönetmen tek turda çoklu eylem (`edit + refresh_media + resynthesize_audio`) yürütüyor (`leaks=[]`, `emojis=[]`, `530.1 / 560.0 KB`).

- **Adım 3 (Shorts Görsel/Kadraj & 1080p Render — `%100 PASS`):** `yt_broll_client.py` FPS/benchmark/reaction filtresi + sinematik skorlayıcı (Riot resmi Demacia sinematiği doğrulandı), tekil sahne video değiştirme (`POST .../slots/{idx}/replace-media` + `exclude_ids` + `StudioSceneControls.tsx`), bulanık arka planlı 16:9→9:16 `contain` kadraj paritesi (önizleme + FFmpeg `split+boxblur+overlay`) ve canlı 1080×1920 FINAL render (`4.9s`, `3.44 MB`, `533.4 / 560.0 KB`).

- **Adım 4 (Shorts Yayın Paketi — `%100 PASS`):** `publish_pack.py` (`192` satır) + `POST .../publish-pack` + `StudioPublishPackPanel.tsx` (`159` satır, 60-30-10 beyaz, sıfır emoji) `ResultPlayer` içine entegre edildi (`ShortsProductionStudio.tsx` `442` satır korundu). Canlı testte `2.1s`'de 3 Türkçe viral başlık, `#shorts` SEO açıklaması, 10 etiket, sabit yorum ve `101 KB` yüksek kontrastlı kapak karesi üretildi + 2. çağrı `8.6ms` SQLite önbelleğinden döndü (`539.4 / 560.0 KB`).

---

## SHORTS FAZI %100 TAMAMLANDI — SONRAKİ SEÇENEKLER
1. **Güvenli Checkpoint & Dağıtım:** Temiz yerel `git commit` + isteğe bağlı Windows `NSIS` kurulum paketi (`pnpm tauri build`) + `ARCHITECTURE_MAP.md` güncellemesi.
2. **Yeni Büyük Faz (Uzun Video):** Uzun Videodan Otomatik Viral Shorts Kırpma & 16:9 Uzun Video Üretimi.
