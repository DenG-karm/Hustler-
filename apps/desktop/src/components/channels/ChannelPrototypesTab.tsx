import type { FC, FormEvent } from 'react'
import type { ChannelItem, DiscoveryFilterOpts } from '../../store/flowTypes'
import { useFlowStore } from '../../store/flowStore'
import { AppIcon } from '../ui/AppIcon'
import { Pager, ProtoCard } from './ChannelWorkspaceCards'
import {
  BADGE_CYAN,
  B_BOX,
  CARD_CLS,
  INP_CLS,
  PROTO_THRESHOLDS,
  TXT_MAIN,
  type ProtoThresholdKey,
} from './channelTypes'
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
  protoThreshold?: ProtoThresholdKey
  setProtoThreshold?: (k: ProtoThresholdKey) => void
  setPrototypePage: (fn: number | ((p: number) => number)) => void
  query: string
  setQuery: (q: string) => void
  hasChannelIdeas: boolean
  isLiveStatsLoading: boolean
  isChannelResearching: boolean
  onResearch: (q: string, opts?: DiscoveryFilterOpts) => Promise<void>
  onCreateOriginalFromProto?: (proto: ProtoItem) => void
  creatingProtoId?: string | null
  onOpenStudioWithProto: (title: string, hook: string) => void
  cloningUrl?: string | null
  onCloneAsTemplate?: (proto: ProtoItem) => void
}

export const ChannelPrototypesTab: FC<ChannelPrototypesTabProps> = ({
  activeChannel,
  prototypesCount,
  shortsPrototypesCount,
  filteredCount,
  paginatedPrototypes,
  safePrototypePage,
  totalPrototypePages,
  prototypeFormatFilter,
  setPrototypeFormatFilter,
  protoThreshold = '10k',
  setProtoThreshold,
  setPrototypePage,
  query,
  setQuery,
  hasChannelIdeas,
  isLiveStatsLoading,
  isChannelResearching,
  onResearch,
  onCreateOriginalFromProto,
  creatingProtoId,
  onOpenStudioWithProto,
  cloningUrl,
  onCloneAsTemplate,
}) => {
  const thr = PROTO_THRESHOLDS[protoThreshold]
  return (
    <div className={`${CARD_CLS} space-y-4`}>
      <div className="ch-phdr">
        <div className="flex items-center gap-2">
          <div className="ch-ico-box w-7 h-7"><AppIcon name="bolt" className="w-4 h-4" /></div>
          <div>
            <h3 className={`text-sm font-bold ${TXT_MAIN}`}>Viral Benchmark &amp; Prototipleme</h3>
            <p className="text-[11px] text-zinc-500">Doğrulanmış dış viral referanslar.</p>
          </div>
        </div>
        <div className="flex items-center gap-2 font-mono text-xs">
          <span className={`px-2 py-0.5 rounded-lg ${BADGE_CYAN} font-bold`}>● AKTİF</span>
          <span className="px-2 py-0.5 rounded-lg bg-[#EEF2F6] text-[#64748B]">{prototypesCount} Ref</span>
        </div>
      </div>

      <div className="ch-pbar">
        <div className="flex items-center gap-2 flex-wrap">
          <div className="ch-seg-wrap p-1 self-start">
            {([
              ['all', 'Tümü', prototypesCount],
              ['short', 'Shorts', shortsPrototypesCount],
              ['video', 'Video', prototypesCount - shortsPrototypesCount],
            ] as const).map(([id, label, cnt]) => (
              <button
                key={id}
                type="button"
                onClick={() => { setPrototypeFormatFilter(id); setPrototypePage(1) }}
                className={`ch-pbtn ${prototypeFormatFilter === id ? 'bg-white text-[#07090E] shadow-xs' : 'text-zinc-500'}`}
              >
                <span>{label}</span>
                <span className="ch-pcnt">{cnt}</span>
              </button>
            ))}
          </div>

          <select
            aria-label="İzlenme ve beğeni barajı"
            data-testid="proto-threshold-picker"
            value={protoThreshold}
            onChange={(e) => { setProtoThreshold?.(e.target.value as ProtoThresholdKey); setPrototypePage(1) }}
            className="ch-thr-sel"
          >
            {(Object.keys(PROTO_THRESHOLDS) as ProtoThresholdKey[]).map((k) => (
              <option key={k} value={k}>{PROTO_THRESHOLDS[k].label}</option>
            ))}
          </select>
        </div>

        <form
          onSubmit={async (e: FormEvent) => {
            e.preventDefault()
            const trimmed = query.trim()
            if (trimmed && !isChannelResearching) {
              setPrototypePage(1)
              const qOut = prototypeFormatFilter === 'short' && !/#?shorts\b/i.test(trimmed) ? `${trimmed} #shorts` : trimmed
              await onResearch(qOut, {
                min_views: thr.minViews,
                min_likes: thr.minLikes,
                shorts_only: prototypeFormatFilter === 'short',
              })
            }
          }}
          className="ch-pform"
        >
          <input type="text" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Dış niş ara..." className={`${INP_CLS} flex-1 !py-1`} />
          <button type="submit" disabled={!query.trim() || isChannelResearching} className="ch-pgo">
            {isChannelResearching ? '...' : 'Ara'}
          </button>
          {hasChannelIdeas && (
            <button
              type="button"
              onClick={() => { setQuery(''); setPrototypePage(1); useFlowStore.setState({ channelIdeas: [] }) }}
              className={`px-2 py-1 rounded-xl text-xs text-zinc-500 border ${B_BOX} cursor-pointer`}
            >
              Sıfırla
            </button>
          )}
        </form>
      </div>

      {filteredCount === 0 ? (
        <div className="ch-pempty space-y-2">
          <div>
            {isLiveStatsLoading || isChannelResearching ? 'Dış YouTube verileri taranıyor...' : 'Seçili eşikte dış kanal referansı bulunamadı.'}
          </div>
          {prototypeFormatFilter === 'short' && !isLiveStatsLoading && !isChannelResearching && (
            <button
              type="button"
              data-testid="scan-external-shorts-btn"
              onClick={() => void onResearch(`${query.trim() || activeChannel.name} #shorts`, { min_views: thr.minViews, min_likes: thr.minLikes, shorts_only: true })}
              className="ch-pgo"
            >
              Dış Shorts Tara
            </button>
          )}
        </div>
      ) : (
        <div className="space-y-3 pt-1">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {paginatedPrototypes.map((proto) => (
              <ProtoCard
                key={proto.id}
                proto={proto}
                cloningUrl={cloningUrl}
                isCreatingOriginal={creatingProtoId === proto.id}
                onCreateOriginal={onCreateOriginalFromProto ? () => onCreateOriginalFromProto(proto) : undefined}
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
}
