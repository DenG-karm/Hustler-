import { useEffect, useRef, useState, type FC } from 'react'
import { getIpcClient } from '../../../lib/ipc'
import { toSafeAssetUrl } from '../../../lib/securityGuard'
import { AppIcon } from '../../ui/AppIcon'
import type {
  ChannelMediaAsset, ChannelShortsTemplate, ElevenLabsVoiceSettings, MediaZone, SlotLayout,
  StudioCueWord, SubtitleStyleConfig, TemplateMode, TemplateSlotItem, TtsMode,
} from '../channelTypes'
import type { ProduceJobState } from './useProduceJob'
import type { ChatEditResult, InitialChatPrompt, StudioChatResult } from './useStudioActions'
export {
  addSlotAfter,
  alignCuesToSlots,
  alignSlotsToDuration,
  cleanSlotBadge,
  deleteSlotAt,
  distributeScriptToSlots,
  duplicateSlotAfter,
  insertBlankSlotAfter,
  insertMediaSlotAt,
  moveSlot,
  reorderSlot,
  resizeSlotDuration,
  retimeSlotsSequential,
  splitSlotAtMidpoint,
  trimSlotLeft,
} from './studioSceneHelpers'

export type AudioMix = NonNullable<ChannelShortsTemplate['audioMix']>

export interface CompatibleViralIdea {
  id: string
  title: string
  hook: string
  viralScore: number
  viewsText: string
}

export interface StudioSharedCue {
  index: number
  start_sec: number
  end_sec: number
  text: string
  words?: StudioCueWord[]
}

export interface ShortsProductionStudioProps {
  template: ChannelShortsTemplate
  channelName?: string
  channelDescription?: string; channelNiche?: string; initialViewMode?: 'stitch' | 'nle'
  voices: { voice_id: string; name: string }[]
  topic: string
  compatibleIdeas?: CompatibleViralIdea[]
  availableTemplates?: ChannelShortsTemplate[]
  onBindTemplate?: (tplId: string) => void
  isScanningIdeas?: boolean
  isAnalyzing: boolean
  isSynthesizingVoice?: boolean
  isRendering: boolean
  onTopicChange: (value: string) => void
  onScanIdeas?: (query: string) => void
  onBack: () => void
  onUpdate: (patch: Partial<ChannelShortsTemplate>) => void
  onPickSlotMedia: (slotIdx: number, zone: MediaZone) => void
  onClearSlotMedia: (slotIdx: number, zone: MediaZone) => void
  onAnalyze: (slotCount?: number) => void
  onRegenerateSlot?: (slotIdx: number, instruction?: string) => Promise<void>
  isRegeneratingSlot?: boolean
  onGenerateSlotImage?: (slotIdx: number, prompt?: string, zone?: MediaZone) => Promise<void>
  isGeneratingSlotImage?: boolean
  aiMode?: 'llm' | 'fallback' | 'llm_failed'
  aiNotice?: string
  onSynthesizeVoice?: () => void
  onRefreshElevenLabsVoices?: () => Promise<void>
  onPickBgm?: () => void
  onRender: () => void
  renderProfile?: 'DRAFT' | 'FINAL'
  onRenderProfileChange?: (profile: 'DRAFT' | 'FINAL') => void
  renderProgress?: number | null
  renderStep?: string
  onCancelRender?: () => void
  channelAssets?: ChannelMediaAsset[]
  onAddPoolAsset?: (kind: 'broll_video' | 'broll_image' | 'bgm') => void
  ttsMode?: TtsMode
  ttsNotice?: string
  produceJob?: ProduceJobState; onAutoFillMedia?: () => void; isAutoFillingMedia?: boolean
  onChatEdit?: (instruction: string, mode: 'balanced' | 'fast' | 'deep') => Promise<ChatEditResult | null>; isChatEditing?: boolean
  onStudioChat?: (message: string, history: { role: 'user' | 'director'; text: string }[], mode: 'balanced' | 'fast' | 'deep') => Promise<StudioChatResult | null>
  onProduceFromChat?: (prompt: string, mode: 'balanced' | 'fast' | 'deep', opts?: { durationSec?: number; templateId?: string }) => void; onCloneReferenceUrl?: (url: string) => void; initialChatPrompt?: InitialChatPrompt | null
  onUploadChannelMedia?: (filePath: string) => Promise<{ storedPath: string; durationSec?: number; hasOriginalAudio?: boolean } | null>
}

