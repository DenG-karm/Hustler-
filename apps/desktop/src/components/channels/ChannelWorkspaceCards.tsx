import { useMemo, useRef, useState, type FC } from 'react'
import { toSafeAssetUrl } from '../../lib/securityGuard'
import type { RealVideoItem } from '../../store/flowTypes'
import { AppIcon } from '../ui/AppIcon'
import { formatCount, inferVideoDaysAgo } from './channelMetadata'
import type { deriveGlobalViralPrototypes } from './globalPrototypes'
import {
  BADGE_BASE,
  BADGE_BLUE,
  BADGE_CYAN,
  BG_ACT,
  BG_CARD,
  BTN_DARK,
  BTN_PAGE,
  B_BOX,
  B_SEP,
  CARD_916,
  CARD_CLS,
  INP_CLS,
  PAGE_SZ,
  TAB_BLUE,
  TXT_MAIN,
  openExternalWithToast,
  type ChannelShortsTemplate,
} from './channelTypes'

export const Pager: FC<{ page: number; total: number; count: number; onPrev: () => void; onNext: () => void }> = ({
  page,
  total,
  count,
  onPrev,
  onNext,
}) =>
  total > 1 ? (
    <div className={`flex items-center justify-between pt-2 border-t ${B_SEP} text-xs font-mono text-zinc-500`}>
      <span>Sayfa {page} / {total} ({count})</span>
      <div className="flex items-center gap-1">
        <button type="button" disabled={page <= 1} onClick={onPrev} className={BTN_PAGE}>← Önceki</button>
        <button type="button" disabled={page >= total} onClick={onNext} className={BTN_PAGE}>Sonraki →</button>
      </div>
    </div>
  ) : null

