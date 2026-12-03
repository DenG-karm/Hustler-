import { useEffect, useRef, useState, type FC, type PointerEvent as ReactPointerEvent, type ReactNode, type WheelEvent as ReactWheelEvent } from 'react'
import { AppIcon } from '../../ui/AppIcon'
import type { ChannelShortsTemplate, SubtitleStyleConfig, TemplateSlotItem } from '../channelTypes'
import type { StudioRailTab } from './StudioSceneInspector'
import { StudioStitchChat } from './StudioStitchChat'
import type { ProduceJobState } from './useProduceJob'
import type { ChatEditResult, InitialChatPrompt, StudioChatResult } from './useStudioActions'

interface StudioStitchCanvasProps {
  template: ChannelShortsTemplate
  availableTemplates?: ChannelShortsTemplate[]
  channelName?: string
  channelNiche?: string
  topic: string
  slots: TemplateSlotItem[]
  duration: number
  time?: number
  subStyle: SubtitleStyleConfig
  isPlaying: boolean
  isAudioReady: boolean
  isAnalyzing: boolean
  isRendering: boolean
  renderProfile: 'DRAFT' | 'FINAL'
  renderProgress?: number | null
  renderStep?: string
  renderedOutputPath?: string
  canUndo: boolean
  canRedo: boolean
  activePanel: StudioRailTab | null
  onSetActivePanel: (tab: StudioRailTab | null) => void
  onSelectScene?: (idx: number) => void
  onTogglePlay: () => void
  onTopicChange: (v: string) => void
  onAnalyze: (slotCount?: number) => void
  onBack: () => void
  onSelectTemplate?: (tplId: string) => void
  onUndo: () => void
  onRedo: () => void
  onRenderProfileChange?: (profile: 'DRAFT' | 'FINAL') => void
  onCancelRender?: () => void
  onRender: () => void
  onOpenResult: () => void
  produceJob?: ProduceJobState
  onAutoFillMedia?: () => void
  isAutoFillingMedia?: boolean
  onChatEdit?: (instruction: string, mode: 'balanced' | 'fast' | 'deep') => Promise<ChatEditResult | null>
  onStudioChat?: (message: string, history: { role: 'user' | 'director'; text: string }[], mode: 'balanced' | 'fast' | 'deep') => Promise<StudioChatResult | null>
  onProduceFromChat?: (prompt: string, mode: 'balanced' | 'fast' | 'deep', opts?: { durationSec?: number; templateId?: string }) => void
  onCloneReferenceUrl?: (url: string) => void
  initialChatPrompt?: InitialChatPrompt | null
  isChatEditing?: boolean
  previewNode: ReactNode
  timelineNode: ReactNode
  inspectorNode: ReactNode
}

const VISUAL_SRC_META: Record<string, { label: string; cls: string }> = {
  pool: { label: 'Havuz', cls: 'bg-[#EEF2FF] text-[#1E40AF]' },
  data_card: { label: 'Veri Kartı', cls: 'bg-sky-50 text-sky-700' },
  pexels: { label: 'Pexels', cls: 'bg-emerald-50 text-emerald-700' },
  ai_image: { label: 'AI', cls: 'bg-amber-50 text-amber-800' },
  stock: { label: 'Stok HD', cls: 'bg-teal-50 text-teal-700' },
}

