import { useEffect, useMemo, useRef, useState, type FC, type FormEvent } from 'react'
import { getIpcClient } from '../../lib/ipc'
import { useFlowStore } from '../../store/flowStore'
import type { RealVideoItem } from '../../store/flowTypes'
import { AppIcon } from '../ui/AppIcon'
import { ChannelAnalyticsTab, ChannelProfileSidebar, CreateChannelForm } from './ChannelProfileSidebar'
import { ChannelPrototypesTab } from './ChannelPrototypesTab'
import { ChannelTemplatesTab } from './ChannelTemplatesTab'
import { TimeFilterBar, VideoPerformanceTable } from './ChannelWorkspaceCards'
import { DraggableChannelCard, type Position } from './DraggableChannelCard'
import { ShortsProductionStudio } from './ShortsProductionStudio'
import { deriveFallbackAnalytics, formatCount, partitionVideosByTimeRange } from './channelMetadata'
import {
  BTN_OUT,
  B_BOX,
  PROTO_SZ,
  TAB_BLUE,
  TAB_CYAN,
  WORKSPACE_TABS,
  defaultSlots,
  tplApi,
  type ChannelProfileData,
  type ChannelShortsTemplate,
  type MediaZone,
  type NlePresetBlueprint,
  type SlotLayout,
  type SlotMotion,
  type SlotTransition,
  type SubtitleStyleConfig,
  type TemplateMode,
  type TemplateSlotItem,
} from './channelTypes'
import { deriveGlobalViralPrototypes } from './globalPrototypes'
import { useChannelTemplates } from './useChannelTemplates'

export type {
  ChannelProfileData,
  ChannelShortsTemplate,
  MediaZone,
  NlePresetBlueprint,
  SlotLayout,
  SlotMotion,
  SlotTransition,
  SubtitleStyleConfig,
  TemplateMode,
  TemplateSlotItem,
}

