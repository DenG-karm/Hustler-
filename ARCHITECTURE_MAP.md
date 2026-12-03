# HUSTLER FILE & CONTRACT MAP (READ THIS INSTEAD OF SCANNING REPO)

## Backend (Python 3.12 / FastAPI / SQLite WAL / Strict Mypy)
- `services/core/hustler/main.py`: App lifespan, `app.state.db`, `app.state.channel_repo`, router registration, RFC 7807 error handler.
- `services/core/hustler/db/engine.py`: `Database` class (`get_reader()`, `execute_write()`, `executemany_write()`, idempotent SQLite migrations).
- `services/core/hustler/contracts/base.py`: `StrictContractMixin` (`TypeAdapter` validate/dump/schema for `@pydantic.dataclasses.dataclass`, zero `BaseModel` / zero `Any`).
- `services/core/hustler/contracts/models.py`: Strict API & domain dataclasses (`@pydantic.dataclasses.dataclass` + `StrictContractMixin`).
- `services/core/hustler/storage/channels.py`: `ChannelRepository(db)` — `channels` & `channel_templates` persistence (including `audio_mix_json`, `mode`, `subtitle_style`, `has_original_audio`, `auto_ducking`, `ai_summary`, `ai_chat_json`).
- `services/core/hustler/storage/scripts.py`: `ScriptRepository(db)` — script CRUD & `channel_id` relational linking.
- `services/core/hustler/services/channel_stats.py`: `fetch_channel_live_stats`, `infer_channel_niche_query` — live yt-dlp/HTML analytics & 30-min cache.
- `services/core/hustler/services/channel_analytics.py`: `compute_channel_analytics` — rolling mean, trend slope, viral multipliers, view tier histogram.
- `services/core/hustler/services/template_deconstructor.py` & `template_vision_dna.py`: Pure video DNA v2 analysis (`deconstruct_template_video_v2`, `_probe_media_meta`, `_detect_scene_cuts`, `_extract_slot_reference_frame`, `analyze_frames_vision_v2`, `align_transcript_to_slots`, `build_template_cues`).
- `services/core/hustler/generators/timeline_compiler.py`: `TimelineCompiler`, `SlotClip`, `AudioMixSpec` — multi-scene `broll`/`blueprint` FFmpeg AST compiler & `GraphValidator`.
- `services/core/hustler/api/routes/channels.py`: Modular channel router coordinator (`/api/v1/channels`) aggregating `media_router`, `storyboard_router`, `render_router`.
  - `channel_schemas.py`: Request/response dataclasses, `to_channel_response`, `get_channel_repo`, voice constants, `MediaAssetCreateRequest`.
  - `channel_media.py`: Media ingestion, reverse-engineering DNA v2 (`deconstruct_template_video_v2`), channel asset pool (`/assets` CRUD), SFX pack & `get_or_build_channel_profile`.
  - `channel_storyboard.py`: AI storyboard analysis (`_generate_mathematical_storyboard`, `SHOT_SPECS`) & slot regeneration.
  - `channel_render.py`: Preview & final MP4 render endpoints using `TimelineCompiler`.
- `services/core/hustler/api/routes/discovery.py`: `/api/v1/discovery/run` (`channel_id` aware, live yt-dlp search + SQLite fallback).
- `services/core/hustler/api/routes/pipeline.py`: `/api/v1/pipeline/script`, TTS/audio, and `/api/v1/pipeline/chat` & `/api/v1/assistant/chat`.

## Desktop Shell & Security Proxy (Tauri Rust + Win32 Native Bridge)
- `apps/desktop/src-tauri/src/lib.rs`: `is_route_allowed(route)` IPC proxy firewall, sidecar lifecycle via Windows Job Object, native Win32 commands (`pick_media_file`, `save_output_file`, `copy_text_native`).
- `apps/desktop/src/lib/securityGuard.ts`: Zero-Network CSP trap, `ALLOWED_IPC_COMMANDS`, `ALLOWED_PROXY_ROUTE_PREFIXES`.
- `apps/desktop/src/lib/ipc.ts`: `tauriIpcClient` (`listChannels`, `createChannel`, `getChannelDetail`, `deleteChannel`, `proxyRequest`, native dialog/clipboard bridges).

## Frontend State & Tek Stüdyo Modular UI (`< 450` lines/file)
- `apps/desktop/src/assets/HustlerLogo.png`: Single palette-optimized (`< 30 KB`) logo used by `Sidebar.tsx` and `ColdStartSplash.tsx`.
- `apps/desktop/src/store/flowTypes.ts`: Strict TS models (`ChannelItem`, `ChannelCreatePayload`, `ChannelLiveStats`, `DiscoveryItem`).
- `apps/desktop/src/store/flowStore.ts`: Combined Zustand store (`channelSlice`, `discoverySlice`, `scriptSlice`, `renderSlice`).
- `apps/desktop/src/components/channels/`:
  - `ChannelsScreen.tsx`: Tek Stüdyo shell integrating channel sidebar, templates/prototypes tabs, and workspace cards.
  - `channelTypes.ts`, `useChannelTemplates.ts`, `useTemplateRenderBridge.ts`, `useChannelMediaPool.ts`: Modular template state hooks, asset pool & typed studio interfaces.
  - `ChannelProfileSidebar.tsx`, `ChannelWorkspaceCards.tsx`, `ChannelTemplatesTab.tsx`, `ChannelPrototypesTab.tsx`, `ChannelMediaPoolCard.tsx`, `DraggableChannelCard.tsx`.
  - `studio/`: Modular `ShortsProductionStudio.tsx` split into `StudioHeader.tsx`, `StudioPreviewStage.tsx`, `StudioTimeline.tsx`, `StudioSceneInspector.tsx`, `StudioScriptTab.tsx`, `StudioStyleStatsTabs.tsx`, `StudioStatsTab.tsx`, `StudioTemplateDnaCard.tsx`, `studioShared.tsx`.
- `apps/desktop/src/components/assistant/HustlerAiWidget.tsx`: Multi-thread persistent AI chat panel with fullscreen expansion (`isExpanded`) and mouse drag resize.
- `apps/desktop/src/components/channels/charts/`: `ChannelTrendChart.tsx`, `ChannelDistributionChart.tsx`.

## CI/CD Gates, SLA & Quality Budgets
- `tools/bench/run_bench.py`: K-804 Budget Gate (Frontend JS `<= 500.0 KB` raw / `<= 150.0 KB` gzip, SQLite queue, AST compilation).
- `tools/security/run_security_gate.py` & `tools/security/static_audit.py`: K-805 Security & License Gate (CSP Level 3, IPC allowlist, `127.0.0.1` loopback isolation).
- `tools/release/timed_runs.py` & `tools/release/verify_v1_release.py`: K-807 5-run real 6-scene 30 sn Shorts SLA benchmark (`<= 900.0s`) and v1.0.0 release verification gate.
