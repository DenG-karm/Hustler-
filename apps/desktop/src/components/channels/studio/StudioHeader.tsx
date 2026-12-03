import { memo, type FC } from 'react'
import { AppIcon } from '../../ui/AppIcon'
import type { ChannelShortsTemplate } from '../ChannelsScreen'
import { ACT, BTN_SEC, INP } from './studioShared'

interface StudioHeaderProps {
  title: string
  templateId?: string
  availableTemplates?: ChannelShortsTemplate[]
  duration?: number
  renderedOutputPath?: string
  isRendering: boolean
  canUndo?: boolean
  canRedo?: boolean
  renderProfile: 'DRAFT' | 'FINAL'
  renderProgress?: number | null
  renderStep?: string
  onBack: () => void
  onBindTemplate?: (tplId: string) => void
  onOpenResult: () => void
  onUndo?: () => void
  onRedo?: () => void
  onRenderProfileChange?: (profile: 'DRAFT' | 'FINAL') => void
  onCancelRender?: () => void
  onRender: () => void
}

export const StudioHeader: FC<StudioHeaderProps> = memo(({
  title,
  templateId,
  availableTemplates,
  duration = 15,
  renderedOutputPath,
  isRendering,
  canUndo = false,
  canRedo = false,
  renderProfile,
  renderProgress,
  renderStep,
  onBack,
  onBindTemplate,
  onOpenResult,
  onUndo,
  onRedo,
  onRenderProfileChange,
  onCancelRender,
  onRender,
}) => {
  const isFree = !templateId || templateId.startsWith('free_')
  const tplList = availableTemplates || []
  const hasCurrent = Boolean(templateId && tplList.some((t) => t.id === templateId))

  return (
    <header className="st-hdr">
      <div className="flex items-center gap-2 min-w-0">
        <button type="button" onClick={onBack} title="Kanallara Dön" className={`${BTN_SEC} shrink-0`}>
          <AppIcon name="left" className="w-3 h-3" />
          <span>Geri</span>
        </button>
        {onBindTemplate ? (
          <select
            aria-label="Aktif Şablon"
            value={isFree ? '' : templateId}
            onChange={(e) => onBindTemplate(e.target.value)}
            className={`${INP} !w-auto max-w-[220px] !py-1 !px-2 text-[11px] font-medium truncate cursor-pointer`}
          >
            <option value="">Serbest Kurgu (Şablonsuz)</option>
            {!isFree && !hasCurrent && (
              <option value={templateId}>{title} ({duration}s)</option>
            )}
            {tplList.map((t) => (
              <option key={t.id} value={t.id}>{t.title} ({t.durationSec || 15}s)</option>
            ))}
          </select>
        ) : (
          <span className="text-xs font-semibold text-[#07090E] truncate max-w-[220px]">
            {title} ({duration}s)
          </span>
        )}
      </div>
      <div className="flex items-center gap-1.5 shrink-0">
        {onUndo && (
          <button type="button" disabled={!canUndo} onClick={onUndo} title="Geri Al (Ctrl+Z)" aria-label="Geri Al" className={`${BTN_SEC} px-2 py-1 text-xs disabled:opacity-45`}>↶</button>
        )}
        {onRedo && (
          <button type="button" disabled={!canRedo} onClick={onRedo} title="Yinele (Ctrl+Shift+Z)" aria-label="Yinele" className={`${BTN_SEC} px-2 py-1 text-xs disabled:opacity-45`}>↷</button>
        )}
        <button type="button" onClick={() => window.dispatchEvent(new CustomEvent('hustler:toggle-ai'))} className={BTN_SEC} title="AI Asistan">
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
          <span>AI Asistan</span>
        </button>
        {onRenderProfileChange && (
          <div data-testid="studio-render-profile" className="st-prof">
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
                  renderProfile === prof ? ACT : 'text-[#64748B] hover:text-[#0A192F]'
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
            className="inline-flex items-center gap-1.5 px-2 py-1 rounded-lg bg-[#F7F9FC] border border-[#E2E8F0]"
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
        <button type="button" disabled={isRendering} onClick={onRender} className="st-cta">
          {isRendering ? '...' : 'Dışa Aktar'}
        </button>
        {renderedOutputPath && (
          <button
            type="button"
            onClick={onOpenResult}
            title="Son render sonucunu oynat"
            className="st-cta-ok"
          >
            <AppIcon name="play" className="w-3 h-3" />
            <span>Sonucu Oynat</span>
          </button>
        )}
      </div>
    </header>
  )
})
