import { useEffect, useRef, useState, type FC, type PointerEvent as ReactPointerEvent, type MouseEvent as ReactMouseEvent, type SyntheticEvent } from 'react'
import { toSafeAssetUrl } from '../../lib/securityGuard'
import type { ChannelShortsTemplate, TemplateSlotItem, SubtitleStyleConfig, SlotLayout, MediaZone, TemplateMode } from './ChannelsScreen'
import { AppIcon } from '../ui/AppIcon'

type AudioMix = NonNullable<ChannelShortsTemplate['audioMix']>

export interface CompatibleViralIdea {
  id: string
  title: string
  hook: string
  viralScore: number
  viewsText: string
}

interface ShortsProductionStudioProps {
  template: ChannelShortsTemplate
  channelName?: string
  channelDescription?: string
  voices: { voice_id: string; name: string }[]
  topic: string
  compatibleIdeas?: CompatibleViralIdea[]
  availableTemplates?: ChannelShortsTemplate[]
  onBindTemplate?: (tplId: string) => void
  onAskAi?: (prompt: string) => Promise<string>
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
  aiMode?: 'llm' | 'fallback' | 'llm_failed'
  aiNotice?: string
  onSynthesizeVoice?: () => void
  onRender: () => void
  renderProfile?: 'DRAFT' | 'FINAL'
  onRenderProfileChange?: (profile: 'DRAFT' | 'FINAL') => void
  renderProgress?: number | null
  renderStep?: string
  onCancelRender?: () => void
}

const DEFAULT_SUB_STYLE: SubtitleStyleConfig = { font: 'impact', size: 'lg', color: '#FFE600', yPct: 80, bgMode: 'box' }

const SUB_FONT_CLS: Record<SubtitleStyleConfig['font'], string> = {
  impact: 'font-black uppercase tracking-tight',
  sans: 'font-sans font-bold',
  serif: 'font-serif italic font-semibold',
  mono: 'font-mono font-bold tracking-wide',
  pop: 'font-extrabold tracking-tight',
}

const SUB_SIZE_CLS: Record<SubtitleStyleConfig['size'], string> = {
  sm: 'text-xs',
  md: 'text-sm',
  lg: 'text-base',
  xl: 'text-lg',
}

const SUB_FONTS = [
  ['impact', 'Hormozi Impact'],
  ['sans', 'Modern Minimal'],
  ['serif', 'Sinematik Belgesel'],
  ['mono', 'Cyber Teknoloji'],
  ['pop', 'Dinamik Vurgu'],
] as const

const SUB_SIZES = [
  ['sm', 'Küçük'],
  ['md', 'Orta'],
  ['lg', 'Büyük'],
  ['xl', 'Hormozi XL'],
] as const

const SUB_COLORS = ['#FFE600', '#FFFFFF', '#00F0FF', '#FF0055', '#00FF66']

