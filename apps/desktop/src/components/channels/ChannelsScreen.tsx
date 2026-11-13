import { useState, useMemo, useEffect, useRef, type FC, type FormEvent } from 'react'
import { useFlowStore } from '../../store/flowStore'
import type { RealVideoItem } from '../../store/flowTypes'
import { toSafeAssetUrl, secureInvoke } from '../../lib/securityGuard'
import { DraggableChannelCard, type Position } from './DraggableChannelCard'
import { ChannelTrendChart } from './charts/ChannelTrendChart'
import { ChannelDistributionChart, ViralMultiplierCard, ViewTierDistributionCard } from './charts/ChannelDistributionChart'
import { resolveChannelAvatar, formatCount, deriveFallbackAnalytics } from './channelMetadata'
import { deriveGlobalViralPrototypes } from './globalPrototypes'
import { ShortsProductionStudio, resolveTemplateMode } from './ShortsProductionStudio'
import { getIpcClient } from '../../lib/ipc'
import {
  getEventBridge,
  type JobCancelledEvent,
  type JobCompletedEvent,
  type JobFailedEvent,
  type JobProgressEvent,
} from '../../lib/events'
import { parseProblemDetails } from '../../lib/problemDetails'
import { AppIcon } from '../ui/AppIcon'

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
}

const B_SEP = 'border-zinc-100 dark:border-zinc-800'
const B_BOX = 'border-zinc-200 dark:border-zinc-800'
const BG_CARD = 'bg-white dark:bg-zinc-900'
const TXT_MAIN = 'text-zinc-900 dark:text-zinc-100'
const BG_ACT = `${BG_CARD} ${TXT_MAIN}`
const CARD_CLS = `p-5 rounded-2xl border ${B_BOX} ${BG_CARD} shadow-xs`
const CARD_916 = 'relative w-48 sm:w-52 aspect-[9/16] shrink-0 rounded-2xl'
const BADGE_BASE = 'px-2 py-0.5 rounded text-[10px] font-bold border'
const BADGE_BLUE = 'bg-blue-500/10 text-blue-600 dark:text-blue-400 border-blue-500/20'
const BADGE_CYAN = 'bg-cyan-500/10 text-cyan-600 dark:text-cyan-400 border-cyan-500/20'
const TAB_BLUE = 'border-blue-500 text-blue-500 bg-blue-50/40 dark:bg-blue-950/20'
const TAB_CYAN = 'border-cyan-500 text-cyan-500 bg-cyan-50/40 dark:bg-cyan-950/20'
const INP_CLS = `w-full px-3 py-2 rounded-xl bg-white dark:bg-zinc-800 border ${B_BOX} text-xs ${TXT_MAIN} placeholder-zinc-400 focus:outline-none`
const BTN_PAGE = `px-2 py-1 rounded-lg border ${B_BOX} disabled:opacity-40 cursor-pointer text-xs`
const BTN_DARK = `w-full py-2 px-3 rounded-xl text-xs font-semibold bg-zinc-900 dark:bg-zinc-100 dark:text-zinc-900 text-white shadow-xs cursor-pointer inline-flex items-center justify-center gap-1.5`
const BTN_OUT = `px-3 py-1.5 rounded-xl text-xs font-medium ${BG_CARD} border ${B_BOX} cursor-pointer`

const PAGE_SZ = 10
const PROTO_SZ = 6

const tplApi = (method: 'GET' | 'POST' | 'DELETE', chId: string, sub = '', body?: unknown) =>
  getIpcClient().proxyRequest(method, `/api/v1/channels/${chId}/templates${sub}`, body)

const openDlg = (title: string, extensions: string[]) =>
  secureInvoke<string | null>('plugin:dialog|open', { options: { title, filters: [{ name: title, extensions }], multiple: false } })

const Pager: FC<{ page: number; total: number; count: number; onPrev: () => void; onNext: () => void }> = ({ page, total, count, onPrev, onNext }) =>
  total > 1 ? (
    <div className={`flex items-center justify-between pt-2 border-t ${B_SEP} text-xs font-mono text-zinc-500`}>
      <span>Sayfa {page} / {total} ({count})</span>
      <div className="flex items-center gap-1">
        <button type="button" disabled={page <= 1} onClick={onPrev} className={BTN_PAGE}>← Önceki</button>
        <button type="button" disabled={page >= total} onClick={onNext} className={BTN_PAGE}>Sonraki →</button>
      </div>
    </div>
  ) : null

