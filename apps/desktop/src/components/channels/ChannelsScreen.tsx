import { useEffect, useMemo, useRef, useState, type FC, type FormEvent } from 'react'
import { getIpcClient } from '../../lib/ipc'
import { useFlowStore } from '../../store/flowStore'
import type { RealVideoItem } from '../../store/flowTypes'
import { ChannelAnalyticsTab, ChannelProfileSidebar, CreateChannelForm } from './ChannelProfileSidebar'
import { ChannelStudioHub, type PromptProjectOptions } from './ChannelStudioHub'
import { TimeFilterBar, VideoPerformanceTable } from './ChannelWorkspaceCards'
import { DraggableChannelCard, type Position } from './DraggableChannelCard'
import { ShortsProductionStudio } from './ShortsProductionStudio'
import { deriveFallbackAnalytics, formatCount, partitionVideosByTimeRange } from './channelMetadata'
import {
  BTN_OUT, B_BOX, TAB_BLUE, TAB_CYAN, WORKSPACE_TABS, defaultSlots, mapTpl, tplApi,
  type ChannelProfileData, type ChannelShortsTemplate, type MediaZone, type NlePresetBlueprint,
  type SlotLayout, type SlotMotion, type SlotTransition, type SubtitleStyleConfig, type TemplateMode,
  type TemplateSlotItem, type WorkspaceTabId,
} from './channelTypes'
import { deriveGlobalViralPrototypes } from './globalPrototypes'
import { useProduceJob } from './studio/useProduceJob'
import { useStudioActions, type InitialChatPrompt } from './studio/useStudioActions'
import { useChannelTemplates } from './useChannelTemplates'

export type {
  ChannelProfileData, ChannelShortsTemplate, MediaZone, NlePresetBlueprint,
  SlotLayout, SlotMotion, SlotTransition, SubtitleStyleConfig, TemplateMode, TemplateSlotItem,
}