export const DEFAULT_SUB_STYLE: SubtitleStyleConfig = {
  font: 'impact',
  size: 'lg',
  color: '#FFE600',
  yPct: 80,
  bgMode: 'box',
  wordsPerCue: 1,
  activeColor: '#FFE600',
  uppercase: true,
  outlinePx: 6,
  bgAlpha: 80,
  maskSourceCaption: false,
  maskMode: 'delogo',
  maskXPct: 10,
  maskWPct: 80,
}

export const WORD_CUE_MODES: readonly [0 | 1 | 2, string][] = [
  [1, '1 Kelime'],
  [2, '2-3 Kelime'],
  [0, 'Tam Cümle'],
]

export function groupCueWordsForPreview(
  text: string,
  time: number,
  cue: StudioSharedCue | undefined,
  wordsPerCue: number
): { words: string[]; activeWordIdx: number } {
  const wList = cue?.words?.length ? cue.words : undefined
  const all = wList ? wList.map((x) => x.w) : text.trim().split(/\s+/).filter(Boolean)
  if (!all.length) return { words: [], activeWordIdx: 0 }
  let globalIdx = 0
  if (wList) {
    const exact = wList.findIndex((x) => time >= x.s && time < x.e)
    if (exact >= 0) {
      globalIdx = exact
    } else if (time >= wList[0].s) {
      for (let i = 0; i < wList.length; i++) if (time >= wList[i].s) globalIdx = i
    }
  } else {
    const s = cue?.start_sec ?? 0
    const e = Math.max(s + 0.5, cue?.end_sec ?? s + 3)
    const prog = Math.min(0.999, Math.max(0, (time - s) / (e - s)))
    globalIdx = Math.min(all.length - 1, Math.floor(prog * all.length))
  }
  if (wordsPerCue === 1) return { words: [all[globalIdx]], activeWordIdx: 0 }
  if (wordsPerCue >= 2) {
    const grpIdx = Math.floor(globalIdx / wordsPerCue)
    const start = grpIdx * wordsPerCue
    return { words: all.slice(start, start + wordsPerCue), activeWordIdx: globalIdx - start }
  }
  return { words: all, activeWordIdx: globalIdx }
}

export const SUB_FONT_CLS: Record<SubtitleStyleConfig['font'], string> = {
  impact: 'font-black tracking-tight',
  sans: 'font-sans font-bold',
  serif: 'font-serif italic font-semibold',
  mono: 'font-mono font-bold tracking-wide',
  pop: 'font-extrabold tracking-tight',
}

export const SUB_SIZE_CLS: Record<SubtitleStyleConfig['size'], string> = {
  sm: 'text-xs',
  md: 'text-sm',
  lg: 'text-base',
  xl: 'text-lg',
}

export const SUB_FONTS = [
  ['impact', 'Hormozi Impact'],
  ['sans', 'Modern Minimal'],
  ['serif', 'Sinematik Belgesel'],
  ['mono', 'Cyber Teknoloji'],
  ['pop', 'Dinamik Vurgu'],
] as const

export const SUB_SIZES = [
  ['sm', 'Küçük'],
  ['md', 'Orta'],
  ['lg', 'Büyük'],
  ['xl', 'Hormozi XL'],
] as const

export const SUB_COLORS = ['#FFE600', '#FFFFFF', '#00F0FF', '#FF0055', '#00FF66']