const VideoPerformanceTable: FC<{
  title: string
  subtitle: string
  countLabel: string
  badgeText: string
  badgeColor: 'blue' | 'cyan'
  videos: RealVideoItem[]
  isLoading: boolean
  emptyMessage: string
  onCloneAsTemplate?: (video: RealVideoItem) => void
}> = ({ title, subtitle, countLabel, badgeText, badgeColor, videos, isLoading, emptyMessage, onCloneAsTemplate }) => {
  const [sort, setSort] = useState<'top' | 'recent' | 'outliers'>('top')
  const [q, setQ] = useState('')
  const [page, setPage] = useState(1)
  const isBlue = badgeColor === 'blue'
  const bCls = isBlue ? BADGE_BLUE : BADGE_CYAN
  const avg = useMemo(() => (videos.length ? videos.reduce((s, v) => s + (v.view_count ?? 0), 0) / videos.length : 0), [videos])
  const list = useMemo(() => {
    const s = q.trim().toLowerCase()
    const f = s ? videos.filter((v) => v.title.toLowerCase().includes(s)) : [...videos]
    const out = sort === 'outliers' ? f.filter((v) => (v.view_count ?? 0) >= avg) : f
    return sort === 'recent' ? out : out.sort((a, b) => (b.view_count ?? 0) - (a.view_count ?? 0))
  }, [videos, q, sort, avg])

  const total = Math.max(1, Math.ceil(list.length / PAGE_SZ))
  const slice = list.slice((Math.min(page, total) - 1) * PAGE_SZ, Math.min(page, total) * PAGE_SZ)

  return (
    <div className={`${CARD_CLS} space-y-3`}>
      <div className={`flex items-center justify-between pb-2.5 border-b ${B_SEP}`}>
        <div className="flex items-center gap-2">
          <div className={`w-7 h-7 rounded-lg flex items-center justify-center ${bCls}`}><AppIcon name={isBlue ? 'film' : 'bolt'} className="w-4 h-4" /></div>
          <div><h3 className={`text-sm font-bold ${TXT_MAIN}`}>{title}</h3><p className="text-[11px] text-zinc-500">{subtitle}</p></div>
        </div>
        <span className={`text-[10px] px-2 py-0.5 rounded-full font-mono border ${bCls}`}>{countLabel}</span>
      </div>
      {videos.length > 0 && (
        <div className="flex items-center justify-between gap-2">
          <div className={`inline-flex p-1 rounded-xl bg-zinc-100 dark:bg-zinc-800 border ${B_BOX}`}>
            {(['top', 'recent', 'outliers'] as const).map((id) => (
              <button key={id} type="button" onClick={() => { setSort(id); setPage(1) }} className={`px-2 py-0.5 rounded-lg text-[11px] font-semibold cursor-pointer ${sort === id ? `${BG_ACT} shadow-2xs` : 'text-zinc-500'}`}>{id === 'top' ? 'Popüler' : id === 'recent' ? 'Son' : 'Outlier'}</button>
            ))}
          </div>
          <input type="text" value={q} onChange={(e) => { setQ(e.target.value); setPage(1) }} placeholder="Ara..." className={`${INP_CLS} !w-36 !py-1`} />
        </div>
      )}
      {isLoading ? <div className="p-6 text-center text-xs text-zinc-500 font-mono">Veriler çekiliyor...</div> : !list.length ? <div className={`p-6 rounded-xl border border-dashed ${B_BOX} text-center text-xs text-zinc-500`}>{emptyMessage}</div> : (
        <>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead><tr className={`border-b ${B_BOX} text-zinc-500 uppercase text-[10px]`}>{['#', 'Tip', 'Başlık', 'Tarih', 'İzlenme', 'Çarpan', 'Link'].map((h, i) => <th key={h} className={`py-1.5 px-2 ${i >= 4 ? 'text-right' : ''}`}>{h}</th>)}</tr></thead>
              <tbody className={`divide-y ${B_SEP}`}>
                {slice.map((v, i) => (
                  <tr key={v.id || i} className="hover:bg-zinc-50/80 dark:hover:bg-zinc-800/40 [&_td]:py-1.5 [&_td]:px-2">
                    <td className="text-zinc-400 font-mono">{i + 1}</td>
                    <td><span className={`${BADGE_BASE} ${bCls}`}>{badgeText}</span></td>
                    <td className={`font-medium ${TXT_MAIN} max-w-xs truncate`}>{v.title}</td>
                    <td className="text-zinc-500 text-[11px]">{v.published_text || (v.days_ago != null ? `${v.days_ago}g` : '-')}</td>
                    <td className={`text-right font-bold font-mono ${TXT_MAIN}`}>{v.view_count != null ? formatCount(v.view_count) : '-'}</td>
                    <td className="text-right font-mono">{avg > 0 && v.view_count ? <span className="text-[10px] font-bold text-emerald-600">{(v.view_count / avg).toFixed(1)}x</span> : '-'}</td>
                    <td className="text-right">
                      {v.url ? (
                        <div className="inline-flex items-center justify-end gap-1.5">
                          <a href={v.url} target="_blank" rel="noreferrer" className={`hover:underline font-semibold text-[11px] ${isBlue ? 'text-blue-600' : 'text-cyan-600'}`}>İzle ↗</a>
                          {onCloneAsTemplate && (
                            <button type="button" onClick={() => onCloneAsTemplate(v)} className="px-1.5 py-0.5 rounded bg-cyan-500/15 text-cyan-600 dark:text-cyan-400 border border-cyan-500/30 text-[10px] font-bold hover:bg-cyan-500/25 cursor-pointer">
                              Şablon Çıkart
                            </button>
                          )}
                        </div>
                      ) : '-'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pager page={Math.min(page, total)} total={total} count={list.length} onPrev={() => setPage((p) => Math.max(1, p - 1))} onNext={() => setPage((p) => Math.min(total, p + 1))} />
        </>
      )}
    </div>
  )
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
export type TemplateMode = 'blueprint' | 'broll'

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
}

export interface SubtitleStyleConfig {
  font: 'impact' | 'sans' | 'serif' | 'mono' | 'pop'
  size: 'sm' | 'md' | 'lg' | 'xl'
  color: string
  yPct: number
  bgMode: 'box' | 'outline'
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
  subtitleCues?: { index: number; start_sec: number; end_sec: number; text: string }[]
  voiceId?: string
  audioPath?: string
  renderedOutputPath?: string
  audioMix?: { template: number; voice: number; speed: number }
  targetAudience?: string
  viralFormula?: string
  pacingCadence?: string
  subtitleStyle?: SubtitleStyleConfig
  mode?: TemplateMode
  renderedAt?: number
  hasOriginalAudio?: boolean
  autoDucking?: boolean
}

const mapTpl = (t: Record<string, unknown>, chId: string, dur = 15): ChannelShortsTemplate => ({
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
  audioPath: String(t.audio_path || t.audioPath || ''),
  renderedOutputPath: String(t.rendered_output_path || t.renderedOutputPath || ''),
  targetAudience: typeof t.target_audience === 'string' ? t.target_audience : undefined,
  viralFormula: typeof t.viral_formula === 'string' ? t.viral_formula : undefined,
  pacingCadence: typeof t.pacing_cadence === 'string' ? t.pacing_cadence : undefined,
  subtitleStyle: (t.subtitle_style || t.subtitleStyle) as SubtitleStyleConfig | undefined,
  hasOriginalAudio: typeof t.has_original_audio === 'boolean' ? t.has_original_audio : (typeof t.hasOriginalAudio === 'boolean' ? t.hasOriginalAudio : undefined),
  autoDucking: typeof t.auto_ducking === 'boolean' ? t.auto_ducking : (typeof t.autoDucking === 'boolean' ? t.autoDucking : undefined),
})

const DEFAULT_VOICES = [
  { voice_id: '21m00Tcm4TlvDq8ikWAM', name: 'Rachel' },
  { voice_id: 'pNInz6obpgDQGcFmaJgB', name: 'Adam' },
  { voice_id: 'EXAVITQu4vr4xnSDxMaL', name: 'Bella' },
  { voice_id: 'ErXwobaYiN019PkySvjV', name: 'Antoni' },
]

const defaultSlots = (dur = 15): TemplateSlotItem[] => [
  { slot_id: 'slot_1', label: 'Kanca', media_type: 'image', media_path: '', start_sec: 0, end_sec: 4, layout: 'fullscreen', transition: 'zoom', motionEffect: 'zoom_in', keepTemplateAudio: true },
  { slot_id: 'slot_2', label: 'Gövde', media_type: 'video', media_path: '', start_sec: 4, end_sec: 11, layout: 'fullscreen', transition: 'crossfade', motionEffect: 'zoom_out', keepTemplateAudio: true },
  { slot_id: 'slot_3', label: 'Kapanış', media_type: 'image', media_path: '', start_sec: 11, end_sec: dur, layout: 'fullscreen', transition: 'whip', motionEffect: 'pulse', keepTemplateAudio: true },
]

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

const FALLBACK_SUBTITLE_STYLE: SubtitleStyleConfig = { font: 'sans', size: 'md', color: '#FFFFFF', yPct: 75, bgMode: 'outline' }

const SUBTITLE_THEMES: Record<string, SubtitleStyleConfig> = {
  hormozi_yellow_caps: { font: 'impact', size: 'xl', color: '#FFE600', yPct: 80, bgMode: 'outline' },
  cinematic_minimal: { font: 'serif', size: 'md', color: '#FFFFFF', yPct: 82, bgMode: 'outline' },
  bold_contrast: { font: 'pop', size: 'lg', color: '#00F0FF', yPct: 50, bgMode: 'box' },
  karaoke_highlight: { font: 'pop', size: 'lg', color: '#00FF66', yPct: 50, bgMode: 'outline' },
  clean_modern: { font: 'sans', size: 'md', color: '#FFFFFF', yPct: 78, bgMode: 'box' },
  story_narrative: { font: 'serif', size: 'lg', color: '#FFFFFF', yPct: 75, bgMode: 'outline' },
}

const themeToSubtitleStyle = (theme?: string): SubtitleStyleConfig =>
  (theme ? SUBTITLE_THEMES[theme] : undefined) ?? FALLBACK_SUBTITLE_STYLE

const DEFAULT_NLE_PRESETS: NlePresetBlueprint[] = []

const ShortsTemplateCard: FC<{
  template: ChannelShortsTemplate
  onSelect: (tpl: ChannelShortsTemplate) => void
  onDelete: (id: string) => void
}> = ({ template, onSelect, onDelete }) => {
  const vRef = useRef<HTMLVideoElement>(null)
  const [hasErr, setHasErr] = useState(false)
  const setLoaded = () => { if (vRef.current && vRef.current.currentTime === 0) vRef.current.currentTime = 0.05 }

  return (
    <div
      onClick={() => onSelect(template)}
      onMouseEnter={() => { if (vRef.current && !hasErr) void vRef.current.play().catch(() => {}) }}
      onMouseLeave={() => { if (vRef.current) { vRef.current.pause(); vRef.current.currentTime = 0.05 } }}
      style={{ transform: 'perspective(800px) rotateY(-6deg)' }}
      className={`${CARD_916} overflow-hidden bg-zinc-950 border border-zinc-800 hover:border-cyan-400 hover:scale-[1.02] hover:[transform:none] cursor-pointer group select-none transition-all`}
    >
      <video ref={vRef} src={toSafeAssetUrl(template.filePath) || undefined} className="w-full h-full object-cover" muted loop playsInline preload="metadata" onLoadedData={setLoaded} onLoadedMetadata={setLoaded} onError={() => setHasErr(true)} />
      {hasErr && (
        <div className="absolute inset-0 bg-zinc-900 flex flex-col items-center justify-center p-3 text-center">
          <AppIcon name="film" className="w-6 h-6 text-cyan-400 mb-1" />
          <span className="text-[11px] font-bold text-white truncate">{template.title}</span>
          <span className="text-[9px] font-mono text-zinc-400">{template.durationSec || 15}s</span>
        </div>
      )}
      <div className="absolute top-2 inset-x-2 flex items-center justify-between z-10">
        <span className="px-2 py-0.5 rounded bg-black/75 text-[10px] font-mono font-bold text-cyan-400 border border-cyan-500/30">9:16</span>
        <button type="button" onClick={(e) => { e.stopPropagation(); onDelete(template.id) }} className="w-6 h-6 rounded-full bg-black/75 text-zinc-400 hover:text-white flex items-center justify-center opacity-0 group-hover:opacity-100 cursor-pointer" aria-label="Kaldır">
          <AppIcon name="close" className="w-3 h-3" />
        </button>
      </div>
      <div className="absolute inset-x-0 bottom-0 p-2.5 bg-black/80 pointer-events-none">
        <h5 className="text-xs font-bold text-white truncate">{template.title}</h5>
        <span className="text-[10px] font-mono text-zinc-400">{template.durationSec || 15}s</span>
      </div>
    </div>
  )
}

const AddShortsTemplateCard: FC<{ onClick: () => void; disabled?: boolean }> = ({ onClick, disabled }) => (
  <button
    type="button"
    onClick={onClick}
    disabled={disabled}
    style={{ transform: 'perspective(800px) rotateY(-6deg)' }}
    className={`${CARD_916} border-2 border-dashed ${B_BOX} flex flex-col items-center justify-center p-4 cursor-pointer`}
  >
    <div className="w-10 h-10 rounded-full border border-zinc-400 flex items-center justify-center text-xl text-zinc-500">+</div>
    <span className="text-xs font-bold font-mono mt-3">+ ŞABLON</span>
  </button>
)

const ProtoCard: FC<{
  proto: ReturnType<typeof deriveGlobalViralPrototypes>[number]
  onOpenStudio: () => void
}> = ({ proto, onOpenStudio }) => {
  const isShort = proto.format === 'short'
  return (
    <div className={`p-3.5 rounded-xl border ${B_BOX} ${BG_CARD} flex flex-col justify-between space-y-2.5 ${isShort ? 'hover:border-cyan-400' : 'hover:border-blue-400'}`}>
      <div className="space-y-1.5">
        <div className="flex items-center justify-between text-[11px]">
          <span className={`${BADGE_BASE} font-mono ${isShort ? BADGE_CYAN : BADGE_BLUE}`}>{isShort ? 'SHORTS' : 'VİDEO'}</span>
          <span className="font-mono text-zinc-500 font-bold text-[10px]">SKOR: {proto.viralScore}</span>
        </div>
        <h4 className={`text-xs font-bold ${TXT_MAIN} truncate`} title={proto.globalTitle}>{proto.globalTitle}</h4>
        <div className={`flex items-center gap-1.5 text-[10px] font-mono text-zinc-500 border-b ${B_SEP} pb-1.5`}>
          <span>{proto.globalViewsFormatted} • {proto.durationText}</span>
          <span className="text-cyan-600">{proto.retentionBadge}</span>
        </div>
        <div className={`p-2 rounded-lg ${TAB_BLUE} border text-[11px]`}>
          <p className={`font-bold ${TXT_MAIN} truncate`}>{proto.prototypeTitle}</p>
          <p className="text-zinc-500 italic line-clamp-1">&ldquo;{proto.prototypeHook}&rdquo;</p>
        </div>
      </div>
      <div>
        <button type="button" onClick={onOpenStudio} className={`${BTN_DARK} w-full`}>
          <span>Şablon Seç & Stüdyoda Üret</span>
          <AppIcon name="right" className="w-3 h-3" />
        </button>
      </div>
    </div>
  )
}

const WORKSPACE_TABS = [
  ['prototypes', 'Prototip'],
  ['analytics', 'Analitik'],
  ['tables', 'Tablolar'],
  ['templates', 'Şablonlar'],
] as const

const TimeFilterBar: FC<{
  value: '1_month' | '1_year' | 'all'
  onChange: (val: '1_month' | '1_year' | 'all') => void
}> = ({ value, onChange }) => (
  <div className={`flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-3 rounded-2xl ${BG_CARD} border ${B_BOX}`}>
    <span className={`text-xs font-bold ${TXT_MAIN}`}>Zaman Aralığı</span>
    <div className={`inline-flex items-center p-1 rounded-xl bg-zinc-100 dark:bg-zinc-800 border ${B_BOX}`}>
      {([['1_month', 'Son 1 Ay'], ['1_year', 'Son 1 Yıl'], ['all', 'Tümü']] as const).map(([id, label]) => (
        <button
          key={id}
          type="button"
          onClick={() => onChange(id)}
          className={`px-3 py-1 rounded-lg text-xs font-semibold cursor-pointer ${value === id ? `${BG_ACT} shadow-xs` : 'text-zinc-500'}`}
        >
          {label}
        </button>
      ))}
    </div>
  </div>
)

export const ChannelsScreen: FC = () => {
  const {
    channels,
    activeChannelId,
    isChannelsLoading,
    isChannelResearching,
    channelIdeas,
    channelLiveStats,
    isLiveStatsLoading,
    selectChannel,
    createChannel,
    deleteChannel,
    fetchChannelLiveStats,
    researchChannelContent,
    addToast,
  } = useFlowStore()

  const [isCreating, setIsCreating] = useState(false)
  const [name, setName] = useState('')
  const [channelUrl, setChannelUrl] = useState('')
  const [description, setDescription] = useState('')
  const [query, setQuery] = useState('')
  const [positions, setPositions] = useState<Record<string, Position>>({})
  const [channelProfile, setChannelProfile] = useState<ChannelProfileData | null>(null)
  const [isProfileLoading, setIsProfileLoading] = useState(false)
  const [isEditingProfile, setIsEditingProfile] = useState(false)
  const [editProfileForm, setEditProfileForm] = useState<Partial<ChannelProfileData>>({})
  const [tplAiMode, setTplAiMode] = useState<'llm' | 'fallback' | 'llm_failed' | undefined>(undefined)
  const [tplAiNotice, setTplAiNotice] = useState<string | undefined>(undefined)
  const [deskImgFailed, setDeskImgFailed] = useState(false)
  const [timeCategory, setTimeCategory] = useState<'1_month' | '1_year' | 'all'>('all')
  const [prototypeFormatFilter, setPrototypeFormatFilter] = useState<'all' | 'short' | 'video'>('all')
  const [prototypePage, setPrototypePage] = useState(1)
  const [activeWorkspaceTab, setActiveWorkspaceTab] = useState<'prototypes' | 'analytics' | 'tables' | 'templates'>('prototypes')

  const TPL_KEY = 'hustler_channel_shorts_templates_v2'
  const [channelShortsTemplates, setChannelShortsTemplates] = useState<Record<string, ChannelShortsTemplate[]>>(() => {
    try {
      const raw = localStorage.getItem(TPL_KEY)
      return raw ? (JSON.parse(raw) as Record<string, ChannelShortsTemplate[]>) : {}
    } catch {
      return {}
    }
  })
  const [isPickingFile, setIsPickingFile] = useState(false)
  const [selectedShortsTemplate, setSelectedShortsTemplate] = useState<ChannelShortsTemplate | null>(null)
  const [tplTopic, setTplTopic] = useState('')
  const [isAnalyzingTpl, setIsAnalyzingTpl] = useState(false)
  const [isRegeneratingSlot, setIsRegeneratingSlot] = useState(false)
  const [isSynthesizingVoice, setIsSynthesizingVoice] = useState(false)
  const [isRenderingTpl, setIsRenderingTpl] = useState(false)
  const [renderProfile, setRenderProfile] = useState<'DRAFT' | 'FINAL'>('FINAL')
  const [activeRenderJobId, setActiveRenderJobId] = useState<string | null>(null)
  const [renderProgress, setRenderProgress] = useState<number | null>(null)
  const [renderStep, setRenderStep] = useState<string>('')
  const [voices, setVoices] = useState(DEFAULT_VOICES)
  const [pendingProto, setPendingProto] = useState<{ title: string; hook: string } | null>(null)
  const [templateSubTab, setTemplateSubTab] = useState<'gallery' | 'extract'>('gallery')
  const [nlePresets, setNlePresets] = useState<NlePresetBlueprint[]>(DEFAULT_NLE_PRESETS)
  const [cloneShortUrl, setCloneShortUrl] = useState('')
  const [isCloningUrl, setIsCloningUrl] = useState(false)

  const tplFileRef = useRef<HTMLInputElement>(null)
  const slotFileRef = useRef<HTMLInputElement>(null)
  const pendingSlotRef = useRef<{ idx: number; zone: MediaZone }>({ idx: 0, zone: 'a' })
  const saveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  const saveTemplates = (updated: Record<string, ChannelShortsTemplate[]>) => {
    setChannelShortsTemplates(updated)
    try { localStorage.setItem(TPL_KEY, JSON.stringify(updated)) } catch { /* ignore */ }
  }

  const uploadChannelMedia = async (source: string | File): Promise<{ storedPath: string; durationSec?: number; hasOriginalAudio?: boolean }> => {
    if (!activeChannel) return { storedPath: typeof source === 'string' ? source : source.name }
    try {
      let payload: { filename: string; source_path?: string; content_base64?: string }
      if (typeof source === 'string') {
        payload = { filename: source.split(/[\\/]/).pop() || 'media.mp4', source_path: source }
      } else {
        const directPath = (source as File & { path?: string }).path
        if (directPath) {
          payload = { filename: source.name, source_path: directPath }
        } else {
          const b64 = await new Promise<string>((resolve) => {
            const reader = new FileReader()
            reader.onload = () => resolve(typeof reader.result === 'string' ? reader.result : '')
            reader.onerror = () => resolve('')
            reader.readAsDataURL(source)
          })
          payload = { filename: source.name, content_base64: b64 }
        }
      }
      const res = await getIpcClient().proxyRequest('POST', `/api/v1/channels/${activeChannel.id}/media-upload`, payload)
      const b = (res?.body ?? {}) as { stored_path?: string; duration_sec?: number; has_original_audio?: boolean }
      if (b.stored_path) return { storedPath: b.stored_path, durationSec: b.duration_sec, hasOriginalAudio: b.has_original_audio }
    } catch { /* fallback */ }
    if (typeof source === 'string') return { storedPath: source }
    return { storedPath: (source as File & { path?: string }).path || URL.createObjectURL(source) }
  }

  const handleCloneTemplateFromUrl = async (urlInput: string, customTitle?: string) => {
    const cleanUrl = urlInput.trim()
    if (!activeChannel || !cleanUrl || isCloningUrl) return
    setIsCloningUrl(true)
    try {
      const res = await tplApi('POST', activeChannel.id, '/from-url', {
        url: cleanUrl,
        title: customTitle || '',
        duration_sec: 18,
      })
      const b = (res?.body ?? {}) as { template?: Record<string, unknown> }
      const tpl = b.template
        ? mapTpl(b.template, activeChannel.id, 18)
        : mapTpl({ title: customTitle || 'Shorts Klon Şablonu', base_video_path: 'assets/video/hook.mp4', duration_sec: 18 }, activeChannel.id, 18)
      const nextList = [tpl, ...(channelShortsTemplates[activeChannel.id] || []).filter((t) => t.id !== tpl.id)]
      saveTemplates({ ...channelShortsTemplates, [activeChannel.id]: nextList })
      setCloneShortUrl('')
      setActiveWorkspaceTab('templates')
      setTplTopic(pendingProto ? `${pendingProto.title} — ${pendingProto.hook}` : tpl.title)
      setSelectedShortsTemplate(pendingProto ? { ...tpl, narrationScript: pendingProto.hook || tpl.narrationScript } : tpl)
      if (pendingProto) setPendingProto(null)
    } catch { /* fallback */ } finally {
      setIsCloningUrl(false)
    }
  }

  const updateActiveTemplate = (patch: Partial<ChannelShortsTemplate>) => {
    if (!activeChannel || !selectedShortsTemplate) return
    const nextTpl: ChannelShortsTemplate = { ...selectedShortsTemplate, ...patch }
    setSelectedShortsTemplate(nextTpl)
    saveTemplates({
      ...channelShortsTemplates,
      [activeChannel.id]: (channelShortsTemplates[activeChannel.id] || []).map((t) => (t.id === nextTpl.id ? nextTpl : t)),
    })
    if (saveTimerRef.current) clearTimeout(saveTimerRef.current)
    saveTimerRef.current = setTimeout(() => {
      void tplApi('POST', activeChannel.id, `/${nextTpl.id}/update`, {
        title: nextTpl.title,
        duration_sec: nextTpl.durationSec,
        slots: nextTpl.slots,
        narration_script: nextTpl.narrationScript,
        subtitle_cues: nextTpl.subtitleCues,
        voice_id: nextTpl.voiceId,
      })
    }, 400)
  }

  const createTemplateFromPicked = async (fileName: string, previewUrl: string) => {
    if (!activeChannel) return
    const title = (fileName.split(/[\\/]/).pop() || 'Shorts_Sablonu').replace(/\.[^/.]+$/, '').replace(/[_-]/g, ' ')
    const effectiveUrl = previewUrl || fileName
    let tpl = mapTpl({ title, base_video_path: effectiveUrl, duration_sec: 15 }, activeChannel.id)
    try {
      const res = await tplApi('POST', activeChannel.id, '', { title, base_video_path: effectiveUrl, duration_sec: 15 })
      const b = (res?.body ?? {}) as { template?: Record<string, unknown>; voices?: typeof DEFAULT_VOICES }
      if (b.voices?.length) setVoices(b.voices)
      if (b.template) tpl = { ...mapTpl(b.template, activeChannel.id), filePath: effectiveUrl }
    } catch { /* fallback */ }
    saveTemplates({ ...channelShortsTemplates, [activeChannel.id]: [tpl, ...(channelShortsTemplates[activeChannel.id] || [])] })
  }

  const handlePickShortsTemplate = async () => {
    if (!activeChannel) return
    setIsPickingFile(true)
    try {
      const selected = await openDlg('9:16 Shorts Şablonu', ['mp4', 'mov', 'webm', 'mkv'])
      if (selected && typeof selected === 'string') {
        const up = await uploadChannelMedia(selected)
        return await createTemplateFromPicked(selected, up.storedPath)
      }
    } catch { /* fallback */ } finally {
      setIsPickingFile(false)
    }
    tplFileRef.current?.click()
  }

  const setSlotMedia = (slotIdx: number, media_path = '', isVid = false, zone: MediaZone = 'a') => {
    if (!activeChannel || !selectedShortsTemplate) return
    const slots = [...(selectedShortsTemplate.slots?.length ? selectedShortsTemplate.slots : defaultSlots())]
    const type = isVid ? 'video' : 'image'
    slots[slotIdx] = {
      ...slots[slotIdx],
      ...(zone === 'b' ? { media_type_b: type, media_path_b: media_path } : { media_type: type, media_path }),
    }
    updateActiveTemplate({ slots })
    void tplApi('POST', activeChannel.id, `/${selectedShortsTemplate.id}/update`, { slots })
  }

  const handlePickSlotMedia = async (slotIdx: number, zone: MediaZone = 'a') => {
    if (!activeChannel || !selectedShortsTemplate) return
    pendingSlotRef.current = { idx: slotIdx, zone }
    try {
      const selected = await openDlg('Medya Seçin', ['png', 'jpg', 'jpeg', 'webp', 'mp4', 'mov', 'webm'])
      if (selected && typeof selected === 'string') {
        const up = await uploadChannelMedia(selected)
        return setSlotMedia(slotIdx, up.storedPath, /\.(mp4|mov|webm|mkv)$/i.test(selected), zone)
      }
    } catch { /* fallback */ }
    slotFileRef.current?.click()
  }

  const handleAnalyzeTemplate = async (slotCount?: number) => {
    if (!activeChannel || !selectedShortsTemplate || isAnalyzingTpl) return
    setIsAnalyzingTpl(true)
    const topic = tplTopic || selectedShortsTemplate.title
    try {
      const res = await tplApi('POST', activeChannel.id, `/${selectedShortsTemplate.id}/analyze`, {
        topic,
        tone: 'energetic',
        slot_count: slotCount && slotCount > 0 ? slotCount : null,
      })
      const b = (res?.body ?? {}) as {
        template?: Record<string, unknown>
        narration_script?: string
        subtitle_cues?: ChannelShortsTemplate['subtitleCues']
        target_audience?: string
        viral_formula?: string
        pacing_cadence?: string
        ai_mode?: 'llm' | 'fallback' | 'llm_failed'
        ai_notice?: string
      }
      if (b.ai_mode) setTplAiMode(b.ai_mode)
      if (b.ai_notice) setTplAiNotice(b.ai_notice)
      if (b.template) {
        const mapped = mapTpl(b.template, activeChannel.id, selectedShortsTemplate.durationSec)
        updateActiveTemplate({
          ...mapped,
          filePath: selectedShortsTemplate.filePath || mapped.filePath,
          targetAudience: b.target_audience || mapped.targetAudience,
          viralFormula: b.viral_formula || mapped.viralFormula,
          pacingCadence: b.pacing_cadence || mapped.pacingCadence,
        })
      } else {
        updateActiveTemplate({
          narrationScript: b.narration_script || `${topic} analizi ve kurgu akışı.`,
          subtitleCues: b.subtitle_cues,
          targetAudience: b.target_audience,
          viralFormula: b.viral_formula,
          pacingCadence: b.pacing_cadence,
        })
      }
    } catch { /* fallback */ } finally {
      setIsAnalyzingTpl(false)
    }
  }

  const handleRegenerateSlot = async (slotIdx: number, instruction?: string) => {
    if (!activeChannel || !selectedShortsTemplate || isRegeneratingSlot) return
    setIsRegeneratingSlot(true)
    try {
      const res = await tplApi('POST', activeChannel.id, `/${selectedShortsTemplate.id}/regenerate-slot`, {
        slot_index: slotIdx,
        topic: tplTopic || selectedShortsTemplate.title,
        instruction: instruction || '',
      })
      const b = (res?.body ?? {}) as {
        template?: Record<string, unknown>
        ai_mode?: 'llm' | 'fallback' | 'llm_failed'
        ai_notice?: string
      }
      if (b.ai_mode) setTplAiMode(b.ai_mode)
      if (b.ai_notice) setTplAiNotice(b.ai_notice)
      if (b.template) {
        const mapped = mapTpl(b.template, activeChannel.id, selectedShortsTemplate.durationSec)
        updateActiveTemplate({
          slots: mapped.slots,
          narrationScript: mapped.narrationScript,
          subtitleCues: mapped.subtitleCues,
        })
      }
    } catch { /* fallback */ } finally {
      setIsRegeneratingSlot(false)
    }
  }

  const handleSynthesizeVoice = async () => {
    if (!activeChannel || !selectedShortsTemplate || isSynthesizingVoice) return
    setIsSynthesizingVoice(true)
    try {
      const res = await tplApi('POST', activeChannel.id, `/${selectedShortsTemplate.id}/tts`, {
        narration_script: selectedShortsTemplate.narrationScript || selectedShortsTemplate.title,
        voice_id: selectedShortsTemplate.voiceId || DEFAULT_VOICES[0].voice_id,
        subtitle_style: selectedShortsTemplate.subtitleStyle,
      })
      const b = (res?.body ?? {}) as { audio_path?: string }
      if (b.audio_path) updateActiveTemplate({ audioPath: b.audio_path })
    } catch { /* fallback */ } finally {
      setIsSynthesizingVoice(false)
    }
  }

  const updateActiveTemplateRef = useRef(updateActiveTemplate)
  updateActiveTemplateRef.current = updateActiveTemplate
  const addToastRef = useRef(addToast)
  addToastRef.current = addToast
  const activeRenderJobIdRef = useRef<string | null>(null)
  activeRenderJobIdRef.current = activeRenderJobId
  const isRenderingTplRef = useRef<boolean>(false)
  isRenderingTplRef.current = isRenderingTpl
  const selectedTemplateIdRef = useRef<string | null>(null)
  selectedTemplateIdRef.current = selectedShortsTemplate?.id ?? null

  useEffect(() => {
    let active = true
    let unlisten: (() => void) | undefined
    const resetRenderState = () => {
      activeRenderJobIdRef.current = null
      isRenderingTplRef.current = false
      setIsRenderingTpl(false)
      setActiveRenderJobId(null)
      setRenderProgress(null)
      setRenderStep('')
    }
    const matchesActiveJob = (jobId: string, evt: unknown): boolean => {
      if (activeRenderJobIdRef.current) return jobId === activeRenderJobIdRef.current
      if (!isRenderingTplRef.current || !selectedTemplateIdRef.current) return false
      const tplId = (evt as { template_id?: string }).template_id
      if (tplId && tplId === selectedTemplateIdRef.current) {
        if (jobId) {
          activeRenderJobIdRef.current = jobId
          setActiveRenderJobId(jobId)
        }
        return true
      }
      return false
    }

    void getEventBridge()
      .onEvent((event) => {
        if (!active) return
        if (event.type === 'job_progress') {
          const evt = event as JobProgressEvent
          if (!matchesActiveJob(evt.job_id, evt)) return
          setRenderProgress(evt.progress)
          if (evt.step) setRenderStep(evt.step)
        } else if (event.type === 'job_completed') {
          const evt = event as JobCompletedEvent
          if (!matchesActiveJob(evt.job_id, evt)) return
          if (evt.output_path) {
            updateActiveTemplateRef.current({ renderedOutputPath: evt.output_path, renderedAt: Date.now() })
          }
          resetRenderState()
        } else if (event.type === 'job_failed') {
          const evt = event as JobFailedEvent
          if (!matchesActiveJob(evt.job_id, evt)) return
          const msg = typeof evt.error === 'string'
            ? evt.error
            : evt.error?.detail || 'FFmpeg render işlemi başarısız oldu.'
          addToastRef.current({ title: 'Render Başarısız', message: msg, code: 'ERR_RENDER' })
          resetRenderState()
        } else if (event.type === 'job_cancelled') {
          const evt = event as JobCancelledEvent
          if (!matchesActiveJob(evt.job_id, evt)) return
          addToastRef.current({ title: 'Render İptal Edildi', message: 'Dışa aktarma işlemi durduruldu.', code: 'JOB_CANCELLED' })
          resetRenderState()
        }
      })
      .then((fn) => {
        if (active) unlisten = fn
        else fn()
      })

    return () => {
      active = false
      unlisten?.()
    }
  }, [])

  const handleRenderTemplate = async () => {
    if (!activeChannel || !selectedShortsTemplate || isRenderingTpl) return
    isRenderingTplRef.current = true
    setIsRenderingTpl(true)
    try {
      const res = await tplApi('POST', activeChannel.id, `/${selectedShortsTemplate.id}/render-job`, {
        narration_script: selectedShortsTemplate.narrationScript || selectedShortsTemplate.title,
        voice_id: selectedShortsTemplate.voiceId || DEFAULT_VOICES[0].voice_id,
        profile: renderProfile,
        mode: resolveTemplateMode(selectedShortsTemplate),
        subtitle_style: selectedShortsTemplate.subtitleStyle,
        original_audio: selectedShortsTemplate.hasOriginalAudio ?? true,
        auto_ducking: selectedShortsTemplate.autoDucking ?? true,
        template_volume: selectedShortsTemplate.audioMix?.template ?? 80,
        voice_volume: selectedShortsTemplate.audioMix?.voice ?? 100,
      })
      if (!res || res.status >= 400) {
        const err = parseProblemDetails(res)
        addToast({ title: 'Render Başarısız', message: err.message, code: err.code })
        isRenderingTplRef.current = false
        setIsRenderingTpl(false)
        return
      }
      const b = (res.body ?? {}) as {
        job_id?: string
        progress?: number
        audio_path?: string
        rendered_output_path?: string
      }
      if (b.audio_path) updateActiveTemplate({ audioPath: b.audio_path })
      if (b.job_id) {
        if (isRenderingTplRef.current) {
          activeRenderJobIdRef.current = b.job_id
          setActiveRenderJobId(b.job_id)
          setRenderProgress((prev) => (prev !== null ? prev : (b.progress ?? 5)))
          setRenderStep((prev) => prev || 'Render başlatıldı')
        }
      } else if (b.rendered_output_path) {
        updateActiveTemplate({ renderedOutputPath: b.rendered_output_path, renderedAt: Date.now() })
        isRenderingTplRef.current = false
        setIsRenderingTpl(false)
      } else {
        isRenderingTplRef.current = false
        setIsRenderingTpl(false)
      }
    } catch (err: unknown) {
      const parsed = parseProblemDetails(err)
      addToast({ title: 'Render Başarısız', message: parsed.message, code: parsed.code })
      activeRenderJobIdRef.current = null
      isRenderingTplRef.current = false
      setIsRenderingTpl(false)
      setActiveRenderJobId(null)
    }
  }

  const handleCancelTemplateRender = async () => {
    const jobId = activeRenderJobIdRef.current || activeRenderJobId
    if (!jobId) return
    try {
      await getIpcClient().proxyRequest('POST', `/api/v1/jobs/${jobId}/cancel`)
    } catch {
      /* ignore cancel request errors */
    }
    activeRenderJobIdRef.current = null
    isRenderingTplRef.current = false
    setIsRenderingTpl(false)
    setActiveRenderJobId(null)
    setRenderProgress(null)
    setRenderStep('')
  }

  const handleDeleteShortsTemplate = (tplId: string) => {
    if (!activeChannel) return
    if (selectedShortsTemplate?.id === tplId) setSelectedShortsTemplate(null)
    saveTemplates({
      ...channelShortsTemplates,
      [activeChannel.id]: (channelShortsTemplates[activeChannel.id] || []).filter((t) => t.id !== tplId),
    })
    void tplApi('DELETE', activeChannel.id, `/${tplId}`)
  }

  const handlePositionChange = (id: string, pos: Position) => setPositions((p) => ({ ...p, [id]: pos }))

  const activeChannel = channels.find((c) => c.id === activeChannelId) ?? null
  const liveStats = activeChannel ? channelLiveStats[activeChannel.id] : null

  const loadChannelProfile = async (channelId: string, refresh = false) => {
    setIsProfileLoading(true)
    try {
      const endpoint = refresh
        ? `/api/v1/channels/${channelId}/profile/refresh`
        : `/api/v1/channels/${channelId}/profile`
      const res = await getIpcClient().proxyRequest(refresh ? 'POST' : 'GET', endpoint)
      if (res?.body) {
        const prof = res.body as unknown as ChannelProfileData
        setChannelProfile(prof)
        setEditProfileForm(prof)
      }
    } catch {
      /* ignore */
    } finally {
      setIsProfileLoading(false)
    }
  }

  const handleSaveProfileOverride = async () => {
    if (!activeChannel) return
    setIsProfileLoading(true)
    try {
      const res = await getIpcClient().proxyRequest('POST', `/api/v1/channels/${activeChannel.id}/profile`, {
        niche_label: editProfileForm.niche_label?.trim(),
        content_style: editProfileForm.content_style?.trim(),
        audience: editProfileForm.audience?.trim(),
        tone: editProfileForm.tone?.trim(),
      })
      if (res?.body) {
        const prof = res.body as unknown as ChannelProfileData
        setChannelProfile(prof)
        setEditProfileForm(prof)
      }
      setIsEditingProfile(false)
    } catch {
      /* ignore */
    } finally {
      setIsProfileLoading(false)
    }
  }

  useEffect(() => {
    if (activeChannel) {
      setDeskImgFailed(false)
      setIsEditingProfile(false)
      void loadChannelProfile(activeChannel.id)

      if (!channelLiveStats[activeChannel.id]) void fetchChannelLiveStats(activeChannel.id)
      void tplApi('GET', activeChannel.id)
        .then((res) => {
          const b = (res?.body ?? {}) as { templates?: Record<string, unknown>[]; presets?: NlePresetBlueprint[]; voices?: typeof DEFAULT_VOICES }
          if (b.voices?.length) setVoices(b.voices)
          if (Array.isArray(b.presets) && b.presets.length) {
            setNlePresets(b.presets)
          }
          if (Array.isArray(b.templates) && b.templates.length) {
            const mapped = b.templates.map((t) => mapTpl(t, activeChannel.id))
            setChannelShortsTemplates((prev) => ({
              ...prev,
              [activeChannel.id]: prev[activeChannel.id]?.length ? prev[activeChannel.id] : mapped,
            }))
          }
        })
        .catch(() => {})
    }
  }, [activeChannel?.id, liveStats])

  const handleCreateSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (!name.trim() || !channelUrl.trim()) return
    if (await createChannel({ name: name.trim(), channel_url: channelUrl.trim(), description: description.trim() })) {
      setName('')
      setChannelUrl('')
      setDescription('')
      setIsCreating(false)
    }
  }

  const handleResearchSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (!activeChannel || !query.trim() || isChannelResearching) return
    setPrototypePage(1)
    await researchChannelContent(activeChannel.id, query.trim())
  }

  const rawLongVideos: RealVideoItem[] = useMemo(() => (liveStats?.videos || []).map((v) => ({ ...v, type: 'video' })), [liveStats])
  const rawShortVideos: RealVideoItem[] = useMemo(() => (liveStats?.shorts || []).map((s) => ({ ...s, type: 'short' })), [liveStats])

  const byTime = (list: RealVideoItem[]) => {
    const maxDays = timeCategory === '1_month' ? 30 : 365
    return timeCategory === 'all' || !list.some((v) => v.days_ago != null) ? list : list.filter((v) => v.days_ago != null && v.days_ago <= maxDays)
  }
  const filteredLongVideos = useMemo(() => byTime(rawLongVideos), [rawLongVideos, timeCategory])
  const filteredShortVideos = useMemo(() => byTime(rawShortVideos), [rawShortVideos, timeCategory])
  const allVideos: RealVideoItem[] = useMemo(() => [...rawLongVideos, ...rawShortVideos], [rawLongVideos, rawShortVideos])

  const prototypes = useMemo(() => {
    if (!activeChannel) return []
    return deriveGlobalViralPrototypes(activeChannel.name, activeChannel.description || '', activeChannel.channel_url, channelIdeas, liveStats)
  }, [activeChannel?.name, activeChannel?.description, activeChannel?.channel_url, channelIdeas, liveStats])

  const filteredPrototypes = useMemo(() => {
    if (prototypeFormatFilter === 'all') return prototypes
    return prototypes.filter((p) => p.format === prototypeFormatFilter)
  }, [prototypes, prototypeFormatFilter])

  const totalPrototypePages = Math.max(1, Math.ceil(filteredPrototypes.length / PROTO_SZ))
  const safePrototypePage = Math.min(prototypePage, totalPrototypePages)
  const paginatedPrototypes = useMemo(() => {
    const start = (safePrototypePage - 1) * PROTO_SZ
    return filteredPrototypes.slice(start, start + PROTO_SZ)
  }, [filteredPrototypes, safePrototypePage])

  const shortsPrototypesCount = useMemo(() => prototypes.filter((p) => p.format === 'short').length, [prototypes])
  const videosPrototypesCount = prototypes.length - shortsPrototypesCount

  if (isCreating) {
    return (
      <div className="flex-1 flex flex-col h-full overflow-y-auto p-6 justify-center items-center">
        <form onSubmit={handleCreateSubmit} className={`w-full max-w-xl ${CARD_CLS} space-y-3`}>
          <div className={`flex items-center justify-between pb-2 border-b ${B_SEP}`}>
            <h3 className={`text-sm font-semibold ${TXT_MAIN}`}>Yeni Kanal</h3>
            <button type="button" onClick={() => setIsCreating(false)} className="text-xs text-zinc-500 cursor-pointer">Kapat</button>
          </div>
          {[
            ['Başlık *', 'text', name, setName],
            ['URL *', 'url', channelUrl, setChannelUrl],
          ].map(([lbl, t, val, fn]) => (
            <div key={lbl as string}>
              <label className="text-xs font-medium text-zinc-500">{lbl as string}</label>
              <input type={t as string} required value={val as string} onChange={(e) => (fn as (v: string) => void)(e.target.value)} className={INP_CLS} />
            </div>
          ))}
          <div>
            <label className="text-xs font-medium text-zinc-500">Açıklama</label>
            <textarea rows={2} value={description} onChange={(e) => setDescription(e.target.value)} className={`${INP_CLS} resize-none`} />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setIsCreating(false)} className="px-3 py-1.5 rounded-xl text-xs text-zinc-500 cursor-pointer">İptal</button>
            <button type="submit" disabled={!name.trim() || !channelUrl.trim()} className="px-4 py-1.5 rounded-xl text-xs font-semibold bg-zinc-900 text-white cursor-pointer disabled:opacity-50">Kaydet</button>
          </div>
        </form>
      </div>
    )
  }

  if (activeChannel) {
    const avatarData = resolveChannelAvatar(activeChannel.channel_url, activeChannel.name)
    const effectiveAvatarUrl = liveStats?.avatar_url || activeChannel.avatar_url || avatarData.avatarUrl
    const activeTemplates = channelShortsTemplates[activeChannel.id] || []
    const totalVideosCount = filteredLongVideos.length
    const totalShortsCount = filteredShortVideos.length
    const totalContent = totalVideosCount + totalShortsCount
    const videoRatio = totalContent > 0 ? Math.round((totalVideosCount / totalContent) * 100) : 50
    const shortsRatio = totalContent > 0 ? 100 - videoRatio : 50

    const effectiveAnalytics =
      timeCategory === 'all' && liveStats?.analytics && liveStats.analytics.has_data
        ? liveStats.analytics
        : deriveFallbackAnalytics(filteredLongVideos, filteredShortVideos)

    if (selectedShortsTemplate) {
      return (
        <>
          <input
            ref={slotFileRef}
            type="file"
            accept="image/*,video/*"
            className="hidden"
            data-testid="slot-file-input"
            onChange={(e) => {
              const f = e.target.files?.[0]
              if (f) {
                const { idx: slotIdx, zone } = pendingSlotRef.current
                const isVid = f.type.startsWith('video/') || /\.(mp4|mov|webm|mkv)$/i.test(f.name)
                void uploadChannelMedia(f).then((up) => setSlotMedia(slotIdx, up.storedPath, isVid, zone))
              }
              e.target.value = ''
            }}
          />
          <ShortsProductionStudio
            template={selectedShortsTemplate}
            channelName={activeChannel.name}
            channelDescription={activeChannel.description}
            voices={voices}
            topic={tplTopic}
            compatibleIdeas={prototypes.slice(0, 12).map((p) => ({
              id: p.id,
              title: p.prototypeTitle || p.globalTitle,
              hook: p.prototypeHook,
              viralScore: p.viralScore,
              viewsText: p.globalViewsFormatted,
            }))}
            availableTemplates={activeTemplates}
            onBindTemplate={(tplId) => {
              const target = activeTemplates.find((t) => t.id === tplId)
              if (target && selectedShortsTemplate) {
                const oldDur = Math.max(1, selectedShortsTemplate.durationSec || 30)
                const newDur = Math.max(1, target.durationSec || 15)
                const r = newDur / oldDur
                const sc = (x: number) => Number((x * r).toFixed(1))
                setSelectedShortsTemplate({
                  ...target,
                  durationSec: newDur,
                  narrationScript: selectedShortsTemplate.narrationScript || target.narrationScript,
                  subtitleCues: selectedShortsTemplate.subtitleCues?.map((c) => ({ ...c, start_sec: sc(c.start_sec), end_sec: sc(c.end_sec) })) || target.subtitleCues,
                  slots: (selectedShortsTemplate.slots?.length ? selectedShortsTemplate.slots : target.slots || defaultSlots(newDur)).map((s) => ({ ...s, start_sec: sc(s.start_sec), end_sec: sc(s.end_sec) })),
                })
              } else if (!tplId && selectedShortsTemplate) {
                setSelectedShortsTemplate({
                  ...selectedShortsTemplate,
                  id: selectedShortsTemplate.id.startsWith('free_') ? selectedShortsTemplate.id : `free_${selectedShortsTemplate.id}`,
                  filePath: '',
                })
              }
            }}
            onAskAi={async (p: string) => {
              try {
                const res = await getIpcClient().proxyRequest('POST', '/api/v1/pipeline/chat', {
                  message: `Shorts Stüdyosu (${selectedShortsTemplate.title}, ${selectedShortsTemplate.durationSec || 15}sn, Senaryo: ${selectedShortsTemplate.narrationScript || tplTopic}). Kullanıcı isteği: ${p}. Yıldız (*) kullanmadan net yanıt ver.`,
                  history: [],
                  active_view: 'channels',
                  channel_id: activeChannel.id,
                })
                return ((res?.body ?? {}) as { reply?: string }).reply?.replace(/\*/g, '').trim() || 'Kurgu önerisi oluşturulamadı.'
              } catch {
                return `${selectedShortsTemplate.title} için daha güçlü bir kanca ve yüksek dinamizm önerilir.`
              }
            }}
            isScanningIdeas={isChannelResearching}
            onScanIdeas={(q) => void researchChannelContent(activeChannel.id, q || tplTopic || activeChannel.name)}
            isAnalyzing={isAnalyzingTpl}
            isSynthesizingVoice={isSynthesizingVoice}
            isRendering={isRenderingTpl}
            onTopicChange={setTplTopic}
            onBack={() => setSelectedShortsTemplate(null)}
            onUpdate={updateActiveTemplate}
            onPickSlotMedia={(idx, zone) => void handlePickSlotMedia(idx, zone)}
            onClearSlotMedia={(idx, zone) => setSlotMedia(idx, '', false, zone)}
            onAnalyze={(cnt) => void handleAnalyzeTemplate(cnt)}
            onRegenerateSlot={handleRegenerateSlot}
            isRegeneratingSlot={isRegeneratingSlot}
            aiMode={tplAiMode}
            aiNotice={tplAiNotice}
            onSynthesizeVoice={() => void handleSynthesizeVoice()}
            onRender={() => void handleRenderTemplate()}
            renderProfile={renderProfile}
            onRenderProfileChange={setRenderProfile}
            renderProgress={renderProgress}
            renderStep={renderStep}
            onCancelRender={() => { void handleCancelTemplateRender() }}
          />
        </>
      )
    }

    return (
      <div className="flex-1 flex flex-col h-full overflow-y-auto p-6 select-text">
        <div className="max-w-7xl mx-auto w-full space-y-6">
          <div className="flex items-center justify-between">
            <button type="button" onClick={() => selectChannel(null)} className={BTN_OUT}>
              ← Kanallara Dön
            </button>
            <div className="flex items-center gap-2">
              <button type="button" onClick={() => fetchChannelLiveStats(activeChannel.id, true)} disabled={isLiveStatsLoading} className={`${BTN_OUT} inline-flex items-center gap-1.5`}>
                <AppIcon name="spin" className={`w-3.5 h-3.5 ${isLiveStatsLoading ? 'animate-spin' : ''}`} />
                <span>{isLiveStatsLoading ? '...' : 'Yenile'}</span>
              </button>
              <span className="px-2 py-0.5 rounded-lg bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border border-emerald-500/20 text-[10px] font-mono font-bold">CANLI</span>
            </div>
          </div>

          <div className={`flex items-center border-b ${B_BOX} gap-2 overflow-x-auto`}>
            {WORKSPACE_TABS.map(([tId, tLbl]) => {
              const isActive = activeWorkspaceTab === tId
              const isCyan = tId === 'analytics' || tId === 'templates'
              const count = tId === 'prototypes' ? prototypes.length : tId === 'tables' ? totalContent : tId === 'templates' ? activeTemplates.length : 'Canlı'
              return (
                <button
                  key={tId}
                  type="button"
                  onClick={() => setActiveWorkspaceTab(tId as typeof activeWorkspaceTab)}
                  className={`px-4 py-2.5 text-xs font-semibold rounded-t-xl cursor-pointer border-b-2 flex items-center gap-2 shrink-0 ${
                    isActive ? (isCyan ? TAB_CYAN : TAB_BLUE) : 'border-transparent text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-200'
                  }`}
                >
                  <span>{tLbl}</span>
                  <span className={`text-[10px] px-1.5 rounded-full font-mono font-bold ${isActive ? (isCyan ? 'bg-cyan-600 text-white' : 'bg-blue-600 text-white') : 'bg-zinc-100 dark:bg-zinc-800 text-zinc-600 dark:text-zinc-400'}`}>{count}</span>
                </button>
              )
            })}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            <div className="lg:col-span-4 space-y-4">
              <div className={`${CARD_CLS} space-y-4`}>
                <div className="flex items-start gap-3 min-w-0">
                  <div className="relative w-16 h-16 rounded-2xl overflow-hidden border ${B_BOX} bg-zinc-100 dark:bg-zinc-800 shrink-0 flex items-center justify-center">
                    {!deskImgFailed ? (
                      <img src={effectiveAvatarUrl} alt={activeChannel.name} onError={() => setDeskImgFailed(true)} className="w-full h-full object-cover" />
                    ) : (
                      <span className="text-xl font-bold text-zinc-800 dark:text-zinc-200">{avatarData.fallbackLetter}</span>
                    )}
                    <div className="absolute -bottom-1 -right-1 bg-red-600 rounded-full p-1 ring-2 ring-white dark:ring-zinc-900"><AppIcon name="play" className="w-2.5 h-2.5 text-white" /></div>
                  </div>
                  <div className="space-y-1 min-w-0 flex-1">
                    <h2 className={`text-base font-bold ${TXT_MAIN} truncate`}>{liveStats?.channel_name || activeChannel.name}</h2>
                    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold ${BADGE_CYAN}`}>
                      <AppIcon name="check" className="w-3 h-3" /> Doğrulanmış
                    </span>
                    <a
                      href={activeChannel.channel_url}
                      target="_blank"
                      rel="noreferrer"
                      className="text-xs text-blue-600 dark:text-blue-400 hover:underline flex items-center gap-1 font-mono truncate pt-0.5"
                    >
                      <span className="truncate">{activeChannel.channel_url.replace(/^https?:\/\/(www\.)?/, '')}</span>
                      <AppIcon name="trend" className="w-3 h-3 shrink-0" />
                    </a>
                  </div>
                </div>

                {(liveStats?.description || activeChannel.description) && (
                  <p className={`text-xs text-zinc-500 line-clamp-3 pt-1 border-t ${B_SEP}`}>{liveStats?.description || activeChannel.description}</p>
                )}

                <div className={`grid grid-cols-2 gap-2 pt-1 border-t ${B_SEP}`}>
                  {[
                    ['Abone', liveStats?.subscribers_formatted || (isLiveStatsLoading ? '...' : '-')],
                    ['Havuz', liveStats?.channel_total_videos_formatted ? `${liveStats.channel_total_videos_formatted} / ${totalContent}` : totalContent],
                  ].map(([k, v]) => (
                    <div key={String(k)} className={`p-2 rounded-xl bg-zinc-50 dark:bg-zinc-800/50 border ${B_BOX}`}>
                      <span className="text-[10px] uppercase text-zinc-400 block">{k}</span>
                      <span className={`text-sm font-bold font-mono ${TXT_MAIN} block`}>{v}</span>
                    </div>
                  ))}
                </div>

                <div className={`space-y-1 pt-1 border-t ${B_SEP}`}>
                  <div className="flex items-center justify-between text-[11px] text-zinc-500">
                    <span>Format</span>
                    <span className="font-mono">%{videoRatio} / %{shortsRatio}</span>
                  </div>
                  <div className="w-full h-1.5 rounded-full overflow-hidden bg-zinc-200 dark:bg-zinc-700 flex">
                    <div style={{ width: `${videoRatio}%` }} className="bg-blue-600" />
                    <div style={{ width: `${shortsRatio}%` }} className="bg-cyan-500" />
                  </div>
                </div>
              </div>

              <div className={`${CARD_CLS} space-y-3`}>
                <div className={`flex items-center justify-between pb-2 border-b ${B_SEP}`}>
                  <div className="flex items-center gap-2">
                    <div className="w-6 h-6 rounded-lg bg-blue-500/10 text-blue-600 dark:text-blue-400 flex items-center justify-center shrink-0">
                      <AppIcon name="bolt" className="w-4 h-4" />
                    </div>
                    <h3 className={`text-xs font-bold ${TXT_MAIN}`}>AI Kimlik & Profil</h3>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      disabled={isProfileLoading}
                      onClick={() => void loadChannelProfile(activeChannel.id, true)}
                      className={`px-2 py-0.5 rounded-lg text-[10px] border ${B_BOX} cursor-pointer inline-flex items-center gap-1`}
                      title="Profili Yeniden Analiz Et"
                    >
                      <AppIcon name="spin" className={`w-2.5 h-2.5 ${isProfileLoading ? 'animate-spin' : ''}`} />
                      <span>{isProfileLoading ? '...' : 'Yenile'}</span>
                    </button>
                    {!isEditingProfile ? (
                      <button
                        type="button"
                        onClick={() => {
                          setEditProfileForm(channelProfile || {})
                          setIsEditingProfile(true)
                        }}
                        className="px-2 py-0.5 rounded-lg text-[10px] font-semibold bg-zinc-900 dark:bg-zinc-100 dark:text-zinc-900 text-white cursor-pointer"
                      >
                        Düzenle
                      </button>
                    ) : (
                      <button
                        type="button"
                        onClick={() => void handleSaveProfileOverride()}
                        disabled={isProfileLoading}
                        className="px-2 py-0.5 rounded-lg text-[10px] font-semibold bg-emerald-600 text-white cursor-pointer"
                      >
                        Kaydet
                      </button>
                    )}
                  </div>
                </div>

                {isEditingProfile ? (
                  <div className="space-y-2 text-xs">
                    <div>
                      <label className="text-[10px] font-bold text-zinc-400 uppercase">Niş Adı</label>
                      <input
                        type="text"
                        value={editProfileForm.niche_label || ''}
                        onChange={(e) => setEditProfileForm((p) => ({ ...p, niche_label: e.target.value }))}
                        className={INP_CLS}
                        placeholder="Örn: Psikoloji & İnsan Davranışı"
                      />
                    </div>
                    <div>
                      <label className="text-[10px] font-bold text-zinc-400 uppercase">İçerik Tarzı</label>
                      <input
                        type="text"
                        value={editProfileForm.content_style || ''}
                        onChange={(e) => setEditProfileForm((p) => ({ ...p, content_style: e.target.value }))}
                        className={INP_CLS}
                        placeholder="Örn: anlatı/gizem, veri/analiz, eğitim, kıyaslama"
                      />
                    </div>
                    <div>
                      <label className="text-[10px] font-bold text-zinc-400 uppercase">Hedef Kitle</label>
                      <input
                        type="text"
                        value={editProfileForm.audience || ''}
                        onChange={(e) => setEditProfileForm((p) => ({ ...p, audience: e.target.value }))}
                        className={INP_CLS}
                        placeholder="Hedef kitle tanımı..."
                      />
                    </div>
                    <div>
                      <label className="text-[10px] font-bold text-zinc-400 uppercase">Anlatım Tonu</label>
                      <input
                        type="text"
                        value={editProfileForm.tone || ''}
                        onChange={(e) => setEditProfileForm((p) => ({ ...p, tone: e.target.value }))}
                        className={INP_CLS}
                        placeholder="Örn: gizemli, analitik, tempolu"
                      />
                    </div>
                    <div className="flex justify-end pt-1">
                      <button
                        type="button"
                        onClick={() => setIsEditingProfile(false)}
                        className="text-[10px] text-zinc-500 hover:text-zinc-800 dark:hover:text-zinc-200 cursor-pointer"
                      >
                        İptal
                      </button>
                    </div>
                  </div>
                ) : channelProfile ? (
                  <div className="space-y-2.5 text-xs">
                    <div className="flex items-center justify-between gap-1">
                      <span className="font-bold text-sm text-cyan-600 dark:text-cyan-400 truncate">
                        {channelProfile.niche_label}
                      </span>
                      <div className="flex items-center gap-1 shrink-0">
                        <span
                          className={`px-1.5 py-0.5 rounded text-[9px] font-mono font-bold ${
                            channelProfile.confidence >= 0.7
                              ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border border-emerald-500/20'
                              : 'bg-amber-500/10 text-amber-600 dark:text-amber-400 border border-amber-500/20'
                          }`}
                        >
                          %{Math.round(channelProfile.confidence * 100)} Güven
                        </span>
                        <span className="px-1.5 py-0.5 rounded text-[9px] font-mono bg-zinc-100 dark:bg-zinc-800 text-zinc-500">
                          {channelProfile.source}
                        </span>
                      </div>
                    </div>

                    {channelProfile.confidence < 0.7 && (
                      <div className="p-2 rounded-xl border border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-400 text-[11px] space-y-1">
                        <p>Kimlik düşük güvenle çıkarıldı, kanal açıklamasını zenginleştirin veya elle düzenleyin.</p>
                        <button
                          type="button"
                          disabled={isProfileLoading}
                          onClick={() => void loadChannelProfile(activeChannel.id, true)}
                          className="px-2 py-0.5 rounded bg-amber-500/20 hover:bg-amber-500/30 font-semibold cursor-pointer"
                        >
                          Yeniden Analiz Et
                        </button>
                      </div>
                    )}

                    <div className="space-y-1 text-[11px] text-zinc-600 dark:text-zinc-300">
                      <div>
                        <span className="text-zinc-400 font-bold uppercase text-[9px] block">İçerik Tarzı & Ton</span>
                        <span>{channelProfile.content_style} • {channelProfile.tone}</span>
                      </div>
                      <div>
                        <span className="text-zinc-400 font-bold uppercase text-[9px] block">Hedef Kitle</span>
                        <p className="line-clamp-2">{channelProfile.audience}</p>
                      </div>
                    </div>

                    {channelProfile.niche_keywords?.length > 0 && (
                      <div className="flex flex-wrap gap-1 pt-1">
                        {channelProfile.niche_keywords.map((kw) => (
                          <span
                            key={kw}
                            className="px-1.5 py-0.5 rounded bg-zinc-100 dark:bg-zinc-800 text-zinc-600 dark:text-zinc-300 text-[10px] font-mono"
                          >
                            #{kw}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                ) : (
                  <div className="text-[11px] text-zinc-400 py-3 text-center">
                    {isProfileLoading ? 'Profil analiz ediliyor...' : 'Profil verisi bulunamadı.'}
                  </div>
                )}
              </div>

              {activeWorkspaceTab === 'analytics' && (
                <>
                  <ViralMultiplierCard outliers={effectiveAnalytics?.outliers} />
                  <ViewTierDistributionCard tiers={effectiveAnalytics?.view_tiers} />
                </>
              )}
            </div>

            <div className="lg:col-span-8 space-y-5">
              {activeWorkspaceTab === 'prototypes' && (
                <div className={`${CARD_CLS} space-y-4`}>
                  <div className={`flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b ${B_SEP}`}>
                    <div className="flex items-center gap-2">
                      <div className="w-7 h-7 rounded-lg bg-blue-500/10 text-blue-600 dark:text-blue-400 flex items-center justify-center shrink-0"><AppIcon name="bolt" className="w-4 h-4" /></div>
                      <div>
                        <h3 className={`text-sm font-bold ${TXT_MAIN}`}>Viral Benchmark &amp; Prototipleme</h3>
                        <p className="text-[11px] text-zinc-500">Doğrulanmış viral referanslar.</p>
                      </div>
                    </div>
                    <div className="flex items-center gap-2 font-mono text-xs">
                      <span className={`px-2 py-0.5 rounded-lg ${BADGE_CYAN} font-bold`}>● AKTİF</span>
                      <span className="px-2 py-0.5 rounded-lg bg-zinc-100 dark:bg-zinc-800 text-zinc-500">{prototypes.length} Ref</span>
                    </div>
                  </div>

                  <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
                    <div className={`inline-flex items-center p-1 rounded-xl bg-zinc-100 dark:bg-zinc-800 border ${B_BOX} self-start`}>
                      {([['all', 'Tümü', prototypes.length], ['short', 'Shorts', shortsPrototypesCount], ['video', 'Video', videosPrototypesCount]] as const).map(([id, label, cnt]) => (
                        <button
                          key={id}
                          type="button"
                          onClick={() => { setPrototypeFormatFilter(id); setPrototypePage(1) }}
                          className={`px-3 py-1 rounded-lg text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5 ${
                            prototypeFormatFilter === id ? `${BG_ACT} shadow-xs` : 'text-zinc-500'
                          }`}
                        >
                          <span>{label}</span>
                          <span className="text-[10px] px-1.5 rounded font-mono bg-zinc-200/60 dark:bg-zinc-700/60">{cnt}</span>
                        </button>
                      ))}
                    </div>

                    <form onSubmit={handleResearchSubmit} className="flex items-center gap-2 max-w-sm w-full">
                      <input type="text" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Niş filtrele..." className={`${INP_CLS} flex-1 !py-1`} />
                      <button type="submit" disabled={!query.trim() || isChannelResearching} className="px-3 py-1 rounded-xl text-xs font-semibold bg-zinc-900 text-white disabled:opacity-40 cursor-pointer shrink-0">
                        {isChannelResearching ? '...' : 'Ara'}
                      </button>
                      {channelIdeas.length > 0 && (
                        <button type="button" onClick={() => { setQuery(''); setPrototypePage(1); useFlowStore.setState({ channelIdeas: [] }) }} className={`px-2 py-1 rounded-xl text-xs text-zinc-500 border ${B_BOX} cursor-pointer`}>Sıfırla</button>
                      )}
                    </form>
                  </div>

                  {filteredPrototypes.length === 0 ? (
                    <div className={`p-8 rounded-xl border border-dashed ${B_BOX} text-center text-xs text-zinc-500`}>
                      {isLiveStatsLoading || isChannelResearching ? 'YouTube verileri taranıyor...' : 'İçerik verisi bulunamadı.'}
                    </div>
                  ) : (
                    <div className="space-y-3 pt-1">
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                        {paginatedPrototypes.map((proto) => (
                          <ProtoCard
                            key={proto.id}
                            proto={proto}
                            onOpenStudio={() => {
                              setPendingProto({ title: proto.prototypeTitle || proto.globalTitle, hook: proto.prototypeHook })
                              setActiveWorkspaceTab('templates')
                            }}
                          />
                        ))}
                      </div>
                      <Pager page={safePrototypePage} total={totalPrototypePages} count={filteredPrototypes.length} onPrev={() => setPrototypePage((p) => Math.max(1, p - 1))} onNext={() => setPrototypePage((p) => Math.min(totalPrototypePages, p + 1))} />
                    </div>
                  )}
                </div>
              )}

              {activeWorkspaceTab === 'analytics' && (
                <div className="space-y-5">
                  <TimeFilterBar value={timeCategory} onChange={setTimeCategory} />
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    {[
                      ['Ort. İzlenme', liveStats?.avg_views_formatted || (isLiveStatsLoading ? '...' : '-'), `${allVideos.length} İçerik`],
                      ['Videolar', `${totalVideosCount} Video`, 'Uzun Format'],
                      ['Shorts', `${totalShortsCount} Shorts`, '9:16 Kurgu'],
                    ].map(([l, v, s]) => (
                      <div key={l} className={`${CARD_CLS} !p-3 space-y-1`}>
                        <span className="text-[10px] text-zinc-400 uppercase block">{l}</span>
                        <span className={`text-xl font-bold font-mono block ${TXT_MAIN}`}>{v}</span>
                        <span className="text-[10px] text-zinc-400 block">{s}</span>
                      </div>
                    ))}
                  </div>

                  <div className="space-y-5">
                    <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                      <ChannelTrendChart variant="video" analytics={effectiveAnalytics} title="Uzun Trend" subtitle="3-içerik ortalama" colorTheme="blue" />
                      <ChannelTrendChart variant="short" analytics={effectiveAnalytics} title="Shorts Trend" subtitle="3-içerik ortalama" colorTheme="cyan" />
                    </div>
                    <ChannelDistributionChart analytics={effectiveAnalytics} />
                  </div>
                </div>
              )}

              {activeWorkspaceTab === 'tables' && (
                <div className="space-y-5">
                  <TimeFilterBar value={timeCategory} onChange={setTimeCategory} />
                  <VideoPerformanceTable title="Uzun Videolar" subtitle="Yatay videolar." countLabel={`${filteredLongVideos.length} Video`} badgeText="VİDEO" badgeColor="blue" videos={filteredLongVideos} isLoading={isLiveStatsLoading} emptyMessage="Yok" />
                  <VideoPerformanceTable
                    title="Shorts Videoları"
                    subtitle="9:16 videolar."
                    countLabel={`${filteredShortVideos.length} Shorts`}
                    badgeText="SHORTS"
                    badgeColor="cyan"
                    videos={filteredShortVideos}
                    isLoading={isLiveStatsLoading}
                    emptyMessage="Yok"
                    onCloneAsTemplate={(v) => {
                      if (v.url) void handleCloneTemplateFromUrl(v.url, v.title)
                    }}
                  />
                </div>
              )}

              {activeWorkspaceTab === 'templates' && (
                <div className="space-y-4" data-testid="channel-templates-panel">
                  <input
                    ref={tplFileRef}
                    type="file"
                    accept="video/mp4,video/quicktime,video/webm,video/*"
                    className="hidden"
                    data-testid="template-file-input"
                    onChange={(e) => {
                      const f = e.target.files?.[0]
                      if (f) {
                        const filePath = (f as File & { path?: string }).path || f.name
                        void uploadChannelMedia(f).then((up) => createTemplateFromPicked(filePath, up.storedPath))
                      }
                      e.target.value = ''
                    }}
                  />

                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-2 border-b border-zinc-200 dark:border-zinc-800">
                    <div className="inline-flex p-1 rounded-xl bg-zinc-100 dark:bg-zinc-800 border border-zinc-200 dark:border-zinc-800">
                      <button
                        type="button"
                        onClick={() => setTemplateSubTab('gallery')}
                        className={`px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5 ${
                          templateSubTab === 'gallery' ? `${BG_ACT} shadow-xs` : 'text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-200'
                        }`}
                      >
                        <span>Şablonlar</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => setTemplateSubTab('extract')}
                        className={`px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5 ${
                          templateSubTab === 'extract' ? `${BG_ACT} shadow-xs` : 'text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-200'
                        }`}
                      >
                        <span>Şablon Çıkart</span>
                      </button>
                    </div>

                    {templateSubTab === 'gallery' && (
                      <button
                        type="button"
                        onClick={handlePickShortsTemplate}
                        disabled={isPickingFile}
                        className={`${BTN_OUT} inline-flex items-center gap-1.5 font-semibold text-xs`}
                      >
                        <AppIcon name="plus" className="w-3.5 h-3.5" />
                        <span>+ Video Şablon Yükle</span>
                      </button>
                    )}
                  </div>

                  {templateSubTab === 'gallery' && (
                    <div className="space-y-4">
                      {pendingProto && (
                        <div className="p-3 rounded-xl border border-cyan-500/40 bg-cyan-500/10 flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 text-xs">
                          <div className="space-y-0.5">
                            <div className="flex items-center gap-1.5 font-bold text-cyan-600 dark:text-cyan-400">
                              <AppIcon name="spark" className="w-3.5 h-3.5" />
                              <span>Seçilen Fikir: {pendingProto.title}</span>
                            </div>
                            <p className="text-zinc-500 text-[11px]">Üretim stüdyosuna geçmek için bir 9:16 Shorts şablonu seçin veya serbest başlayın.</p>
                          </div>
                          <div className="flex items-center gap-1.5 shrink-0">
                            <button
                              type="button"
                              onClick={() => {
                                setTplTopic(`${pendingProto.title} — ${pendingProto.hook}`)
                                setSelectedShortsTemplate({
                                  id: `free_${Date.now()}`,
                                  channelId: activeChannel.id,
                                  title: pendingProto.title,
                                  filePath: '',
                                  format: '9:16',
                                  addedAt: Date.now(),
                                  durationSec: 30,
                                  slots: defaultSlots(30),
                                  narrationScript: pendingProto.hook,
                                })
                                setPendingProto(null)
                              }}
                              className={`${BTN_OUT} bg-cyan-600 text-white dark:bg-cyan-500 dark:text-black border-transparent font-medium`}
                            >
                              Şablonsuz Serbest Başla
                            </button>
                            <button type="button" onClick={() => setPendingProto(null)} className={`${BTN_OUT} text-zinc-500`}>İptal</button>
                          </div>
                        </div>
                      )}

                      <div className="flex flex-wrap items-center gap-6 p-3 min-h-[360px] overflow-x-auto select-none" style={{ perspective: '1400px' }}>
                        {activeTemplates.map((tpl) => (
                          <ShortsTemplateCard
                            key={tpl.id}
                            template={tpl}
                            onSelect={(t) => {
                              const baseSlots = t.slots?.length ? t.slots : defaultSlots(t.durationSec)
                              if (pendingProto) {
                                setTplTopic(`${pendingProto.title} — ${pendingProto.hook}`)
                                setSelectedShortsTemplate({
                                  ...t,
                                  slots: baseSlots,
                                  narrationScript: pendingProto.hook,
                                })
                                setPendingProto(null)
                              } else {
                                setSelectedShortsTemplate({ ...t, slots: baseSlots })
                                setTplTopic(t.title)
                              }
                            }}
                            onDelete={handleDeleteShortsTemplate}
                          />
                        ))}
                        <AddShortsTemplateCard onClick={handlePickShortsTemplate} disabled={isPickingFile} />
                      </div>
                    </div>
                  )}

                  {templateSubTab === 'extract' && (
                    <div className="space-y-5">
                      <div className={`${CARD_CLS} space-y-3`}>
                        <div className="flex items-start justify-between gap-2">
                          <div className="flex items-center gap-2.5">
                            <div className={`w-8 h-8 rounded-xl flex items-center justify-center ${BADGE_CYAN}`}>
                              <AppIcon name="film" className="w-4 h-4" />
                            </div>
                            <div>
                              <h4 className={`text-xs font-bold ${TXT_MAIN}`}>YouTube Shorts Bağlantısından Şablon Çıkart</h4>
                              <p className="text-[11px] text-zinc-500">Hedef videoyu 9:16 dikey formatta indirir, FFmpeg ile sahne kesim noktalarını ve zamanlamalı altyazı katmanlarını otomatik ayrıştırır.</p>
                            </div>
                          </div>
                          <span className={`${BADGE_BASE} ${BADGE_CYAN} font-mono shrink-0`}>FFMPEG + TRANSCRIPT</span>
                        </div>
                        <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2 pt-1">
                          <input
                            type="url"
                            value={cloneShortUrl}
                            onChange={(e) => setCloneShortUrl(e.target.value)}
                            placeholder="YouTube Shorts bağlantısı yapıştırın (https://youtube.com/shorts/...)..."
                            className={`${INP_CLS} flex-1`}
                          />
                          <button
                            type="button"
                            disabled={!cloneShortUrl.trim() || isCloningUrl}
                            onClick={() => void handleCloneTemplateFromUrl(cloneShortUrl)}
                            className="px-4 py-2 rounded-xl text-xs font-bold bg-cyan-500 hover:bg-cyan-400 text-zinc-950 disabled:opacity-40 cursor-pointer shrink-0"
                          >
                            {isCloningUrl ? 'Çıkartılıyor...' : 'Şablon Çıkart'}
                          </button>
                        </div>
                      </div>

                      <div className={`${CARD_CLS} space-y-4`}>
                        <div className={`pb-2.5 border-b ${B_SEP} flex items-center justify-between`}>
                          <div>
                            <h4 className={`text-xs font-bold ${TXT_MAIN}`}>Kanala Özel NLE Kurgu Kalıpları ({activeChannel.name} İçin Uyarlanmış {nlePresets.length} Kalıp)</h4>
                            <p className="text-[11px] text-zinc-500">Kanalınızın nişine göre uyarlanmış dinamik sahne kurguları, altyazı tipografisi ve kamera hareketleri.</p>
                          </div>
                          <span className={`${BADGE_BASE} ${BADGE_BLUE} font-mono`}>{nlePresets.length} KALIP</span>
                        </div>
                        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                          {nlePresets.map((pr) => {
                            const totalDur = Math.max(1, pr.duration_sec ?? 45)
                            return (
                              <div key={pr.id} className={`p-4 rounded-xl border ${B_BOX} bg-zinc-50/50 dark:bg-zinc-950/50 hover:border-cyan-500/50 flex flex-col justify-between space-y-3 transition-all`}>
                                <div className="space-y-2">
                                  <div className="flex items-center justify-between gap-1">
                                    <div className="flex items-center gap-1.5 flex-wrap">
                                      <span className={`${BADGE_BASE} ${BADGE_CYAN} font-mono`}>{pr.category}</span>
                                      {pr.fit_score != null && (
                                        <span className={`${BADGE_BASE} ${pr.fit_score >= 80 ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/20' : pr.fit_score >= 60 ? 'bg-cyan-500/10 text-cyan-600 dark:text-cyan-400 border-cyan-500/20' : 'bg-zinc-500/10 text-zinc-600 dark:text-zinc-400 border-zinc-500/20'} font-mono`}>
                                          %{pr.fit_score} UYUM
                                        </span>
                                      )}
                                    </div>
                                    <span className="text-[10px] font-mono font-bold text-zinc-400">{pr.slots.length} KESİM • {totalDur}SN</span>
                                  </div>
                                  <h5 className={`text-xs font-bold ${TXT_MAIN}`}>{pr.title}</h5>
                                  <p className="text-[11px] text-zinc-500 line-clamp-2 leading-relaxed">{pr.description}</p>
                                  {pr.fit_reason ? (
                                    <div className="p-2 rounded bg-cyan-500/5 dark:bg-cyan-500/10 border border-cyan-500/20 text-[10px] text-cyan-700 dark:text-cyan-300 leading-tight">
                                      {pr.fit_reason}
                                    </div>
                                  ) : null}

                                  <div className="space-y-1 pt-1">
                                    <div className="flex items-center justify-between text-[9px] font-mono text-zinc-400">
                                      <span>Ritim Dağılımı</span>
                                      <span>{pr.slots.length} Sahne</span>
                                    </div>
                                    <div className="h-1.5 rounded-full overflow-hidden flex gap-0.5 bg-zinc-200 dark:bg-zinc-800 p-0.5">
                                      {pr.slots.map((s, idx) => {
                                        const segW = Math.max(4, Math.round(((s.end_sec - s.start_sec) / totalDur) * 100))
                                        const barColors = ['bg-cyan-500', 'bg-blue-500', 'bg-indigo-500', 'bg-violet-500', 'bg-emerald-500', 'bg-amber-500']
                                        return (
                                          <div
                                            key={s.slot_id || idx}
                                            style={{ width: `${segW}%` }}
                                            className={`h-full rounded-xs ${barColors[idx % barColors.length]}`}
                                            title={`${s.label}: ${s.start_sec}s - ${s.end_sec}s`}
                                          />
                                        )
                                      })}
                                    </div>
                                  </div>

                                  {pr.subtitle_style && (() => {
                                    const st = themeToSubtitleStyle(pr.subtitle_style)
                                    return (
                                      <div className="flex flex-wrap items-center gap-1.5 pt-1 text-[10px] font-mono text-zinc-400">
                                        <span className="px-1.5 py-0.5 rounded bg-zinc-200/70 dark:bg-zinc-800 text-[9px]">Font: {st.font.toUpperCase()}</span>
                                        <span className="px-1.5 py-0.5 rounded bg-zinc-200/70 dark:bg-zinc-800 text-[9px]">Y: %{st.yPct}</span>
                                        <span className="w-2.5 h-2.5 rounded-full border border-white/20 inline-block" style={{ backgroundColor: st.color }} />
                                      </div>
                                    )
                                  })()}
                                </div>
                                <button
                                  type="button"
                                  onClick={() => {
                                    const topicTitle = pendingProto ? `${pendingProto.title} — ${pendingProto.hook}` : pr.title
                                    setTplTopic(topicTitle)
                                    setSelectedShortsTemplate({
                                      id: `free_${pr.id}_${Date.now()}`,
                                      channelId: activeChannel.id,
                                      title: pendingProto ? pendingProto.title : pr.title,
                                      filePath: '',
                                      format: '9:16',
                                      addedAt: Date.now(),
                                      durationSec: pr.duration_sec ?? 45,
                                      slots: pr.slots.map((s) => ({ ...s })),
                                      subtitleStyle: themeToSubtitleStyle(pr.subtitle_style),
                                      narrationScript: pendingProto ? pendingProto.hook : '',
                                    })
                                    if (pendingProto) setPendingProto(null)
                                  }}
                                  className={`${BTN_DARK} w-full`}
                                >
                                  <span>Kalıbı Stüdyoda Aç</span>
                                  <AppIcon name="right" className="w-3 h-3" />
                                </button>
                              </div>
                            )
                          })}
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    )
  }

  if (channels.length === 0) {
    return (
      <div className="flex-1 flex flex-col h-full overflow-hidden p-6 justify-center items-center studio-grid-lines">
        {isChannelsLoading ? (
          <div className="text-xs font-mono text-zinc-400">KANALLAR YÜKLENİYOR...</div>
        ) : (
          <div className="flex-1 flex flex-col items-center justify-center text-center p-8 select-none my-auto" data-testid="empty-channels-state">
            <button
              type="button"
              onClick={() => setIsCreating(true)}
              className={`w-24 h-24 rounded-full border-2 border-dashed ${B_BOX} flex items-center justify-center cursor-pointer text-2xl font-light text-zinc-500`}
              aria-label="Create first channel"
            >
              +
            </button>
            <h2 className="text-lg font-bold text-zinc-800 dark:text-zinc-100 mt-4">Kanal Oluştur</h2>
            <p className="text-xs text-zinc-500 mt-1">Başlamak için ilk kanalınızı ekleyin.</p>
          </div>
        )}
      </div>
    )
  }

  return (
    <div className="flex-1 w-full h-full relative overflow-auto select-none p-6 studio-grid-lines" data-testid="channels-canvas">
      <div className="absolute top-5 left-6 z-30 pointer-events-none select-none flex items-center gap-2">
        <span className="text-xs font-semibold text-zinc-500 uppercase tracking-wider">Kanal Masaları</span>
        <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-bold bg-zinc-200/70 dark:bg-zinc-800 text-zinc-600 dark:text-zinc-300">{channels.length}</span>
      </div>

      <div className="absolute top-5 right-6 z-40">
        <button type="button" onClick={() => setIsCreating(true)} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-zinc-900 dark:bg-zinc-100 dark:text-zinc-900 text-white shadow-2xs cursor-pointer">
          <span>+ Yeni Kanal</span>
        </button>
      </div>

      <div className="relative w-full h-[1400px] min-w-[900px]">
        {channels.map((channel, i) => (
          <DraggableChannelCard
            key={channel.id}
            channel={channel}
            initialPosition={positions[channel.id] ?? { x: 56 + (i % 2) * 400, y: 72 + ~~(i / 2) * 290 }}
            onPositionChange={handlePositionChange}
            onSelect={selectChannel}
            onDelete={(id) => { if (confirm(`"${channel.name}" silinsin mi?`)) void deleteChannel(id) }}
          />
        ))}
      </div>
    </div>
  )
}
