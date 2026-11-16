import { useMemo, useState, type FC } from 'react'
import type { ChannelAnalytics, RealVideoItem } from '../../../store/flowTypes'
import { formatCount } from '../channelMetadata'

const BOX = 'p-5 rounded-2xl border border-[#E2E8F0] bg-white shadow-xs space-y-3 h-full flex flex-col justify-between'
const B_SEP = 'border-b border-[#E2E8F0]'

interface DurationBucket {
  id: string
  label: string
  hint: string
  count: number
  avgViews: number
  totalViews: number
  sharePct: number
}

const BUCKET_DEFS: ReadonlyArray<{ id: string; label: string; hint: string; min: number; max: number }> = [
  { id: '0-30', label: '0–30 sn', hint: 'Hızlı Hook Shorts', min: 1, max: 30 },
  { id: '31-45', label: '31–45 sn', hint: 'Standart Shorts', min: 31, max: 45 },
  { id: '46-65', label: '46–65 sn', hint: 'Detaylı Shorts', min: 46, max: 65 },
  { id: '66+', label: '65 sn+', hint: 'Uzun Video', min: 66, max: Number.POSITIVE_INFINITY },
]

export function computeDurationBrackets(videos: RealVideoItem[]): DurationBucket[] {
  const withDur = videos.filter((v) => typeof v.duration === 'number' && v.duration > 0)
  const totalViewsAll = withDur.reduce((sum, v) => sum + (v.view_count ?? 0), 0)

  return BUCKET_DEFS.map((def) => {
    const items = withDur.filter((v) => {
      const sec = v.duration ?? 0
      return sec >= def.min && sec <= def.max
    })
    const totalViews = items.reduce((sum, v) => sum + (v.view_count ?? 0), 0)
    const avgViews = items.length ? Math.round(totalViews / items.length) : 0
    const sharePct = totalViewsAll > 0 ? Math.round((totalViews / totalViewsAll) * 100) : 0
    return {
      id: def.id,
      label: def.label,
      hint: def.hint,
      count: items.length,
      avgViews,
      totalViews,
      sharePct,
    }
  })
}

