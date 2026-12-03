import { useState, useRef, useEffect, type FC, type MouseEvent as ReactMouseEvent } from 'react'
import type { ChannelItem } from '../../store/flowTypes'
import { useFlowStore } from '../../store/flowStore'
import { resolveChannelAvatar } from './channelMetadata'
import { openExternalWithToast } from './channelTypes'
import { AppIcon } from '../ui/AppIcon'

export interface Position {
  x: number
  y: number
}

export interface DraggableChannelCardProps {
  channel: ChannelItem
  initialPosition: Position
  onPositionChange?: (id: string, pos: Position) => void
  onSelect?: (id: string) => void
  onDelete?: (id: string) => void
}

export const DraggableChannelCard: FC<DraggableChannelCardProps> = ({
  channel,
  initialPosition,
  onPositionChange,
  onSelect,
  onDelete,
}) => {
  const [position, setPosition] = useState<Position>(initialPosition)
  const [isDragging, setIsDragging] = useState(false)
  const [failedUrl, setFailedUrl] = useState<string | null>(null)
  const [isEditingDesc, setIsEditingDesc] = useState(false)
  const [draftDesc, setDraftDesc] = useState(channel.description || '')
  const [isSavingDesc, setIsSavingDesc] = useState(false)

  const saveDesc = async () => {
    if (isSavingDesc) return
    setIsSavingDesc(true)
    const ok = await useFlowStore.getState().updateChannel(channel.id, { description: draftDesc })
    setIsSavingDesc(false)
    if (ok) setIsEditingDesc(false)
  }

  const cardRef = useRef<HTMLDivElement>(null)
  const posRef = useRef<Position>(initialPosition)
  const rafId = useRef<number | null>(null)
  const hasMovedRef = useRef<boolean>(false)

  useEffect(() => {
    posRef.current = initialPosition
    setPosition(initialPosition)
    if (cardRef.current && !isDragging) {
      cardRef.current.style.transform = `translate3d(${initialPosition.x}px, ${initialPosition.y}px, 0)`
    }
  }, [initialPosition.x, initialPosition.y, isDragging])

  useEffect(() => () => { if (rafId.current !== null) cancelAnimationFrame(rafId.current) }, [])

  const handleMouseDown = (e: ReactMouseEvent<HTMLDivElement>) => {
    const target = e.target as HTMLElement
    if (target.closest('button,a,input,textarea')) return
    e.preventDefault()
    setIsDragging(true)
    hasMovedRef.current = false

    const startX = e.clientX
    const startY = e.clientY
    const originX = posRef.current.x
    const originY = posRef.current.y
    let latestX = originX
    let latestY = originY

    const handleMouseMove = (moveEvent: globalThis.MouseEvent) => {
      const deltaX = moveEvent.clientX - startX
      const deltaY = moveEvent.clientY - startY
      if (!hasMovedRef.current && (Math.abs(deltaX) > 3 || Math.abs(deltaY) > 3)) hasMovedRef.current = true
      const parent = cardRef.current?.parentElement
      const maxX = parent && parent.clientWidth > 380 ? parent.clientWidth - 372 : 2200
      const maxY = parent && parent.clientHeight > 280 ? parent.clientHeight - 260 : 1200
      latestX = Math.min(maxX, Math.max(12, originX + deltaX))
      latestY = Math.min(maxY, Math.max(12, originY + deltaY))
      if (rafId.current === null) {
        rafId.current = requestAnimationFrame(() => {
          if (cardRef.current) cardRef.current.style.transform = `translate3d(${latestX}px, ${latestY}px, 0)`
          rafId.current = null
        })
      }
    }

    const handleMouseUp = () => {
      if (rafId.current !== null) { cancelAnimationFrame(rafId.current); rafId.current = null }
      window.removeEventListener('mousemove', handleMouseMove)
      window.removeEventListener('mouseup', handleMouseUp)
      setIsDragging(false)
      if (hasMovedRef.current) {
        const finalPos = { x: latestX, y: latestY }
        posRef.current = finalPos
        setPosition(finalPos)
        onPositionChange?.(channel.id, finalPos)
      }
    }

    window.addEventListener('mousemove', handleMouseMove, { passive: true })
    window.addEventListener('mouseup', handleMouseUp)
  }

  const avatarData = resolveChannelAvatar(channel.channel_url, channel.name)
  const liveStats = useFlowStore((s) => s.channelLiveStats)[channel.id]
  const effectiveAvatar = liveStats?.avatar_url || channel.avatar_url || avatarData.avatarUrl
  const imgFailed = !effectiveAvatar || failedUrl === effectiveAvatar

  return (
    <div
      ref={cardRef}
      onMouseDown={handleMouseDown}
      onClick={() => { if (!hasMovedRef.current) onSelect?.(channel.id) }}
      style={{ transform: `translate3d(${position.x}px, ${position.y}px, 0)`, position: 'absolute', top: 0, left: 0 }}
      className={`ch-drag ${isDragging ? 'ch-c-on' : 'ch-c-off'}`}
      data-testid={`channel-card-${channel.id}`}
    >
      <div className="ch-drag-hd">
        <div className="flex items-center gap-3 min-w-0">
          <div className="ch-drag-av">
            {!imgFailed ? (
              <img src={effectiveAvatar} alt={channel.name} referrerPolicy="no-referrer" onError={() => setFailedUrl(effectiveAvatar)} className="w-full h-full object-cover" loading="lazy" />
            ) : (
              <span className="font-bold text-sm text-[#07090E]">{avatarData.fallbackLetter}</span>
            )}
          </div>
          <div className="min-w-0 flex-1">
            <h3 className="text-[15px] font-semibold text-[#07090E] truncate">{channel.name}</h3>
            <button
              type="button"
              onMouseDown={(e) => e.stopPropagation()}
              onClick={(e) => { e.stopPropagation(); void openExternalWithToast(channel.channel_url) }}
              title={channel.channel_url}
              className="ch-drag-url"
            >
              {channel.channel_url.replace(/^https?:\/\/(www\.)?/, '')} ↗
            </button>
          </div>
        </div>

        <div className="flex items-center gap-1 shrink-0">
          <span className="text-slate-400 p-1 cursor-grab font-mono">⠿</span>
          {onDelete && (
            <button type="button" onClick={(e) => { e.stopPropagation(); onDelete(channel.id) }} className="ch-c-del" aria-label="Kanalı Sil">
              <AppIcon name="close" className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>

      <div className="mt-3 min-h-[42px]">
        {isEditingDesc ? (
          <div className="space-y-1.5" onMouseDown={(e) => e.stopPropagation()} onClick={(e) => e.stopPropagation()}>
            <textarea
              rows={2} value={draftDesc} onChange={(e) => setDraftDesc(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Escape') setIsEditingDesc(false)
                else if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void saveDesc() }
              }}
              placeholder="Kanal niş açıklaması girin..." className="ch-drag-ed" autoFocus
            />
            <div className="flex items-center justify-end gap-1.5">
              <button type="button" disabled={isSavingDesc} onClick={() => setIsEditingDesc(false)} className="ch-c-cn">İptal</button>
              <button type="button" disabled={isSavingDesc} onClick={() => void saveDesc()} className="ch-c-ok">{isSavingDesc ? '...' : 'Kaydet'}</button>
            </div>
          </div>
        ) : (
          <div className="flex items-start justify-between gap-2 group/desc">
            <p className="text-xs text-slate-600 line-clamp-2 flex-1">{channel.description || 'Bu kanal için niş açıklaması henüz girilmedi.'}</p>
            <button
              type="button" onMouseDown={(e) => e.stopPropagation()}
              onClick={(e) => { e.stopPropagation(); setDraftDesc(channel.description || ''); setIsEditingDesc(true) }}
              title="Açıklamayı Düzenle" aria-label="Açıklamayı Düzenle" className="ch-c-ed"
            >
              <AppIcon name="edit" className="w-3.5 h-3.5" />
            </button>
          </div>
        )}
      </div>

      <div className="ch-drag-grid">
        <div className="space-y-0.5"><span className="ch-lbl-xs">Abone</span><span className="ch-c-val truncate">{liveStats?.subscribers_formatted || '—'}</span></div>
        <div className="space-y-0.5"><span className="ch-lbl-xs">Araştırma</span><span className="ch-c-val">{channel.metrics.total_research}</span></div>
        <div className="space-y-0.5"><span className="ch-lbl-xs">Senaryo</span><span className="ch-c-val">{channel.metrics.total_scripts}</span></div>
        <div className="space-y-0.5"><span className="ch-lbl-xs">Viral</span><span className="ch-c-val">{channel.metrics.avg_viral_score ?? 0}</span></div>
      </div>

      <div className="ch-drag-ft">
        <span className="flex items-center gap-1.5 text-[11px] font-medium text-slate-500">
          <span className="w-2 h-2 rounded-full bg-emerald-500" />
          Hazır
        </span>
        <button
          type="button"
          onClick={(e) => { e.stopPropagation(); onSelect?.(channel.id) }}
          className="ch-drag-cta"
        >
          Masayı Aç →
        </button>
      </div>
    </div>
  )
}