export const TRANSITIONS = [
  ['cut', 'Keskin Kesme (Cut)', 'CUT'],
  ['crossfade', 'Yumuşak Geçiş (Fade)', 'FADE'],
  ['fade_black', 'Siyaha Geçiş (Fade Black)', 'FBLK'],
  ['whip', 'Hızlı Kaydırma (Whip)', 'WHIP'],
  ['whip_left', 'Sola Kaydırma (Whip Left)', 'WHPL'],
  ['whip_right', 'Sağa Kaydırma (Whip Right)', 'WHPR'],
  ['zoom', 'Dinamik Yaklaşma (Zoom)', 'ZOOM'],
  ['pop', 'Pop Vurgusu', 'POP'],
  ['slide_up', 'Yukarı Kayma (Slide Up)', 'SLUP'],
  ['loop_seam', 'Döngü Dikişi (Loop Seam)', 'LOOP'],
] as const

export const MOTIONS = [
  ['none', 'Sabit'],
  ['zoom_in', 'Yaklaşma (Zoom-In)'],
  ['zoom_out', 'Uzaklaşma (Zoom-Out)'],
  ['pulse', 'Ritim Vurgusu (Pulse)'],
  ['push_in', 'Yavaş İtme (Push-In)'],
  ['pull_out', 'Geri Çekilme (Pull-Out)'],
  ['slow_zoom', 'Ağır Zoom'],
  ['slide_left', 'Sola Kayma'],
  ['slide_right', 'Sağa Kayma'],
  ['hud_scan', 'HUD Tarama'],
  ['hud_glow', 'HUD Parlama'],
  ['parallax', 'Parallax'],
] as const

export const LAYOUTS = [
  ['fullscreen', 'Tam Ekran (9:16)', 'FULL'],
  ['split_vertical', 'Zıtlık Split (50/50)', 'SPLIT'],
  ['center_overlay', 'Quiz / Sayaç (Cam Kart)', 'OVERLAY'],
] as const

export const layoutOf = (s?: TemplateSlotItem): SlotLayout =>
  s?.layout === 'split_vertical' || s?.layout === 'center_overlay' ? s.layout : 'fullscreen'

export const resolveTemplateMode = (_t?: Pick<ChannelShortsTemplate, 'mode' | 'filePath'>): TemplateMode => 'broll'

export const isSlotFilled = (s: TemplateSlotItem): boolean =>
  Boolean(s.media_path) && (layoutOf(s) !== 'split_vertical' || Boolean(s.media_path_b))

export const TR_SHORT: Record<string, string> = Object.fromEntries(TRANSITIONS.map(([v, , short]) => [v, short]))

export const MOT_CLS: Record<string, string> = {
  zoom_in: 'st-mot-zoom-in',
  zoom_out: 'st-mot-zoom-out',
  pulse: 'st-mot-pulse',
  push_in: 'st-mot-push-in',
  pull_out: 'st-mot-pull-out',
  slow_zoom: 'st-mot-slow-zoom',
  slide_left: 'st-mot-slide-left',
  slide_right: 'st-mot-slide-right',
  hud_scan: 'st-mot-hud-scan',
  hud_glow: 'st-mot-hud-glow',
  parallax: 'st-mot-parallax',
}

export const TRANS_FX_CLS: Record<string, string> = {
  whip: 'st-tr-whip',
  whip_left: 'st-tr-whip-left',
  whip_right: 'st-tr-whip-right',
  zoom: 'st-tr-zoom',
  pop: 'st-tr-pop',
  slide_up: 'st-tr-slide-up',
  crossfade: 'st-tr-crossfade',
  fade_black: 'st-tr-fade-black',
  loop_seam: 'st-tr-loop-seam',
  cut: '',
}

export const DEFAULT_MIX: AudioMix = {
  template: 80,
  voice: 100,
  speed: 1,
  bgm: 35,
  duck_level: 0.2,
  suppress_vocals: false,
  bgm_offset_sec: 0,
  bgm_fade_in: 0.4,
  bgm_fade_out: 0.8,
}
export const LBL = 'st-lbl'
export const BORDER = 'st-bdr'
export const TXT_MAIN = 'st-txt'
export const ACT = 'st-chip-on'
export const ACT_CYAN = 'st-act'
export const CARD = 'st-card'
export const BOX = 'st-box'
export const INP = 'st-inp'
export const BTN_SEC = 'st-btn-sec'
export const CIRC_BTN = 'st-circ'
export const BTN_PRI = 'st-btn-pri'
export const T_BLOCK = 'st-tblock'
export const SUB_BTN = (sel: boolean) => (sel ? 'st-chip st-chip-on' : 'st-chip')
export const fmt = (s: number) => `${~~(s / 60)}:${String(~~(s % 60)).padStart(2, '0')}`
export const baseName = (p: string) => p.split(/[\\/]/).pop() || p