export const ChannelsScreen: FC = () => {
  const {
    channels, activeChannelId, isChannelsLoading, isChannelResearching, channelIdeas,
    channelLiveStats, isLiveStatsLoading, selectChannel, createChannel, deleteChannel,
    fetchChannelLiveStats, researchChannelContent, addToast,
  } = useFlowStore()

  const [isCreating, setIsCreating] = useState(false)
  const [name, setName] = useState('')
  const [channelUrl, setChannelUrl] = useState('')
  const [description, setDescription] = useState('')
  const [positions, setPositions] = useState<Record<string, Position>>({})
  const [channelProfile, setChannelProfile] = useState<ChannelProfileData | null>(null)
  const [isProfileLoading, setIsProfileLoading] = useState(false)
  const [isEditingProfile, setIsEditingProfile] = useState(false)
  const [editProfileForm, setEditProfileForm] = useState<Partial<ChannelProfileData>>({})
  const [timeCategory, setTimeCategory] = useState<'1_month' | '1_year' | 'all'>('all')
  const [activeWorkspaceTab, setActiveWorkspaceTab] = useState<WorkspaceTabId>('analytics')
  const [activeProduceJobId, setActiveProduceJobId] = useState<string | null>(null)
  const [initialChatPrompt, setInitialChatPrompt] = useState<InitialChatPrompt | null>(null)

  const slotFileRef = useRef<HTMLInputElement>(null)
  const activeChannel = channels.find((c) => c.id === activeChannelId) ?? null
  const liveStats = activeChannel ? channelLiveStats[activeChannel.id] : null
  const studio = useChannelTemplates(activeChannel, liveStats, addToast)
  const studioActions = useStudioActions(activeChannel, studio.selectedShortsTemplate, studio, addToast)
  const produceJob = useProduceJob(
    activeChannel?.id,
    activeProduceJobId,
    (synced) => {
      studio.setSelectedShortsTemplate((cur) => (cur && cur.id === synced.id ? synced : cur))
      if (activeChannel) {
        studio.setChannelShortsTemplates((prev) => ({
          ...prev,
          [activeChannel.id]: (prev[activeChannel.id] || []).map((t) => (t.id === synced.id ? synced : t)),
        }))
      }
    },
    (termStatus) => {
      if (termStatus === 'FAILED') addToast({ title: 'Otonom Üretim Hatası', message: 'Üretim adımı tamamlanamadı.', code: 'ERR_PRODUCE' })
      setActiveProduceJobId(null)
    },
  )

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
    setIsEditingProfile(false)
    void loadChannelProfile(activeChannel.id)
    if (!channelLiveStats[activeChannel.id]) void fetchChannelLiveStats(activeChannel.id)
  }, [activeChannel?.id])

  useEffect(() => {
    if (studio.selectedShortsTemplate) window.dispatchEvent(new CustomEvent('hustler:close-ai'))
  }, [studio.selectedShortsTemplate?.id])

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

  if (isCreating) {
    return (
      <CreateChannelForm
        name={name} channelUrl={channelUrl} description={description}
        onNameChange={setName} onUrlChange={setChannelUrl} onDescriptionChange={setDescription}
        onCancel={() => setIsCreating(false)}
        onSubmit={async (e: FormEvent) => {
          e.preventDefault()
          if (!name.trim() || !channelUrl.trim()) return
          if (await createChannel({ name: name.trim(), channel_url: channelUrl.trim(), description: description.trim() })) {
            setName(''); setChannelUrl(''); setDescription(''); setIsCreating(false)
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

    const openPromptInStudio = (prompt: string, opts: PromptProjectOptions) => {
      const targetDur = opts.durationSec > 0 ? opts.durationSec : 30
      studio.setTplTopic(prompt)
      setInitialChatPrompt({ id: String(Date.now()), text: prompt, mode: opts.mode, durationSec: opts.durationSec, templateId: opts.templateId })
      studio.setSelectedShortsTemplate({
        id: `free_${Date.now()}`, channelId: activeChannel.id, title: prompt.slice(0, 64),
        filePath: '', format: '9:16', addedAt: Date.now(), durationSec: targetDur, mode: 'broll',
        slots: defaultSlots(targetDur), narrationScript: '', pacingCadence: opts.mode,
      })
    }

    const startProduceProject = async (prompt: string, opts: PromptProjectOptions) => {
      studio.setTplTopic(prompt)
      const body = { prompt, template_id: opts.templateId || null, duration_sec: opts.durationSec, mode: opts.mode }
      const res = await getIpcClient().proxyRequest('POST', `/api/v1/channels/${activeChannel.id}/produce`, body).catch(() => null)
      const pBody = (res?.body ?? {}) as { job_id?: string; template?: Record<string, unknown> }
      if (res && res.status < 400 && pBody.template) {
        const created = mapTpl(pBody.template, activeChannel.id)
        studio.setChannelShortsTemplates((prev) => ({ ...prev, [activeChannel.id]: [created, ...(prev[activeChannel.id] || [])] }))
        studio.setSelectedShortsTemplate(created)
        setActiveProduceJobId(pBody.job_id || null)
        return
      }
      const targetDur = opts.durationSec > 0 ? opts.durationSec : 30
      studio.setSelectedShortsTemplate({
        id: `free_${Date.now()}`, channelId: activeChannel.id, title: prompt.slice(0, 64),
        filePath: '', format: '9:16', addedAt: Date.now(), durationSec: targetDur, mode: 'broll',
        slots: defaultSlots(targetDur), narrationScript: '', pacingCadence: opts.mode,
      })
    }

    if (studio.selectedShortsTemplate) {
      const sel = studio.selectedShortsTemplate
      return (
        <>
          <input
            ref={slotFileRef} type="file" accept="image/*,video/*" className="hidden" data-testid="slot-file-input"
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
            template={sel} channelName={activeChannel.name} channelDescription={activeChannel.description}
            channelNiche={channelProfile?.niche_label} initialViewMode="stitch"
            voices={studio.voices} topic={studio.tplTopic}
            compatibleIdeas={[...prototypes].sort((a, b) => Number(b.format === 'short') - Number(a.format === 'short')).slice(0, 12).map((p) => ({ id: p.id, title: p.prototypeTitle || p.globalTitle, hook: p.prototypeHook, viralScore: p.viralScore, viewsText: p.globalViewsFormatted }))}
            availableTemplates={activeTemplates}
            onBindTemplate={(tplId) => {
              const target = activeTemplates.find((t) => t.id === tplId)
              if (target) {
                const sc = (x: number) => Number(((x * Math.max(1, target.durationSec || 15)) / Math.max(1, sel.durationSec || 30)).toFixed(1))
                const nextTpl = {
                  ...target, renderedOutputPath: undefined, renderedAt: undefined, audioPath: target.audioPath || '',
                  durationSec: Math.max(1, target.durationSec || 15), narrationScript: sel.narrationScript || target.narrationScript,
                  subtitleCues: sel.subtitleCues?.map((c) => ({ ...c, start_sec: sc(c.start_sec), end_sec: sc(c.end_sec) })) || target.subtitleCues,
                  slots: (sel.slots?.length ? sel.slots : target.slots || defaultSlots(target.durationSec || 15)).map((s) => ({ ...s, start_sec: sc(s.start_sec), end_sec: sc(s.end_sec) })),
                }
                studio.setSelectedShortsTemplate(nextTpl)
                void studio.persistTemplatePatch(activeChannel.id, nextTpl)
              } else if (!tplId) {
                const freeTpl = { ...sel, id: sel.id.startsWith('free_') ? sel.id : `free_${sel.id}`, filePath: '', renderedOutputPath: undefined, renderedAt: undefined, audioPath: '' }
                studio.setSelectedShortsTemplate(freeTpl)
              }
            }}
            isScanningIdeas={isChannelResearching}
            onScanIdeas={(q) => void researchChannelContent(activeChannel.id, q || studio.tplTopic || activeChannel.name)}
            isAnalyzing={studio.isAnalyzingTpl} isSynthesizingVoice={studio.isSynthesizingVoice} isRendering={studio.isRenderingTpl}
            onTopicChange={studio.setTplTopic}
            onBack={() => { setActiveProduceJobId(null); setInitialChatPrompt(null); void studio.flushPendingTemplateSave(); studio.setSelectedShortsTemplate(null) }}
            onUpdate={studio.updateActiveTemplate}
            onPickSlotMedia={(idx, zone) => void studio.handlePickSlotMedia(idx, zone)}
            onUploadChannelMedia={(filePath) => studio.uploadChannelMedia(filePath)}
            onClearSlotMedia={(idx, zone) => studio.setSlotMedia(idx, '', false, zone)}
            onAnalyze={(cnt) => void studio.handleAnalyzeTemplate(cnt)}
            onRegenerateSlot={studio.handleRegenerateSlot} isRegeneratingSlot={studio.isRegeneratingSlot}
            onGenerateSlotImage={studio.handleGenerateSlotImage} isGeneratingSlotImage={studio.isGeneratingSlotImage}
            aiMode={studio.tplAiMode} aiNotice={studio.tplAiNotice} ttsMode={studio.tplTtsMode} ttsNotice={studio.tplTtsNotice}
            channelAssets={studio.channelAssets} onAddPoolAsset={(k) => void studio.handleAddPoolAsset(k)}
            onSynthesizeVoice={() => void studio.handleSynthesizeVoice()} onRefreshElevenLabsVoices={studio.refreshElevenLabsVoices} onPickBgm={() => void studio.handlePickBgmFile()}
            onRender={() => void studio.handleRenderTemplate()}
            renderProfile={studio.renderProfile} onRenderProfileChange={studio.setRenderProfile}
            renderProgress={studio.renderProgress} renderStep={studio.renderStep} produceJob={produceJob}
            isAutoFillingMedia={studioActions.isAutoFillingMedia}
            onAutoFillMedia={() => void studioActions.handleAutoFillMedia()}
            isChatEditing={studioActions.isChatEditing}
            onChatEdit={studioActions.handleChatEdit}
            onStudioChat={studioActions.handleStudioChat}
            onProduceFromChat={(prompt, mode, opts) => void startProduceProject(prompt, { durationSec: opts?.durationSec ?? 0, mode, templateId: opts?.templateId })}
            onCloneReferenceUrl={(u) => void studio.handleCloneTemplateFromUrl(u, () => setActiveWorkspaceTab('studio'))}
            initialChatPrompt={initialChatPrompt}
            onCancelRender={() => void studio.handleCancelTemplateRender()}
          />
        </>
      )
    }

    const isStudioTab = activeWorkspaceTab === 'studio'
    return (
      <div className={isStudioTab ? 'ch-ws-wrap !p-3 overflow-hidden' : 'ch-ws-wrap'}>
        <div className={isStudioTab ? 'w-full h-full flex-1 flex flex-col gap-3 min-h-0' : 'max-w-7xl mx-auto w-full space-y-6'}>
          <div className={`flex items-center justify-between gap-3 border-b ${B_BOX} min-h-[44px] pb-1`}>
            <button type="button" onClick={() => { setActiveProduceJobId(null); selectChannel(null) }} className={`${BTN_OUT} shrink-0`}>← Kanallara Dön</button>
            <div className="flex items-center gap-2 overflow-x-auto">
              {WORKSPACE_TABS.map(([tId, tLbl]) => {
                const isActive = activeWorkspaceTab === tId
                const isCyan = tId === 'analytics' || tId === 'studio'
                const count = tId === 'tables' ? totalContent : tId === 'studio' ? activeTemplates.length : 'Canlı'
                return (
                  <button key={tId} type="button" onClick={() => setActiveWorkspaceTab(tId)} className={`ch-tab-btn !py-2 ${isActive ? (isCyan ? TAB_CYAN : TAB_BLUE) : 'border-transparent text-[#64748B] hover:text-[#07090E]'}`}>
                    <span>{tLbl}</span>
                    <span className={`ch-cnt ${isActive ? 'bg-[#0A192F] text-white' : 'bg-[#EEF2F6] text-[#334155]'}`}>{count}</span>
                  </button>
                )
              })}
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <span className="ch-pbar-live">{isLiveStatsLoading ? 'SENKRON...' : 'CANLI'}</span>
            </div>
          </div>

          <div className={isStudioTab ? 'w-full flex-1 min-h-0 flex flex-col' : 'w-full space-y-6'}>
            {activeWorkspaceTab !== 'studio' && (
              <ChannelProfileSidebar
                activeChannel={activeChannel} liveStats={liveStats} isLiveStatsLoading={isLiveStatsLoading}
                totalContent={totalContent} videoRatio={videoRatio} shortsRatio={100 - videoRatio}
                channelProfile={channelProfile} isProfileLoading={isProfileLoading} isEditingProfile={isEditingProfile}
                editProfileForm={editProfileForm} setEditProfileForm={setEditProfileForm} setIsEditingProfile={setIsEditingProfile}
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
                activeWorkspaceTab={activeWorkspaceTab} effectiveAnalytics={effectiveAnalytics}
              />
            )}

            {activeWorkspaceTab === 'analytics' && (
              <div className="w-full" data-testid="workspace-analytics-panel">
                <ChannelAnalyticsTab
                  timeCategory={timeCategory} setTimeCategory={setTimeCategory} TimeFilterComponent={TimeFilterBar}
                  avgViewsFormatted={filteredAvgViewsFormatted} isLiveStatsLoading={isLiveStatsLoading}
                  allVideosCount={totalContent} totalVideosCount={totalVideosCount} totalShortsCount={totalShortsCount}
                  effectiveAnalytics={effectiveAnalytics} filteredVideos={filteredAllVideos}
                />
              </div>
            )}

            {activeWorkspaceTab === 'tables' && (
              <div className="w-full space-y-5" data-testid="workspace-tables-panel">
                <TimeFilterBar value={timeCategory} onChange={setTimeCategory} />
                <VideoPerformanceTable title="Uzun Videolar" subtitle="Yatay videolar." countLabel={`${filteredLongVideos.length} Video`} badgeText="VİDEO" badgeColor="blue" videos={filteredLongVideos} isLoading={isLiveStatsLoading} emptyMessage="Seçili zaman aralığında eşleşen video yok." undatedCount={longPartition.undatedCount} timeCategory={timeCategory} />
                <VideoPerformanceTable title="Shorts Videoları" subtitle="9:16 videolar." countLabel={`${filteredShortVideos.length} Shorts`} badgeText="SHORTS" badgeColor="cyan" videos={filteredShortVideos} isLoading={isLiveStatsLoading} emptyMessage="Seçili zaman aralığında eşleşen video yok." undatedCount={shortPartition.undatedCount} timeCategory={timeCategory} />
              </div>
            )}

            {activeWorkspaceTab === 'studio' && (
              <ChannelStudioHub
                activeChannel={activeChannel}
                channelProfile={channelProfile}
                liveStats={liveStats}
                templates={activeTemplates}
                prototypes={prototypes}
                nlePresets={studio.nlePresets}
                isCloningUrl={studio.isCloningUrl}
                onCloneTemplateFromUrl={(u) => void studio.handleCloneTemplateFromUrl(u, () => setActiveWorkspaceTab('studio'))}
                onPickReferenceFile={() => void studio.handlePickShortsTemplate()}
                onStartPromptProject={openPromptInStudio}
                onStartNewStudio={() => {
                  setInitialChatPrompt(null)
                  studio.setTplTopic(activeChannel.name)
                  studio.setSelectedShortsTemplate({
                    id: `free_${Date.now()}`,
                    channelId: activeChannel.id,
                    title: `${activeChannel.name} Yeni Kurgu`,
                    filePath: '',
                    format: '9:16',
                    addedAt: Date.now(),
                    durationSec: 30,
                    mode: 'broll',
                    slots: defaultSlots(30),
                    narrationScript: '',
                  })
                }}
                onOpenTemplate={(t) => {
                  setInitialChatPrompt(null)
                  const baseSlots = t.slots?.length ? t.slots : defaultSlots(t.durationSec)
                  studio.setSelectedShortsTemplate({ ...t, slots: baseSlots })
                  studio.setTplTopic(t.title)
                }}
                onDeleteTemplate={(tplId) => {
                  studio.setChannelShortsTemplates((prev) => ({ ...prev, [activeChannel.id]: (prev[activeChannel.id] || []).filter((t) => t.id !== tplId) }))
                  void tplApi('DELETE', activeChannel.id, `/${tplId}`)
                }}
                onTemplateCreated={(tpl) => {
                  studio.setChannelShortsTemplates((prev) => ({
                    ...prev,
                    [activeChannel.id]: [tpl, ...(prev[activeChannel.id] || []).filter((t) => t.id !== tpl.id)],
                  }))
                }}
                onInstantiateFormat={async (tplId) => {
                  const res = await tplApi('POST', activeChannel.id, `/${tplId}/instantiate`, {})
                  const rawTpl = (res?.body as { template?: Record<string, unknown> } | undefined)?.template
                  if (res && res.status < 400 && rawTpl) {
                    const created = mapTpl(rawTpl, activeChannel.id)
                    studio.setChannelShortsTemplates((prev) => ({ ...prev, [activeChannel.id]: [created, ...(prev[activeChannel.id] || [])] }))
                    studio.setTplTopic(created.title)
                    studio.setSelectedShortsTemplate(created)
                  }
                }}
              />
            )}
          </div>
        </div>
      </div>
    )
  }

  if (channels.length === 0) {
    return (
      <div className="ch-empty-ws studio-grid-lines">
        {isChannelsLoading ? (
          <div className="text-xs font-mono text-zinc-400">KANALLAR YÜKLENİYOR...</div>
        ) : (
          <div className="flex-1 flex flex-col items-center justify-center text-center p-8 select-none my-auto" data-testid="empty-channels-state">
            <button type="button" onClick={() => setIsCreating(true)} className="ch-add-circ" aria-label="Create first channel">+</button>
            <h2 className="text-lg font-bold text-[#07090E] mt-4">Kanal Oluştur</h2>
            <p className="text-xs text-zinc-500 mt-1">Başlamak için ilk kanalınızı ekleyin.</p>
          </div>
        )}
      </div>
    )
  }

  return (
    <div className="ch-canvas studio-grid-lines" data-testid="channels-canvas">
      <div className="absolute top-5 left-6 z-30 pointer-events-none select-none flex items-center gap-2">
        <span className="text-xs font-semibold text-zinc-500 uppercase tracking-wider">Kanal Masaları</span>
        <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-bold bg-[#EEF2F6] text-[#334155]">{channels.length}</span>
      </div>
      <div className="absolute top-5 right-6 z-40 flex items-center gap-2">
        <button type="button" data-testid="reset-desk-positions-btn" onClick={() => setPositions({})} className="ch-desk-btn"><span>Masayı Hizala</span></button>
        <button type="button" onClick={() => setIsCreating(true)} className="ch-desk-pri"><span>+ Yeni Kanal</span></button>
      </div>
      <div className="relative w-full h-[1400px] min-w-[900px]">
        {channels.map((channel, i) => (
          <DraggableChannelCard key={channel.id} channel={channel} initialPosition={positions[channel.id] ?? { x: 56 + (i % 2) * 400, y: 72 + ~~(i / 2) * 290 }} onPositionChange={(id, pos) => setPositions((p) => ({ ...p, [id]: pos }))} onSelect={selectChannel} onDelete={(id) => { if (confirm(`"${channel.name}" silinsin mi?`)) void deleteChannel(id) }} />
        ))}
      </div>
    </div>
  )
}
