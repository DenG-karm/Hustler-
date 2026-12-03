import { useEffect, useMemo, useRef, useState, type FC } from 'react'
import { getIpcClient } from '../../lib/ipc'
import type { ChannelItem, ChannelLiveStats } from '../../store/flowTypes'
import { AppIcon } from '../ui/AppIcon'
import { INP_CLS, TXT_MAIN, type ChannelProfileData, type ChannelShortsTemplate, type NlePresetBlueprint } from './channelTypes'
import type { GlobalViralPrototype } from './globalPrototypes'
import { toSafeAssetUrl } from '../../lib/securityGuard'
import { StudioAutomationDrawer, type ChannelAutomationRule } from './studio/StudioAutomationDrawer'
import { StudioInspirationModal, type InspirationItem } from './studio/StudioInspirationModal'

export type StudioPromptMode = 'balanced' | 'fast' | 'deep'

export interface PromptProjectOptions { templateId?: string; durationSec: number; mode: StudioPromptMode }

interface ChannelStudioHubProps {
  activeChannel: ChannelItem
  channelProfile: ChannelProfileData | null
  liveStats?: ChannelLiveStats | null
  templates: ChannelShortsTemplate[]
  prototypes?: GlobalViralPrototype[]
  nlePresets?: NlePresetBlueprint[]
  isCloningUrl?: boolean
  isRefreshingInspirations?: boolean
  onRefreshInspirations?: () => void
  onCloneTemplateFromUrl?: (url: string) => void; onPickReferenceFile?: () => void
  onStartNewStudio: () => void; onStartPromptProject?: (prompt: string, opts: PromptProjectOptions) => void
  onOpenTemplate: (tpl: ChannelShortsTemplate) => void; onDeleteTemplate: (tplId: string) => void
  onInstantiateFormat?: (tplId: string) => Promise<void> | void
  onTemplateCreated?: (tpl: ChannelShortsTemplate) => void
}

function extractYtId(url?: string, fallbackId?: string): string | null {
  const m = url?.match(/(?:\/shorts\/|[?&]v=|youtu\.be\/)([A-Za-z0-9_-]{4,15})/)
  return m?.[1] || (fallbackId && /^[A-Za-z0-9_-]{11}$/.test(fallbackId) ? fallbackId : null)
}

function resolveProjectThumb(tpl: ChannelShortsTemplate): { kind: 'image' | 'video' | 'meta'; src?: string } {
  const imgRaw = tpl.slots?.[0]?.reference_frame || tpl.slots?.find((s) => s.media_type === 'image' && Boolean(s.media_path))?.media_path
  if (imgRaw) {
    const src = toSafeAssetUrl(imgRaw)
    if (src) return { kind: 'image', src }
  }
  const vidRaw = tpl.slots?.find((s) => s.media_type === 'video' && Boolean(s.media_path))?.media_path
  if (vidRaw) {
    const src = toSafeAssetUrl(vidRaw)
    if (src) return { kind: 'video', src }
  }
  return { kind: 'meta' }
}

const VIS_LABELS: Record<string, string> = { pool: 'Havuz', data_card: 'Veri Kartı', pexels: 'Pexels', ai_image: 'AI', stock: 'Stok HD' }

function projectVisualLabel(tpl: ChannelShortsTemplate): string | null {
  const sum = tpl.templateDna?.visual_summary
  if (sum) {
    for (const k of ['pool', 'data_card', 'pexels', 'ai_image', 'stock'] as const) {
      if ((sum[k] ?? 0) > 0) return VIS_LABELS[k]
    }
  }
  const slotSrc = tpl.slots?.find((s) => s.visual_source && VIS_LABELS[s.visual_source])?.visual_source
  return slotSrc ? VIS_LABELS[slotSrc] : null
}

