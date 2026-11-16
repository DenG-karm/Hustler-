import type { FC } from 'react'
import { toSafeAssetUrl } from '../../../lib/securityGuard'
import { AppIcon } from '../../ui/AppIcon'
import type {
  ChannelShortsTemplate,
  MediaZone,
  SfxPackItem,
  SlotLayout,
  SlotSfx,
  SubtitleStyleConfig,
  TemplateMode,
  TemplateSlotItem,
} from '../channelTypes'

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
}

export interface ShortsProductionStudioProps {
  template: ChannelShortsTemplate
  channelName?: string
  channelDescription?: string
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
  aiMode?: 'llm' | 'fallback' | 'llm_failed'
  aiNotice?: string
  onSynthesizeVoice?: () => void
  onPickBgm?: () => void
  sfxPack?: SfxPackItem[]
  onRender: () => void
  renderProfile?: 'DRAFT' | 'FINAL'
  onRenderProfileChange?: (profile: 'DRAFT' | 'FINAL') => void
  renderProgress?: number | null
  renderStep?: string
  onCancelRender?: () => void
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
}

export const SFX_OPTIONS: readonly [SlotSfx, string][] = [
  ['none', 'Yok (Sessiz)'],
  ['whoosh', 'Whoosh (Geçiş)'],
  ['pop', 'Pop (Vurgu)'],
  ['impact', 'Impact (Bas)'],
  ['glitch', 'Glitch (Dijital)'],
  ['riser', 'Riser (Gerilim)'],
]

export const WORD_CUE_MODES: readonly [0 | 1 | 2, string][] = [
  [1, '1 Kelime'],
  [2, '2-3 Kelime'],
  [0, 'Tam Cümle'],
]

export function splitSlotAtMidpoint(slots: TemplateSlotItem[], idx: number): TemplateSlotItem[] {
  const cur = slots[idx]
  if (!cur) return slots
  const seg = Number((cur.end_sec - cur.start_sec).toFixed(1))
  if (seg < 1.2) return slots
  const mid = Number(((cur.start_sec + cur.end_sec) / 2).toFixed(1))
  const left: TemplateSlotItem = { ...cur, end_sec: mid }
  const right: TemplateSlotItem = {
    ...cur,
    slot_id: `${cur.slot_id}_b_${slots.length + 1}`,
    label: `${cur.label} B`,
    start_sec: mid,
    media_path: '',
    media_path_b: '',
    sfx: cur.sfx && cur.sfx !== 'none' ? cur.sfx : 'pop',
  }
  return [...slots.slice(0, idx), left, right, ...slots.slice(idx + 1)]
}

export function resizeSlotDuration(
  slots: TemplateSlotItem[],
  idx: number,
  deltaSec: number
): { slots: TemplateSlotItem[]; totalDuration: number } {
  if (!slots[idx]) return { slots, totalDuration: slots.reduce((m, s) => Math.max(m, s.end_sec), 15) }
  const next = slots.map((s) => ({ ...s }))
  const cur = next[idx]
  const curDur = Math.max(0.5, Number((cur.end_sec - cur.start_sec + deltaSec).toFixed(1)))
  const actualDelta = Number((cur.start_sec + curDur - cur.end_sec).toFixed(1))
  cur.end_sec = Number((cur.start_sec + curDur).toFixed(1))
  for (let i = idx + 1; i < next.length; i++) {
    next[i].start_sec = Number((next[i].start_sec + actualDelta).toFixed(1))
    next[i].end_sec = Number((next[i].end_sec + actualDelta).toFixed(1))
  }
  return { slots: next, totalDuration: next[next.length - 1]?.end_sec ?? 15 }
}

export function alignSlotsToDuration(slots: TemplateSlotItem[], targetDuration: number): TemplateSlotItem[] {
  if (!slots.length || targetDuration <= 0) return slots
  const oldTotal = slots[slots.length - 1].end_sec || 1
  const ratio = targetDuration / Math.max(1, oldTotal)
  let cursor = 0
  return slots.map((s, idx) => {
    const seg = Math.max(0.5, (s.end_sec - s.start_sec) * ratio)
    const start_sec = Number(cursor.toFixed(1))
    const end_sec = idx === slots.length - 1 ? Number(targetDuration.toFixed(1)) : Number((cursor + seg).toFixed(1))
    cursor = end_sec
    return { ...s, start_sec, end_sec: Math.max(start_sec + 0.5, end_sec) }
  })
}

export function groupCueWordsForPreview(
  text: string,
  time: number,
  cue: StudioSharedCue | undefined,
  wordsPerCue: number
): { words: string[]; activeWordIdx: number } {
  const all = text.trim().split(/\s+/).filter(Boolean)
  if (!all.length) return { words: [], activeWordIdx: 0 }
  const s = cue?.start_sec ?? 0
  const e = Math.max(s + 0.5, cue?.end_sec ?? s + 3)
  const prog = Math.min(0.999, Math.max(0, (time - s) / (e - s)))
  const globalIdx = Math.min(all.length - 1, Math.floor(prog * all.length))
  if (wordsPerCue === 1) return { words: [all[globalIdx]], activeWordIdx: 0 }
  if (wordsPerCue >= 2) {
    const grpIdx = Math.floor(globalIdx / wordsPerCue)
    const start = grpIdx * wordsPerCue
    return { words: all.slice(start, start + wordsPerCue), activeWordIdx: globalIdx - start }
  }
  return { words: all, activeWordIdx: globalIdx }
}

