import { getIpcClient, openExternalUrl } from '../../lib/ipc'
import { useFlowStore } from '../../store/flowStore'
import { DEFAULT_VOICES, DEFAULT_VOICE_SETTINGS } from './studio/studioVoices'
export { DEFAULT_VOICES, DEFAULT_VOICE_SETTINGS }

export interface OriginalPrototypePayload {
  prototype_title: string
  prototype_hook?: string
  source_channel?: string
  source_url?: string
  view_count?: number
  like_count?: number
  target_duration_sec?: number
}

export interface OriginalPrototypeResult {
  template?: Record<string, unknown>
  applied_channel_dna?: boolean
  pool_matched_slots?: number
  ai_mode?: string
}

export type ProtoThresholdKey = '10k' | '50k' | '100k' | 'all'

export const PROTO_THRESHOLDS: Record<ProtoThresholdKey, { label: string; minViews: number; minLikes: number }> = {
  '10k': { label: '10K+ İzl • 250+ Beğ', minViews: 10000, minLikes: 250 },
  '50k': { label: '50K+ İzl • 1K+ Beğ', minViews: 50000, minLikes: 1000 },
  '100k': { label: '100K+ İzl • 2.5K+ Beğ', minViews: 100000, minLikes: 2500 },
  all: { label: 'Tümü', minViews: 0, minLikes: 0 },
}

export interface ChannelProfileData {
  niche_label: string
  niche_keywords: string[]
  audience: string
  tone: string
  content_style: string
  visual_subject_en: string
  top_titles: string[]
  avg_short_duration_sec: number | null
  confidence: number
  source: string
  default_style_dna?: Record<string, unknown> | null
}

export const B_SEP = 'border-[#E2E8F0]'
export const B_BOX = 'border-[#E2E8F0]'
export const BG_CARD = 'bg-white'
export const TXT_MAIN = 'text-[#07090E]'
export const BG_ACT = `${BG_CARD} ${TXT_MAIN}`
export const CARD_CLS = 'ch-card'
export const CARD_916 = 'relative w-48 sm:w-52 aspect-[9/16] shrink-0 rounded-2xl'
export const BADGE_BASE = 'ch-badge'
export const BADGE_BLUE = 'ch-b-blue'
export const BADGE_CYAN = 'ch-b-cyan'
export const TAB_BLUE = 'ch-tab'
export const TAB_CYAN = 'ch-tab'
export const INP_CLS = 'ch-inp'
export const BTN_PAGE = 'ch-btn-pg'
export const BTN_DARK = 'ch-btn-dark'
export const BTN_OUT = 'ch-btn-out'

export const PAGE_SZ = 10
export const PROTO_SZ = 6

export const tplApi = (method: 'GET' | 'POST' | 'PATCH' | 'DELETE', chId: string, sub = '', body?: unknown) =>
  getIpcClient().proxyRequest(method, `/api/v1/channels/${chId}/templates${sub}`, body)

export async function openExternalWithToast(url: string): Promise<void> {
  try {
    await openExternalUrl(url)
  } catch (err) {
    useFlowStore.getState().addToast({
      mode: 'toast',
      code: 'ERR_EXTERNAL_URL',
      title: 'Bağlantı Açılamadı',
      message: err instanceof Error ? err.message : 'Harici bağlantı başlatılamadı.',
    })
  }
}

export type SlotLayout = 'fullscreen' | 'split_vertical' | 'center_overlay'
export type SlotTransition =
  | 'cut' | 'crossfade' | 'whip' | 'zoom'
  | 'fade_black' | 'whip_left' | 'whip_right' | 'pop' | 'slide_up' | 'loop_seam'
export type SlotMotion =
  | 'none' | 'zoom_in' | 'zoom_out' | 'pulse'
  | 'push_in' | 'pull_out' | 'slow_zoom' | 'slide_left' | 'slide_right'
  | 'hud_scan' | 'hud_glow' | 'parallax'
export type MediaZone = 'a' | 'b'
export type TemplateMode = 'broll'
export type SlotSfx = 'none' | 'whoosh' | 'pop' | 'impact' | 'glitch' | 'riser'
export type TtsMode = 'elevenlabs' | 'gemini_tts' | 'edge_tts' | 'source_extracted' | 'fallback'

export interface ElevenLabsVoiceSettings {
  model_id: string
  stability: number
  similarity_boost: number
  style: number
  speed: number
  use_speaker_boost: boolean
}

