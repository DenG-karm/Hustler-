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
  const [imgFailed, setImgFailed] = useState(false)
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

  return (
    <div
      ref={cardRef}
      onMouseDown={handleMouseDown}
      onClick={() => { if (!hasMovedRef.current) onSelect?.(channel.id) }}
      style={{ transform: `translate3d(${position.x}px, ${position.y}px, 0)`, position: 'absolute', top: 0, left: 0 }}
      className={`w-[360px] bg-white border border-[#E2E8F0] rounded-2xl p-5 select-none ${
        isDragging ? 'cursor-grabbing ring-2 ring-[#0A192F]/20 shadow-2xl z-50 scale-[1.015]' : 'cursor-grab shadow-sm hover:shadow-lg z-10'
      }`}
      data-testid={`channel-card-${channel.id}`}
    >
      <div className="flex items-start justify-between gap-3 pb-3 border-b border-[#E2E8F0]">
        <div className="flex items-center gap-3 min-w-0">
          <div className="relative w-11 h-11 rounded-xl overflow-hidden border border-[#E2E8F0] bg-[#F7F9FC] shrink-0 flex items-center justify-center">
            {!imgFailed ? (
              <img src={effectiveAvatar} alt={channel.name} onError={() => setImgFailed(true)} className="w-full h-full object-cover" loading="lazy" />
            ) : (
              <span className="font-bold text-sm text-[#07090E]">{avatarData.fallbackLetter}</span>
            )}
          </div>
          <div className="min-w-0 flex-1">
            <h3 className="text-[15px] font-semibold text-[#07090E] truncate">{channel.name}</h3>
            <button
              type="button"
              onMouseDown={(e) => e.stopPropagation()}
              onClick={(e) => {
                e.stopPropagation()
                void openExternalWithToast(channel.channel_url)
              }}
              title={channel.channel_url}
              className="text-[11px] text-[#0A192F] hover:underline truncate font-mono block cursor-pointer max-w-full text-left"
            >
              {channel.channel_url.replace(/^https?:\/\/(www\.)?/, '')} ↗
            </button>
          </div>
        </div>

        <div className="flex items-center gap-1 shrink-0">
          <span className="text-slate-400 p-1 cursor-grab font-mono">⠿</span>
          {onDelete && (
            <button
              type="button"
              onClick={(e) => { e.stopPropagation(); onDelete(channel.id) }}
              className="p-1 text-slate-400 hover:text-red-600 rounded-md cursor-pointer flex items-center justify-center"
              aria-label="Kanalı Sil"
            >
              <AppIcon name="close" className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>

      <div className="mt-3 min-h-[42px]">
        {isEditingDesc ? (
          <div
            className="space-y-1.5"
            onMouseDown={(e) => e.stopPropagation()}
            onClick={(e) => e.stopPropagation()}
          >
            <textarea
              rows={2}
              value={draftDesc}
              onChange={(e) => setDraftDesc(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Escape') {
                  setIsEditingDesc(false)
                } else if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  void saveDesc()
                }
              }}
              placeholder="Kanal niş açıklaması girin..."
              className="w-full px-2.5 py-1.5 rounded-lg border border-[#CBD5E1] bg-white text-xs text-[#07090E] focus:border-[#0A192F] focus:outline-none resize-none"
              autoFocus
            />
            <div className="flex items-center justify-end gap-1.5">
              <button
                type="button"
                disabled={isSavingDesc}
                onClick={() => setIsEditingDesc(false)}
                className="px-2 py-0.5 rounded text-[10px] text-slate-500 hover:text-slate-800 cursor-pointer"
              >
                İptal
              </button>
              <button
                type="button"
                disabled={isSavingDesc}
                onClick={() => void saveDesc()}
                className="px-2 py-0.5 rounded text-[10px] font-semibold bg-[#0A192F] text-white hover:bg-[#0F2544] cursor-pointer disabled:opacity-50"
              >
                {isSavingDesc ? '...' : 'Kaydet'}
              </button>
            </div>
          </div>
        ) : (
          <div className="flex items-start justify-between gap-2 group/desc">
            <p className="text-xs text-slate-600 line-clamp-2 flex-1">
              {channel.description || 'Bu kanal için niş açıklaması henüz girilmedi.'}
            </p>
            <button
              type="button"
              onMouseDown={(e) => e.stopPropagation()}
              onClick={(e) => {
                e.stopPropagation()
                setDraftDesc(channel.description || '')
                setIsEditingDesc(true)
              }}
              title="Açıklamayı Düzenle"
              aria-label="Açıklamayı Düzenle"
              className="p-1 rounded-md text-slate-400 hover:text-[#0A192F] hover:bg-[#EEF2F6] cursor-pointer shrink-0"
            >
              <svg className="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.75}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M16.862 4.487l1.687-1.688a1.875 1.875 0 112.652 2.652L10.582 16.07a4.5 4.5 0 01-1.897 1.13L6 18l.8-2.685a4.5 4.5 0 011.13-1.897l8.932-8.931z" />
              </svg>
            </button>
          </div>
        )}
      </div>

      <div className="grid grid-cols-4 gap-1.5 mt-4 p-2.5 rounded-xl bg-[#F7F9FC] border border-[#E2E8F0] text-center font-mono">
        <div className="space-y-0.5"><span className="block text-[9.5px] font-semibold uppercase text-slate-500">Abone</span><span className="text-[13px] font-bold block text-[#07090E] truncate">{liveStats?.subscribers_formatted || '—'}</span></div>
        <div className="space-y-0.5"><span className="block text-[9.5px] font-semibold uppercase text-slate-500">Araştırma</span><span className="text-[13px] font-bold block text-[#07090E]">{channel.metrics.total_research}</span></div>
        <div className="space-y-0.5"><span className="block text-[9.5px] font-semibold uppercase text-slate-500">Senaryo</span><span className="text-[13px] font-bold block text-[#07090E]">{channel.metrics.total_scripts}</span></div>
        <div className="space-y-0.5"><span className="block text-[9.5px] font-semibold uppercase text-slate-500">Viral</span><span className="text-[13px] font-bold block text-[#0A192F]">{channel.metrics.avg_viral_score ?? 0}</span></div>
      </div>

      <div className="mt-4 pt-3.5 border-t border-[#E2E8F0] flex items-center justify-between">
        <span className="flex items-center gap-1.5 text-[11px] font-medium text-slate-500">
          <span className="w-2 h-2 rounded-full bg-emerald-500" />
          Hazır
        </span>
        <button
          type="button"
          onClick={(e) => { e.stopPropagation(); onSelect?.(channel.id) }}
          className="px-3.5 py-1.5 rounded-xl text-xs font-semibold bg-[#0A192F] hover:bg-[#0F2544] text-white cursor-pointer"
        >
          Masayı Aç →
        </button>
      </div>
    </div>
  )
}
