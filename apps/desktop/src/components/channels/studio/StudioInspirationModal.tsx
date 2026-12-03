import { useEffect, type FC } from 'react'
import { AppIcon } from '../../ui/AppIcon'

export interface InspirationItem {
  key: string
  ytId: string | null
  format: 'short' | 'video'
  title: string
  views: string
  likes: string
  durationText: string
  viralScore: number
  sourceChannel: string
  hook: string
  url: string
  thumbUrl: string | null
  prompt: string
}

interface StudioInspirationModalProps {
  item: InspirationItem | null
  onClose: () => void
  onUsePrompt: (prompt: string) => void
  onCloneUrl?: (url: string) => void
}

function cleanHookSummary(raw: string): string {
  return raw.replace(/https?:\/\/\S+/gi, '').replace(/\s{2,}/g, ' ').trim()
}

export const StudioInspirationModal: FC<StudioInspirationModalProps> = ({ item, onClose, onUsePrompt, onCloneUrl }) => {
  useEffect(() => {
    if (!item) return
    const handleKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', handleKey)
    return () => window.removeEventListener('keydown', handleKey)
  }, [item, onClose])

  if (!item) return null
  const isShort = item.format === 'short'
  const cleanHook = cleanHookSummary(item.hook)
  const showHook = Boolean(cleanHook) && cleanHook.length >= 4 && cleanHook.toLowerCase() !== item.title.trim().toLowerCase()
  const stats: readonly [string, string, string][] = [
    ['İzlenme', item.views.replace(/\s*İzlenme$/i, ''), 'text-[#0A192F]'],
    ['Beğeni', item.likes ? item.likes.replace(/\s*Beğeni$/i, '') : 'Doğrulandı', 'text-[#0A192F]'],
    ['Süre', item.durationText || '—', 'text-[#0A192F]'],
    ['Viral Skor', item.viralScore > 0 ? `${item.viralScore}/100` : '—', 'text-[#1E40AF]'],
  ]

  return (
    <div
      data-testid="studio-insp-modal" role="dialog" aria-modal="true" aria-label={item.title} onClick={onClose}
      className="fixed inset-0 z-50 bg-[#0A192F]/45 backdrop-blur-sm flex items-center justify-center p-4"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className={`rounded-2xl bg-white text-[#0A192F] border border-[#E2E8F0] shadow-2xl overflow-hidden flex flex-col max-h-[90vh] ${isShort ? 'w-auto max-w-3xl md:flex-row' : 'w-full max-w-3xl'}`}
      >
        <div className={`bg-[#07090E] flex items-center justify-center shrink-0 ${isShort ? '' : 'w-full'}`}>
          <div className={isShort ? 'w-[310px] sm:w-[340px] aspect-[9/16] max-h-[78vh]' : 'w-full aspect-video max-h-[56vh]'}>
            {item.ytId ? (
              <iframe
                title={item.title} allow="autoplay; encrypted-media" allowFullScreen
                src={`https://www.youtube-nocookie.com/embed/${item.ytId}?autoplay=1&rel=0&modestbranding=1&playsinline=1`}
                className="w-full h-full border-0"
              />
            ) : item.thumbUrl ? (
              <img src={item.thumbUrl} alt={item.title} className="w-full h-full object-cover" />
            ) : null}
          </div>
        </div>

        <div className={isShort ? 'w-full md:w-[340px] p-5 flex flex-col justify-between gap-4' : 'w-full p-5 flex flex-col justify-between gap-4'}>
          <div className="space-y-3">
            <div className="flex items-center justify-between gap-2">
              <span className="px-2 py-0.5 rounded-full bg-[#F1F5F9] border border-[#E2E8F0] text-[10px] font-mono font-semibold text-[#0A192F]">
                {isShort ? 'Shorts 9:16' : 'Uzun Video 16:9'}
              </span>
              <button type="button" aria-label="Kapat" onClick={onClose} className="text-[#64748B] hover:text-[#0A192F] cursor-pointer p-1">
                <AppIcon name="close" className="w-4 h-4" />
              </button>
            </div>
            <div className="space-y-1">
              {item.sourceChannel && <div className="text-xs font-semibold text-[#2563EB] truncate">{item.sourceChannel}</div>}
              <h3 className="text-lg font-bold tracking-tight text-[#0A192F] leading-snug line-clamp-3">{item.title}</h3>
            </div>
          </div>

          <div className="space-y-3">
            <div className="grid grid-cols-2 gap-2">
              {stats.map(([lbl, val, cls]) => (
                <div key={lbl} className="rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] px-3 py-2">
                  <div className="text-[9px] uppercase tracking-wider text-[#64748B]">{lbl}</div>
                  <div className={`text-xs font-mono font-bold mt-0.5 truncate ${cls}`}>{val}</div>
                </div>
              ))}
            </div>
            {showHook && (
              <p className="border-l-2 border-[#0A192F] bg-[#F8FAFC] rounded-r-xl px-3 py-2 text-xs text-[#334155] leading-relaxed line-clamp-4">{cleanHook}</p>
            )}
          </div>

          <div className="mt-auto pt-3 border-t border-[#E2E8F0] space-y-2">
            {isShort && item.url && onCloneUrl && (
              <button
                type="button" data-testid="studio-insp-modal-clone"
                onClick={() => { onCloneUrl(item.url); onClose() }}
                className="w-full py-2.5 rounded-xl bg-[#0A192F] text-white text-xs font-bold hover:bg-[#1E293B] cursor-pointer"
              >
                Referans Olarak Klonla
              </button>
            )}
            <button
              type="button" data-testid="studio-insp-modal-use-prompt"
              onClick={() => { onUsePrompt(item.prompt); onClose() }}
              className={`w-full rounded-xl text-xs cursor-pointer ${isShort && item.url && onCloneUrl ? 'py-2 bg-white text-[#0A192F] border border-[#CBD5E1] font-semibold hover:bg-[#F8FAFC]' : 'py-2.5 bg-[#0A192F] text-white font-bold hover:bg-[#1E293B]'}`}
            >
              Prompt&apos;a Al
            </button>
            <div className="text-[10px] text-center text-[#94A3B8]">ESC ile kapat</div>
          </div>
        </div>
      </div>
    </div>
  )
}