export const StudioStitchCanvas: FC<StudioStitchCanvasProps> = ({
  template, channelName, channelNiche, topic, slots, duration, time = 0, subStyle,
  isPlaying, isAudioReady, isAnalyzing, isRendering, renderProfile, renderProgress, renderStep,
  renderedOutputPath, canUndo, canRedo, activePanel, onSetActivePanel, onSelectScene, onTogglePlay, onTopicChange,
  onAnalyze, onBack, onUndo, onRedo, onRenderProfileChange, onCancelRender,
  onRender, onOpenResult, produceJob, onAutoFillMedia, isAutoFillingMedia = false, onChatEdit, onStudioChat, onProduceFromChat, onCloneReferenceUrl, initialChatPrompt, isChatEditing = false, previewNode, timelineNode, inspectorNode,
}) => {
  const [isNleOpen, setIsNleOpen] = useState(false)
  const [selectedVideoTitle, setSelectedVideoTitle] = useState(template.title)
  useEffect(() => { setSelectedVideoTitle(template.title) }, [template.title])
  const [tool, setTool] = useState<'select' | 'pan'>('select')
  const [pan, setPan] = useState({ x: 0, y: 0 })
  const [zoom, setZoom] = useState(100)
  const [showMoreMenu, setShowMoreMenu] = useState(false)
  const panDragRef = useRef<{ sx: number; sy: number; px: number; py: number } | null>(null)

  const recipe = template.templateDna?.recipe
  const avgCut = recipe?.rhythm?.avg_cut_sec ?? template.templateDna?.avg_cut_sec ?? Number((duration / Math.max(1, slots.length)).toFixed(1))
  const capFont = recipe?.caption_dna?.font || subStyle.font
  const dnaFontCls = capFont === 'serif' ? 'font-serif' : capFont === 'mono' ? 'font-mono' : 'font-sans'

  const handleCanvasDown = (e: ReactPointerEvent<HTMLDivElement>) => {
    const target = e.target as HTMLElement
    const isEmpty = target === e.currentTarget || Boolean(target.dataset.stitchStage)
    if (tool !== 'pan' && !isEmpty) return
    panDragRef.current = { sx: e.clientX, sy: e.clientY, px: pan.x, py: pan.y }
    e.currentTarget.setPointerCapture?.(e.pointerId)
  }
  const handleCanvasMove = (e: ReactPointerEvent<HTMLDivElement>) => {
    const drag = panDragRef.current
    if (!drag) return
    setPan({ x: drag.px + (e.clientX - drag.sx), y: drag.py + (e.clientY - drag.sy) })
  }
  const handleCanvasUp = () => { panDragRef.current = null }
  const handleCanvasWheel = (e: ReactWheelEvent<HTMLDivElement>) => {
    if (!e.ctrlKey && !e.metaKey) return
    e.preventDefault()
    setZoom((z) => Math.max(40, Math.min(135, z + (e.deltaY < 0 ? 10 : -10))))
  }
  const handleCanvasDoubleClick = (e: React.MouseEvent<HTMLDivElement>) => {
    const target = e.target as HTMLElement
    if (target === e.currentTarget || Boolean(target.dataset.stitchStage)) { setPan({ x: 0, y: 0 }); setZoom(100) }
  }
  const togglePanel = (tab: StudioRailTab) => onSetActivePanel(activePanel === tab ? null : tab)

  return (
    <div className="st-stitch-root">
      <header data-testid="stitch-context-bar" className="st-stitch-bar">
        <div className="flex items-center gap-2 min-w-0">
          <button type="button" onClick={onBack} className="ch-st-pill shrink-0">← Stüdyoya Dön</button>
          <span className="text-xs font-bold text-[#0A192F] truncate max-w-[180px]">{template.title}</span>
        </div>

        <div className="flex items-center gap-1.5 flex-wrap justify-center relative">
          <button type="button" onClick={onTogglePlay} className="ch-st-pill">{isPlaying ? '❚❚ Duraklat' : '▶ Oynat'}</button>
          <button type="button" disabled={isAnalyzing} onClick={() => onAnalyze()} className="ch-st-pill">✦ Varyasyon</button>
          <button type="button" data-testid="stitch-toggle-nle-btn" onClick={() => setIsNleOpen((v) => !v)} className={`ch-st-pill ${isNleOpen ? 'ch-st-pill-on' : ''}`}>
            ✂ Özelleştir (NLE)
          </button>
          <button type="button" onClick={() => setShowMoreMenu((v) => !v)} className="ch-st-pill">⋯ Diğer</button>
          {showMoreMenu && (
            <div className="st-stitch-pop">
              <button type="button" onClick={() => { setPan({ x: 0, y: 0 }); setZoom(100); setShowMoreMenu(false) }} className="ch-st-item !py-1 text-[11px]">Görünümü Sıfırla</button>
              <button type="button" onClick={() => { togglePanel('stats'); setShowMoreMenu(false) }} className="ch-st-item !py-1 text-[11px]">Paket Özeti</button>
            </div>
          )}
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          {onRenderProfileChange && (
            <div data-testid="studio-render-profile" className="st-prof">
              {([['DRAFT', '540p Taslak'], ['FINAL', '1080p HD']] as const).map(([prof, label]) => (
                <button key={prof} type="button" disabled={isRendering} onClick={() => onRenderProfileChange(prof)} className={`px-2 py-0.5 rounded-md text-[10px] font-semibold cursor-pointer disabled:opacity-50 ${renderProfile === prof ? 'bg-[#0A192F] text-white' : 'text-[#64748B] hover:text-[#0A192F]'}`}>
                  {label}
                </button>
              ))}
            </div>
          )}
          {isRendering && (
            <div data-testid="studio-render-progress" title={renderStep || 'Render ediliyor'} className="inline-flex items-center gap-1 px-2 py-0.5 rounded-lg bg-[#F7F9FC] border border-[#E2E8F0]">
              <span className="text-[10px] font-mono font-semibold text-[#0A192F]">%{Math.round(renderProgress ?? 0)}</span>
            </div>
          )}
          {isRendering && onCancelRender && (
            <button type="button" data-testid="studio-cancel-render" onClick={onCancelRender} className="ch-st-pill text-rose-600">İptal</button>
          )}
          <span className={`ch-badge ${isAudioReady ? 'ch-b-cyan' : 'bg-[#F1F5F9] text-[#64748B]'}`}>{isAudioReady ? 'Hazır' : 'Taslak'}</span>
          <button type="button" disabled={isRendering} onClick={onRender} className="st-cta"><span>⬇</span><span>Dışa Aktar</span></button>
          {renderedOutputPath && <button type="button" onClick={onOpenResult} className="st-cta-ok">Sonucu Oynat</button>}
        </div>
      </header>

      <div className="st-stitch-body">
        <StudioStitchChat
          template={template} channelName={channelName} channelNiche={channelNiche} topic={topic}
          slots={slots} duration={duration} isAudioReady={isAudioReady} isAnalyzing={isAnalyzing}
          isChatEditing={isChatEditing} produceJob={produceJob}
          selectedVideoTitle={selectedVideoTitle}
          onClearSelectedVideo={() => setSelectedVideoTitle('')}
          onTopicChange={onTopicChange} onAnalyze={onAnalyze} onChatEdit={onChatEdit} onStudioChat={onStudioChat}
          onProduceFromChat={onProduceFromChat} onFillMediaFromChat={onAutoFillMedia} onCloneReferenceUrl={onCloneReferenceUrl}
          initialChatPrompt={initialChatPrompt}
        />

        <div
          data-testid="stitch-infinite-canvas"
          onPointerDown={handleCanvasDown} onPointerMove={handleCanvasMove} onPointerUp={handleCanvasUp} onPointerCancel={handleCanvasUp}
          onWheel={handleCanvasWheel} onDoubleClick={handleCanvasDoubleClick}
          className={`st-stitch-canvas studio-grid-bg ${tool === 'pan' ? 'cursor-grab' : ''}`}
        >
          <div data-stitch-stage="1" style={{ transform: `translate3d(${pan.x}px, ${pan.y}px, 0) scale(${zoom / 100})` }} className="st-stitch-stage">
            <div
              data-testid="stitch-video-card"
              onClick={() => setSelectedVideoTitle(template.title)}
              className="flex flex-col items-center gap-2.5 bg-transparent border-0 p-0 shadow-none"
            >
              <div className="w-full flex items-center justify-between gap-2 text-[10px] font-mono font-semibold text-[#64748B] px-1">
                <span className="truncate text-[#0A192F] max-w-[155px]">{template.title}</span>
                <button
                  type="button"
                  data-testid="stitch-format-recipe-card"
                  onClick={(e) => { e.stopPropagation(); togglePanel('captions') }}
                  title="Format Reçetesini Düzenle"
                  className="ch-st-pill !px-2 !py-0.5 !text-[10px] inline-flex items-center gap-1"
                >
                  <span className={`font-bold text-[#0A192F] ${dnaFontCls}`}>Aa</span>
                  <span>• {capFont} • {avgCut}s</span>
                </button>
              </div>
              <div className={`st-stitch-preview-box group rounded-[24px] overflow-hidden shadow-[0_22px_50px_rgba(10,25,47,0.24)] ring-1 ring-black/10 ${isNleOpen ? 'st-stitch-preview-box-sm' : ''}`}>{previewNode}</div>
              <div className="rounded-full bg-white/90 backdrop-blur-md border border-[#E2E8F0] shadow-sm px-3 py-1 flex items-center gap-3 text-[10px] font-mono text-[#475569]">
                <button type="button" onClick={(e) => { e.stopPropagation(); onTogglePlay() }} className="hover:text-[#0A192F] cursor-pointer font-bold">{isPlaying ? '❚❚' : '▶'}</button>
                <span>{time.toFixed(1)}s / {duration}s</span>
                <button type="button" onClick={(e) => { e.stopPropagation(); setIsNleOpen((v) => !v) }} className="hover:text-[#0A192F] cursor-pointer font-semibold">✂ NLE</button>
              </div>
            </div>

            <div data-testid="stitch-scenes-card" className="st-stitch-scenes rounded-2xl shadow-sm border border-[#E2E8F0]">
              <div className="flex items-center justify-between gap-2 mb-2">
                <span className="text-[10px] font-mono font-bold text-[#64748B]">SAHNE AKIŞI ({slots.length})</span>
                {onAutoFillMedia && (
                  <button
                    type="button" data-testid="stitch-auto-fill-media-btn"
                    disabled={isAutoFillingMedia || Boolean(produceJob?.isActive)}
                    onClick={onAutoFillMedia}
                    className="ch-st-pill !px-2 !py-0.5 !text-[10px] disabled:opacity-50"
                  >
                    {isAutoFillingMedia ? 'Dolduruluyor...' : 'Görselleri Doldur'}
                  </button>
                )}
              </div>
              <div className="space-y-1.5 max-h-[420px] overflow-y-auto pr-0.5">
                {slots.map((s, idx) => {
                  const isActive = time >= s.start_sec && time <= s.end_sec + 0.05
                  const visMeta = s.visual_source ? VISUAL_SRC_META[s.visual_source] : undefined
                  const cleanLabel = (s.label || '').replace(/^#\d+\s*/, '').trim() || 'Sahne'
                  return (
                    <button key={s.slot_id || idx} type="button" onClick={() => onSelectScene?.(idx)} className={`ch-st-item !py-2 !px-2.5 ${isActive ? 'border-[#2563EB] bg-[#EEF2FF]' : ''}`}>
                      <span className="text-[11px] font-semibold text-[#0A192F] truncate">#{idx + 1} {cleanLabel}</span>
                      <span className="flex items-center gap-1 shrink-0">
                        {visMeta && <span className={`px-1.5 py-0.5 rounded text-[9px] font-semibold ${visMeta.cls}`}>{visMeta.label}</span>}
                        <span className="text-[10px] font-mono text-[#64748B]">{s.start_sec.toFixed(0)}-{s.end_sec.toFixed(0)}s</span>
                      </span>
                    </button>
                  )
                })}
              </div>
            </div>
          </div>

          <div data-testid="stitch-right-tools" className="st-stitch-tools">
            <button type="button" onClick={() => setTool('select')} className={`st-stitch-tool-btn ${tool === 'select' ? 'st-stitch-tool-on' : ''}`}><AppIcon name="bolt" className="w-3.5 h-3.5" /><span>Seç</span></button>
            <button type="button" onClick={() => setTool('pan')} className={`st-stitch-tool-btn ${tool === 'pan' ? 'st-stitch-tool-on' : ''}`}><AppIcon name="menu" className="w-3.5 h-3.5" /><span>Kaydır</span></button>
            <button type="button" onClick={() => setIsNleOpen((v) => !v)} className={`st-stitch-tool-btn ${isNleOpen ? 'st-stitch-tool-on' : ''}`}><AppIcon name="film" className="w-3.5 h-3.5" /><span>NLE</span></button>
            <button type="button" data-testid="stitch-tool-script" onClick={() => togglePanel('script')} className={`st-stitch-tool-btn ${activePanel === 'script' ? 'st-stitch-tool-on' : ''}`}><AppIcon name="edit" className="w-3.5 h-3.5" /><span>Senaryo</span></button>
            <button type="button" data-testid="stitch-tool-captions" onClick={() => togglePanel('captions')} className={`st-stitch-tool-btn ${activePanel === 'captions' ? 'st-stitch-tool-on' : ''}`}><AppIcon name="spark" className="w-3.5 h-3.5" /><span>Altyazı</span></button>
            <button type="button" data-testid="stitch-tool-pool" onClick={() => togglePanel('pool')} className={`st-stitch-tool-btn ${activePanel === 'pool' ? 'st-stitch-tool-on' : ''}`}><AppIcon name="plus" className="w-3.5 h-3.5" /><span>Havuz</span></button>
          </div>

          {activePanel && <div className="st-stitch-float-drawer">{inspectorNode}</div>}

          <div className="st-stitch-zoom">
            <button type="button" disabled={!canUndo} onClick={onUndo} title="Geri Al" className="ch-st-pill !px-1.5 disabled:opacity-40">↶</button>
            <button type="button" disabled={!canRedo} onClick={onRedo} title="Yinele" className="ch-st-pill !px-1.5 disabled:opacity-40">↷</button>
            <button type="button" onClick={() => setZoom((z) => Math.max(40, z - 15))} className="ch-st-pill !px-1.5">-</button>
            <span className="text-[11px] font-mono font-bold text-[#0A192F] w-9 text-center">{zoom}%</span>
            <button type="button" onClick={() => setZoom((z) => Math.min(135, z + 15))} className="ch-st-pill !px-1.5">+</button>
          </div>
        </div>
      </div>

      {isNleOpen && <div className="st-stitch-nle-drawer">{timelineNode}</div>}
    </div>
  )
}
