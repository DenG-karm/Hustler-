import type { FC } from 'react'
import { AppIcon } from '../../ui/AppIcon'
import { ACT, BORDER, BTN_PRI, BTN_SEC } from './studioShared'

interface StudioHeaderProps {
  channelName?: string
  title: string
  duration?: number
  renderedOutputPath?: string
  filledSlotsCount: number
  slotsLength: number
  isLeftPanelOpen: boolean
  isRendering: boolean
  renderProfile: 'DRAFT' | 'FINAL'
  renderProgress?: number | null
  renderStep?: string
  onBack: () => void
  onOpenLeftPanel: () => void
  onOpenResult: () => void
  onRenderProfileChange?: (profile: 'DRAFT' | 'FINAL') => void
  onCancelRender?: () => void
  onRender: () => void
}

export const StudioHeader: FC<StudioHeaderProps> = ({
  channelName,
  title,
  duration = 15,
  renderedOutputPath,
  filledSlotsCount,
  slotsLength,
  isLeftPanelOpen,
  isRendering,
  renderProfile,
  renderProgress,
  renderStep,
  onBack,
  onOpenLeftPanel,
  onOpenResult,
  onRenderProfileChange,
  onCancelRender,
  onRender,
}) => {
  const allReady = slotsLength > 0 && filledSlotsCount === slotsLength
  const statusTone = renderedOutputPath || allReady
    ? 'bg-emerald-500/10 text-emerald-700 border border-emerald-500/20'
    : 'bg-[#EEF2F6] text-[#334155] border border-[#CBD5E1]'
  const statusText = renderedOutputPath
    ? 'Render Hazır'
    : isRendering
      ? 'Render Ediliyor'
      : allReady
        ? `${filledSlotsCount}/${slotsLength} Sahne • Hazır`
        : `${filledSlotsCount}/${slotsLength} Sahne`

  return (
    <header className="h-12 shrink-0 flex items-center justify-between gap-4 px-4 border-b border-[#E2E8F0] bg-white">
      <div className="flex items-center gap-2.5 min-w-0">
        <button type="button" onClick={onBack} className={`${BTN_SEC} shrink-0`}>
          <AppIcon name="left" className="w-3 h-3" />
          <span>Kanallara Dön</span>
        </button>
        {!isLeftPanelOpen && (
          <button
            type="button"
            onClick={onOpenLeftPanel}
            className={`p-1.5 rounded-xl ${BORDER} bg-white text-slate-500 hover:text-[#0A192F] cursor-pointer shrink-0`}
            title="Aç"
            aria-label="Aç"
          >
            <AppIcon name="right" className="w-3 h-3" />
          </button>
        )}
        <h1 className="text-xs font-semibold tracking-tight truncate max-w-sm">
          {channelName ? `${channelName} / ${title}` : title}{' '}
          <span className="font-mono text-slate-500">({duration}s)</span>
        </h1>
        <span className={`px-2 py-0.5 rounded-md text-[10px] font-mono font-semibold shrink-0 ${statusTone}`}>
          {statusText}
        </span>
      </div>
      <div className="flex items-center gap-1.5 shrink-0">
        <button type="button" onClick={() => window.dispatchEvent(new CustomEvent('hustler:toggle-ai'))} className={BTN_SEC} title="AI Asistan">
          <span className="w-1.5 h-1.5 rounded-full bg-[#0A192F] animate-pulse" />
          <span>AI Asistan</span>
        </button>
        {onRenderProfileChange && (
          <div data-testid="studio-render-profile" className={`inline-flex rounded-lg p-0.5 bg-[#F7F9FC] ${BORDER}`}>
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
                  renderProfile === prof ? `${ACT} shadow-2xs` : 'text-slate-500 hover:text-[#07090E]'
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
            className={`inline-flex items-center gap-1.5 px-2 py-1 rounded-lg bg-[#F7F9FC] ${BORDER}`}
          >
            <span className="text-[10px] font-mono font-semibold text-[#0A192F]">%{Math.round(renderProgress ?? 0)}</span>
            <span className="w-12 h-1.5 rounded-full bg-[#E2E8F0] overflow-hidden">
              <span className="block h-full bg-[#0A192F] transition-all" style={{ width: `${Math.min(100, Math.max(0, Math.round(renderProgress ?? 0)))}%` }} />
            </span>
          </div>
        )}
        {isRendering && onCancelRender && (
          <button type="button" data-testid="studio-cancel-render" onClick={onCancelRender} className={`${BTN_SEC} text-rose-600`}>
            İptal
          </button>
        )}
        <button type="button" disabled={isRendering} onClick={onRender} className={`${BTN_PRI} px-3`}>
          {isRendering ? '...' : 'Dışa Aktar'}
        </button>
        {renderedOutputPath && (
          <button
            type="button"
            onClick={onOpenResult}
            title="Son render sonucunu oynat"
            className="px-3 py-1.5 rounded-xl text-xs font-semibold bg-emerald-600 hover:bg-emerald-500 text-white shadow-xs cursor-pointer inline-flex items-center gap-1 shrink-0"
          >
            <AppIcon name="play" className="w-3 h-3" />
            <span>Sonucu Oynat</span>
          </button>
        )}
      </div>
    </header>
  )
}