const TRANSITIONS = [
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

const MOTIONS = [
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

const LAYOUTS = [
  ['fullscreen', 'Tam Ekran (9:16)', 'FULL'],
  ['split_vertical', 'Zıtlık Split (50/50)', 'SPLIT'],
  ['center_overlay', 'Quiz / Sayaç (Cam Kart)', 'OVERLAY'],
] as const

const layoutOf = (s?: TemplateSlotItem): SlotLayout =>
  s?.layout === 'split_vertical' || s?.layout === 'center_overlay' ? s.layout : 'fullscreen'

export const resolveTemplateMode = (t: Pick<ChannelShortsTemplate, 'mode' | 'filePath'>): TemplateMode =>
  t.mode ?? (t.filePath ? 'blueprint' : 'broll')

export const isSlotFilled = (s: TemplateSlotItem): boolean =>
  Boolean(s.media_path) && (layoutOf(s) !== 'split_vertical' || Boolean(s.media_path_b))

const TR_SHORT: Record<string, string> = Object.fromEntries(TRANSITIONS.map(([v, , short]) => [v, short]))

const MOT_CLS: Record<string, string> = {
  zoom_in: 'scale-110 transition-transform duration-1000 ease-out',
  zoom_out: 'scale-95 transition-transform duration-1000 ease-out',
  pulse: 'scale-105 brightness-110 contrast-110 transition-all duration-700 ease-in-out',
  push_in: 'scale-105 transition-transform duration-[2500ms] ease-out',
  pull_out: 'scale-95 transition-transform duration-[2500ms] ease-out',
  slow_zoom: 'scale-[1.08] transition-transform duration-[3500ms] ease-linear',
  slide_left: '-translate-x-2 scale-105 transition-transform duration-1000 ease-out',
  slide_right: 'translate-x-2 scale-105 transition-transform duration-1000 ease-out',
  hud_scan: 'contrast-125 saturate-150 hue-rotate-15 transition-all duration-700',
  hud_glow: 'brightness-125 saturate-125 transition-all duration-700',
  parallax: 'scale-[1.04] -translate-y-1 transition-transform duration-[2000ms] ease-out',
}

const TRANS_FX_CLS: Record<string, string> = {
  whip: 'translate-x-3 blur-[1px] brightness-125 transition-all duration-200',
  whip_left: '-translate-x-3 blur-[1px] brightness-125 transition-all duration-200',
  whip_right: 'translate-x-3 blur-[1px] brightness-125 transition-all duration-200',
  zoom: 'scale-125 brightness-110 transition-all duration-200',
  pop: 'scale-110 brightness-125 transition-all duration-150',
  slide_up: '-translate-y-3 transition-transform duration-200',
  crossfade: 'opacity-70 transition-opacity duration-300',
  fade_black: 'opacity-30 brightness-50 transition-all duration-300',
  loop_seam: 'opacity-80 transition-opacity duration-300',
  cut: 'scale-100',
}

const DEFAULT_MIX: AudioMix = { template: 80, voice: 100, speed: 1 }
const LBL = 'text-[10px] font-mono font-semibold uppercase tracking-wider text-zinc-400'
const BORDER = 'border border-zinc-200 dark:border-zinc-800'
const BG_CARD = 'bg-white dark:bg-zinc-900'
const TXT_MAIN = 'text-zinc-900 dark:text-zinc-100'
const ACT = `${BG_CARD} ${TXT_MAIN}`
const ACT_CYAN = 'border-cyan-500 bg-cyan-500/15 text-cyan-600 dark:text-cyan-400 ring-1 ring-cyan-500 font-semibold'
const CARD = `p-3.5 rounded-2xl ${BORDER} ${BG_CARD} shadow-xs`
const BOX = `p-2 rounded-lg ${BORDER} bg-zinc-50 dark:bg-zinc-800/40`
const INP = `w-full px-3 py-1.5 rounded-xl ${BG_CARD} ${BORDER} text-xs ${TXT_MAIN} placeholder-zinc-400 focus:outline-none`
const BTN_SEC = `px-2.5 py-1 rounded-xl text-xs font-medium ${BORDER} text-zinc-700 dark:text-zinc-300 hover:bg-zinc-100 dark:hover:bg-zinc-800 cursor-pointer inline-flex items-center gap-1`
const CIRC_BTN = 'rounded-full flex items-center justify-center cursor-pointer'
const BTN_PRI = `py-1.5 rounded-xl text-xs font-semibold bg-zinc-900 text-white dark:${ACT} disabled:opacity-50 cursor-pointer`
const T_BLOCK = 'absolute inset-y-0.5 rounded px-1.5 flex items-center text-[9px] truncate border'
const SUB_BTN = (sel: boolean) => (sel ? `${ACT} border-cyan-500 font-bold ring-1 ring-cyan-500` : `${BORDER} text-zinc-500`)
const fmt = (s: number) => `${~~(s / 60)}:${String(~~(s % 60)).padStart(2, '0')}`
const baseName = (p: string) => p.split(/[\\/]/).pop() || p

const MiniGrid: FC<{ cols: 2 | 3; data: readonly (readonly [string, string])[] }> = ({ cols, data }) => (
  <div className={`grid ${cols === 3 ? 'grid-cols-3' : 'grid-cols-2'} gap-1.5 pt-1 text-center text-[10px] font-mono`}>
    {data.map(([k, v]) => (
      <div key={k} className={BOX}>
        <span className="text-zinc-400 block text-[8px]">{k}</span>
        <span className="font-bold">{v}</span>
      </div>
    ))}
  </div>
)

const SlotPreview: FC<{
  type: 'image' | 'video'
  path: string
  label: string
  fitMode?: 'cover' | 'contain'
}> = ({ type, path, label, fitMode = 'cover' }) => {
  const u = toSafeAssetUrl(path)
  const isVid = type === 'video'
  const el = (cls: string) => (isVid ? <video src={u || undefined} className={cls} autoPlay muted loop playsInline /> : <img src={u || undefined} alt={label} className={cls} />)
  if (fitMode === 'contain') {
    return (
      <div className="relative w-full h-full overflow-hidden bg-black flex items-center justify-center">
        {el('absolute inset-0 w-full h-full object-cover blur-2xl opacity-40 scale-125')}
        {el('relative z-10 max-w-full max-h-full object-contain')}
      </div>
    )
  }
  return el('w-full h-full object-cover')
}

const CopyBtn: FC<{ id: string; text: string; copied: boolean; onCopy: (id: string, text: string) => void }> = ({ id, text, copied, onCopy }) => (
  <button type="button" onClick={(e) => { e.stopPropagation(); onCopy(id, text) }} className="cursor-pointer flex items-center gap-1 text-[9px] font-semibold text-zinc-500 hover:text-cyan-400" title="Kopyala">
    <AppIcon name={copied ? 'check' : 'copy'} className="w-2.5 h-2.5 text-cyan-400" />
    <span>{copied ? 'Kopyalandı' : 'Kopyala'}</span>
  </button>
)

const dl = (text: string, filename: string) => {
  const u = URL.createObjectURL(new Blob([text], { type: 'text/plain;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = u
  a.download = filename
  a.click()
  URL.revokeObjectURL(u)
}

const SlotMediaPicker: FC<{
  title: string
  type: 'image' | 'video'
  path?: string
  label: string
  fitMode?: 'cover' | 'contain'
  onFit?: () => void
  onPick: () => void
  onClear: () => void
}> = ({ title, type, path, label, fitMode, onFit, onPick, onClear }) => (
  <div className="space-y-1.5">
    <span className={LBL}>{title}</span>
    {path ? (
      <div className={`flex items-center justify-between gap-2 p-2 rounded-xl bg-zinc-100 dark:bg-zinc-800/60 border ${BORDER}`}>
        <div className="flex items-center gap-2 min-w-0">
          <div className={`w-8 h-8 rounded-lg overflow-hidden shrink-0 border ${BORDER}`}>
            <SlotPreview type={type} path={path} label={label} />
          </div>
          <span className="text-xs font-mono text-zinc-600 dark:text-zinc-300 truncate max-w-[140px]">{baseName(path)}</span>
        </div>
        <div className="flex items-center gap-1 shrink-0">
          {onFit && (
            <button type="button" onClick={onFit} className={`${BTN_SEC} px-2 py-1 text-[10px]`}>
              {fitMode === 'contain' ? 'Sığdır' : 'Dolgu'}
            </button>
          )}
          <button type="button" onClick={onPick} className={`${BTN_SEC} px-2 py-1 text-[10px]`}>Değiştir</button>
          <button type="button" onClick={onClear} className="w-6 h-6 rounded-lg text-zinc-400 hover:text-red-500 flex items-center justify-center cursor-pointer" title="Kaldır">
            <AppIcon name="close" className="w-3 h-3" />
          </button>
        </div>
      </div>
    ) : (
      <button
        type="button"
        onClick={onPick}
        className="w-full py-2.5 rounded-xl border border-dashed border-cyan-500/50 bg-cyan-500/10 hover:bg-cyan-500/20 text-cyan-600 dark:text-cyan-400 font-medium text-xs cursor-pointer flex items-center justify-center gap-1.5"
      >
        <AppIcon name="plus" className="w-3.5 h-3.5" />
        <span>Görsel / Video Yükle</span>
      </button>
    )}
  </div>
)

const ZONE_BADGE = 'absolute top-1 left-1 z-20 px-2 py-0.5 rounded bg-black/80 text-[9px] font-mono font-bold text-white border border-white/20'

const LayoutStage: FC<{ slot: TemplateSlotItem; cueText: string }> = ({ slot, cueText }) => {
  const layout = layoutOf(slot)
  const media = slot.media_path ? (
    <SlotPreview type={slot.media_type} path={slot.media_path} label={slot.label} fitMode={slot.fitMode || 'cover'} />
  ) : null

  if (layout === 'split_vertical') {
    return (
      <div className="absolute inset-0 overflow-hidden pointer-events-none z-10 grid grid-rows-2">
        <div className="relative overflow-hidden bg-zinc-900 border-b-2 border-cyan-500/80">
          {media}
          <div className={ZONE_BADGE}>ÜST: ESKİ YÖNTEM / ZITLIK A</div>
        </div>
        <div className="relative overflow-hidden bg-zinc-900 flex items-center justify-center">
          {slot.media_path_b ? (
            <SlotPreview type={slot.media_type_b ?? 'image'} path={slot.media_path_b} label={slot.label} fitMode={slot.fitMode || 'cover'} />
          ) : (
            <span className="text-[10px] font-mono text-zinc-500">ZITLIK B ALANI</span>
          )}
          <div className={ZONE_BADGE}>ALT: YENİ ÇÖZÜM / ZITLIK B</div>
        </div>
      </div>
    )
  }
  if (layout === 'center_overlay') {
    return (
      <div className="absolute inset-0 overflow-hidden pointer-events-none z-10">
        {media}
        <div className="absolute inset-0 backdrop-blur-sm bg-black/60 flex items-center justify-center">
          <div className="rounded-2xl border border-white/20 bg-black/80 shadow-2xl backdrop-blur-md p-4 w-[85%] mx-auto space-y-1">
            <h4 className="text-xs font-bold text-white">{slot.label}</h4>
            <p className="text-[10px] text-cyan-100 leading-snug">{cueText}</p>
          </div>
        </div>
      </div>
    )
  }
  return media ? <div className="absolute inset-0 overflow-hidden pointer-events-none z-10">{media}</div> : null
}

const ResultPlayer: FC<{ path: string; title: string; onClose: () => void }> = ({ path, title, onClose }) => {
  const [failed, setFailed] = useState(false)
  const url = toSafeAssetUrl(path)

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div role="dialog" aria-modal="true" aria-label="Render sonucu" data-testid="result-player" className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4">
      <div className={`${CARD} flex max-h-full flex-col items-center gap-3`}>
        <div className="flex w-full items-center justify-between gap-6">
          <h2 className="truncate text-xs font-semibold">{title}</h2>
          <button type="button" onClick={onClose} className={BTN_SEC}>Kapat</button>
        </div>
        {failed ? (
          <p className="max-w-xs py-10 text-center text-xs text-zinc-500">Video yüklenemedi. Dosya taşınmış veya silinmiş olabilir; yeniden dışa aktarın.</p>
        ) : (
          <video src={url || undefined} controls autoPlay playsInline onError={() => setFailed(true)} className="aspect-[9/16] max-h-[75vh] rounded-2xl bg-black" />
        )}
        <a href={url} download={`${title || 'shorts'}.mp4`} className={`${BTN_PRI} inline-flex items-center justify-center px-4`}>MP4 İndir</a>
      </div>
    </div>
  )
}

export const ShortsProductionStudio: FC<ShortsProductionStudioProps> = ({
  template,
  channelName,
  voices,
  topic,
  compatibleIdeas,
  availableTemplates,
  onBindTemplate,
  onAskAi,
  isScanningIdeas,
  onScanIdeas,
  isAnalyzing,
  isSynthesizingVoice,
  isRendering,
  onTopicChange,
  onBack,
  onUpdate,
  onPickSlotMedia,
  onClearSlotMedia,
  onAnalyze,
  onRegenerateSlot,
  isRegeneratingSlot,
  aiMode,
  aiNotice,
  onSynthesizeVoice,
  onRender,
  renderProfile = 'FINAL',
  onRenderProfileChange,
  renderProgress,
  renderStep,
  onCancelRender,
}) => {
  const videoRef = useRef<HTMLVideoElement>(null)
  const voiceRef = useRef<HTMLAudioElement>(null)
  const timelineRef = useRef<HTMLDivElement>(null)
  const [time, setTime] = useState(0)
  const [isPlaying, setIsPlaying] = useState(false)
  const [isLeftPanelOpen, setIsLeftPanelOpen] = useState(true)
  const [panelWidth, setPanelWidth] = useState(440)
  const [activeLeftTab, setActiveLeftTab] = useState<'script' | 'scenes' | 'style' | 'stats'>('script')
  const [selectedSceneIdx, setSelectedSceneIdx] = useState(0)
  const [isMixerOpen, setIsMixerOpen] = useState(false)
  const [slotCountChoice, setSlotCountChoice] = useState<number>(0)
  const [copiedSlotId, setCopiedSlotId] = useState<string | null>(null)
  const mode = resolveTemplateMode(template)
  const baseVideoPath = mode === 'blueprint' ? template.filePath : ''
  const [isResultOpen, setIsResultOpen] = useState(false)
  const lastRenderedAtRef = useRef(template.renderedAt)
  useEffect(() => {
    if (template.renderedAt && template.renderedAt !== lastRenderedAtRef.current) setIsResultOpen(true)
    lastRenderedAtRef.current = template.renderedAt
  }, [template.renderedAt])
  const [videoLoadError, setVideoLoadError] = useState(!baseVideoPath)
  const [aiPrompt, setAiPrompt] = useState('')
  const [aiReply, setAiReply] = useState('')
  const [isAskingAi, setIsAskingAi] = useState(false)
  const [slotInstruction, setSlotInstruction] = useState('')
  const isResizingRef = useRef(false)

  const subStyle = template.subtitleStyle ?? DEFAULT_SUB_STYLE
  const updateSubStyle = (patch: Partial<SubtitleStyleConfig>) => onUpdate({ subtitleStyle: { ...subStyle, ...patch } })

  useEffect(() => {
    setVideoLoadError(!baseVideoPath)
  }, [baseVideoPath])

  const handleAskAi = async () => {
    if (!aiPrompt.trim() || !onAskAi || isAskingAi) return
    setIsAskingAi(true)
    try {
      setAiReply(await onAskAi(aiPrompt.trim()))
    } catch {
      setAiReply('Kurgu danışmanına erişilemedi.')
    } finally {
      setIsAskingAi(false)
    }
  }

  const duration = template.durationSec ?? 15
  const slots = template.slots ?? []
  const mix: AudioMix = { ...DEFAULT_MIX, ...template.audioMix }
  const activeIdx = slots.findIndex((s) => time >= s.start_sec && time < s.end_sec)
  const activeSlot = activeIdx >= 0 ? slots[activeIdx] : undefined
  const curSlot = slots[selectedSceneIdx] || slots[0]

  useEffect(() => {
    if (isPlaying && activeIdx >= 0) setSelectedSceneIdx(activeIdx)
  }, [isPlaying, activeIdx])

  const cues =
    template.subtitleCues && template.subtitleCues.length > 0
      ? template.subtitleCues
      : [
          { index: 1, start_sec: 0, end_sec: Math.min(4, duration), text: template.narrationScript?.slice(0, 50) || 'Kanca' },
          { index: 2, start_sec: Math.min(4, duration), end_sec: Math.min(11, duration), text: template.narrationScript?.slice(50, 120) || 'Gelişme' },
          { index: 3, start_sec: Math.min(11, duration), end_sec: duration, text: template.narrationScript?.slice(120) || 'Sonuç & CTA' },
        ]

  const activeCue = cues.find((c) => time >= c.start_sec && time < c.end_sec)
  const activeSubtitle = activeCue?.text || ''

  const words = (template.narrationScript || '').trim().split(/\s+/).filter(Boolean)
  const wordCount = words.length
  const speechRate = duration > 0 ? Number((wordCount / duration).toFixed(2)) : 0
  const isSpeechFast = speechRate > 2.5
  const speechRateLabel = wordCount === 0 ? 'Metin Yok' : isSpeechFast ? 'Hızlı' : 'İdeal'

  const filledSlotsCount = slots.filter(isSlotFilled).length
  const mediaReadyPercent = slots.length > 0 ? Math.round((filledSlotsCount / slots.length) * 100) : 0
  const isAudioReady = Boolean(template.audioPath)
  const hasOrigAudio = template.hasOriginalAudio ?? true
  const autoDuck = template.autoDucking ?? true

  const handleVideoLoadedData = (e: SyntheticEvent<HTMLVideoElement>) => {
    setVideoLoadError(false)
    const v = e.currentTarget
    if (v.currentTime === 0) v.currentTime = 0.05
    if (Number.isFinite(v.duration) && v.duration > 1 && (template.durationSec === undefined || template.durationSec === 15)) {
      onUpdate({ durationSec: Math.round(v.duration) })
    }
  }

  useEffect(() => {
    if (!isPlaying) return
    const v = videoRef.current
    if (v && !v.paused && !videoLoadError) return

    const timer = setInterval(() => {
      setTime((prev) => {
        const next = prev + 0.1 * mix.speed
        if (next >= duration) {
          if (voiceRef.current) voiceRef.current.currentTime = 0
          return 0
        }
        return next
      })
    }, 100)

    return () => clearInterval(timer)
  }, [isPlaying, videoLoadError, duration, mix.speed])

  useEffect(() => {
    for (const el of [videoRef.current, voiceRef.current]) {
      if (!el) continue
      el.playbackRate = mix.speed
    }
    if (videoRef.current) {
      const slotKeepsAudio = activeSlot?.keepTemplateAudio ?? true
      const hasVoice = Boolean(template.audioPath && isPlaying)
      const duckingFactor = autoDuck && hasVoice ? 0.2 : 1
      const originalAudioEnabled = hasOrigAudio && slotKeepsAudio
      videoRef.current.volume = originalAudioEnabled ? (mix.template / 100) * duckingFactor : 0
    }
    if (voiceRef.current) {
      voiceRef.current.volume = mix.voice / 100
    }
  }, [mix.template, mix.voice, mix.speed, template.audioPath, autoDuck, hasOrigAudio, activeSlot?.keepTemplateAudio, isPlaying])

  const applyTransitionAndEffectToAll = () => {
    onUpdate({
      slots: slots.map((s) => ({
        ...s,
        transition: curSlot?.transition,
        motionEffect: curSlot?.motionEffect,
        keepTemplateAudio: curSlot?.keepTemplateAudio,
      })),
    })
  }

  const isTransitionMoment = Boolean(activeSlot && time - activeSlot.start_sec >= 0 && time - activeSlot.start_sec < 0.35)
  const transitionBurstClass = isTransitionMoment ? TRANS_FX_CLS[activeSlot?.transition || 'crossfade'] || '' : ''
  const motionClass = (activeSlot?.motionEffect && MOT_CLS[activeSlot.motionEffect]) || 'scale-100'
  const subFontClass = SUB_FONT_CLS[subStyle.font] || SUB_FONT_CLS.impact
  const subSizeClass = SUB_SIZE_CLS[subStyle.size] || SUB_SIZE_CLS.lg

  const setMix = (patch: Partial<AudioMix>) => onUpdate({ audioMix: { ...mix, ...patch } })

  const seek = (t: number) => {
    const next = Math.min(Math.max(0, t), duration)
    if (videoRef.current && !videoLoadError) videoRef.current.currentTime = next
    if (voiceRef.current) voiceRef.current.currentTime = next
    setTime(next)
  }

  const togglePlay = () => {
    const v = videoRef.current
    if (!v || videoLoadError) {
      const next = !isPlaying
      setIsPlaying(next)
      if (next) void voiceRef.current?.play().catch(() => {})
      else voiceRef.current?.pause()
      return
    }
    if (v.paused) {
      void v.play().then(() => setIsPlaying(true)).catch(() => setIsPlaying(true))
      void voiceRef.current?.play().catch(() => {})
    } else {
      v.pause()
      voiceRef.current?.pause()
      setIsPlaying(false)
    }
  }

  const onPointerSeek = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (!timelineRef.current) return
    if (e.type === 'pointermove' && e.buttons !== 1) return
    const r = timelineRef.current.getBoundingClientRect()
    const trackLeft = r.left + 80
    const trackWidth = Math.max(1, r.width - 80)
    const relX = Math.max(0, Math.min(e.clientX - trackLeft, trackWidth))
    seek((relX / trackWidth) * duration)
  }

  const handleResizeStart = (e: ReactMouseEvent) => {
    e.preventDefault()
    isResizingRef.current = true
    const startX = e.clientX
    const startW = panelWidth
    const onMouseMove = (ev: MouseEvent) => {
      if (!isResizingRef.current) return
      setPanelWidth(Math.max(320, Math.min(680, startW + (ev.clientX - startX))))
    }
    const onMouseUp = () => {
      isResizingRef.current = false
      window.removeEventListener('mousemove', onMouseMove)
      window.removeEventListener('mouseup', onMouseUp)
    }
    window.addEventListener('mousemove', onMouseMove)
    window.addEventListener('mouseup', onMouseUp)
  }

  const handleCopyPrompt = (slotId: string, promptText: string) => {
    void navigator.clipboard.writeText(promptText)
    setCopiedSlotId(slotId)
    setTimeout(() => setCopiedSlotId(null), 1600)
  }

  const updateSlot = (idx: number, patch: Partial<TemplateSlotItem>) => {
    const nextSlots = [...slots]
    nextSlots[idx] = { ...nextSlots[idx], ...patch }
    onUpdate({ slots: nextSlots })
  }

  const handleSlotSubtitleChange = (slotIdx: number, newSubtitle: string) => {
    const nextSlots = slots.map((s, i) => (i === slotIdx ? { ...s, subtitle: newSubtitle } : s))
    const nextCues = nextSlots.map((s, i) => ({ index: i + 1, start_sec: s.start_sec, end_sec: s.end_sec, text: s.subtitle ?? cues[i]?.text ?? '' }))
    onUpdate({
      slots: nextSlots,
      subtitleCues: nextCues,
      narrationScript: nextSlots.map((s, i) => (s.subtitle ?? cues[i]?.text ?? '').trim()).filter(Boolean).join(' '),
    })
  }

  const handleNarrationScriptChange = (newNarration: string) => {
    const sents = newNarration.split(/(?<=[.?!])\s+/).map((s) => s.trim()).filter(Boolean)
    const nextSlots = slots.map((s, i) => ({ ...s, subtitle: sents[i] ?? (i === 0 ? newNarration : '') }))
    const nextCues = nextSlots.map((s, i) => ({ index: i + 1, start_sec: s.start_sec, end_sec: s.end_sec, text: sents[i] ?? (i === 0 ? newNarration : '') }))
    onUpdate({ narrationScript: newNarration, slots: nextSlots, subtitleCues: nextCues })
  }

  const pct = (s: number) => `${(Math.min(s, duration) / duration) * 100}%`
  const slotW = (s: { start_sec: number; end_sec: number }) => ({ left: pct(s.start_sec), width: `calc(${pct(s.end_sec - s.start_sec)} - 2px)` })

  const fmtSrt = (s: number) => {
    const m = String(~~((s % 3600) / 60)).padStart(2, '0')
    const sec = String(~~(s % 60)).padStart(2, '0')
    const ms = String(Math.min(999, Math.round((s % 1) * 1000))).padStart(3, '0')
    return `00:${m}:${sec},${ms}`
  }

  const downloadSrt = () => {
    dl(cues.map((c, i) => `${i + 1}\n${fmtSrt(c.start_sec)} --> ${fmtSrt(c.end_sec)}\n${c.text}\n`).join('\n'), `${template.title || 'shorts'}.srt`)
  }

  const downloadPackage = () => {
    const lines = [
      `PROJE: ${template.title} | ${duration}s`,
      `KİTLE: ${template.targetAudience || 'Shorts'}`,
      `ALTYAZI STİLİ: ${subStyle.font.toUpperCase()} (${subStyle.size}, ${subStyle.color}, Konum: %${subStyle.yPct})`,
      '\n[SESLENDİRME]\n' + (template.narrationScript || '-'),
      '\n[SAHNELER, GEÇİŞLER VE PROMPTLAR]',
      ...slots.map((s, i) => `#${i + 1} ${s.label} (${s.start_sec}-${s.end_sec}s) [Geçiş: ${s.transition || 'crossfade'} | Efekt: ${s.motionEffect || 'zoom_in'}] Altyazı: ${s.subtitle ?? cues[i]?.text ?? '-'} | Prompt: ${s.prompt || '-'}`),
    ].join('\n')
    dl(lines, `${template.title || 'shorts'}_paket.txt`)
  }

  return (
    <div className="fixed inset-0 z-40 flex flex-col bg-white dark:bg-zinc-950 text-zinc-900 dark:text-zinc-100 select-none font-sans antialiased" data-testid="shorts-production-studio">
      <header className={`h-12 shrink-0 flex items-center justify-between gap-4 px-4 border-b ${BORDER} bg-white/95 dark:bg-zinc-950/95`}>
        <div className="flex items-center gap-2">
          <button type="button" onClick={onBack} className={BTN_SEC}>
            <AppIcon name="left" className="w-3 h-3" />
            <span>Geri</span>
          </button>
          {!isLeftPanelOpen && (
            <button type="button" onClick={() => setIsLeftPanelOpen(true)} className={`p-1.5 rounded-xl ${BORDER} text-zinc-500 cursor-pointer`} title="Aç" aria-label="Aç">
              <AppIcon name="right" className="w-3 h-3" />
            </button>
          )}
        </div>
        <h1 className="text-xs font-semibold tracking-tight truncate max-w-xs">{template.title}</h1>
        <div className="flex items-center gap-1.5">
          <button type="button" onClick={downloadSrt} className={BTN_SEC}><span>SRT</span></button>
          <button type="button" onClick={downloadPackage} className={BTN_SEC}><span>Paket TXT</span></button>
          {template.audioPath && (
            <a href={toSafeAssetUrl(template.audioPath)} download={`${template.title || 'shorts'}_ses.wav`} className={`${BTN_SEC} text-emerald-600 dark:text-emerald-400`} title="Ses İndir">
              <span>WAV</span>
            </a>
          )}
          <button type="button" onClick={() => window.dispatchEvent(new CustomEvent('hustler:toggle-ai'))} className={BTN_SEC} title="AI Chat">
            <span className="w-1.5 h-1.5 rounded-full bg-zinc-900 dark:bg-zinc-100 animate-pulse" />
            <span>AI Chat</span>
          </button>
          {template.renderedOutputPath && (
            <button type="button" onClick={() => setIsResultOpen(true)} className={`${BTN_SEC} text-emerald-600 dark:text-emerald-400`} title="Son render sonucunu oynat">
              <span>Sonucu Oynat</span>
            </button>
          )}
          {onRenderProfileChange && (
            <div data-testid="studio-render-profile" className={`inline-flex rounded-lg p-0.5 bg-zinc-100 dark:bg-zinc-900 ${BORDER}`}>
              {([
                ['DRAFT', '540p Taslak'],
                ['FINAL', '1080p HD'],
              ] as const).map(([prof, label]) => (
                <button
                  key={prof}
                  type="button"
                  disabled={isRendering}
                  onClick={() => onRenderProfileChange(prof)}
                  className={`px-2 py-0.5 rounded-md text-[10px] font-semibold cursor-pointer disabled:opacity-50 ${
                    renderProfile === prof
                      ? `${ACT} shadow-2xs`
                      : 'text-zinc-500 hover:text-zinc-800 dark:hover:text-zinc-200'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          )}
          {isRendering && (
            <div
              data-testid="studio-render-progress"
              title={renderStep || 'Render ediliyor'}
              className={`inline-flex items-center gap-1.5 px-2 py-1 rounded-lg bg-zinc-100 dark:bg-zinc-900 ${BORDER}`}
            >
              <span className="text-[10px] font-mono font-semibold text-zinc-700 dark:text-zinc-200">
                %{Math.round(renderProgress ?? 0)}
              </span>
              <span className="w-12 h-1.5 rounded-full bg-zinc-300 dark:bg-zinc-700 overflow-hidden">
                <span
                  className="block h-full bg-zinc-900 dark:bg-zinc-100 transition-all"
                  style={{ width: `${Math.min(100, Math.max(0, Math.round(renderProgress ?? 0)))}%` }}
                />
              </span>
            </div>
          )}
          {isRendering && onCancelRender && (
            <button
              type="button"
              data-testid="studio-cancel-render"
              onClick={onCancelRender}
              className={`${BTN_SEC} text-rose-600 dark:text-rose-400`}
            >
              İptal
            </button>
          )}
          <button type="button" disabled={isRendering} onClick={onRender} className={`${BTN_PRI} px-3`}>
            {isRendering ? '...' : 'Dışa Aktar'}
          </button>
        </div>
      </header>

      <div className="flex-1 min-h-0 flex relative overflow-hidden">
        {isLeftPanelOpen && (
          <aside style={{ width: `${panelWidth}px` }} className={`relative shrink-0 border-r ${BORDER} p-4 space-y-4 bg-zinc-50/70 dark:bg-zinc-900/40 overflow-y-auto select-none scrollbar-thin`}>
            <div onMouseDown={handleResizeStart} className="absolute top-0 right-0 bottom-0 w-2 cursor-col-resize hover:bg-cyan-500/30 transition-colors z-20 flex items-center justify-center">
              <span className="w-0.5 h-6 rounded-full bg-zinc-400" />
            </div>

            <div className="flex items-center gap-1.5">
              <div className={`flex-1 p-1 rounded-xl bg-zinc-200/60 dark:bg-zinc-800/60 ${BORDER} grid grid-cols-4 gap-1`}>
                {([
                  ['script', '1. Senaryo'],
                  ['scenes', '2. Sahne & FX'],
                  ['style', '3. Altyazı & Ses'],
                  ['stats', '4. Ritim & İndir'],
                ] as const).map(([t, lbl]) => (
                  <button
                    key={t}
                    type="button"
                    onClick={() => setActiveLeftTab(t)}
                    className={`py-1.5 px-1 rounded-lg text-[11px] font-medium cursor-pointer text-center truncate ${
                      activeLeftTab === t ? `${ACT} shadow-2xs font-semibold` : 'text-zinc-500 hover:text-zinc-800 dark:hover:text-zinc-200'
                    }`}
                  >
                    {lbl}
                  </button>
                ))}
              </div>
              <button type="button" onClick={() => setIsLeftPanelOpen(false)} className={`w-7 h-7 rounded-lg ${BORDER} flex items-center justify-center text-zinc-500 cursor-pointer shrink-0`} title="Gizle" aria-label="Gizle">
                <AppIcon name="left" className="w-3 h-3" />
              </button>
            </div>

            {aiMode && (
              <div
                className={`p-2 rounded-xl border text-[11px] flex items-center justify-between ${
                  aiMode === 'llm'
                    ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400'
                    : aiMode === 'llm_failed'
                    ? 'border-red-500/30 bg-red-500/10 text-red-600 dark:text-red-400'
                    : 'border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-400'
                }`}
              >
                <div className="flex items-center gap-1.5 min-w-0">
                  <AppIcon name={aiMode === 'llm' ? 'check' : 'bolt'} className="w-3.5 h-3.5 shrink-0" />
                  <span className="truncate">{aiNotice || (aiMode === 'llm' ? 'AI motoru ile üretildi' : 'Yapay zeka bağlı değil, taslak üretildi')}</span>
                </div>
                <span className="text-[9px] font-mono font-bold uppercase shrink-0 px-1 rounded bg-black/10 dark:bg-white/10">
                  {aiMode === 'llm' ? 'AI' : aiMode === 'llm_failed' ? 'HATA' : 'TASLAK'}
                </span>
              </div>
            )}

            {activeLeftTab === 'script' && (
              <div className="space-y-3">
                <div className={`p-2.5 rounded-xl ${BORDER} bg-cyan-500/5 flex items-center justify-between text-[11px] font-mono`}>
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-cyan-600 dark:text-cyan-400">{duration}s</span>
                    <span className="text-zinc-400">•</span>
                    <span>{slots.length} Kesim</span>
                    <span className="text-zinc-400">•</span>
                    <span>{slots.length} Geçiş</span>
                  </div>
                  <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${hasOrigAudio ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400' : 'bg-zinc-200 dark:bg-zinc-800 text-zinc-500'}`}>
                    {hasOrigAudio ? 'Orijinal Ses Aktif' : 'Sessiz Şablon'}
                  </span>
                </div>

                <div className={`${CARD} space-y-2.5`}>
                  <div className="flex items-center justify-between">
                    <span className={LBL}>Viral Konu & Fikir</span>
                    <div className="flex items-center gap-1 font-mono text-[10px]">
                      {([
                        [0, 'Şablon Ritmi'],
                        [8, '8S'],
                        [10, '10S'],
                        [12, '12S'],
                      ] as const).map(([cnt, lbl]) => (
                        <button
                          key={cnt}
                          type="button"
                          onClick={() => setSlotCountChoice(cnt)}
                          className={`px-2 py-0.5 rounded cursor-pointer ${
                            slotCountChoice === cnt ? 'bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-900 font-bold' : 'text-zinc-400'
                          }`}
                        >
                          {lbl}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] font-mono text-zinc-500">Şablona Uygun Fikirler</span>
                      {onScanIdeas && (
                        <button
                          type="button"
                          disabled={isScanningIdeas}
                          onClick={() => onScanIdeas(topic || channelName || '')}
                          className="text-[10px] font-mono text-cyan-600 hover:underline cursor-pointer disabled:opacity-50"
                        >
                          {isScanningIdeas ? '...' : 'Viral Tara'}
                        </button>
                      )}
                    </div>
                    {compatibleIdeas && compatibleIdeas.length > 0 && (
                      <div className="max-h-32 overflow-y-auto space-y-1 pr-1">
                        {compatibleIdeas.map((idea) => (
                          <div
                            key={idea.id}
                            onClick={() => onTopicChange(`${idea.title} — ${idea.hook}`)}
                            className={`${BOX} !p-1.5 cursor-pointer hover:border-cyan-500/50 space-y-0.5`}
                          >
                            <div className="flex items-center justify-between text-[11px] font-medium text-zinc-800 dark:text-zinc-200">
                              <span className="truncate pr-1">{idea.title}</span>
                              <span className="text-[9px] font-mono text-amber-500 font-bold whitespace-nowrap">SKOR: {idea.viralScore}</span>
                            </div>
                            <div className="text-[10px] text-zinc-400 truncate">{idea.hook}</div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  <input
                    type="text"
                    value={topic}
                    onChange={(e) => onTopicChange(e.target.value)}
                    placeholder="Konu veya fikre tıklayın..."
                    className={`${INP} py-2 px-3 text-xs`}
                  />
                  <button
                    type="button"
                    disabled={isAnalyzing}
                    onClick={() => onAnalyze(slotCountChoice > 0 ? slotCountChoice : undefined)}
                    className={`w-full ${BTN_PRI} py-2.5 text-xs font-semibold`}
                  >
                    {isAnalyzing ? 'Kurgu Çıkarılıyor...' : 'AI Kurgu, Prompt & Altyazı Oluştur'}
                  </button>
                </div>

                <div className={`${CARD} space-y-2.5`}>
                  <div className="flex items-center justify-between">
                    <span className={LBL}>ElevenLabs Seslendirme</span>
                    {template.audioPath && <span className="px-1.5 py-0.5 rounded bg-emerald-500/10 text-emerald-600 text-[10px] font-mono font-bold border border-emerald-500/20">Ses Hazır</span>}
                  </div>
                  <div className="grid grid-cols-[1fr_auto] gap-2 items-center">
                    <select
                      value={template.voiceId || voices[0]?.voice_id}
                      onChange={(e) => onUpdate({ voiceId: e.target.value })}
                      className={INP}
                    >
                      {voices.map((v) => <option key={v.voice_id} value={v.voice_id}>{v.name}</option>)}
                    </select>
                    {onSynthesizeVoice && (
                      <button
                        type="button"
                        disabled={isSynthesizingVoice}
                        onClick={onSynthesizeVoice}
                        className={`${BTN_SEC} bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-900 border-transparent`}
                      >
                        {isSynthesizingVoice ? '...' : 'Seslendir'}
                      </button>
                    )}
                  </div>
                  <div className="space-y-1">
                    <span className={LBL}>Seslendirme Metni</span>
                    <textarea
                      rows={4}
                      value={template.narrationScript || ''}
                      onChange={(e) => handleNarrationScriptChange(e.target.value)}
                      placeholder="Senaryo metni..."
                      className={`${INP} resize-y text-xs leading-relaxed p-2.5`}
                    />
                  </div>
                </div>

                <div className={`${CARD} space-y-2`}>
                  <div className="flex items-center justify-between">
                    <span className={LBL}>AI Kurgu Danışmanı</span>
                    <span className="text-[10px] font-mono text-cyan-600">Danış & Revize Et</span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <input
                      type="text"
                      value={aiPrompt}
                      onChange={(e) => setAiPrompt(e.target.value)}
                      onKeyDown={(e) => { if (e.key === 'Enter') void handleAskAi() }}
                      placeholder="Görseller nasıl olmalı, kancayı nasıl güçlendiririm?..."
                      className={`${INP} flex-1 py-2 px-3 text-xs`}
                    />
                    <button
                      type="button"
                      disabled={!aiPrompt.trim() || isAskingAi}
                      onClick={() => void handleAskAi()}
                      className={`${BTN_SEC} bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-900 border-transparent shrink-0 disabled:opacity-40`}
                    >
                      {isAskingAi ? '...' : 'Sor'}
                    </button>
                  </div>
                  {aiReply && (
                    <div className="space-y-1.5 pt-1">
                      <div className={`${BOX} text-xs font-mono max-h-36 overflow-y-auto whitespace-pre-wrap select-text leading-relaxed`}>
                        {aiReply}
                      </div>
                      <button
                        type="button"
                        onClick={() => handleNarrationScriptChange(aiReply)}
                        className={`w-full ${BTN_PRI} py-1.5 text-xs font-semibold`}
                      >
                        Metni Senaryoya Uygula
                      </button>
                    </div>
                  )}
                </div>
              </div>
            )}

            {activeLeftTab === 'scenes' && (
              <div className="space-y-3">
                <div className={`${CARD} space-y-2`}>
                  <div className="flex items-center justify-between">
                    <span className={LBL}>Sahne, Kesim & Geçiş Seçici</span>
                    <span className="text-[10px] font-mono text-cyan-600 font-bold">{slots.length} Sahne</span>
                  </div>
                  <div className="grid grid-cols-4 gap-1.5">
                    {slots.map((s, idx) => {
                      const isSel = selectedSceneIdx === idx
                      const isCur = activeIdx === idx
                      const segDur = Math.max(0.5, Number((s.end_sec - s.start_sec).toFixed(1)))
                      const trBadge = TR_SHORT[s.transition || 'crossfade'] || 'FADE'
                      return (
                        <button
                          key={s.slot_id || idx}
                          type="button"
                          onClick={() => {
                            setSelectedSceneIdx(idx)
                            seek(s.start_sec)
                          }}
                          className={`p-1.5 rounded-xl border text-left font-mono cursor-pointer relative flex flex-col justify-between transition-all ${
                            isSel
                              ? ACT_CYAN
                              : isCur
                              ? `${BORDER} bg-zinc-200 dark:bg-zinc-800 text-zinc-900 dark:text-zinc-100`
                              : `${BORDER} bg-zinc-50 dark:bg-zinc-850/50 text-zinc-500 hover:border-zinc-400`
                          }`}
                        >
                          <div className="flex items-center justify-between w-full text-[11px] font-bold">
                            <span>#{idx + 1}</span>
                            {isSlotFilled(s) ? (
                              <span className="w-2 h-2 rounded-full bg-emerald-500" />
                            ) : (
                              <span className="text-[9px] opacity-70">{segDur}s</span>
                            )}
                          </div>
                          <div className="flex items-center justify-between w-full text-[8px] mt-1 opacity-80">
                            <span className="px-1 rounded bg-black/10 dark:bg-white/10">{trBadge}</span>
                            <span>{segDur}s</span>
                          </div>
                        </button>
                      )
                    })}
                  </div>
                </div>

                {curSlot && (
                  <div className={`${CARD} space-y-3`}>
                    <div className={`flex items-center justify-between border-b pb-2 ${BORDER}`}>
                      <div>
                        <h3 className={`text-sm font-bold ${TXT_MAIN}`}>{curSlot.label}</h3>
                        <span className="text-[10px] font-mono text-zinc-400">{curSlot.start_sec}s - {curSlot.end_sec}s ({Math.max(0.5, Number((curSlot.end_sec - curSlot.start_sec).toFixed(1)))}s)</span>
                      </div>
                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          disabled={selectedSceneIdx <= 0}
                          onClick={() => {
                            const prevIdx = selectedSceneIdx - 1
                            setSelectedSceneIdx(prevIdx)
                            seek(slots[prevIdx].start_sec)
                          }}
                          className={`${BTN_SEC} px-2 py-1 text-[11px] disabled:opacity-30`}
                        >
                          ← Önceki
                        </button>
                        <button
                          type="button"
                          disabled={selectedSceneIdx >= slots.length - 1}
                          onClick={() => {
                            const nextIdx = selectedSceneIdx + 1
                            setSelectedSceneIdx(nextIdx)
                            seek(slots[nextIdx].start_sec)
                          }}
                          className={`${BTN_SEC} px-2 py-1 text-[11px] disabled:opacity-30`}
                        >
                          Sonraki →
                        </button>
                      </div>
                    </div>

                    <div className="space-y-2">
                      <div className="flex items-center justify-between">
                        <span className={LBL}>Sahne Geçişi (Transition)</span>
                        <button type="button" onClick={applyTransitionAndEffectToAll} className="text-[10px] font-mono text-cyan-600 hover:underline cursor-pointer">
                          Bu Geçiş/Efekti Tüm Sahnelere Uygula
                        </button>
                      </div>
                      <div className="grid grid-cols-2 gap-1.5">
                        {TRANSITIONS.map(([val, label]) => (
                          <button
                            key={val}
                            type="button"
                            onClick={() => updateSlot(selectedSceneIdx, { transition: val })}
                            className={`py-1.5 px-2 rounded-xl border text-xs cursor-pointer text-left truncate ${
                              (curSlot.transition || 'crossfade') === val ? ACT_CYAN : `${BORDER} text-zinc-500`
                            }`}
                          >
                            {label}
                          </button>
                        ))}
                      </div>
                    </div>

                    <div className="space-y-1.5">
                      <span className={LBL}>Kamera & Görsel Efekti (Motion)</span>
                      <div className="grid grid-cols-2 gap-1.5">
                        {MOTIONS.map(([val, label]) => (
                          <button
                            key={val}
                            type="button"
                            onClick={() => updateSlot(selectedSceneIdx, { motionEffect: val })}
                            className={`py-1.5 px-2 rounded-xl border text-xs cursor-pointer text-left truncate ${
                              (curSlot.motionEffect || 'zoom_in') === val ? ACT_CYAN : `${BORDER} text-zinc-500`
                            }`}
                          >
                            {label}
                          </button>
                        ))}
                      </div>
                      <label className="flex items-center gap-2 pt-1 cursor-pointer text-xs select-none text-zinc-600 dark:text-zinc-400">
                        <input
                          type="checkbox"
                          checked={curSlot.keepTemplateAudio ?? true}
                          onChange={(e) => updateSlot(selectedSceneIdx, { keepTemplateAudio: e.target.checked })}
                          className="rounded"
                        />
                        <span>Bu sahnede şablonun orijinal ses/SFX izini koru</span>
                      </label>

                      <div className="space-y-1 pt-1.5">
                        <span className={LBL}>Kadraj Düzeni (Layout)</span>
                        <div className="grid grid-cols-3 gap-1">
                          {LAYOUTS.map(([val, label]) => (
                            <button
                              key={val}
                              type="button"
                              onClick={() => updateSlot(selectedSceneIdx, { layout: val })}
                              className={`py-1.5 px-2 rounded-xl border text-xs cursor-pointer text-left truncate ${
                                layoutOf(curSlot) === val ? ACT_CYAN : `${BORDER} text-zinc-500`
                              }`}
                            >
                              {label}
                            </button>
                          ))}
                        </div>
                      </div>
                    </div>

                    <div className={`space-y-1.5 pt-2 border-t ${BORDER}`}>
                      {onRegenerateSlot && (
                        <div className="flex items-center gap-1.5 pb-1">
                          <input
                            type="text"
                            value={slotInstruction}
                            onChange={(e) => setSlotInstruction(e.target.value)}
                            placeholder="Sahne revize notu (opsiyonel)..."
                            className={`${INP} flex-1 py-1.5 px-2.5 text-xs`}
                          />
                          <button
                            type="button"
                            disabled={Boolean(isRegeneratingSlot)}
                            onClick={() => void onRegenerateSlot(selectedSceneIdx, slotInstruction.trim())}
                            className={`${BTN_SEC} shrink-0 px-2.5 py-1.5 text-xs text-cyan-600 dark:text-cyan-400 border-cyan-500/30`}
                          >
                            <AppIcon name="spark" className="w-3.5 h-3.5" />
                            <span>{isRegeneratingSlot ? 'Yenileniyor...' : 'Bu Sahneyi AI İle Yenile'}</span>
                          </button>
                        </div>
                      )}
                      <label className={LBL}>Sahne Altyazısı</label>
                      <input
                        type="text"
                        value={curSlot.subtitle ?? cues[selectedSceneIdx]?.text ?? ''}
                        onChange={(e) => handleSlotSubtitleChange(selectedSceneIdx, e.target.value)}
                        placeholder="Sahne altyazı metni..."
                        className={`${INP} py-2 px-3 text-xs`}
                      />
                    </div>

                    <div className="space-y-1">
                      <span className={LBL}>Reji & Kamera Direktifi</span>
                      <div className={`${BOX} p-2.5 text-xs leading-relaxed text-zinc-700 dark:text-zinc-300`}>
                        {curSlot.directive || '9:16 sinematik dikey kompozisyon.'}
                      </div>
                    </div>

                    <div className="space-y-1">
                      <div className="flex items-center justify-between">
                        <span className={LBL}>AI Görsel / Video Promptu</span>
                        <CopyBtn id={curSlot.slot_id} text={curSlot.prompt || ''} copied={copiedSlotId === curSlot.slot_id} onCopy={handleCopyPrompt} />
                      </div>
                      <textarea
                        rows={3}
                        value={curSlot.prompt || ''}
                        onChange={(e) => updateSlot(selectedSceneIdx, { prompt: e.target.value })}
                        placeholder="AI görsel prompt..."
                        className={`${INP} resize-y text-xs font-mono p-2`}
                      />
                    </div>

                    <div className={`space-y-2 pt-1 border-t ${BORDER}`}>
                      <SlotMediaPicker
                        title={layoutOf(curSlot) === 'split_vertical' ? 'Üst Medya (Zıtlık A)' : 'Sahne Medyası'}
                        type={curSlot.media_type}
                        path={curSlot.media_path}
                        label={curSlot.label}
                        fitMode={curSlot.fitMode}
                        onFit={() => updateSlot(selectedSceneIdx, { fitMode: curSlot.fitMode === 'contain' ? 'cover' : 'contain' })}
                        onPick={() => onPickSlotMedia(selectedSceneIdx, 'a')}
                        onClear={() => onClearSlotMedia(selectedSceneIdx, 'a')}
                      />
                      {layoutOf(curSlot) === 'split_vertical' && (
                        <SlotMediaPicker
                          title="Alt Medya (Zıtlık B)"
                          type={curSlot.media_type_b ?? 'image'}
                          path={curSlot.media_path_b}
                          label={curSlot.label}
                          onPick={() => onPickSlotMedia(selectedSceneIdx, 'b')}
                          onClear={() => onClearSlotMedia(selectedSceneIdx, 'b')}
                        />
                      )}
                    </div>
                  </div>
                )}
              </div>
            )}

            {activeLeftTab === 'style' && (
              <div className="space-y-3 text-xs">
                <div className={`${CARD} space-y-2`}>
                  <span className={LBL}>Altyazı Font Stili (5 Karakter)</span>
                  <div className="space-y-1.5">
                    {SUB_FONTS.map(([fId, fLabel]) => (
                      <button
                        key={fId}
                        type="button"
                        onClick={() => updateSubStyle({ font: fId })}
                        className={`w-full p-2 rounded-xl border flex items-center justify-between cursor-pointer ${
                          subStyle.font === fId ? ACT_CYAN : `${BORDER} text-zinc-500`
                        }`}
                      >
                        <span className="font-semibold">{fLabel}</span>
                        <span className={SUB_FONT_CLS[fId]}>ÖRNEK METİN</span>
                      </button>
                    ))}
                  </div>
                </div>

                <div className={`${CARD} space-y-2.5`}>
                  <span className={LBL}>Boyut, Renk & Dikey Konum</span>
                  <div className="grid grid-cols-4 gap-1">
                    {SUB_SIZES.map(([sId, sLabel]) => (
                      <button
                        key={sId}
                        type="button"
                        onClick={() => updateSubStyle({ size: sId })}
                        className={`py-1.5 rounded-lg border text-xs cursor-pointer ${SUB_BTN(subStyle.size === sId)}`}
                      >
                        {sLabel}
                      </button>
                    ))}
                  </div>

                  <div className="flex items-center justify-between pt-1">
                    <span className="text-[11px] text-zinc-500">Vurgu Rengi</span>
                    <div className="flex items-center gap-2">
                      {SUB_COLORS.map((c) => (
                        <button
                          key={c}
                          type="button"
                          onClick={() => updateSubStyle({ color: c })}
                          style={{ backgroundColor: c }}
                          className={`w-6 h-6 rounded-full border cursor-pointer ${subStyle.color === c ? 'scale-125 ring-2 ring-cyan-500' : 'opacity-75'}`}
                        />
                      ))}
                      <input
                        type="color"
                        value={subStyle.color}
                        onChange={(e) => updateSubStyle({ color: e.target.value })}
                        className="w-6 h-6 p-0 rounded-full border-0 cursor-pointer bg-transparent"
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-1.5">
                    {([
                      ['box', 'Yarı Saydam Kutu'],
                      ['outline', 'Kalın Kontur / Şeffaf'],
                    ] as const).map(([bMode, bLabel]) => (
                      <button
                        key={bMode}
                        type="button"
                        onClick={() => updateSubStyle({ bgMode: bMode })}
                        className={`py-1.5 px-2 rounded-lg border text-xs cursor-pointer ${SUB_BTN(subStyle.bgMode === bMode)}`}
                      >
                        {bLabel}
                      </button>
                    ))}
                  </div>

                  <div className="space-y-1 pt-1">
                    <div className="flex items-center justify-between text-[11px] text-zinc-500">
                      <span>Ekranda Dikey Konum (%{subStyle.yPct})</span>
                      <div className="flex items-center gap-2 font-mono text-[10px]">
                        {([
                          ['Üst (%22)', 22],
                          ['Merkez (%50)', 50],
                          ['Alt Güvenli (%80)', 80],
                        ] as const).map(([posLbl, pVal]) => (
                          <button key={posLbl} type="button" onClick={() => updateSubStyle({ yPct: pVal })} className="text-cyan-600 hover:underline cursor-pointer">
                            {posLbl}
                          </button>
                        ))}
                      </div>
                    </div>
                    <input
                      type="range"
                      min={15}
                      max={88}
                      step={1}
                      value={subStyle.yPct}
                      onChange={(e) => updateSubStyle({ yPct: Number(e.target.value) })}
                      className="w-full h-1.5 cursor-pointer"
                    />
                  </div>
                </div>

                <div className={`${CARD} space-y-2.5`}>
                  <span className={LBL}>Ses, Müzik & Auto-Ducking Stüdyosu</span>
                  <label className="flex items-center justify-between cursor-pointer">
                    <span className="text-zinc-700 dark:text-zinc-300 font-medium">Şablon Orijinal Müzik / SFX</span>
                    <input type="checkbox" checked={hasOrigAudio} onChange={(e) => onUpdate({ hasOriginalAudio: e.target.checked })} className="rounded" />
                  </label>
                  <label className="flex items-center justify-between cursor-pointer">
                    <div>
                      <span className="text-zinc-700 dark:text-zinc-300 font-medium block">Auto-Ducking (Akıllı Müzik Kısma)</span>
                      <span className="text-[10px] text-zinc-400">ElevenLabs konuşurken şablon müziğini otomatik %20&apos;ye kıs</span>
                    </div>
                    <input type="checkbox" checked={autoDuck} onChange={(e) => onUpdate({ autoDucking: e.target.checked })} className="rounded" />
                  </label>
                  <div className={`space-y-2 pt-2 border-t ${BORDER}`}>
                    {[
                      ['Şablon Müzik Seviyesi', `%${mix.template}`, 0, 100, 1, mix.template, (v: number) => setMix({ template: v })],
                      ['ElevenLabs Ses Seviyesi', `%${mix.voice}`, 0, 100, 1, mix.voice, (v: number) => setMix({ voice: v })],
                      ['Video & Ses Oynatma Hızı', `${mix.speed.toFixed(2)}x`, 0.5, 2, 0.05, mix.speed, (v: number) => setMix({ speed: v })],
                    ].map(([l, v, min, max, step, val, fn]) => (
                      <label key={l as string} className="block space-y-0.5">
                        <div className="flex items-center justify-between text-[11px]">
                          <span className="text-zinc-500">{l as string}</span>
                          <span className="font-mono font-bold">{v as string}</span>
                        </div>
                        <input
                          type="range"
                          min={min as number}
                          max={max as number}
                          step={step as number}
                          value={val as number}
                          onChange={(e) => (fn as (n: number) => void)(Number(e.target.value))}
                          className="w-full h-1 cursor-pointer"
                        />
                      </label>
                    ))}
                  </div>
                </div>
              </div>
            )}

            {activeLeftTab === 'stats' && (
              <div className="space-y-3 text-xs">
                <div className={`${CARD} space-y-2`}>
                  <div className="flex items-center justify-between">
                    <span className={LBL}>Şablon & Kitle</span>
                    <span className="text-[10px] font-mono text-cyan-600 font-bold">{mode === 'blueprint' ? 'Blueprint' : 'B-Roll'}</span>
                  </div>
                  <div className="grid grid-cols-2 gap-1.5">
                    {([
                      ['blueprint', 'Blueprint (Referans Ritim)'],
                      ['broll', 'B-Roll (Arka Plan)'],
                    ] as const).map(([m, lbl]) => (
                      <button
                        key={m}
                        type="button"
                        disabled={m === 'blueprint' && !template.filePath}
                        title={m === 'blueprint' && !template.filePath ? 'Referans video yok' : undefined}
                        onClick={() => onUpdate({ mode: m })}
                        className={`py-1.5 px-2 rounded-xl border text-xs cursor-pointer truncate disabled:opacity-40 disabled:cursor-not-allowed ${mode === m ? ACT_CYAN : `${BORDER} text-zinc-500`}`}
                      >
                        {lbl}
                      </button>
                    ))}
                  </div>
                  {onBindTemplate && (
                    <select
                      value={template.id.startsWith('free_') || !template.filePath ? '' : template.id}
                      onChange={(e) => onBindTemplate(e.target.value)}
                      className={INP}
                    >
                      <option value="">Serbest Kurgu (Şablonsuz — Harici Edit)</option>
                      {(availableTemplates || []).map((t) => (
                        <option key={t.id} value={t.id}>{t.title} ({t.durationSec || 15}s)</option>
                      ))}
                    </select>
                  )}
                  <MiniGrid cols={3} data={[['SÜRE', `${duration}s`], ['SAHNE', `${slots.length}`], ['TEMPO', `~${(duration / Math.max(1, slots.length)).toFixed(1)}s`]]} />
                  <div className="space-y-1 text-[11px]">
                    <div className={BOX}>
                      <span className="text-zinc-400 block text-[8px] font-mono uppercase">Hedef Kitle</span>
                      <span className="font-medium text-zinc-800 dark:text-zinc-200">{template.targetAudience || (channelName ? `${channelName} Takipçileri` : 'Shorts')}</span>
                    </div>
                    <div className={BOX}>
                      <span className="text-zinc-400 block text-[8px] font-mono uppercase">Viral Model</span>
                      <span className="font-mono text-[10px] text-zinc-600 dark:text-zinc-300">{template.viralFormula || 'Kanca → Problem → Çözüm'}</span>
                    </div>
                  </div>
                </div>

                <div className={`${CARD} space-y-2`}>
                  <div className="flex items-center justify-between">
                    <div>
                      <span className={LBL}>Ritim Analizi</span>
                      <h4 className={`text-xs font-bold ${TXT_MAIN}`}>Ses Temposu</h4>
                    </div>
                    <span className={`px-2 py-0.5 rounded text-[10px] font-mono font-bold border ${wordCount === 0 ? 'bg-zinc-100 text-zinc-500 border-zinc-300' : isSpeechFast ? 'bg-amber-500/10 text-amber-600 border-amber-500/20' : 'bg-emerald-500/10 text-emerald-600 border-emerald-500/20'}`}>{speechRateLabel}</span>
                  </div>
                  <MiniGrid cols={2} data={[['KELİME', String(wordCount)], ['HIZ', `${speechRate} kel/sn`]]} />
                  <div className={`pt-1 border-t ${BORDER} space-y-1.5`}>
                    <div className="flex items-center justify-between">
                      <span className={LBL}>Medya Durumu</span>
                      <span className="text-[10px] font-mono font-bold text-cyan-600">%{mediaReadyPercent}</span>
                    </div>
                    <div className="w-full h-1.5 rounded-full bg-zinc-100 dark:bg-zinc-800 overflow-hidden">
                      <div className="h-full bg-cyan-500 rounded-full" style={{ width: `${mediaReadyPercent}%` }} />
                    </div>
                    <MiniGrid cols={2} data={[['DOLU SAHNE', `${filledSlotsCount}/${slots.length}`], ['SES', isAudioReady ? 'Hazır' : 'Yok']]} />
                  </div>
                </div>

                <div className={`${CARD} space-y-2`}>
                  <div className="flex items-center justify-between">
                    <span className={LBL}>Harici Edit Paketi</span>
                    <span className="text-[10px] font-mono text-zinc-400">CapCut / Premiere</span>
                  </div>
                  <div className="grid grid-cols-1 gap-1.5">
                    <button type="button" onClick={downloadSrt} className={`${BTN_SEC} justify-center py-2 text-xs font-semibold`}>
                      <AppIcon name="copy" className="w-3.5 h-3.5 text-cyan-500" />
                      <span>.SRT Altyazı İndir</span>
                    </button>
                    <button type="button" onClick={downloadPackage} className={`${BTN_SEC} justify-center py-2 text-xs font-semibold`}>
                      <AppIcon name="chart" className="w-3.5 h-3.5 text-cyan-500" />
                      <span>Kurgu, Geçiş & Prompt Paketi (.TXT) İndir</span>
                    </button>
                    {template.audioPath && (
                      <a href={toSafeAssetUrl(template.audioPath)} download={`${template.title || 'shorts'}_ses.wav`} className={`${BTN_SEC} w-full justify-center py-2 text-xs font-semibold text-emerald-600 dark:text-emerald-400`}>
                        <AppIcon name="play" className="w-3.5 h-3.5" />
                        <span>.WAV Ses İndir</span>
                      </a>
                    )}
                  </div>
                </div>
              </div>
            )}
          </aside>
        )}

        <main className="flex-1 min-w-0 flex flex-col bg-white dark:bg-zinc-950 overflow-hidden">
          <section className="flex-1 min-h-0 flex flex-col items-center justify-center p-3 bg-zinc-50/60 dark:bg-zinc-950 studio-grid-lines relative overflow-hidden">
            <div className="flex-1 min-h-0 flex items-center justify-center gap-3 max-w-full">
              <div className={`relative h-full ${isMixerOpen ? 'max-h-[calc(100vh-20rem)]' : 'max-h-[calc(100vh-14rem)]'} aspect-[9/16] rounded-2xl overflow-hidden bg-black shadow-2xl ${BORDER} flex items-center justify-center`}>
                <div className={`relative w-full h-full overflow-hidden ${motionClass} ${transitionBurstClass}`}>
                  <video
                    ref={videoRef}
                    src={toSafeAssetUrl(baseVideoPath) || undefined}
                    className="w-full h-full object-cover"
                    playsInline
                    loop
                    onClick={togglePlay}
                    onLoadedData={handleVideoLoadedData}
                    onLoadedMetadata={handleVideoLoadedData}
                    onTimeUpdate={(e) => {
                      const t = e.currentTarget.currentTime
                      if (t >= duration) seek(0)
                      else setTime(t)
                    }}
                    onError={() => setVideoLoadError(true)}
                  />
                  {template.audioPath && <audio ref={voiceRef} src={toSafeAssetUrl(template.audioPath)} preload="auto" />}

                  {videoLoadError && (
                    <div className="absolute inset-0 bg-zinc-950 flex flex-col items-center justify-center p-4 text-center z-0">
                      <AppIcon name="film" className="w-8 h-8 text-cyan-400 mb-2" />
                      <span className="text-xs font-bold text-white truncate max-w-[180px]">{template.title}</span>
                      <span className="text-[10px] font-mono text-zinc-400">{baseVideoPath ? `${duration}s 9:16 Shorts` : `${duration}s Serbest Kurgu`}</span>
                    </div>
                  )}

                  {activeSlot && <LayoutStage slot={activeSlot} cueText={activeSlot.subtitle ?? activeCue?.text ?? ''} />}
                </div>

                {activeSlot && (
                  <div className="absolute top-2.5 left-2.5 z-20 pointer-events-none space-y-1">
                    <div className="px-2 py-0.5 rounded bg-black/75 backdrop-blur-xs text-[10px] font-mono font-bold text-white border border-white/20">
                      {activeSlot.label} ({activeSlot.start_sec}-{activeSlot.end_sec}s)
                    </div>
                    <div className="px-1.5 py-0.5 rounded bg-black/65 text-[9px] font-mono text-cyan-300 border border-cyan-500/30">
                      Geçiş: {(activeSlot.transition || 'crossfade').toUpperCase()} • Efekt: {(activeSlot.motionEffect || 'zoom_in').toUpperCase()} • Kadraj: {layoutOf(activeSlot).toUpperCase()}
                    </div>
                  </div>
                )}

                {activeSlot?.media_path && (
                  <div className="absolute top-2.5 right-2.5 pointer-events-auto z-20">
                    <button type="button" onClick={() => updateSlot(activeIdx, { fitMode: activeSlot.fitMode === 'contain' ? 'cover' : 'contain' })} className="px-2 py-0.5 rounded bg-black/80 text-[9px] font-mono font-semibold text-cyan-300 border border-cyan-500/30 cursor-pointer">
                      {activeSlot.fitMode === 'contain' ? 'Sığdır' : 'Dolgu'}
                    </button>
                  </div>
                )}

                {activeSubtitle && (
                  <div
                    style={{
                      top: `${subStyle.yPct}%`,
                      transform: 'translate(-50%, -50%)',
                      color: subStyle.color,
                    }}
                    className={`absolute left-1/2 w-[90%] text-center pointer-events-none transition-all duration-150 z-20 ${
                      subStyle.bgMode === 'box'
                        ? 'px-3 py-1.5 rounded-xl bg-black/80 border border-white/15 shadow-lg backdrop-blur-xs'
                        : 'bg-transparent drop-shadow-[0_2px_4px_rgba(0,0,0,0.95)] [text-shadow:_0_2px_8px_rgb(0_0_0_/_95%),_0_0_2px_rgb(0_0_0)]'
                    }`}
                  >
                    <p className={`leading-snug line-clamp-2 ${subFontClass} ${subSizeClass}`}>{activeSubtitle}</p>
                  </div>
                )}
              </div>
            </div>

            <div className="flex items-center gap-3 mt-1.5 shrink-0">
              <button type="button" onClick={() => seek(0)} className={`w-7 h-7 text-zinc-500 hover:text-white ${CIRC_BTN}`} aria-label="Başa sar">
                <AppIcon name="rewind" className="w-3.5 h-3.5" />
              </button>
              <button type="button" onClick={togglePlay} className={`w-9 h-9 bg-zinc-900 text-white dark:bg-white dark:text-zinc-900 font-bold shadow-xs ${CIRC_BTN}`} aria-label={isPlaying ? 'Duraklat' : 'Oynat'}>
                <AppIcon name={isPlaying ? 'pause' : 'play'} className="w-3.5 h-3.5" />
              </button>
              <span className="text-xs font-mono text-zinc-400 w-20 text-center">{fmt(time)} / {fmt(duration)}</span>
            </div>
          </section>

          <section className={`shrink-0 border-t ${BORDER} bg-white dark:bg-zinc-950 px-4 py-2 space-y-1.5`}>
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <span className={LBL}>4 Katmanlı NLE Zaman Çizelgesi ({duration}s)</span>
                {autoDuck && <span className="px-1.5 py-0.5 rounded bg-cyan-500/10 text-cyan-600 dark:text-cyan-400 text-[9px] font-mono font-bold">Auto-Ducking %20</span>}
              </div>
              <button type="button" onClick={() => setIsMixerOpen(!isMixerOpen)} className={`${BTN_SEC} ${isMixerOpen ? 'bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-900' : ''}`} title="Ses Mikseri">
                <AppIcon name="settings" className="w-3 h-3" />
                <span>{isMixerOpen ? 'Kapat' : 'Mikser'}</span>
              </button>
            </div>

            <div ref={timelineRef} onPointerDown={onPointerSeek} onPointerMove={onPointerSeek} className="grid grid-cols-[68px_1fr] gap-x-3 gap-y-1 items-center cursor-pointer select-none touch-none">
              <span />
              <div className="relative h-2.5 select-none">
                {Array.from({ length: Math.floor(duration / 5) + 1 }, (_, i) => i * 5).map((s) => (
                  <span key={s} className="absolute top-0 text-[8px] font-mono text-zinc-400 -translate-x-1/2" style={{ left: pct(s) }}>{s}s</span>
                ))}
              </div>

              <span className="text-[10px] font-mono text-zinc-400 text-right">Görsel</span>
              <div className={`relative h-6 rounded-lg bg-zinc-100 dark:bg-zinc-900 ${BORDER} overflow-hidden`}>
                {slots.map((s, idx) => (
                  <div
                    key={s.slot_id || idx}
                    style={slotW(s)}
                    onClick={(e) => {
                      e.stopPropagation()
                      setSelectedSceneIdx(idx)
                      seek(s.start_sec)
                    }}
                    className={`${T_BLOCK} font-mono cursor-pointer ${s.media_path ? 'bg-zinc-800 text-white dark:bg-zinc-200 dark:text-zinc-900 border-zinc-700' : 'bg-zinc-200/60 dark:bg-zinc-800/60 border-dashed text-zinc-500'} ${idx === activeIdx ? 'ring-2 ring-cyan-500' : ''}`}
                  >
                    {s.media_path ? baseName(s.media_path) : s.label}
                  </div>
                ))}
                <div className="absolute inset-y-0 w-0.5 bg-zinc-900 dark:bg-white pointer-events-none z-20" style={{ left: pct(time) }} />
              </div>

              <span className="text-[10px] font-mono text-zinc-400 text-right">Geçiş / FX</span>
              <div className={`relative h-5 rounded-lg bg-zinc-100 dark:bg-zinc-900 ${BORDER} overflow-hidden`}>
                {slots.map((s, idx) => (
                  <div
                    key={`fx_${s.slot_id || idx}`}
                    style={slotW(s)}
                    onClick={(e) => {
                      e.stopPropagation()
                      setSelectedSceneIdx(idx)
                      setActiveLeftTab('scenes')
                      seek(s.start_sec)
                    }}
                    className={`${T_BLOCK} font-mono cursor-pointer ${
                      selectedSceneIdx === idx ? 'bg-purple-500/25 text-purple-700 dark:text-purple-300 border-purple-500/50 font-bold' : 'bg-purple-500/10 text-purple-600 dark:text-purple-400 border-purple-500/20'
                    }`}
                  >
                    FX: {TR_SHORT[s.transition || 'crossfade'] || 'FADE'} • {s.motionEffect || 'zoom_in'}
                  </div>
                ))}
                <div className="absolute inset-y-0 w-0.5 bg-zinc-900 dark:white pointer-events-none z-20" style={{ left: pct(time) }} />
              </div>

              <span className="text-[10px] font-mono text-zinc-400 text-right">Altyazı</span>
              <div className={`relative h-5 rounded-lg bg-zinc-100 dark:bg-zinc-900 ${BORDER} overflow-hidden`}>
                {cues.map((c, idx) => (
                  <div key={c.index || idx} style={slotW(c)} className={`${T_BLOCK} text-[9px] truncate ${activeCue?.index === c.index ? 'bg-cyan-500/20 text-cyan-700 dark:text-cyan-300 border-cyan-500/40 font-semibold' : 'bg-zinc-200/90 dark:bg-zinc-800/90 border-zinc-300'}`}>
                    {c.text}
                  </div>
                ))}
                <div className="absolute inset-y-0 w-0.5 bg-zinc-900 dark:white pointer-events-none z-20" style={{ left: pct(time) }} />
              </div>

              <span className="text-[10px] font-mono text-zinc-400 text-right">Ses / Müzik</span>
              <div className={`relative h-5 rounded-lg bg-zinc-100 dark:bg-zinc-900 ${BORDER} overflow-hidden flex items-center px-2 gap-2 text-[9px] font-mono`}>
                <span className={hasOrigAudio ? 'text-emerald-600 dark:text-emerald-400 font-semibold' : 'text-zinc-400'}>
                  {hasOrigAudio ? `MÜZİK: Şablon (%${mix.template})` : 'MÜZİK: Kapalı'}
                </span>
                <span className="text-zinc-400">•</span>
                <span className={template.audioPath ? 'text-cyan-600 dark:text-cyan-400 font-semibold' : 'text-zinc-400'}>
                  {template.audioPath ? `SES: ElevenLabs (%${mix.voice})` : 'SES: Yok'}
                </span>
                <div className="absolute inset-y-0 w-0.5 bg-zinc-900 dark:bg-white pointer-events-none z-20" style={{ left: pct(time) }} />
              </div>
            </div>

            {isMixerOpen && (
              <div className={`p-2.5 rounded-xl ${BORDER} bg-zinc-50 dark:bg-zinc-900/60 grid grid-cols-1 md:grid-cols-4 gap-3 items-end`}>
                {[
                  ['Şablon', `%${mix.template}`, 0, 100, 1, mix.template, (v: number) => setMix({ template: v })],
                  ['Ses', `%${mix.voice}`, 0, 100, 1, mix.voice, (v: number) => setMix({ voice: v })],
                  ['Hız', `${mix.speed.toFixed(2)}x`, 0.5, 2, 0.05, mix.speed, (v: number) => setMix({ speed: v })],
                ].map(([l, v, min, max, step, val, fn]) => (
                  <label key={l as string} className="block space-y-0.5">
                    <div className="flex items-center justify-between">
                      <span className={LBL}>{l as string}</span>
                      <span className="text-[10px] font-mono font-bold">{v as string}</span>
                    </div>
                    <input type="range" min={min as number} max={max as number} step={step as number} value={val as number} onChange={(e) => (fn as (n: number) => void)(Number(e.target.value))} className="w-full h-1 cursor-pointer" />
                  </label>
                ))}
                <label className="block space-y-0.5">
                  <span className={LBL}>Ses</span>
                  <select value={template.voiceId || voices[0]?.voice_id} onChange={(e) => onUpdate({ voiceId: e.target.value })} className={INP}>
                    {voices.map((v) => <option key={v.voice_id} value={v.voice_id}>{v.name}</option>)}
                  </select>
                </label>
              </div>
            )}
          </section>
        </main>
      </div>
      {isResultOpen && template.renderedOutputPath && (
        <ResultPlayer path={template.renderedOutputPath} title={template.title} onClose={() => setIsResultOpen(false)} />
      )}
    </div>
  )
}