export const ChannelStudioHub: FC<ChannelStudioHubProps> = ({
  activeChannel, channelProfile, templates, prototypes = [], nlePresets = [], isCloningUrl = false,
  onCloneTemplateFromUrl, onPickReferenceFile, onStartNewStudio, onStartPromptProject, onOpenTemplate, onDeleteTemplate, onInstantiateFormat, onTemplateCreated,
}) => {
  const [sideTab, setSideTab] = useState<'projects' | 'formats'>('projects')
  const [search, setSearch] = useState('')
  const [showRefPanel, setShowRefPanel] = useState(false)
  const [refUrl, setRefUrl] = useState('')
  const [promptText, setPromptText] = useState('')
  const [selectedFormatId, setSelectedFormatId] = useState('')
  const [durationSec, setDurationSec] = useState(0)
  const [mode, setMode] = useState<StudioPromptMode>('balanced')
  const [studioCategory, setStudioCategory] = useState<'short' | 'video'>('short')
  const [activeInsp, setActiveInsp] = useState<InspirationItem | null>(null)
  const [showAutomation, setShowAutomation] = useState(false)
  const [automation, setAutomation] = useState<ChannelAutomationRule | null>(null)
  const [brokenImgs, setBrokenImgs] = useState<Record<string, boolean>>({})
  const [previewCardKey, setPreviewCardKey] = useState<string | null>(null)
  const [isStripPaused, setIsStripPaused] = useState(false)
  const [instantiatingId, setInstantiatingId] = useState<string | null>(null)
  const promptRef = useRef<HTMLTextAreaElement>(null)
  const hoverTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  useEffect(() => () => { if (hoverTimerRef.current) clearTimeout(hoverTimerRef.current) }, [])
  useEffect(() => {
    let alive = true
    void getIpcClient().proxyRequest('GET', `/api/v1/channels/${activeChannel.id}/automation`).then((res) => {
      const rule = (res?.body as { automation?: ChannelAutomationRule } | undefined)?.automation
      if (alive && res && res.status < 400 && rule) setAutomation(rule)
    }).catch(() => {})
    return () => { alive = false }
  }, [activeChannel.id])
  const toggleAutomation = () => {
    const nextOpen = !showAutomation; setShowAutomation(nextOpen)
    if (!nextOpen) return
    setShowRefPanel(false)
    setAutomation((prev) => (prev ? { ...prev, unread_draft_count: 0 } : prev))
    void getIpcClient().proxyRequest('POST', `/api/v1/channels/${activeChannel.id}/automation/ack`, {}).catch(() => {})
  }
  const defaultAutoRule: ChannelAutomationRule = automation ?? {
    channel_id: activeChannel.id, enabled: false, brief_prompt: '', cadence: 'daily', run_hour: 9, run_minute: 0, interval_hours: 24,
    template_id: null, duration_sec: 35, mode: 'balanced', generate_audio: true, last_run_at: null, next_run_at: null, last_template_id: null, last_status: 'idle', last_error: '', unread_draft_count: 0,
  }

  const handleCardEnter = (renderKey: string, ytId: string | null) => {
    setIsStripPaused(true)
    if (hoverTimerRef.current) clearTimeout(hoverTimerRef.current)
    if (ytId) hoverTimerRef.current = setTimeout(() => setPreviewCardKey(renderKey), 220)
  }
  const handleCardLeave = () => {
    if (hoverTimerRef.current) clearTimeout(hoverTimerRef.current)
    hoverTimerRef.current = null; setPreviewCardKey(null); setIsStripPaused(false)
  }

  const nicheLabel = channelProfile?.niche_label || activeChannel.name
  const q = search.trim().toLowerCase()
  const sortedTemplates = useMemo(() => [...templates].sort((a, b) => (b.addedAt || 0) - (a.addedAt || 0)), [templates])
  const filteredProjects = useMemo(() => sortedTemplates.filter((t) => !q || t.title.toLowerCase().includes(q) || (t.narrationScript || '').toLowerCase().includes(q)), [sortedTemplates, q])
  const formatTemplates = useMemo(
    () => sortedTemplates.filter((t) => Boolean(t.filePath || t.templateDna?.recipe || (t.templateDna && Object.keys(t.templateDna).length > 0))),
    [sortedTemplates],
  )
  const handleInstantiate = async (tplId: string) => {
    if (!onInstantiateFormat || instantiatingId) return
    setInstantiatingId(tplId)
    try { await onInstantiateFormat(tplId) } finally { setInstantiatingId(null) }
  }
  const filteredPresets = useMemo(() => nlePresets.filter((p) => !q || p.title.toLowerCase().includes(q) || p.description.toLowerCase().includes(q)), [nlePresets, q])

  const inspirations: InspirationItem[] = useMemo(() => {
    const byFormat = prototypes.filter((p) => p.format === studioCategory && Boolean(extractYtId(p.globalUrl, p.id)))
    const high = byFormat.filter((p) => (p.viewCount || 0) >= 10_000)
    const mid = byFormat.filter((p) => (p.viewCount || 0) >= 2_500)
    const low = byFormat.filter((p) => (p.viewCount || 0) >= 1_000)
    const unenriched = byFormat.filter((p) => (p.viewCount || 0) === 0)
    const pool = high.length >= 3 ? high : (mid.length > 0 ? mid : (low.length > 0 ? low : (unenriched.length > 0 ? unenriched : byFormat)))
    return [...pool]
      .sort((a, b) => (b.viralScore || 0) - (a.viralScore || 0) || (b.viewCount || 0) - (a.viewCount || 0)).slice(0, 8)
      .map((p): InspirationItem => {
        const ytId = extractYtId(p.globalUrl, p.id)
        const title = (p.globalTitle || p.prototypeTitle || '').trim()
        return {
          key: `proto_${p.id}`, ytId, format: p.format, title, views: p.globalViewsFormatted || '0', likes: p.likesFormatted || '', durationText: p.durationText || '',
          viralScore: p.viralScore || 0, sourceChannel: p.sourceChannelName || '', hook: p.prototypeHook || p.hookAnalysis || '',
          url: p.globalUrl || '', thumbUrl: ytId ? `https://i.ytimg.com/vi/${ytId}/hqdefault.jpg` : null, prompt: p.prototypeHook ? `${title} — ${p.prototypeHook}` : title,
        }
      })
  }, [prototypes, studioCategory])
  const halfItems = useMemo(() => (!inspirations.length ? [] : Array.from({ length: Math.max(1, Math.ceil(12 / inspirations.length)) }, () => inspirations).flat()), [inspirations])

  const submitPrompt = () => {
    if (studioCategory === 'video') return
    const clean = promptText.trim()
    if (!clean) return
    setPromptText('')
    if (!onStartPromptProject) { onStartNewStudio(); return }
    onStartPromptProject(clean, { templateId: selectedFormatId || undefined, durationSec, mode })
  }

  return (
    <div className="ch-st-shell w-full" data-testid="channel-studio-hub">
      <aside className="ch-st-side">
        <div className="flex items-center gap-1.5">
          <button type="button" onClick={() => setSideTab('projects')} className={`ch-st-pill flex-1 justify-center ${sideTab === 'projects' ? 'ch-st-pill-on' : ''}`}>Projelerim</button>
          <button type="button" onClick={() => setSideTab('formats')} className={`ch-st-pill flex-1 justify-center ${sideTab === 'formats' ? 'ch-st-pill-on' : ''}`}>Formatlarım</button>
        </div>

        <input type="text" value={search} onChange={(e) => setSearch(e.target.value)} data-testid="studio-hub-search" placeholder="Projelerde ara..." className={`${INP_CLS} !py-1.5`} />

        <div className="flex-1 min-h-0 overflow-y-auto space-y-1.5">
          {sideTab === 'projects' ? (
            filteredProjects.length > 0 ? (
              filteredProjects.map((tpl) => {
                const thumb = !brokenImgs[tpl.id] ? resolveProjectThumb(tpl) : { kind: 'meta' as const }
                const statusLbl = tpl.audioPath ? 'Hazır' : 'Taslak'
                const visLbl = projectVisualLabel(tpl)
                return (
                  <div
                    key={tpl.id} role="button" tabIndex={0} data-testid={`studio-hub-tpl-${tpl.id}`}
                    onClick={() => onOpenTemplate(tpl)}
                    onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onOpenTemplate(tpl) } }}
                    className="ch-st-item group"
                  >
                    <div className="ch-st-thumb">
                      {thumb.kind === 'image' && thumb.src ? (
                        <img src={thumb.src} alt={tpl.title} className="w-full h-full object-cover" onError={() => setBrokenImgs((b) => ({ ...b, [tpl.id]: true }))} />
                      ) : thumb.kind === 'video' && thumb.src ? (
                        <video src={thumb.src} preload="metadata" muted playsInline className="w-full h-full object-cover" onError={() => setBrokenImgs((b) => ({ ...b, [tpl.id]: true }))} />
                      ) : (
                        <div className="flex flex-col items-center justify-center leading-tight text-center px-0.5">
                          <span className="text-[9px] font-mono font-bold text-white">{tpl.slots?.length ?? 0}S</span>
                          <span className="text-[7px] font-mono text-sky-300">{statusLbl}</span>
                        </div>
                      )}
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className={`text-xs font-semibold ${TXT_MAIN} truncate`}>{tpl.title}</div>
                      <div className="text-[10px] font-mono text-zinc-400 truncate">
                        {tpl.durationSec || 15}s • {tpl.slots?.length ?? 0} Sahne • {statusLbl}{visLbl ? ` • ${visLbl}` : ''}
                      </div>
                    </div>
                    <button type="button" aria-label="Projeyi Sil" title="Projeyi Sil" onClick={(e) => { e.stopPropagation(); onDeleteTemplate(tpl.id) }} className="ch-c-del opacity-60 group-hover:opacity-100 shrink-0">
                      <AppIcon name="close" className="w-3.5 h-3.5" />
                    </button>
                  </div>
                )
              })
            ) : (
              <div className="text-[11px] text-zinc-400 py-4 text-center">Kayıtlı proje bulunamadı.</div>
            )
          ) : (
            <>
              {formatTemplates.map((tpl) => {
                const rec = tpl.templateDna?.recipe
                const beatCount = rec?.beats?.length ?? tpl.slots?.length ?? 0
                const avgCut = rec?.rhythm?.avg_cut_sec ?? tpl.templateDna?.avg_cut_sec
                return (
                  <div key={tpl.id} className="ch-st-item flex-col !items-stretch gap-1.5">
                    <button type="button" onClick={() => onOpenTemplate(tpl)} className="text-left min-w-0 cursor-pointer">
                      <div className={`text-xs font-semibold ${TXT_MAIN} truncate`}>{tpl.title}</div>
                      <div className="text-[10px] font-mono text-zinc-400">
                        {beatCount ? `${beatCount} Sahne` : 'Format'}{avgCut ? ` • ${avgCut}s kesim` : ` • ${tpl.durationSec || 15}s`}
                      </div>
                    </button>
                    {onInstantiateFormat && (
                      <button
                        type="button"
                        data-testid="recipe-instantiate-btn"
                        disabled={instantiatingId === tpl.id}
                        onClick={() => void handleInstantiate(tpl.id)}
                        className="ch-st-pill ch-st-pill-on !py-1 !text-[10px] justify-center"
                      >
                        {instantiatingId === tpl.id ? 'Hazırlanıyor...' : 'Bu Formatla Başlat'}
                      </button>
                    )}
                  </div>
                )
              })}
              {filteredPresets.map((p) => (
                <button key={p.id} type="button" onClick={() => setPromptText((prev) => prev.trim() || `${p.title}: ${p.description}`)} className="ch-st-item">
                  <div className="min-w-0 flex-1">
                    <div className={`text-xs font-semibold ${TXT_MAIN} truncate`}>{p.title}</div>
                    <div className="text-[10px] font-mono text-zinc-400">{p.duration_sec || 30}s • {p.category || 'Format'}</div>
                  </div>
                </button>
              ))}
              {!formatTemplates.length && !filteredPresets.length && (
                <div className="text-[11px] text-zinc-400 py-4 text-center">Henüz format yok.</div>
              )}
            </>
          )}
        </div>

        <div className="ch-st-fmt-foot">
          <div className="flex items-center justify-between text-[10px] font-semibold text-zinc-500">
            <span>Kayıtlı Formatlar</span>
            <span className="font-mono text-[#0A192F]">{nlePresets.length}</span>
          </div>
          {nlePresets.length > 0 ? (
            <div className="flex flex-wrap gap-1 mt-1">
              {nlePresets.slice(0, 3).map((p) => (
                <button key={p.id} type="button" onClick={() => setSideTab('formats')} className="ch-badge ch-b-cyan truncate max-w-[110px] cursor-pointer">{p.category || p.title}</button>
              ))}
            </div>
          ) : (
            <div className="text-[10px] text-zinc-400 mt-0.5">Referans klonladıkça burada birikir.</div>
          )}
        </div>
      </aside>

      <div className="ch-st-main studio-grid-bg relative">
        <div className="ch-st-hero-col my-auto space-y-3 relative">
          <div className="flex items-center justify-between gap-3 flex-wrap">
            <h2 className="text-xl font-bold text-[#0A192F] tracking-tight">Üretim Stüdyosu</h2>
            <div className="flex items-center gap-2 shrink-0">
              <button type="button" data-testid="studio-automation-btn" onClick={toggleAutomation} className={`ch-st-pill ${showAutomation ? 'ch-st-pill-on' : ''}`}>
                {automation?.enabled && <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />}<span>Otomasyon</span>
                {(automation?.unread_draft_count ?? 0) > 0 && <span data-testid="studio-automation-badge" className="px-1.5 rounded-full bg-[#2563EB] text-white text-[9px] font-mono">{automation?.unread_draft_count}</span>}
              </button>
              <button type="button" data-testid="studio-start-ref-btn" onClick={() => { setShowAutomation(false); setShowRefPanel((v) => !v) }} className={`ch-st-pill ${showRefPanel ? 'ch-st-pill-on' : ''}`}>+ Referansla Başla</button>
              <button type="button" data-testid="open-free-studio-btn" onClick={onStartNewStudio} className="ch-st-pill ch-st-pill-on">+ Boş Proje</button>
            </div>
          </div>
          {showAutomation && (
            <StudioAutomationDrawer
              channelId={activeChannel.id} channelName={activeChannel.name} initialRule={defaultAutoRule} templates={sortedTemplates}
              onClose={() => setShowAutomation(false)} onSaved={setAutomation}
              onRunCompleted={(rule, tpl) => { setAutomation(rule); if (tpl) onTemplateCreated?.(tpl) }}
              onOpenTemplateById={(tplId) => { const found = sortedTemplates.find((t) => t.id === tplId); if (found) onOpenTemplate(found) }}
            />
          )}

          {showRefPanel && (
            <div data-testid="studio-ref-panel" className="ch-st-ref-pop">
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-bold text-[#0A192F]">Referans Video ile Başla</span>
                <button type="button" aria-label="Referans Panelini Kapat" onClick={() => setShowRefPanel(false)} className="text-xs text-zinc-400 hover:text-[#0A192F] cursor-pointer">✕</button>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <input type="url" value={refUrl} onChange={(e) => setRefUrl(e.target.value)} placeholder="YouTube Shorts URL yapıştırın..." className={`${INP_CLS} flex-1 min-w-[200px]`} />
                <button type="button" disabled={isCloningUrl || !refUrl.trim()} onClick={() => { if (refUrl.trim()) onCloneTemplateFromUrl?.(refUrl.trim()) }} className="ch-st-pill ch-st-pill-on">{isCloningUrl ? 'Klonlanıyor...' : 'Klonla'}</button>
                <button type="button" onClick={() => { setShowRefPanel(false); onPickReferenceFile?.() }} className="ch-st-pill">Bilgisayardan Video Seç</button>
              </div>
            </div>
          )}

          {isCloningUrl && (
            <div data-testid="studio-cloning-banner" className="flex items-center gap-2.5 px-3.5 py-2.5 rounded-xl bg-white border border-[#0A192F]/20 shadow-sm text-xs font-medium text-[#0A192F]">
              <span className="w-3.5 h-3.5 rounded-full border-2 border-[#0A192F]/25 border-t-[#0A192F] animate-spin shrink-0" />
              <span>Referans video indiriliyor ve sahne kurgusu çözümleniyor...</span>
            </div>
          )}

          <div data-testid="studio-prompt-box" className="ch-st-prompt">
            <textarea
              ref={promptRef}
              rows={3}
              data-testid="studio-prompt-input"
              value={promptText}
              onChange={(e) => setPromptText(e.target.value)}
              onKeyDown={(e) => { if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') { e.preventDefault(); submitPrompt() } }}
              placeholder={`${nicheLabel} nişinde yeni bir Shorts fikri yaz...`}
              className="w-full resize-none bg-transparent text-sm text-[#07090E] placeholder:text-[#94A3B8] border-0 p-0 focus:outline-none"
            />
            <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-[#E2E8F0]">
              <div className="flex items-center gap-1.5 flex-wrap">
                <button type="button" aria-label="Medya veya Referans Ekle" onClick={() => setShowRefPanel((v) => !v)} className="ch-st-pill">+</button>
                <button type="button" data-testid="studio-cat-short" onClick={() => setStudioCategory('short')} className={`ch-st-pill ${studioCategory === 'short' ? 'ch-st-pill-on' : ''}`}>Shorts 9:16</button>
                <button type="button" data-testid="studio-cat-video" onClick={() => setStudioCategory('video')} className={`ch-st-pill ${studioCategory === 'video' ? 'ch-st-pill-on' : ''}`}>Uzun Video 16:9</button>
                <select aria-label="Format Seçici" data-testid="studio-format-select" value={selectedFormatId} onChange={(e) => setSelectedFormatId(e.target.value)} className="ch-st-sel">
                  <option value="">Format: AI Önersin</option>
                  {sortedTemplates.map((t) => <option key={t.id} value={t.id}>Format: {t.title}</option>)}
                </select>
              </div>
              <div className="flex items-center gap-1.5">
                <select aria-label="Süre Seçici" data-testid="studio-duration-select" value={durationSec} onChange={(e) => setDurationSec(Number(e.target.value))} className="ch-st-sel">
                  <option value={0}>Süre: Otomatik</option>
                  <option value={25}>25sn</option>
                  <option value={35}>35sn</option>
                  <option value={45}>45sn</option>
                  <option value={60}>60sn</option>
                </select>
                <select aria-label="Üretim Modu" data-testid="studio-mode-select" value={mode} onChange={(e) => setMode(e.target.value as StudioPromptMode)} className="ch-st-sel">
                  <option value="balanced">Dengeli</option>
                  <option value="fast">Hızlı</option>
                  <option value="deep">Derin</option>
                </select>
                <button type="button" data-testid="studio-prompt-submit" aria-label="Üretimi Başlat" disabled={studioCategory === 'video' || !promptText.trim()} onClick={submitPrompt} className="ch-st-go">↑</button>
              </div>
            </div>
            {studioCategory === 'video' && (
              <div data-testid="studio-video-soon-notice" className="text-[11px] font-medium text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-2.5 py-1.5">
                Uzun Video 16:9 üretimi yakında — şimdilik yalnızca ilham önizlemesi açık.
              </div>
            )}
          </div>
        </div>

        <div data-testid="studio-inspiration-strip" className="space-y-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-bold text-[#0A192F]">İlham mı lazım?</span>
            <span className="text-[10px] font-mono text-[#64748B]">Global 100K+ Viral • Önizlemek için üzerine gel</span>
          </div>
          {halfItems.length > 0 ? (
            <div className="ch-st-insp-wrap">
              <div data-testid="studio-insp-marquee" className="ch-st-insp-track" style={isStripPaused || Boolean(activeInsp) ? { animationPlayState: 'paused' } : undefined}>
                {[0, 1].map((halfIdx) => (
                  <div key={halfIdx} data-testid={`studio-insp-half-${halfIdx}`} aria-hidden={halfIdx === 1 || undefined} className="ch-st-insp-half">
                    {halfItems.map((item, i) => {
                      const renderKey = `${halfIdx}_${i}_${item.key}`
                      const showImg = Boolean(item.thumbUrl) && !brokenImgs[item.key]
                      const isPlayingPreview = previewCardKey === renderKey && Boolean(item.ytId)
                      return (
                        <button
                          key={renderKey} type="button" aria-label={item.title}
                          data-testid={halfIdx === 0 && i < inspirations.length ? `studio-insp-card-${i}` : undefined}
                          onMouseEnter={() => handleCardEnter(renderKey, item.ytId)} onMouseLeave={handleCardLeave}
                          onClick={() => { setPreviewCardKey(null); setActiveInsp(item) }}
                          className={`ch-st-insp-card ${studioCategory === 'video' ? 'ch-st-insp-card-wide' : ''}`}
                        >
                          {showImg && <img src={item.thumbUrl || ''} alt={item.title} className="ch-st-insp-img" onError={() => setBrokenImgs((b) => ({ ...b, [item.key]: true }))} />}
                          {isPlayingPreview && (
                            <iframe
                              data-testid="insp-hover-video" title={item.title} allow="autoplay; encrypted-media"
                              src={`https://www.youtube-nocookie.com/embed/${item.ytId}?autoplay=1&mute=1&controls=0&loop=1&playlist=${item.ytId}&modestbranding=1&rel=0&playsinline=1`}
                              className="ch-st-insp-iframe"
                            />
                          )}
                        </button>
                      )
                    })}
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <div data-testid="studio-insp-syncing-note" className="flex items-center justify-between gap-2 py-3 px-3 rounded-xl border border-[#E2E8F0] bg-white">
              <span className="text-xs text-zinc-500">Global 100K+ viral içerikler arka planda taranıyor...</span>
            </div>
          )}
        </div>
      </div>
      <StudioInspirationModal item={activeInsp} onClose={() => setActiveInsp(null)} onUsePrompt={(prompt) => { setPromptText(prompt); promptRef.current?.focus() }} onCloneUrl={onCloneTemplateFromUrl} />
    </div>
  )
}