export const DurationBracketChart: FC<{ videos: RealVideoItem[] }> = ({ videos }) => {
  const [hoveredId, setHoveredId] = useState<string | null>(null)
  const buckets = useMemo(() => computeDurationBrackets(videos), [videos])
  const hasAny = buckets.some((b) => b.count > 0)
  const maxAvg = Math.max(1, ...buckets.map((b) => b.avgViews))
  const best = buckets.reduce<DurationBucket | null>(
    (top, cur) => (cur.count > 0 && (!top || cur.avgViews > top.avgViews) ? cur : top),
    null
  )
  const hovered = buckets.find((b) => b.id === hoveredId) ?? null

  if (!hasAny) {
    return (
      <div className={`${BOX} items-center justify-center min-h-[240px] text-center`}>
        <div className="space-y-1">
          <p className="text-xs text-zinc-500 font-semibold">Süre Aralığına Göre Performans</p>
          <p className="text-[11px] text-zinc-400">Süre ve izlenme verisi olan video/Shorts bulunmuyor.</p>
        </div>
      </div>
    )
  }

  return (
    <div className={BOX}>
      <div className={`flex items-center justify-between ${B_SEP} pb-2.5 gap-2`}>
        <div>
          <h3 className="text-sm font-semibold text-[#07090E]">Süre Aralığı Verimliliği</h3>
          <p className="text-[11px] text-zinc-500">Kısa/uzun süreye göre ortalama izlenme</p>
        </div>
        {best && (
          <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold border bg-[#EEF2F6] text-[#0A192F] border-[#CBD5E1] shrink-0">
            En Güçlü: {best.label}
          </span>
        )}
      </div>

      <div className="relative w-full">
        <svg viewBox="0 0 420 156" className="w-full h-auto overflow-visible select-none">
          {[0, 0.5, 1].map((ratio) => {
            const y = 122 - ratio * 96
            return (
              <g key={ratio}>
                <line x1={38} y1={y} x2={402} y2={y} stroke="currentColor" className="text-[#E2E8F0]" strokeDasharray="3 3" />
                <text x={32} y={y + 3} textAnchor="end" className="fill-zinc-400 text-[9px] font-mono">
                  {formatCount(Math.round(ratio * maxAvg))}
                </text>
              </g>
            )
          })}
          {buckets.map((b, idx) => {
            const colWidth = 86
            const xCenter = 82 + idx * colWidth
            const barW = 36
            const barH = b.count > 0 ? Math.max(6, (b.avgViews / maxAvg) * 96) : 2
            const y = 122 - barH
            const isBest = best?.id === b.id
            const isHovered = hovered?.id === b.id
            return (
              <g
                key={b.id}
                className="cursor-pointer"
                onMouseEnter={() => setHoveredId(b.id)}
                onMouseLeave={() => setHoveredId(null)}
              >
                <rect
                  x={xCenter - barW / 2}
                  y={y}
                  width={barW}
                  height={barH}
                  rx={6}
                  fill={b.count === 0 ? '#E2E8F0' : isBest ? '#0A192F' : isHovered ? '#1E3A5F' : '#64748B'}
                />
                <text x={xCenter} y={Math.max(14, y - 5)} textAnchor="middle" className="fill-[#07090E] text-[9px] font-mono font-semibold">
                  {b.count > 0 ? formatCount(b.avgViews) : '-'}
                </text>
                <text x={xCenter} y={138} textAnchor="middle" className="fill-zinc-600 text-[9px] font-mono font-semibold">
                  {b.label}
                </text>
                <text x={xCenter} y={150} textAnchor="middle" className="fill-zinc-400 text-[8px] font-mono">
                  {b.count} içerik
                </text>
              </g>
            )
          })}
        </svg>

        {hovered && hovered.count > 0 && (
          <div className="absolute top-1 right-2 p-2 rounded-xl bg-[#07090E] text-white shadow-lg text-xs pointer-events-none z-10">
            <p className="text-[11px] font-semibold">{hovered.label} • {hovered.hint}</p>
            <div className="flex justify-between gap-4 text-[10px] font-mono pt-0.5">
              <span>Ort: {formatCount(hovered.avgViews)}</span>
              <span>Pay: %{hovered.sharePct}</span>
            </div>
          </div>
        )}
      </div>

      <div className="flex items-center justify-between pt-2 border-t border-[#E2E8F0] text-[11px] text-zinc-500 font-mono">
        <span>Shorts Kurgusu vs Yatay Video</span>
        <span>{videos.length} İçerik Analiz Edildi</span>
      </div>
    </div>
  )
}

export const PerformanceBenchSummaryChart: FC<{ analytics: ChannelAnalytics }> = ({ analytics }) => {
  const { summary, line_chart, videos_line_chart, shorts_line_chart } = analytics
  const videoAvg = videos_line_chart?.avg_val ?? 0
  const shortsAvg = shorts_line_chart?.avg_val ?? 0

  const rows = [
    { label: 'En Düşük', value: summary.min_views, tone: 'bg-[#94A3B8]' },
    { label: 'Medyan', value: summary.median_views, tone: 'bg-[#475569]' },
    { label: 'Genel Ort.', value: line_chart?.avg_val ?? 0, tone: 'bg-[#0F2544]' },
    ...(shortsAvg > 0 ? [{ label: 'Shorts Ort.', value: shortsAvg, tone: 'bg-[#0F2544]' }] : []),
    ...(videoAvg > 0 ? [{ label: 'Video Ort.', value: videoAvg, tone: 'bg-[#334155]' }] : []),
    { label: 'Tavan (Max)', value: summary.max_views, tone: 'bg-[#0A192F]' },
  ]
  const maxVal = Math.max(1, ...rows.map((r) => r.value))
  const skewRatio = summary.median_views > 0 ? (summary.max_views / summary.median_views).toFixed(1) : '0.0'

  if (!summary.sample_count) {
    return (
      <div className={`${BOX} items-center justify-center min-h-[240px] text-center`}>
        <div className="space-y-1">
          <p className="text-xs text-zinc-500 font-semibold">Eşik &amp; Çarpım Özeti</p>
          <p className="text-[11px] text-zinc-400">Özet metrikler için örneklem verisi bekleniyor.</p>
        </div>
      </div>
    )
  }

  return (
    <div className={BOX}>
      <div className={`flex items-center justify-between ${B_SEP} pb-2.5 gap-2`}>
        <div>
          <h3 className="text-sm font-semibold text-[#07090E]">Eşik &amp; Performans Dağılımı</h3>
          <p className="text-[11px] text-zinc-500">Taban, medyan, format ortalaması ve tavan kıyaslaması</p>
        </div>
        <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-semibold bg-emerald-500/10 text-emerald-700 shrink-0">
          Tavan/Medyan: {skewRatio}x
        </span>
      </div>

      <div className="space-y-2.5 py-1">
        {rows.map((r) => {
          const pct = Math.max(r.value > 0 ? 5 : 0, Math.round((r.value / maxVal) * 100))
          return (
            <div key={r.label} className="space-y-1">
              <div className="flex items-center justify-between text-[11px] font-mono">
                <span className="font-semibold text-[#334155]">{r.label}</span>
                <span className="font-bold text-[#07090E]">{formatCount(r.value)}</span>
              </div>
              <div className="w-full h-2 rounded-full bg-[#EEF2F6] overflow-hidden">
                <div style={{ width: `${pct}%` }} className={`h-full rounded-full ${r.tone}`} />
              </div>
            </div>
          )
        })}
      </div>

      <div className="flex items-center justify-between pt-2 border-t border-[#E2E8F0] text-[11px] text-zinc-500 font-mono">
        <span>Medyan: {summary.median_views_formatted}</span>
        <span>Örneklem: {summary.sample_count} İçerik</span>
      </div>
    </div>
  )
}