export interface SfxPackItem {
  id: Exclude<SlotSfx, 'none'>
  label: string
  duration_sec: number
  path: string
}

export interface StudioAudioMix {
  template: number
  voice: number
  speed: number
  bgm?: number
  sfx?: number
  duck_level?: number
  suppress_vocals?: boolean
  bgm_offset_sec?: number
  bgm_fade_in?: number
  bgm_fade_out?: number
}

export interface TemplateFormatRecipe {
  rhythm?: { total_sec?: number; scene_count?: number; avg_cut_sec?: number; first_cut_sec?: number; cut_ratios?: number[] }
  beats?: { role?: string; ratio?: number; pattern_meta?: { word_count?: number; has_question?: boolean; has_number?: boolean } }[]
  visual_language?: { shot_type?: string; motion?: string; transition?: string; layout?: string }[]
  caption_dna?: { font?: string; size?: string; color?: string; active_color?: string; yPct?: number; bgMode?: string; words_per_cue?: number; uppercase?: boolean; outline_px?: number; bg_alpha?: number }
  audio_profile?: { duration_sec?: number; rms_db?: number; peak_db?: number; speech_ratio?: number; estimated_pitch_band?: string; recommended_voice_style?: string }
  pace?: { wpm?: number; words_per_scene?: number; pacing_label?: string }
}

export interface TemplateResearchSource { title: string; url: string }
export interface TemplateResearchData { summary?: string; facts?: string[]; sources?: TemplateResearchSource[]; provider?: string }
export interface TemplateCriticData {
  overall: number
  passed: boolean
  pass_threshold?: number
  axes?: Record<string, number>
  issues?: string[]
  revision_count?: number
}

export interface TemplatePublishPack {
  titles: string[]
  description: string
  tags: string[]
  pinned_comment: string
  cover_path?: string
  generated_at?: number
}

export interface TemplateDna {
  avg_cut_sec?: number
  min_cut_sec?: number
  max_cut_sec?: number
  cuts_count?: number
  wpm?: number
  cps?: number
  words_per_cue?: number
  avg_words_per_cue?: number
  avg_cue_duration_sec?: number
  has_audio?: boolean
  dominant_transition?: string
  transition_counts?: Record<string, number>
  transition_sequence?: string[]
  dominant_sfx?: string
  sfx_sequence?: string[]
  pacing_label?: string
  detected_caption_y_pct?: number
  caption_box_mode?: 'box' | 'outline'
  has_burned_captions?: boolean
  mask_x_pct?: number
  mask_w_pct?: number
  mask_y_pct?: number
  mask_height_pct?: number
  caption_font?: SubtitleStyleConfig['font']
  caption_size?: SubtitleStyleConfig['size']
  caption_color?: string
  caption_active_color?: string
  caption_uppercase?: boolean
  caption_outline_px?: number
  caption_bg_alpha?: number
  ocr_captions?: string[]
  width?: number
  height?: number
  fps?: number
  extracted_audio_path?: string
  extracted_bgm_path?: string
  audio_profile?: Record<string, unknown>
  voice_settings?: ElevenLabsVoiceSettings
  waveform_peaks?: number[]
  recipe?: TemplateFormatRecipe
  source_template_id?: string
  research?: TemplateResearchData
  critic?: TemplateCriticData
  production_warnings?: string[]
  visual_summary?: { pool?: number; data_card?: number; pexels?: number; ai_image?: number; stock?: number }
  publish_pack?: TemplatePublishPack
  chat_history?: { id: string; role: 'user' | 'director'; text: string; changes?: string[]; ideas?: { title: string; hook: string; prompt: string; reason: string }[] }[]
}

export interface ChannelMediaAsset {
  id: string
  channel_id: string
  asset_kind: 'broll_video' | 'broll_image' | 'bgm'
  label: string
  tags: string[]
  file_path: string
  duration_sec: number
  has_audio: boolean
  created_at: number
}