export function useTtsPreview(voiceId: string, voiceSettings?: ElevenLabsVoiceSettings) {
  const audRef = useRef<HTMLAudioElement | null>(null)
  const [busy, setBusy] = useState(false)
  const [playing, setPlaying] = useState(false)
  const [warn, setWarn] = useState('')
  useEffect(() => () => { audRef.current?.pause(); audRef.current = null }, [])
  const togglePreview = async () => {
    if (playing) { audRef.current?.pause(); setPlaying(false); return }
    if (busy) return
    setBusy(true)
    setWarn('')
    try {
      const body = voiceSettings ? { voice_id: voiceId, voice_settings: voiceSettings } : { voice_id: voiceId }
      const res = await getIpcClient().proxyRequest('POST', '/api/v1/channels/tts-preview', body)
      if (!res || res.status >= 400) { setWarn('Ses önizleme başarısız.'); return }
      const b = (res.body ?? {}) as { audio_path?: string; tts_mode?: TtsMode; tts_notice?: string }
      if (b.tts_mode === 'fallback') setWarn(b.tts_notice || 'Neural TTS yok; geçici sessiz WAV önizleniyor.')
      if (!b.audio_path) { setWarn('Önizleme ses yolu boş döndü.'); return }
      audRef.current?.pause()
      const aud = new Audio(toSafeAssetUrl(b.audio_path))
      aud.onended = () => setPlaying(false)
      audRef.current = aud
      setPlaying(true)
      await aud.play().catch(() => { setPlaying(false); setWarn('Tarayıcı ses önizlemeyi çalamadı.') })
    } catch { setWarn('Önizleme servisine bağlanılamadı.') } finally { setBusy(false) }
  }
  return { previewBusy: busy, previewPlaying: playing, previewWarn: warn, togglePreview }
}

export const fmtSrt = (s: number) => {
  const m = String(~~((s % 3600) / 60)).padStart(2, '0')
  const sec = String(~~(s % 60)).padStart(2, '0')
  const ms = String(Math.min(999, Math.round((s % 1) * 1000))).padStart(3, '0')
  return `00:${m}:${sec},${ms}`
}