export const ChannelsScreen: FC = () => {
  const {
    channels,
    activeChannelId,
    isChannelsLoading,
    isChannelResearching,
    channelIdeas,
    channelLiveStats,
    isLiveStatsLoading,
    selectChannel,
    createChannel,
    deleteChannel,
    fetchChannelLiveStats,
    researchChannelContent,
    addToast,
  } = useFlowStore()

  const [isCreating, setIsCreating] = useState(false)
  const [name, setName] = useState('')
  const [channelUrl, setChannelUrl] = useState('')
  const [description, setDescription] = useState('')
  const [query, setQuery] = useState('')
  const [positions, setPositions] = useState<Record<string, Position>>({})
  const [channelProfile, setChannelProfile] = useState<ChannelProfileData | null>(null)
  const [isProfileLoading, setIsProfileLoading] = useState(false)
  const [isEditingProfile, setIsEditingProfile] = useState(false)
  const [editProfileForm, setEditProfileForm] = useState<Partial<ChannelProfileData>>({})
  const [deskImgFailed, setDeskImgFailed] = useState(false)
  const [timeCategory, setTimeCategory] = useState<'1_month' | '1_year' | 'all'>('all')
  const [prototypeFormatFilter, setPrototypeFormatFilter] = useState<'all' | 'short' | 'video'>('all')
  const [prototypePage, setPrototypePage] = useState(1)
  const [activeWorkspaceTab, setActiveWorkspaceTab] = useState<'prototypes' | 'analytics' | 'tables' | 'templates'>('prototypes')
  const [templateSubTab, setTemplateSubTab] = useState<'gallery' | 'extract'>('gallery')

  const tplFileRef = useRef<HTMLInputElement>(null)
  const slotFileRef = useRef<HTMLInputElement>(null)
  const activeChannel = channels.find((c) => c.id === activeChannelId) ?? null
  const liveStats = activeChannel ? channelLiveStats[activeChannel.id] : null
  const studio = useChannelTemplates(activeChannel, liveStats, addToast)

  const loadChannelProfile = async (channelId: string, refresh = false) => {
    setIsProfileLoading(true)
    try {
      const endpoint = refresh ? `/api/v1/channels/${channelId}/profile/refresh` : `/api/v1/channels/${channelId}/profile`
      const res = await getIpcClient().proxyRequest(refresh ? 'POST' : 'GET', endpoint)
      if (res?.body) {
        const prof = res.body as unknown as ChannelProfileData
        setChannelProfile(prof)
        setEditProfileForm(prof)
      }
    } catch { /* ignore */ } finally {
      setIsProfileLoading(false)
    }
  }

  useEffect(() => {
    if (!activeChannel) return
    setDeskImgFailed(false)
    setIsEditingProfile(false)
    void loadChannelProfile(activeChannel.id)
    if (!channelLiveStats[activeChannel.id]) void fetchChannelLiveStats(activeChannel.id)
  }, [activeChannel?.id])

  const rawLongVideos: RealVideoItem[] = useMemo(() => (liveStats?.videos || []).map((v) => ({ ...v, type: 'video' })), [liveStats])
  const rawShortVideos: RealVideoItem[] = useMemo(() => (liveStats?.shorts || []).map((s) => ({ ...s, type: 'short' })), [liveStats])
  const longPartition = useMemo(() => partitionVideosByTimeRange(rawLongVideos, timeCategory), [rawLongVideos, timeCategory])
  const shortPartition = useMemo(() => partitionVideosByTimeRange(rawShortVideos, timeCategory), [rawShortVideos, timeCategory])
  const filteredLongVideos = longPartition.visible
  const filteredShortVideos = shortPartition.visible
  const filteredAllVideos: RealVideoItem[] = useMemo(() => [...filteredLongVideos, ...filteredShortVideos], [filteredLongVideos, filteredShortVideos])
  const prototypes = useMemo(
    () => (activeChannel ? deriveGlobalViralPrototypes(activeChannel.name, activeChannel.description || '', activeChannel.channel_url, channelIdeas, liveStats) : []),
    [activeChannel?.name, activeChannel?.description, activeChannel?.channel_url, channelIdeas, liveStats],
  )
  const filteredPrototypes = useMemo(() => (prototypeFormatFilter === 'all' ? prototypes : prototypes.filter((p) => p.format === prototypeFormatFilter)), [prototypes, prototypeFormatFilter])
  const totalPrototypePages = Math.max(1, Math.ceil(filteredPrototypes.length / PROTO_SZ))
  const safePrototypePage = Math.min(prototypePage, totalPrototypePages)
  const paginatedPrototypes = useMemo(() => filteredPrototypes.slice((safePrototypePage - 1) * PROTO_SZ, safePrototypePage * PROTO_SZ), [filteredPrototypes, safePrototypePage])
  const shortsPrototypesCount = useMemo(() => prototypes.filter((p) => p.format === 'short').length, [prototypes])

  if (isCreating) {
    return (
      <CreateChannelForm
        name={name}
        channelUrl={channelUrl}
        description={description}
        onNameChange={setName}
        onUrlChange={setChannelUrl}
        onDescriptionChange={setDescription}
        onCancel={() => setIsCreating(false)}
        onSubmit={async (e: FormEvent) => {
          e.preventDefault()
          if (!name.trim() || !channelUrl.trim()) return
          if (await createChannel({ name: name.trim(), channel_url: channelUrl.trim(), description: description.trim() })) {
            setName('')
            setChannelUrl('')
            setDescription('')
            setIsCreating(false)
          }
        }}
      />
    )
  }

  if (activeChannel) {
    const activeTemplates = studio.channelShortsTemplates[activeChannel.id] || []
    const totalVideosCount = filteredLongVideos.length
    const totalShortsCount = filteredShortVideos.length
    const totalContent = totalVideosCount + totalShortsCount
    const videoRatio = totalContent > 0 ? Math.round((totalVideosCount / totalContent) * 100) : 50
    const effectiveAnalytics = timeCategory === 'all' && liveStats?.analytics && liveStats.analytics.has_data ? liveStats.analytics : deriveFallbackAnalytics(filteredLongVideos, filteredShortVideos)
    const filteredAvgViewsFormatted = timeCategory === 'all' && liveStats?.avg_views_formatted
      ? liveStats.avg_views_formatted
      : filteredAllVideos.length > 0
      ? formatCount(Math.round(filteredAllVideos.reduce((s, v) => s + (v.view_count ?? 0), 0) / filteredAllVideos.length))
      : null

    if (studio.selectedShortsTemplate) {
      const sel = studio.selectedShortsTemplate
      return (
        <>
          <input
            ref={slotFileRef}
            type="file"
            accept="image/*,video/*"
            className="hidden"
            data-testid="slot-file-input"
            onChange={(e) => {
              const f = e.target.files?.[0]
              if (f) {
                const { idx: slotIdx, zone } = studio.pendingSlotRef.current
                const isVid = f.type.startsWith('video/') || /\.(mp4|mov|webm|mkv)$/i.test(f.name)
                void studio.uploadChannelMedia(f).then((up) => { if (up) studio.setSlotMedia(slotIdx, up.storedPath, isVid, zone) })
              }
              e.target.value = ''
            }}
          />
          <ShortsProductionStudio
            template={sel}
            channelName={activeChannel.name}
            channelDescription={activeChannel.description}
            voices={studio.voices}
            topic={studio.tplTopic}
            compatibleIdeas={prototypes.slice(0, 12).map((p) => ({ id: p.id, title: p.prototypeTitle || p.globalTitle, hook: p.prototypeHook, viralScore: p.viralScore, viewsText: p.globalViewsFormatted }))}
            availableTemplates={activeTemplates}
            onBindTemplate={(tplId) => {
              const target = activeTemplates.find((t) => t.id === tplId)
              if (target) {
                const sc = (x: number) => Number(((x * Math.max(1, target.durationSec || 15)) / Math.max(1, sel.durationSec || 30)).toFixed(1))
                studio.setSelectedShortsTemplate({
                  ...target,
                  durationSec: Math.max(1, target.durationSec || 15),
                  narrationScript: sel.narrationScript || target.narrationScript,
                  subtitleCues: sel.subtitleCues?.map((c) => ({ ...c, start_sec: sc(c.start_sec), end_sec: sc(c.end_sec) })) || target.subtitleCues,
                  slots: (sel.slots?.length ? sel.slots : target.slots || defaultSlots(target.durationSec || 15)).map((s) => ({ ...s, start_sec: sc(s.start_sec), end_sec: sc(s.end_sec) })),
                })
              } else if (!tplId) {
                studio.setSelectedShortsTemplate({ ...sel, id: sel.id.startsWith('free_') ? sel.id : `free_${sel.id}`, filePath: '' })
              }
            }}
            isScanningIdeas={isChannelResearching}
            onScanIdeas={(q) => void researchChannelContent(activeChannel.id, q || studio.tplTopic || activeChannel.name)}
            isAnalyzing={studio.isAnalyzingTpl}
            isSynthesizingVoice={studio.isSynthesizingVoice}
            isRendering={studio.isRenderingTpl}
            onTopicChange={studio.setTplTopic}
            onBack={() => { studio.flushPendingTemplateSave(); studio.setSelectedShortsTemplate(null) }}
            onUpdate={studio.updateActiveTemplate}
            onPickSlotMedia={(idx, zone) => void studio.handlePickSlotMedia(idx, zone)}
            onClearSlotMedia={(idx, zone) => studio.setSlotMedia(idx, '', false, zone)}
            onAnalyze={(cnt) => void studio.handleAnalyzeTemplate(cnt)}
            onRegenerateSlot={studio.handleRegenerateSlot}
            isRegeneratingSlot={studio.isRegeneratingSlot}
            aiMode={studio.tplAiMode}
            aiNotice={studio.tplAiNotice}
            onSynthesizeVoice={() => void studio.handleSynthesizeVoice()}
            onPickBgm={() => void studio.handlePickBgmFile()}
            sfxPack={studio.sfxPack}
            onRender={() => void studio.handleRenderTemplate()}
            renderProfile={studio.renderProfile}
            onRenderProfileChange={studio.setRenderProfile}
            renderProgress={studio.renderProgress}
            renderStep={studio.renderStep}
            onCancelRender={() => void studio.handleCancelTemplateRender()}
          />
        </>
      )
    }

    return (
      <div className="flex-1 flex flex-col h-full overflow-y-auto p-6 select-text">
        <div className="max-w-7xl mx-auto w-full space-y-6">
          <div className="flex items-center justify-between">
            <button type="button" onClick={() => selectChannel(null)} className={BTN_OUT}>← Kanallara Dön</button>
            <div className="flex items-center gap-2">
              <button type="button" onClick={() => fetchChannelLiveStats(activeChannel.id, true)} disabled={isLiveStatsLoading} className={`${BTN_OUT} inline-flex items-center gap-1.5`}>
                <AppIcon name="spin" className={`w-3.5 h-3.5 ${isLiveStatsLoading ? 'animate-spin' : ''}`} />
                <span>{isLiveStatsLoading ? '...' : 'Yenile'}</span>
              </button>
              <span className="px-2 py-0.5 rounded-lg bg-emerald-500/10 text-emerald-700 border border-emerald-500/20 text-[10px] font-mono font-bold">CANLI</span>
            </div>
          </div>

          <div className={`flex items-center border-b ${B_BOX} gap-2 overflow-x-auto`}>
            {WORKSPACE_TABS.map(([tId, tLbl]) => {
              const isActive = activeWorkspaceTab === tId
              const isCyan = tId === 'analytics' || tId === 'templates'
              const count = tId === 'prototypes' ? prototypes.length : tId === 'tables' ? totalContent : tId === 'templates' ? activeTemplates.length : 'Canlı'
              return (
                <button key={tId} type="button" onClick={() => setActiveWorkspaceTab(tId)} className={`px-4 py-2.5 text-xs font-semibold rounded-t-xl cursor-pointer border-b-2 flex items-center gap-2 shrink-0 ${isActive ? (isCyan ? TAB_CYAN : TAB_BLUE) : 'border-transparent text-[#64748B] hover:text-[#07090E]'}`}>
                  <span>{tLbl}</span>
                  <span className={`text-[10px] px-1.5 rounded-full font-mono font-bold ${isActive ? 'bg-[#0A192F] text-white' : 'bg-[#EEF2F6] text-[#334155]'}`}>{count}</span>
                </button>
              )
            })}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            <ChannelProfileSidebar
              activeChannel={activeChannel}
              liveStats={liveStats}
              isLiveStatsLoading={isLiveStatsLoading}
              deskImgFailed={deskImgFailed}
              onDeskImgError={() => setDeskImgFailed(true)}
              totalContent={totalContent}
              videoRatio={videoRatio}
              shortsRatio={100 - videoRatio}
              channelProfile={channelProfile}
              isProfileLoading={isProfileLoading}
              isEditingProfile={isEditingProfile}
              editProfileForm={editProfileForm}
              setEditProfileForm={setEditProfileForm}
              setIsEditingProfile={setIsEditingProfile}
              onRefreshProfile={() => void loadChannelProfile(activeChannel.id, true)}
              onStartEditProfile={() => { setEditProfileForm(channelProfile || {}); setIsEditingProfile(true) }}
              onSaveProfileOverride={async () => {
                setIsProfileLoading(true)
                try {
                  const res = await getIpcClient().proxyRequest('POST', `/api/v1/channels/${activeChannel.id}/profile`, { niche_label: editProfileForm.niche_label?.trim(), content_style: editProfileForm.content_style?.trim(), audience: editProfileForm.audience?.trim(), tone: editProfileForm.tone?.trim() })
                  if (res?.body) { const prof = res.body as unknown as ChannelProfileData; setChannelProfile(prof); setEditProfileForm(prof) }
                  setIsEditingProfile(false)
                } catch { /* ignore */ } finally { setIsProfileLoading(false) }
              }}
              activeWorkspaceTab={activeWorkspaceTab}
              effectiveAnalytics={effectiveAnalytics}
            />

            <div className="lg:col-span-8 space-y-5">
              {activeWorkspaceTab === 'prototypes' && (
                <ChannelPrototypesTab
                  activeChannel={activeChannel}
                  prototypesCount={prototypes.length}
                  shortsPrototypesCount={shortsPrototypesCount}
                  filteredCount={filteredPrototypes.length}
                  paginatedPrototypes={paginatedPrototypes}
                  safePrototypePage={safePrototypePage}
                  totalPrototypePages={totalPrototypePages}
                  prototypeFormatFilter={prototypeFormatFilter}
                  setPrototypeFormatFilter={setPrototypeFormatFilter}
                  setPrototypePage={setPrototypePage}
                  query={query}
                  setQuery={setQuery}
                  hasChannelIdeas={channelIdeas.length > 0}
                  isLiveStatsLoading={isLiveStatsLoading}
                  isChannelResearching={isChannelResearching}
                  onResearch={(q) => researchChannelContent(activeChannel.id, q)}
                  onOpenStudioWithProto={(title, hook) => { studio.setPendingProto({ title, hook }); setActiveWorkspaceTab('templates') }}
                  onCloneAsTemplate={(proto) => {
                    void studio.handleCloneTemplateFromUrl(
                      proto.globalUrl,
                      () => setActiveWorkspaceTab('templates'),
                      proto.globalTitle
                    )
                  }}
                />
              )}

              {activeWorkspaceTab === 'analytics' && (
                <ChannelAnalyticsTab
                  timeCategory={timeCategory}
                  setTimeCategory={setTimeCategory}
                  TimeFilterComponent={TimeFilterBar}
                  avgViewsFormatted={filteredAvgViewsFormatted}
                  isLiveStatsLoading={isLiveStatsLoading}
                  allVideosCount={totalContent}
                  totalVideosCount={totalVideosCount}
                  totalShortsCount={totalShortsCount}
                  effectiveAnalytics={effectiveAnalytics}
                  filteredVideos={filteredAllVideos}
                />
              )}

              {activeWorkspaceTab === 'tables' && (
                <div className="space-y-5">
                  <TimeFilterBar value={timeCategory} onChange={setTimeCategory} />
                  <VideoPerformanceTable title="Uzun Videolar" subtitle="Yatay videolar." countLabel={`${filteredLongVideos.length} Video`} badgeText="VİDEO" badgeColor="blue" videos={filteredLongVideos} isLoading={isLiveStatsLoading} emptyMessage="Seçili zaman aralığında eşleşen video yok." undatedCount={longPartition.undatedCount} timeCategory={timeCategory} />
                  <VideoPerformanceTable title="Shorts Videoları" subtitle="9:16 videolar." countLabel={`${filteredShortVideos.length} Shorts`} badgeText="SHORTS" badgeColor="cyan" videos={filteredShortVideos} isLoading={isLiveStatsLoading} emptyMessage="Seçili zaman aralığında eşleşen video yok." undatedCount={shortPartition.undatedCount} timeCategory={timeCategory} onCloneAsTemplate={(v) => { if (v.url) void studio.handleCloneTemplateFromUrl(v.url, () => setActiveWorkspaceTab('templates'), v.title) }} />
                </div>
              )}

              {activeWorkspaceTab === 'templates' && (
                <ChannelTemplatesTab
                  activeChannel={activeChannel}
                  tplFileRef={tplFileRef}
                  templateSubTab={templateSubTab}
                  setTemplateSubTab={setTemplateSubTab}
                  isPickingFile={studio.isPickingFile}
                  onPickShortsTemplate={() => void studio.handlePickShortsTemplate()}
                  onUploadFilePicked={(f) => {
                    const filePath = (f as File & { path?: string }).path || f.name
                    void studio.uploadChannelMedia(f).then((up) => up && studio.createTemplateFromStored(filePath, up.storedPath))
                  }}
                  pendingProto={studio.pendingProto}
                  setPendingProto={studio.setPendingProto}
                  activeTemplates={activeTemplates}
                  onSelectTemplate={(t) => {
                    const baseSlots = t.slots?.length ? t.slots : defaultSlots(t.durationSec)
                    if (studio.pendingProto) {
                      studio.setTplTopic(`${studio.pendingProto.title} — ${studio.pendingProto.hook}`)
                      studio.setSelectedShortsTemplate({ ...t, slots: baseSlots, narrationScript: studio.pendingProto.hook })
                      studio.setPendingProto(null)
                    } else {
                      studio.setSelectedShortsTemplate({ ...t, slots: baseSlots })
                      studio.setTplTopic(t.title)
                    }
                  }}
                  onDeleteTemplate={(tplId) => {
                    studio.setChannelShortsTemplates((prev) => ({ ...prev, [activeChannel.id]: (prev[activeChannel.id] || []).filter((t) => t.id !== tplId) }))
                    void tplApi('DELETE', activeChannel.id, `/${tplId}`)
                  }}
                  onSetTplTopic={studio.setTplTopic}
                  onSelectShortsTemplate={studio.setSelectedShortsTemplate}
                  cloneShortUrl={studio.cloneShortUrl}
                  setCloneShortUrl={studio.setCloneShortUrl}
                  isCloningUrl={studio.isCloningUrl}
                  onCloneTemplateFromUrl={(u) => void studio.handleCloneTemplateFromUrl(u, () => setActiveWorkspaceTab('templates'))}
                  nlePresets={studio.nlePresets}
                  channelAssets={studio.channelAssets}
                  isPoolBusy={studio.isPoolBusy}
                  onAddPoolAsset={(k) => void studio.handleAddPoolAsset(k)}
                  onDeletePoolAsset={(id) => void studio.handleDeletePoolAsset(id)}
                />
              )}
            </div>
          </div>
        </div>
      </div>
    )
  }

  if (channels.length === 0) {
    return (
      <div className="flex-1 flex flex-col h-full overflow-hidden p-6 justify-center items-center studio-grid-lines">
        {isChannelsLoading ? (
          <div className="text-xs font-mono text-zinc-400">KANALLAR YÜKLENİYOR...</div>
        ) : (
          <div className="flex-1 flex flex-col items-center justify-center text-center p-8 select-none my-auto" data-testid="empty-channels-state">
            <button type="button" onClick={() => setIsCreating(true)} className={`w-24 h-24 rounded-full border-2 border-dashed ${B_BOX} flex items-center justify-center cursor-pointer text-2xl font-light text-zinc-500`} aria-label="Create first channel">+</button>
            <h2 className="text-lg font-bold text-[#07090E] mt-4">Kanal Oluştur</h2>
            <p className="text-xs text-zinc-500 mt-1">Başlamak için ilk kanalınızı ekleyin.</p>
          </div>
        )}
      </div>
    )
  }

  return (
    <div className="flex-1 w-full h-full relative overflow-auto select-none p-6 studio-grid-lines" data-testid="channels-canvas">
      <div className="absolute top-5 left-6 z-30 pointer-events-none select-none flex items-center gap-2">
        <span className="text-xs font-semibold text-zinc-500 uppercase tracking-wider">Kanal Masaları</span>
        <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-bold bg-[#EEF2F6] text-[#334155]">{channels.length}</span>
      </div>
      <div className="absolute top-5 right-6 z-40 flex items-center gap-2">
        <button type="button" data-testid="reset-desk-positions-btn" onClick={() => setPositions({})} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-white border border-[#CBD5E1] text-[#0A192F] hover:bg-[#F1F5F9] shadow-2xs cursor-pointer"><span>Masayı Hizala</span></button>
        <button type="button" onClick={() => setIsCreating(true)} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-[#0A192F] hover:bg-[#0F2544] text-white shadow-2xs cursor-pointer"><span>+ Yeni Kanal</span></button>
      </div>
      <div className="relative w-full h-[1400px] min-w-[900px]">
        {channels.map((channel, i) => (
          <DraggableChannelCard key={channel.id} channel={channel} initialPosition={positions[channel.id] ?? { x: 56 + (i % 2) * 400, y: 72 + ~~(i / 2) * 290 }} onPositionChange={(id, pos) => setPositions((p) => ({ ...p, [id]: pos }))} onSelect={selectChannel} onDelete={(id) => { if (confirm(`"${channel.name}" silinsin mi?`)) void deleteChannel(id) }} />
        ))}
      </div>
    </div>
  )
}