export const VideoPerformanceTable: FC<{
  title: string
  subtitle: string
  countLabel: string
  badgeText: string
  badgeColor: 'blue' | 'cyan'
  videos: RealVideoItem[]
  isLoading: boolean
  emptyMessage: string
  undatedCount?: number
  timeCategory?: '1_month' | '1_year' | 'all'
  onCloneAsTemplate?: (video: RealVideoItem) => void
}> = ({ title, subtitle, countLabel, badgeText, badgeColor, videos, isLoading, emptyMessage, undatedCount, timeCategory, onCloneAsTemplate }) => {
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
    if (sort === 'recent') {
      return [...out].sort((a, b) => (inferVideoDaysAgo(a) ?? Number.POSITIVE_INFINITY) - (inferVideoDaysAgo(b) ?? Number.POSITIVE_INFINITY))
    }
    return [...out].sort((a, b) => (b.view_count ?? 0) - (a.view_count ?? 0))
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
          <div className={`inline-flex p-1 rounded-xl bg-[#F7F9FC] border ${B_BOX}`}>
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
                  <tr key={v.id || i} className="hover:bg-[#F1F5F9] [&_td]:py-1.5 [&_td]:px-2">
                    <td className="text-zinc-400 font-mono">{i + 1}</td>
                    <td><span className={`${BADGE_BASE} ${bCls}`}>{badgeText}</span></td>
                    <td className={`font-medium ${TXT_MAIN} max-w-xs truncate`}>{v.title}</td>
                    <td className="text-zinc-500 text-[11px] whitespace-nowrap">
                      {v.publish_date && v.published_text
                        ? `${v.publish_date} (${v.published_text})`
                        : v.publish_date || v.published_text || (v.days_ago != null ? `${v.days_ago}g` : '-')}
                    </td>
                    <td className={`text-right font-bold font-mono ${TXT_MAIN}`}>{v.view_count != null ? formatCount(v.view_count) : '-'}</td>
                    <td className="text-right font-mono">{avg > 0 && v.view_count ? <span className="text-[10px] font-bold text-emerald-600">{(v.view_count / avg).toFixed(1)}x</span> : '-'}</td>
                    <td className="text-right">
                      {v.url ? (
                        <div className="inline-flex items-center justify-end gap-1.5">
                          <button
                            type="button"
                            onClick={() => void openExternalWithToast(v.url!)}
                            className={`hover:underline font-semibold text-[11px] cursor-pointer ${isBlue ? 'text-[#0A192F]' : 'text-[#0F2544]'}`}
                          >
                            İzle ↗
                          </button>
                          {onCloneAsTemplate && (
                            <button type="button" onClick={() => onCloneAsTemplate(v)} className="px-1.5 py-0.5 rounded bg-[#0A192F]/10 text-[#0A192F] border border-[#0A192F]/25 text-[10px] font-bold hover:bg-[#0A192F]/20 cursor-pointer">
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
      {undatedCount != null && undatedCount > 0 && timeCategory && timeCategory !== 'all' && (
        <p className="text-[11px] text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-2.5 py-1.5">
          Tarihi doğrulanamayan {undatedCount} içerik bu aralık filtresi dışında tutuldu.
        </p>
      )}
    </div>
  )
}

export const ShortsTemplateCard: FC<{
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
      className={`${CARD_916} overflow-hidden bg-[#07090E] border border-[#CBD5E1] hover:border-[#0A192F] hover:scale-[1.02] hover:[transform:none] cursor-pointer group select-none transition-all`}
    >
      <video ref={vRef} src={toSafeAssetUrl(template.filePath) || undefined} className="w-full h-full object-cover" muted loop playsInline preload="metadata" onLoadedData={setLoaded} onLoadedMetadata={setLoaded} onError={() => setHasErr(true)} />
      {hasErr && (
        <div className="absolute inset-0 bg-[#07090E] flex flex-col items-center justify-center p-3 text-center">
          <AppIcon name="film" className="w-6 h-6 text-white mb-1" />
          <span className="text-[11px] font-bold text-white truncate">{template.title}</span>
          <span className="text-[9px] font-mono text-zinc-400">{template.durationSec || 15}s</span>
        </div>
      )}
      <div className="absolute top-2 inset-x-2 flex items-center justify-between z-10">
        <span className="px-2 py-0.5 rounded bg-black/75 text-[10px] font-mono font-bold text-white border border-white/25">9:16</span>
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

export const AddShortsTemplateCard: FC<{ onClick: () => void; disabled?: boolean }> = ({ onClick, disabled }) => (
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

export const ProtoCard: FC<{
  proto: ReturnType<typeof deriveGlobalViralPrototypes>[number]
  onOpenStudio: () => void
  onCloneAsTemplate?: () => void
}> = ({ proto, onOpenStudio, onCloneAsTemplate }) => {
  const isShort = proto.format === 'short'
  const canCloneShort = isShort && Boolean(onCloneAsTemplate) && !proto.globalUrl.includes('results?search_query=')
  return (
    <div className={`p-3.5 rounded-xl border ${B_BOX} ${BG_CARD} flex flex-col justify-between space-y-2.5 hover:border-[#0A192F]`}>
      <div className="space-y-1.5">
        <div className="flex items-center justify-between text-[11px]">
          <span className={`${BADGE_BASE} font-mono ${isShort ? BADGE_CYAN : BADGE_BLUE}`}>{isShort ? 'SHORTS' : 'VİDEO'}</span>
          <span className="font-mono text-zinc-500 font-bold text-[10px]">SKOR: {proto.viralScore}</span>
        </div>
        <h4 className={`text-xs font-bold ${TXT_MAIN} truncate`} title={proto.globalTitle}>{proto.globalTitle}</h4>
        <div className={`flex items-center gap-1.5 text-[10px] font-mono text-zinc-500 border-b ${B_SEP} pb-1.5`}>
          <span className="px-1.5 py-0.5 rounded bg-[#EEF2F6] text-[#0A192F] font-semibold truncate max-w-[160px]" title={proto.sourceChannelName}>{proto.sourceChannelName}</span>
          <span>•</span>
          <span>{proto.globalViewsFormatted} • {proto.durationText}</span>
        </div>
        <div className={`p-2 rounded-lg ${TAB_BLUE} border text-[11px]`}>
          <p className={`font-bold ${TXT_MAIN} truncate`}>{proto.prototypeTitle}</p>
          <p className="text-zinc-500 italic line-clamp-1">&ldquo;{proto.prototypeHook}&rdquo;</p>
        </div>
      </div>
      <div className="space-y-1.5">
        <button type="button" onClick={onOpenStudio} className={`${BTN_DARK} w-full`}>
          <span>Şablon Seç & Stüdyoda Üret</span>
          <AppIcon name="right" className="w-3 h-3" />
        </button>
        <div className="flex items-center justify-between gap-2 pt-0.5">
          <button
            type="button"
            onClick={() => void openExternalWithToast(proto.globalUrl)}
            className="hover:underline font-semibold text-[11px] text-[#0A192F] cursor-pointer"
          >
            İzle ↗
          </button>
          {canCloneShort && (
            <button
              type="button"
              onClick={onCloneAsTemplate}
              className="px-1.5 py-0.5 rounded bg-[#0A192F]/10 text-[#0A192F] border border-[#0A192F]/25 text-[10px] font-bold hover:bg-[#0A192F]/20 cursor-pointer"
            >
              Şablon Çıkart
            </button>
          )}
        </div>
      </div>
    </div>
  )
}

export const TimeFilterBar: FC<{
  value: '1_month' | '1_year' | 'all'
  onChange: (val: '1_month' | '1_year' | 'all') => void
}> = ({ value, onChange }) => {
  const windowLabel = value === '1_month' ? 'Son 30 Gün' : value === '1_year' ? 'Son 365 Gün' : 'Tüm Çekilen Kayıtlar'
  return (
    <div className={`flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-3 rounded-2xl ${BG_CARD} border ${B_BOX}`}>
      <div className="flex items-center gap-2">
        <span className={`text-xs font-bold ${TXT_MAIN}`}>Zaman Aralığı</span>
        <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-semibold bg-[#EEF2F6] text-[#0A192F] border border-[#CBD5E1]">
          {windowLabel}
        </span>
      </div>
      <div className={`inline-flex items-center p-1 rounded-xl bg-[#F7F9FC] border ${B_BOX}`}>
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
}
