import type { FC, FormEvent } from 'react'
import type { ChannelItem } from '../../store/flowTypes'
import { useFlowStore } from '../../store/flowStore'
import { AppIcon } from '../ui/AppIcon'
import { Pager, ProtoCard } from './ChannelWorkspaceCards'
import { BADGE_CYAN, B_BOX, B_SEP, CARD_CLS, INP_CLS, TXT_MAIN } from './channelTypes'
import type { deriveGlobalViralPrototypes } from './globalPrototypes'

type ProtoItem = ReturnType<typeof deriveGlobalViralPrototypes>[number]

interface ChannelPrototypesTabProps {
  activeChannel: ChannelItem
  prototypesCount: number
  shortsPrototypesCount: number
  filteredCount: number
  paginatedPrototypes: ProtoItem[]
  safePrototypePage: number
  totalPrototypePages: number
  prototypeFormatFilter: 'all' | 'short' | 'video'
  setPrototypeFormatFilter: (f: 'all' | 'short' | 'video') => void
  setPrototypePage: (fn: number | ((p: number) => number)) => void
  query: string
  setQuery: (q: string) => void
  hasChannelIdeas: boolean
  isLiveStatsLoading: boolean
  isChannelResearching: boolean
  onResearch: (q: string) => Promise<void>
  onOpenStudioWithProto: (title: string, hook: string) => void
  onCloneAsTemplate?: (proto: ProtoItem) => void
}

export const ChannelPrototypesTab: FC<ChannelPrototypesTabProps> = ({
  prototypesCount,
  shortsPrototypesCount,
  filteredCount,
  paginatedPrototypes,
  safePrototypePage,
  totalPrototypePages,
  prototypeFormatFilter,
  setPrototypeFormatFilter,
  setPrototypePage,
  query,
  setQuery,
  hasChannelIdeas,
  isLiveStatsLoading,
  isChannelResearching,
  onResearch,
  onOpenStudioWithProto,
  onCloneAsTemplate,
}) => (
  <div className={`${CARD_CLS} space-y-4`}>
    <div className={`flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b ${B_SEP}`}>
      <div className="flex items-center gap-2">
        <div className="w-7 h-7 rounded-lg bg-[#0A192F]/10 text-[#0A192F] flex items-center justify-center shrink-0"><AppIcon name="bolt" className="w-4 h-4" /></div>
        <div><h3 className={`text-sm font-bold ${TXT_MAIN}`}>Viral Benchmark &amp; Prototipleme</h3><p className="text-[11px] text-zinc-500">Doğrulanmış viral referanslar.</p></div>
      </div>
      <div className="flex items-center gap-2 font-mono text-xs">
        <span className={`px-2 py-0.5 rounded-lg ${BADGE_CYAN} font-bold`}>● AKTİF</span>
        <span className="px-2 py-0.5 rounded-lg bg-[#EEF2F6] text-[#64748B]">{prototypesCount} Ref</span>
      </div>
    </div>

    <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
      <div className={`inline-flex items-center p-1 rounded-xl bg-[#F7F9FC] border ${B_BOX} self-start`}>
        {([
          ['all', 'Tümü', prototypesCount],
          ['short', 'Shorts', shortsPrototypesCount],
          ['video', 'Video', prototypesCount - shortsPrototypesCount],
        ] as const).map(([id, label, cnt]) => (
          <button
            key={id}
            type="button"
            onClick={() => {
              setPrototypeFormatFilter(id)
              setPrototypePage(1)
            }}
            className={`px-3 py-1 rounded-lg text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5 ${
              prototypeFormatFilter === id ? 'bg-white text-[#07090E] shadow-xs' : 'text-zinc-500'
            }`}
          >
            <span>{label}</span>
            <span className="text-[10px] px-1.5 rounded font-mono bg-[#E2E8F0] text-[#07090E]">{cnt}</span>
          </button>
        ))}
      </div>

      <form
        onSubmit={async (e: FormEvent) => {
          e.preventDefault()
          const trimmed = query.trim()
          if (trimmed && !isChannelResearching) {
            setPrototypePage(1)
            const qOut = prototypeFormatFilter === 'short' && !/#?shorts\b/i.test(trimmed) ? `${trimmed} #shorts` : trimmed
            await onResearch(qOut)
          }
        }}
        className="flex items-center gap-2 max-w-sm w-full"
      >
        <input type="text" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Niş filtrele..." className={`${INP_CLS} flex-1 !py-1`} />
        <button type="submit" disabled={!query.trim() || isChannelResearching} className="px-3 py-1 rounded-xl text-xs font-semibold bg-[#0A192F] hover:bg-[#0F2544] text-white disabled:opacity-40 cursor-pointer shrink-0">
          {isChannelResearching ? '...' : 'Ara'}
        </button>
        {hasChannelIdeas && (
          <button
            type="button"
            onClick={() => {
              setQuery('')
              setPrototypePage(1)
              useFlowStore.setState({ channelIdeas: [] })
            }}
            className={`px-2 py-1 rounded-xl text-xs text-zinc-500 border ${B_BOX} cursor-pointer`}
          >
            Sıfırla
          </button>
        )}
      </form>
    </div>

    {filteredCount === 0 ? (
      <div className={`p-8 rounded-xl border border-dashed ${B_BOX} text-center text-xs text-zinc-500`}>
        {isLiveStatsLoading || isChannelResearching ? 'YouTube verileri taranıyor...' : 'İçerik verisi bulunamadı.'}
      </div>
    ) : (
      <div className="space-y-3 pt-1">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {paginatedPrototypes.map((proto) => (
            <ProtoCard
              key={proto.id}
              proto={proto}
              onOpenStudio={() => onOpenStudioWithProto(proto.prototypeTitle || proto.globalTitle, proto.prototypeHook)}
              onCloneAsTemplate={onCloneAsTemplate ? () => onCloneAsTemplate(proto) : undefined}
            />
          ))}
        </div>
        <Pager
          page={safePrototypePage}
          total={totalPrototypePages}
          count={filteredCount}
          onPrev={() => setPrototypePage((p) => Math.max(1, p - 1))}
          onNext={() => setPrototypePage((p) => Math.min(totalPrototypePages, p + 1))}
        />
      </div>
    )}
  </div>
)
