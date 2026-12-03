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
  BTN_DARK,
  BTN_PAGE,
  B_SEP,
  CARD_CLS,
  INP_CLS,
  PAGE_SZ,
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
    <div className="ch-pager">
      <span>Sayfa {page} / {total} ({count})</span>
      <div className="flex items-center gap-1">
        <button type="button" disabled={page <= 1} onClick={onPrev} className={BTN_PAGE}>← Önceki</button>
        <button type="button" disabled={page >= total} onClick={onNext} className={BTN_PAGE}>Sonraki →</button>
      </div>
    </div>
  ) : null

const CloneTplBtn: FC<{ url?: string; cloningUrl?: string | null; onClick: () => void; label?: string; testId?: string }> = ({
  url,
  cloningUrl,
  onClick,
  label = 'Şablon Çıkart',
  testId,
}) => {
  const busyAny = Boolean(cloningUrl)
  const busyThis = Boolean(cloningUrl && url && cloningUrl === url.trim())
  return (
    <button
      type="button"
      data-testid={testId}
      disabled={busyAny}
      onClick={onClick}
      className="ch-clone-btn"
    >
      {busyThis && <AppIcon name="spin" className="w-2.5 h-2.5 animate-spin" />}
      <span>{busyThis ? 'Çıkarılıyor...' : label}</span>
    </button>
  )
}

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
  cloningUrl?: string | null
  onCloneAsTemplate?: (video: RealVideoItem) => void
}> = ({ title, subtitle, countLabel, badgeText, badgeColor, videos, isLoading, emptyMessage, undatedCount, timeCategory, cloningUrl, onCloneAsTemplate }) => {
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
      <div className="ch-hd pb-2.5">
        <div className="flex items-center gap-2">
          <div className={`ch-tbl-ico ${bCls}`}><AppIcon name={isBlue ? 'film' : 'bolt'} className="w-4 h-4" /></div>
          <div><h3 className={`text-sm font-bold ${TXT_MAIN}`}>{title}</h3><p className="text-[11px] text-zinc-500">{subtitle}</p></div>
        </div>
        <span className={`ch-tbl-cnt ${bCls}`}>{countLabel}</span>
      </div>
      {videos.length > 0 && (
        <div className="ch-row gap-2">
          <div className="ch-seg-wrap">
            {(['top', 'recent', 'outliers'] as const).map((id) => (
              <button key={id} type="button" onClick={() => { setSort(id); setPage(1) }} className={`ch-sort-btn ${sort === id ? `${BG_ACT} shadow-2xs` : 'text-zinc-500'}`}>{id === 'top' ? 'Popüler' : id === 'recent' ? 'Son' : 'Outlier'}</button>
            ))}
          </div>
          <input type="text" value={q} onChange={(e) => { setQ(e.target.value); setPage(1) }} placeholder="Ara..." className={`${INP_CLS} !w-36 !py-1`} />
        </div>
      )}
      {isLoading ? <div className="p-6 text-center text-xs text-zinc-500 font-mono">Veriler çekiliyor...</div> : !list.length ? <div className="ch-empty">{emptyMessage}</div> : (
        <>
          <div className="overflow-x-auto">
            <table className="ch-tbl">
              <thead><tr className="border-b border-[#E2E8F0] text-zinc-500 uppercase text-[10px]">{['#', 'Tip', 'Başlık', 'Tarih', 'İzlenme', 'Çarpan', 'Link'].map((h, i) => <th key={h} className={`py-1.5 px-2 ${i >= 4 ? 'text-right' : ''} ${h === 'Link' ? 'sticky right-0 bg-white/95 whitespace-nowrap' : ''}`}>{h}</th>)}</tr></thead>
              <tbody className={`divide-y ${B_SEP}`}>
                {slice.map((v, i) => (
                  <tr key={v.id || i} className="ch-tbl-tr">
                    <td className="text-zinc-400 font-mono">{i + 1}</td>
                    <td><span className={`${BADGE_BASE} ${bCls}`}>{badgeText}</span></td>
                    <td className={`font-medium ${TXT_MAIN} max-w-[170px] xl:max-w-[260px] truncate`}>{v.title}</td>
                    <td className="text-zinc-500 text-[11px] whitespace-nowrap">
                      {v.publish_date && v.published_text
                        ? `${v.publish_date} (${v.published_text})`
                        : v.publish_date || v.published_text || (v.days_ago != null ? `${v.days_ago}g` : '-')}
                    </td>
                    <td className={`text-right font-bold font-mono ${TXT_MAIN}`}>{v.view_count != null ? formatCount(v.view_count) : '-'}</td>
                    <td className="text-right font-mono">{avg > 0 && v.view_count ? <span className="text-[10px] font-bold text-emerald-600">{(v.view_count / avg).toFixed(1)}x</span> : '-'}</td>
                    <td className="text-right sticky right-0 bg-white/95 whitespace-nowrap">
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
                            <CloneTplBtn url={v.url} cloningUrl={cloningUrl} onClick={() => onCloneAsTemplate(v)} testId="table-clone-tpl-btn" />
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
        <p className="ch-undated">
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
  onExportJson?: (tpl: ChannelShortsTemplate) => void
}> = ({ template, onSelect, onDelete, onExportJson }) => {
  const vRef = useRef<HTMLVideoElement>(null)
  const [hasErr, setHasErr] = useState(false)
  const videoSrc = template.filePath ? toSafeAssetUrl(template.filePath) : ''
  const setLoaded = () => { if (vRef.current && vRef.current.currentTime === 0) vRef.current.currentTime = 0.05 }

  return (
    <div
      onClick={() => onSelect(template)}
      onMouseEnter={() => { if (videoSrc && vRef.current && !hasErr) void vRef.current.play().catch(() => {}) }}
      onMouseLeave={() => { if (videoSrc && vRef.current) { vRef.current.pause(); vRef.current.currentTime = 0.05 } }}
      style={{ transform: 'perspective(800px) rotateY(-6deg)' }}
      className="ch-card916 group transition-all"
    >
      {videoSrc && !hasErr ? (
        <video ref={vRef} src={videoSrc} className="w-full h-full object-cover" muted loop playsInline preload="metadata" onLoadedData={setLoaded} onLoadedMetadata={setLoaded} onError={() => setHasErr(true)} />
      ) : (
        <div className="ch-card916-empty">
          <AppIcon name="film" className="w-7 h-7 text-zinc-400 mb-1.5" />
          <span className="text-[10px] font-mono text-zinc-500">Temiz İskelet</span>
        </div>
      )}
      <div className="ch-card916-top">
        <span className="ch-card916-pill">9:16</span>
        <div className="flex items-center gap-1 opacity-90 sm:opacity-0 sm:group-hover:opacity-100 transition-opacity">
          {onExportJson && (
            <button type="button" onClick={(e) => { e.stopPropagation(); onExportJson(template) }} className="ch-card916-pill cursor-pointer" aria-label="JSON Dışa Aktar" title=".JSON Şablon İndir">.JSON</button>
          )}
          <button type="button" onClick={(e) => { e.stopPropagation(); onDelete(template.id) }} className="ch-card916-del" aria-label="Kaldır">
            <AppIcon name="close" className="w-3 h-3" />
          </button>
        </div>
      </div>
      <div className="ch-card916-bot">
        <h5 className="text-xs font-bold text-white truncate">{template.title}</h5>
        <span className="text-[10px] font-mono text-zinc-400">{template.durationSec || 15}s</span>
      </div>
    </div>
  )
}

export const AddShortsTemplateCard: FC<{ onClick: () => void; disabled?: boolean }> = ({ onClick, disabled }) => (
  <button type="button" onClick={onClick} disabled={disabled} style={{ transform: 'perspective(800px) rotateY(-6deg)' }} className="ch-card916-add">
    <div className="w-10 h-10 rounded-full border border-zinc-400 flex items-center justify-center text-xl text-zinc-500">+</div>
    <span className="text-xs font-bold font-mono mt-3">+ ŞABLON</span>
  </button>
)

export const ProtoCard: FC<{
  proto: ReturnType<typeof deriveGlobalViralPrototypes>[number]
  cloningUrl?: string | null
  isCreatingOriginal?: boolean
  onCreateOriginal?: () => void
  onOpenStudio?: () => void
  onCloneAsTemplate?: () => void
}> = ({ proto, cloningUrl, isCreatingOriginal = false, onCreateOriginal, onOpenStudio, onCloneAsTemplate }) => {
  const isShort = proto.format === 'short'
  const canCloneShort = isShort && Boolean(onCloneAsTemplate) && !proto.globalUrl.includes('results?search_query=')
  return (
    <div className="ch-proto-card">
      <div className="space-y-1.5">
        <div className="ch-row text-[11px]">
          <span className={`${BADGE_BASE} font-mono ${isShort ? BADGE_CYAN : BADGE_BLUE}`}>{isShort ? 'SHORTS' : 'VİDEO'}</span>
          <span className="font-mono text-zinc-500 font-bold text-[10px]">SKOR: {proto.viralScore}</span>
        </div>
        <h4 className={`text-xs font-bold ${TXT_MAIN} truncate`} title={proto.globalTitle}>{proto.globalTitle}</h4>
        <div className="ch-proto-meta">
          <span className="ch-proto-src" title={proto.sourceChannelName}>{proto.sourceChannelName}</span>
          <span>•</span>
          <span className="truncate">{proto.globalViewsFormatted} • {proto.likesFormatted} • {proto.durationText}</span>
        </div>
        <div className="ch-cbox-angle">
          <span className="ch-lbl-xs">Özgün Kanal Uyarlama Açısı</span>
          <p className={`font-bold ${TXT_MAIN} truncate`}>{proto.prototypeTitle}</p>
          <p className="text-zinc-500 italic line-clamp-1">&ldquo;{proto.prototypeHook}&rdquo;</p>
        </div>
      </div>
      <div className="space-y-1.5">
        <button
          type="button"
          data-testid="create-original-short-btn"
          disabled={isCreatingOriginal}
          onClick={onCreateOriginal ?? onOpenStudio}
          className={`${BTN_DARK} w-full`}
        >
          {isCreatingOriginal && <AppIcon name="spin" className="w-3 h-3 animate-spin" />}
          <span>{isCreatingOriginal ? 'Özgün Üretiliyor...' : '✦ Kanalım İçin Özgün Üret'}</span>
          <AppIcon name="right" className="w-3 h-3" />
        </button>
        <div className="ch-row gap-2 pt-0.5">
          <button type="button" onClick={() => void openExternalWithToast(proto.globalUrl)} className="hover:underline font-semibold text-[11px] text-[#0A192F] cursor-pointer">İzle ↗</button>
          {canCloneShort && onCloneAsTemplate && (
            <CloneTplBtn url={proto.globalUrl} cloningUrl={cloningUrl} onClick={onCloneAsTemplate} label="Yapıyı Sök" />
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
    <div className="ch-timebar">
      <div className="flex items-center gap-2">
        <span className={`text-xs font-bold ${TXT_MAIN}`}>Zaman Aralığı</span>
        <span className="ch-time-pill">{windowLabel}</span>
      </div>
      <div className="ch-seg-wrap">
        {([['1_month', 'Son 1 Ay'], ['1_year', 'Son 1 Yıl'], ['all', 'Tümü']] as const).map(([id, label]) => (
          <button key={id} type="button" onClick={() => onChange(id)} className={`ch-time-btn ${value === id ? `${BG_ACT} shadow-xs` : 'text-zinc-500'}`}>{label}</button>
        ))}
      </div>
    </div>
  )
}