export const dl = (text: string, filename: string) => {
  const u = URL.createObjectURL(new Blob([text], { type: 'text/plain;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = u
  a.download = filename
  a.click()
  URL.revokeObjectURL(u)
}

export const MiniGrid: FC<{ cols: 2 | 3; data: readonly (readonly [string, string])[] }> = ({ cols, data }) => (
  <div className={`grid ${cols === 3 ? 'grid-cols-3' : 'grid-cols-2'} gap-1.5 pt-1 text-center text-[10px] font-mono`}>
    {data.map(([k, v]) => (
      <div key={k} className={BOX}>
        <span className="text-[#64748B] block text-[8px]">{k}</span>
        <span className="font-bold st-txt">{v}</span>
      </div>
    ))}
  </div>
)

export const SlotPreview: FC<{
  type: 'image' | 'video'
  path: string
  label: string
  fitMode?: 'cover' | 'contain'
  cropX?: number
  cropY?: number
  scale?: number
  clipSpeed?: number
  clipVolume?: number
  isPlaying?: boolean
  seekVersion?: number
  initialRelSec?: number
  slotStartSec?: number
  mediaOffsetSec?: number
  speed?: number
  referenceFrame?: string
}> = ({
  type, path, label, fitMode = 'cover', cropX = 50, cropY = 50, scale = 100,
  clipSpeed = 1, clipVolume = 100, isPlaying = false, seekVersion = 0, initialRelSec = 0,
  slotStartSec = 0, mediaOffsetSec = 0, speed = 1, referenceFrame,
}) => {
  const u = toSafeAssetUrl(path)
  const isVid = type === 'video'
  const vRef = useRef<HTMLVideoElement>(null)
  const relRef = useRef(initialRelSec)
  const lastSeekVerRef = useRef(seekVersion)
  const lastUrlRef = useRef(u)
  relRef.current = initialRelSec

  const seekToTarget = (v: HTMLVideoElement, relSec: number, force: boolean) => {
    const relTime = Math.max(0, relSec) * clipSpeed + mediaOffsetSec
    const target = Number.isFinite(v.duration) && v.duration > 0 ? relTime % v.duration : relTime
    if (force || v.readyState < 1 || !Number.isFinite(v.currentTime) || Math.abs(v.currentTime - target) > 0.18) {
      try { v.currentTime = target } catch { /* ignore unready seek */ }
    }
  }

  useEffect(() => {
    const v = vRef.current
    if (!isVid || !v) return
    const manual = seekVersion !== lastSeekVerRef.current
    const urlChanged = u !== lastUrlRef.current
    lastSeekVerRef.current = seekVersion
    lastUrlRef.current = u
    seekToTarget(v, relRef.current, manual || urlChanged || !isPlaying)
  }, [isVid, u, slotStartSec, mediaOffsetSec, seekVersion])

  useEffect(() => {
    const v = vRef.current
    if (!isVid || !v || isPlaying) return
    seekToTarget(v, initialRelSec, true)
  }, [isVid, isPlaying, initialRelSec, clipSpeed, mediaOffsetSec])

  useEffect(() => {
    const v = vRef.current
    if (!isVid || !v) return
    v.playbackRate = Math.max(0.25, Math.min(4, speed * clipSpeed))
    v.volume = Math.max(0, Math.min(1, clipVolume / 100))
    v.muted = !isPlaying || clipVolume <= 0
    if (isPlaying) {
      if (v.paused) void v.play().catch(() => {})
    } else {
      v.pause()
    }
  }, [isVid, isPlaying, u, speed, clipSpeed, clipVolume])

  const mediaStyle = {
    ...(fitMode === 'cover' ? { objectPosition: `${cropX}% ${cropY}%` } : {}),
    ...(scale > 100 ? { transform: `scale(${scale / 100})` } : {}),
  }
  const el = (cls: string) =>
    isVid ? (
      <video
        ref={vRef}
        src={u || undefined}
        className={cls}
        style={mediaStyle}
        muted={!isPlaying || clipVolume <= 0}
        loop
        playsInline
        preload="metadata"
        onLoadedMetadata={(e) => {
          seekToTarget(e.currentTarget, relRef.current, false)
          if (isPlaying && e.currentTarget.paused) void e.currentTarget.play().catch(() => {})
        }}
      />
    ) : (
      <img src={u || undefined} alt={label} className={cls} style={mediaStyle} />
    )
  if (fitMode === 'contain') {
    const bgImgUrl = !isVid ? u : (referenceFrame ? toSafeAssetUrl(referenceFrame) : '')
    return (
      <div className="relative w-full h-full overflow-hidden bg-[#07090E] flex items-center justify-center">
        {bgImgUrl && <img src={bgImgUrl} alt="" aria-hidden="true" className="absolute inset-0 w-full h-full object-cover blur-2xl opacity-40 scale-125" />}
        {el('relative z-10 max-w-full max-h-full object-contain')}
      </div>
    )
  }
  return el('block w-full h-full object-cover')
}

export const CopyBtn: FC<{ id: string; text: string; copied: boolean; onCopy: (id: string, text: string) => void }> = ({ id, text, copied, onCopy }) => (
  <button type="button" onClick={(e) => { e.stopPropagation(); onCopy(id, text) }} className="cursor-pointer flex items-center gap-1 text-[10px] font-semibold text-[#64748B] hover:text-[#0A192F]" title="Kopyala">
    <AppIcon name={copied ? 'check' : 'copy'} className="w-2.5 h-2.5 text-[#0A192F]" />
    <span>{copied ? 'Kopyalandı' : 'Kopyala'}</span>
  </button>
)

export { ResultPlayer } from './StudioResultPlayer'