export interface TemplateSlotItem {
  slot_id: string
  label: string
  media_type: 'image' | 'video'
  media_path: string
  media_type_b?: 'image' | 'video'
  media_path_b?: string
  start_sec: number
  end_sec: number
  layout: SlotLayout
  prompt?: string
  directive?: string
  subtitle?: string
  fitMode?: 'cover' | 'contain'
  transition?: SlotTransition
  motionEffect?: SlotMotion
  keepTemplateAudio?: boolean
  sfx?: SlotSfx
  sfxVolume?: number
  mediaOffsetSec?: number
  reference_frame?: string
  cropX?: number
  source_start_sec?: number
  source_end_sec?: number
  scale?: number
  cropY?: number
  clipSpeed?: number
  clipVolume?: number
  visual_source?: 'pool' | 'data_card' | 'pexels' | 'ai_image' | 'stock' | string
  beat_role?: string
}

export interface SubtitleStyleConfig {
  font: 'impact' | 'sans' | 'serif' | 'mono' | 'pop'
  size: 'sm' | 'md' | 'lg' | 'xl'
  color: string
  yPct: number
  bgMode: 'box' | 'outline'
  wordsPerCue?: 0 | 1 | 2 | 3
  activeColor?: string
  uppercase?: boolean
  outlinePx?: number
  bgAlpha?: number
  maskSourceCaption?: boolean
  maskMode?: 'none' | 'delogo' | 'blur' | 'box'
  maskXPct?: number
  maskWPct?: number
  maskYPct?: number
  maskHeightPct?: number
}

export interface StudioCueWord {
  w: string
  s: number
  e: number
}

export interface ChannelShortsTemplate {
  id: string
  channelId: string
  title: string
  filePath: string
  format: '9:16'
  addedAt: number
  durationSec?: number
  slots?: TemplateSlotItem[]
  narrationScript?: string
  subtitleCues?: { index: number; start_sec: number; end_sec: number; text: string; words?: StudioCueWord[] }[]
  voiceId?: string
  voiceSettings?: ElevenLabsVoiceSettings
  audioPath?: string
  renderedOutputPath?: string
  audioMix?: StudioAudioMix
  targetAudience?: string
  viralFormula?: string
  pacingCadence?: string
  subtitleStyle?: SubtitleStyleConfig
  mode?: TemplateMode
  renderedAt?: number
  hasOriginalAudio?: boolean
  autoDucking?: boolean
  bgmPath?: string
  templateDna?: TemplateDna
}

export interface NlePresetBlueprint {
  id: string
  title: string
  category?: string
  duration_sec?: number
  description: string
  subtitle_style?: string
  fit_score?: number
  fit_reason?: string
  slots: TemplateSlotItem[]
}


export const defaultSlots = (dur = 15): TemplateSlotItem[] => [
  { slot_id: 'slot_1', label: 'Kanca', media_type: 'image', media_path: '', start_sec: 0, end_sec: 4, layout: 'fullscreen', transition: 'zoom', motionEffect: 'zoom_in', keepTemplateAudio: true },
  { slot_id: 'slot_2', label: 'Gövde', media_type: 'video', media_path: '', start_sec: 4, end_sec: 11, layout: 'fullscreen', transition: 'crossfade', motionEffect: 'zoom_out', keepTemplateAudio: true },
  { slot_id: 'slot_3', label: 'Kapanış', media_type: 'image', media_path: '', start_sec: 11, end_sec: dur, layout: 'fullscreen', transition: 'whip', motionEffect: 'pulse', keepTemplateAudio: true },
]

function mapSubStyle(raw: unknown): SubtitleStyleConfig | undefined {
  if (!raw || typeof raw !== 'object') return undefined
  const r = raw as Record<string, unknown>
  const wpcRaw = Number(r.wordsPerCue ?? r.words_per_cue ?? 1)
  const wordsPerCue: 0 | 1 | 2 | 3 = wpcRaw === 0 || wpcRaw === 2 || wpcRaw === 3 ? wpcRaw : 1
  const rawMode = String(r.maskMode ?? r.mask_mode ?? 'delogo')
  const maskMode: SubtitleStyleConfig['maskMode'] =
    rawMode === 'none' || rawMode === 'blur' || rawMode === 'box' ? rawMode : 'delogo'
  return {
    font: (r.font as SubtitleStyleConfig['font']) || 'impact',
    size: (r.size as SubtitleStyleConfig['size']) || 'lg',
    color: String(r.color || '#FFE600'),
    yPct: Number(r.yPct ?? 80),
    bgMode: r.bgMode === 'outline' ? 'outline' : 'box',
    wordsPerCue,
    activeColor: typeof (r.activeColor ?? r.active_color) === 'string' ? String(r.activeColor ?? r.active_color) : '',
    uppercase: typeof r.uppercase === 'boolean' ? r.uppercase : true,
    outlinePx: Number(r.outlinePx ?? r.outline_px ?? 6),
    bgAlpha: Number(r.bgAlpha ?? r.bg_alpha ?? 80),
    maskSourceCaption: Boolean(r.maskSourceCaption ?? r.mask_source_caption ?? false),
    maskMode,
    maskXPct: typeof (r.maskXPct ?? r.mask_x_pct) === 'number' ? Number(r.maskXPct ?? r.mask_x_pct) : undefined,
    maskWPct: typeof (r.maskWPct ?? r.mask_w_pct) === 'number' ? Number(r.maskWPct ?? r.mask_w_pct) : undefined,
    maskYPct: typeof (r.maskYPct ?? r.mask_y_pct) === 'number' ? Number(r.maskYPct ?? r.mask_y_pct) : undefined,
    maskHeightPct: typeof (r.maskHeightPct ?? r.mask_height_pct) === 'number' ? Number(r.maskHeightPct ?? r.mask_height_pct) : undefined,
  }
}