export const SUB_FONT_CLS: Record<SubtitleStyleConfig['font'], string> = {
  impact: 'font-black uppercase tracking-tight',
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

export const resolveTemplateMode = (t: Pick<ChannelShortsTemplate, 'mode' | 'filePath'>): TemplateMode =>
  t.mode ?? (t.filePath ? 'blueprint' : 'broll')

export const isSlotFilled = (s: TemplateSlotItem): boolean =>
  Boolean(s.media_path) && (layoutOf(s) !== 'split_vertical' || Boolean(s.media_path_b))

export const TR_SHORT: Record<string, string> = Object.fromEntries(TRANSITIONS.map(([v, , short]) => [v, short]))

export const MOT_CLS: Record<string, string> = {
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

export const TRANS_FX_CLS: Record<string, string> = {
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

export const DEFAULT_MIX: AudioMix = {
  template: 80,
  voice: 100,
  speed: 1,
  bgm: 35,
  sfx: 80,
  duck_level: 0.2,
  suppress_vocals: false,
  bgm_offset_sec: 0,
  bgm_fade_in: 0.4,
  bgm_fade_out: 0.8,
}
export const LBL = 'text-[10px] font-mono font-semibold uppercase tracking-wider text-slate-500'
export const BORDER = 'border border-[#E2E8F0]'
export const BG_CARD = 'bg-white'
export const TXT_MAIN = 'text-[#07090E]'
export const ACT = 'bg-white text-[#07090E]'
export const ACT_CYAN = 'border-[#0A192F] bg-[#0A192F]/10 text-[#0A192F] ring-1 ring-[#0A192F] font-semibold'
export const CARD = `p-3.5 rounded-2xl ${BORDER} ${BG_CARD} shadow-xs`
export const BOX = 'p-2 rounded-lg border border-[#E2E8F0] bg-[#F7F9FC]'
export const INP = 'w-full px-3 py-1.5 rounded-xl bg-white border border-[#CBD5E1] text-xs text-[#07090E] placeholder-slate-400 focus:border-[#0A192F] focus:outline-none'
export const BTN_SEC = 'px-2.5 py-1 rounded-xl text-xs font-medium border border-[#E2E8F0] bg-white text-[#07090E] hover:bg-[#F1F5F9] cursor-pointer inline-flex items-center gap-1'
export const CIRC_BTN = 'rounded-full flex items-center justify-center cursor-pointer'
export const BTN_PRI = 'py-1.5 rounded-xl text-xs font-semibold bg-[#0A192F] hover:bg-[#0F2544] text-white disabled:opacity-50 cursor-pointer'
export const T_BLOCK = 'absolute inset-y-0.5 rounded px-1.5 flex items-center text-[9px] truncate border'
export const SUB_BTN = (sel: boolean) => (sel ? 'bg-[#0A192F] text-white border border-[#0A192F] font-bold' : 'border border-[#E2E8F0] text-slate-600')
export const fmt = (s: number) => `${~~(s / 60)}:${String(~~(s % 60)).padStart(2, '0')}`
export const baseName = (p: string) => p.split(/[\\/]/).pop() || p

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
        <span className="text-slate-500 block text-[8px]">{k}</span>
        <span className="font-bold text-[#07090E]">{v}</span>
      </div>
    ))}
  </div>
)

export const SlotPreview: FC<{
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

export const CopyBtn: FC<{ id: string; text: string; copied: boolean; onCopy: (id: string, text: string) => void }> = ({ id, text, copied, onCopy }) => (
  <button type="button" onClick={(e) => { e.stopPropagation(); onCopy(id, text) }} className="cursor-pointer flex items-center gap-1 text-[9px] font-semibold text-slate-500 hover:text-[#0A192F]" title="Kopyala">
    <AppIcon name={copied ? 'check' : 'copy'} className="w-2.5 h-2.5 text-[#0A192F]" />
    <span>{copied ? 'Kopyalandı' : 'Kopyala'}</span>
  </button>
)

export const SlotMediaPicker: FC<{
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
      <div className={`flex items-center justify-between gap-2 p-2 rounded-xl bg-[#F7F9FC] ${BORDER}`}>
        <div className="flex items-center gap-2 min-w-0">
          <div className={`w-8 h-8 rounded-lg overflow-hidden shrink-0 ${BORDER}`}>
            <SlotPreview type={type} path={path} label={label} />
          </div>
          <span className="text-xs font-mono text-[#07090E] truncate max-w-[140px]">{baseName(path)}</span>
        </div>
        <div className="flex items-center gap-1 shrink-0">
          {onFit && (
            <button type="button" onClick={onFit} className={`${BTN_SEC} px-2 py-1 text-[10px]`}>
              {fitMode === 'contain' ? 'Sığdır' : 'Dolgu'}
            </button>
          )}
          <button type="button" onClick={onPick} className={`${BTN_SEC} px-2 py-1 text-[10px]`}>Değiştir</button>
          <button type="button" onClick={onClear} className="w-6 h-6 rounded-lg text-slate-400 hover:text-red-500 flex items-center justify-center cursor-pointer" title="Kaldır">
            <AppIcon name="close" className="w-3 h-3" />
          </button>
        </div>
      </div>
    ) : (
      <button
        type="button"
        onClick={onPick}
        className="w-full py-2.5 rounded-xl border border-dashed border-[#0A192F]/40 bg-[#0A192F]/5 hover:bg-[#0A192F]/10 text-[#0A192F] font-medium text-xs cursor-pointer flex items-center justify-center gap-1.5"
      >
        <AppIcon name="plus" className="w-3.5 h-3.5" />
        <span>Görsel / Video Yükle</span>
      </button>
    )}
  </div>
)

export { ResultPlayer } from './StudioResultPlayer'
