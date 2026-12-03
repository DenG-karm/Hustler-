import { useState, type FC } from 'react'
import type { ChannelAnalytics, PieSlice } from '../../../store/flowTypes'

interface ChannelDistributionChartProps {
  analytics?: ChannelAnalytics
}

const BOX = 'ch-cbox'
const B_SEP = 'ch-chd'

export const ViralMultiplierCard: FC<{ outliers?: ChannelAnalytics['outliers'] }> = ({ outliers = [] }) => {
  if (!outliers.length) {
    return (
      <div className={`${BOX} ch-cemp`}>
        <div className="space-y-1">
          <p className="ch-mt">Viral Çarpan Analizi</p>
          <p className="ch-mut">Ortalamanın üzerinde sıçrayan içerik bulunmuyor.</p>
        </div>
      </div>
    )
  }
  const maxMult = Math.max(1, ...outliers.map((o) => o.multiplier))
  return (
    <div className={BOX}>
      <div className={B_SEP}>
        <div>
          <h3 className="ch-h3">Viral Çarpan Analizi</h3>
          <p className="ch-sub">Ortalamanın üzerinde izlenen içerikler</p>
        </div>
        <span className="ch-cpill bg-emerald-500/10 text-emerald-700">{outliers.length} Outlier</span>
      </div>
      <div className="space-y-2.5 pt-1">
        {outliers.map((o, i) => (
          <div key={o.id || i} className="space-y-1">
            <div className="flex items-center justify-between text-xs gap-2">
              <span className="ch-out-t" title={o.title}>{o.title}</span>
              <span className="font-mono text-[10px] text-zinc-400 shrink-0">{o.view_count_formatted}</span>
              <span className="ch-out-m">{o.multiplier_formatted}</span>
            </div>
            <div className="ch-bar !h-1.5">
              <div style={{ width: `${Math.max(8, Math.round((o.multiplier / maxMult) * 100))}%` }} className={`h-full rounded-full ${o.type === 'short' ? 'bg-[#0F2544]' : 'bg-[#0A192F]'}`} />
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

export const ViewTierDistributionCard: FC<{ tiers?: ChannelAnalytics['view_tiers'] }> = ({ tiers = [] }) => {
  if (!tiers.length) {
    return (
      <div className={`${BOX} ch-cemp`}>
        <div className="space-y-1">
          <p className="ch-mt">İzlenme Kademesi Dağılımı</p>
          <p className="ch-mut">Henüz kademe dağılımı verisi bulunmuyor.</p>
        </div>
      </div>
    )
  }
  return (
    <div className={BOX}>
      <div className={B_SEP}>
        <div>
          <h3 className="ch-h3">İzlenme Kademesi Dağılımı</h3>
          <p className="ch-sub">İzlenme yoğunluk histogramı</p>
        </div>
      </div>
      <div className="space-y-2.5 pt-1">
        {tiers.map((t) => (
          <div key={t.label} className="space-y-1">
            <div className="st-row text-[11px] font-mono">
              <span className="font-semibold text-[#334155]">{t.label}</span>
              <span className="text-zinc-500">{t.count} içerik (%{t.percentage})</span>
            </div>
            <div className="ch-bar">
              <div style={{ width: `${Math.max(t.count > 0 ? 6 : 0, t.percentage)}%` }} className="h-full rounded-full bg-[#0A192F]" />
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

export const ChannelDistributionChart: FC<ChannelDistributionChartProps> = ({ analytics }) => {
  const [hoveredSlice, setHoveredSlice] = useState<PieSlice | null>(null)
  const pieData = analytics?.pie_chart
  const slices = pieData?.slices || []

  if (!pieData || !slices.length) {
    return (
      <div className={`${BOX} ch-cemp !min-h-[240px]`}>
        <div className="space-y-1">
          <p className="ch-mt">Format Dağılımı</p>
          <p className="ch-mut">Henüz taranmış içerik bulunmuyor.</p>
        </div>
      </div>
    )
  }

  const size = 152
  const strokeWidth = 22
  const radius = (size - strokeWidth) / 2
  const circ = 2 * Math.PI * radius
  const center = size / 2
  let acc = 0

  return (
    <div className={BOX}>
      <div className={B_SEP}>
        <div>
          <h3 className="text-sm font-semibold text-[#07090E]">Format Dağılımı</h3>
          <p className="text-[11px] text-zinc-500">İzlenme payı</p>
        </div>
        <span className="ch-cpill bg-[#EEF2F6] text-[#334155]">Toplam: {pieData.total_views_formatted}</span>
      </div>

      <div className="flex flex-col sm:flex-row items-center gap-6 justify-between pt-1">
        <div className="ch-pie-wrap">
          <svg width={size} height={size} className="-rotate-90 overflow-visible select-none">
            <circle cx={center} cy={center} r={radius} fill="transparent" stroke="currentColor" className="text-[#EEF2F6]" strokeWidth={strokeWidth} />
            {slices.map((s) => {
              const dash = (s.percentage / 100) * circ
              const offset = -((acc / 100) * circ)
              acc += s.percentage
              return (
                <circle
                  key={s.type} cx={center} cy={center} r={radius} fill="transparent" stroke={s.color}
                  strokeWidth={hoveredSlice?.type === s.type ? strokeWidth + 4 : strokeWidth}
                  strokeDasharray={`${dash} ${circ - dash}`} strokeDashoffset={offset} strokeLinecap="round"
                  className="cursor-pointer" onMouseEnter={() => setHoveredSlice(s)} onMouseLeave={() => setHoveredSlice(null)}
                />
              )
            })}
          </svg>
          <div className="ch-pie-ctr">
            <span className="text-base font-bold font-mono text-[#07090E]">{hoveredSlice ? `%${hoveredSlice.percentage}` : pieData.total_views_formatted}</span>
            <span className="text-[10px] text-zinc-400 truncate max-w-[80px]">{hoveredSlice ? hoveredSlice.label : 'Toplam'}</span>
          </div>
        </div>

        <div className="flex-1 w-full space-y-2">
          {slices.map((s) => (
            <div key={s.type} onMouseEnter={() => setHoveredSlice(s)} onMouseLeave={() => setHoveredSlice(null)} className="ch-slc st-row text-xs">
              <div className="flex items-center gap-2">
                <span className="w-3 h-3 rounded-full" style={{ backgroundColor: s.color }} />
                <span className="font-semibold text-[#07090E]">{s.label} ({s.count})</span>
              </div>
              <span className="font-bold font-mono text-[#07090E]">%{s.percentage} • {s.total_views_formatted}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