export const mapTpl = (t: Record<string, unknown>, chId: string, dur = 15): ChannelShortsTemplate => ({
  id: String(t.id || `tpl_${Date.now()}`),
  channelId: chId,
  title: String(t.title || 'Şablon'),
  filePath: String(t.base_video_path || t.filePath || ''),
  format: '9:16',
  addedAt: Number(t.created_at || t.addedAt || Date.now()),
  durationSec: Number(t.duration_sec || t.durationSec || dur),
  slots: (t.slots as TemplateSlotItem[]) || defaultSlots(dur),
  narrationScript: String(t.narration_script || t.narrationScript || ''),
  subtitleCues: (t.subtitle_cues as ChannelShortsTemplate['subtitleCues']) || undefined,
  voiceId: String(t.voice_id || t.voiceId || DEFAULT_VOICES[0].voice_id),
  voiceSettings: ((t.template_dna || t.templateDna) as TemplateDna | undefined)?.voice_settings,
  audioPath: String(t.audio_path || t.audioPath || ''),
  renderedOutputPath: String(t.rendered_output_path || t.renderedOutputPath || ''),
  targetAudience: typeof t.target_audience === 'string' ? t.target_audience : undefined,
  viralFormula: typeof t.viral_formula === 'string' ? t.viral_formula : undefined,
  pacingCadence: typeof t.pacing_cadence === 'string' ? t.pacing_cadence : undefined,
  subtitleStyle: mapSubStyle(t.subtitle_style || t.subtitleStyle),
  mode: 'broll',
  audioMix: (t.audio_mix || t.audioMix) as ChannelShortsTemplate['audioMix'] | undefined,
  hasOriginalAudio: typeof t.has_original_audio === 'boolean' ? t.has_original_audio : (typeof t.hasOriginalAudio === 'boolean' ? t.hasOriginalAudio : undefined),
  autoDucking: typeof t.auto_ducking === 'boolean' ? t.auto_ducking : (typeof t.autoDucking === 'boolean' ? t.autoDucking : undefined),
  bgmPath: typeof (t.bgm_path ?? t.bgmPath) === 'string' ? String(t.bgm_path ?? t.bgmPath) : '',
  templateDna: (t.template_dna || t.templateDna) as TemplateDna | undefined,
  renderedAt: typeof t.updated_at === 'number' ? t.updated_at * 1000 : typeof t.renderedAt === 'number' ? t.renderedAt : undefined,
})

const FALLBACK_SUBTITLE_STYLE: SubtitleStyleConfig = { font: 'sans', size: 'md', color: '#FFFFFF', yPct: 75, bgMode: 'outline' }

const SUBTITLE_THEMES: Record<string, SubtitleStyleConfig> = {
  hormozi_yellow_caps: { font: 'impact', size: 'xl', color: '#FFE600', yPct: 80, bgMode: 'outline' },
  cinematic_minimal: { font: 'serif', size: 'md', color: '#FFFFFF', yPct: 82, bgMode: 'outline' },
  bold_contrast: { font: 'pop', size: 'lg', color: '#00F0FF', yPct: 50, bgMode: 'box' },
  karaoke_highlight: { font: 'pop', size: 'lg', color: '#00FF66', yPct: 50, bgMode: 'outline' },
  clean_modern: { font: 'sans', size: 'md', color: '#FFFFFF', yPct: 78, bgMode: 'box' },
  story_narrative: { font: 'serif', size: 'lg', color: '#FFFFFF', yPct: 75, bgMode: 'outline' },
}

export const themeToSubtitleStyle = (theme?: string): SubtitleStyleConfig =>
  (theme ? SUBTITLE_THEMES[theme] : undefined) ?? FALLBACK_SUBTITLE_STYLE

export type WorkspaceTabId = 'analytics' | 'tables' | 'studio'

export const WORKSPACE_TABS: readonly (readonly [WorkspaceTabId, string])[] = [
  ['analytics', 'Analitik'], ['tables', 'Tablolar'], ['studio', 'Üretim Stüdyosu'],
] as const

export const toSubStylePayload = (st?: SubtitleStyleConfig) =>
  st ? {
    font: st.font, size: st.size, color: st.color, yPct: st.yPct, bgMode: st.bgMode,
    words_per_cue: st.wordsPerCue ?? 1, active_color: st.activeColor ?? '', uppercase: st.uppercase ?? true,
    outline_px: st.outlinePx ?? 6, bg_alpha: st.bgAlpha ?? 80, mask_source_caption: st.maskSourceCaption ?? false,
    mask_mode: st.maskMode ?? 'delogo', mask_x_pct: st.maskXPct ?? null, mask_w_pct: st.maskWPct ?? null,
    mask_y_pct: st.maskYPct ?? null, mask_height_pct: st.maskHeightPct ?? null,
  } : null

export const buildTemplatePatchBody = (tpl: ChannelShortsTemplate, mode: TemplateMode) => ({
  title: tpl.title, duration_sec: tpl.durationSec, slots: tpl.slots, narration_script: tpl.narrationScript,
  subtitle_cues: tpl.subtitleCues, voice_id: tpl.voiceId, mode,
  audio_mix: tpl.audioMix ?? { template: 80, voice: 100, speed: 1, bgm: 35, sfx: 80, duck_level: 0.2 },
  subtitle_style: toSubStylePayload(tpl.subtitleStyle),
  has_original_audio: tpl.hasOriginalAudio ?? true, auto_ducking: tpl.autoDucking ?? true, bgm_path: tpl.bgmPath ?? '',
  template_dna: (() => { const { voice_settings: _vs, ...rest } = tpl.templateDna ?? {}; return tpl.voiceSettings ? { ...rest, voice_settings: tpl.voiceSettings } : rest })(),
})

export const buildRenderJobBody = (tpl: ChannelShortsTemplate, mode: TemplateMode, profile: 'DRAFT' | 'FINAL') => ({
  narration_script: tpl.narrationScript || tpl.title, voice_id: tpl.voiceId || DEFAULT_VOICES[0].voice_id,
  profile, mode, subtitle_style: toSubStylePayload(tpl.subtitleStyle),
  original_audio: tpl.hasOriginalAudio ?? true, auto_ducking: tpl.autoDucking ?? true,
  template_volume: tpl.audioMix?.template ?? 80, voice_volume: tpl.audioMix?.voice ?? 100, speed: tpl.audioMix?.speed ?? 1,
  bgm_path: tpl.bgmPath ?? '', bgm_volume: tpl.audioMix?.bgm ?? 35, sfx_volume: tpl.audioMix?.sfx ?? 80,
  duck_level: tpl.audioMix?.duck_level ?? 0.2, suppress_vocals: tpl.audioMix?.suppress_vocals ?? false,
  bgm_offset_sec: tpl.audioMix?.bgm_offset_sec ?? 0, bgm_fade_in: tpl.audioMix?.bgm_fade_in ?? 0.4,
  bgm_fade_out: tpl.audioMix?.bgm_fade_out ?? 0.8, mask_source_caption: tpl.subtitleStyle?.maskSourceCaption ?? false,
  voice_settings: tpl.voiceSettings ?? null,
})

export const exportTemplateJson = (tpl: ChannelShortsTemplate): void => {
  const clean = {
    ...tpl,
    filePath: '',
    slots: (tpl.slots || []).map((s) => ({ ...s, media_path: '', media_path_b: '', reference_frame: '' })),
  }
  const blob = new Blob([JSON.stringify(clean, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `${(tpl.title || 'sablon').replace(/[^a-zA-Z0-9_-]/g, '_')}.json`
  a.click()
  URL.revokeObjectURL(url)
}
