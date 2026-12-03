/**
 * Hustler Desktop — Kanal Çalışma Alanı Durum Dilimi (Channel Slice)
 * Kanal-Merkezli Mimari (Faz 2/2): Kanal CRUD, kanal içi içerik araştırması ve
 * seçilen içerikle Akış Stüdyosu → Senaryo adımına doğrudan geçiş (handoff).
 */

import type { StateCreator } from 'zustand'
import {
  createInitialAssetsData,
  createInitialPreviewData,
  createInitialRenderData,
  type AppView,
  type ChannelCreatePayload,
  type ChannelItem,
  type ChannelLiveStats,
  type DiscoveryFilterOpts,
  type DiscoveryItem,
  type FlowState,
  type VideoIdea,
} from '../flowTypes'
import { getIpcClient, type ProxyResponse } from '../../lib/ipc'
import { parseProblemDetails } from '../../lib/problemDetails'
import { generateDefaultAiSummary } from '../../components/channels/channelMetadata'

export interface ChannelSlice {
  activeView: AppView
  channels: ChannelItem[]
  activeChannelId: string | null
  /** Mevcut üretim akışının bağlı olduğu kanal (senaryo kaydına channel_id olarak iletilir). */
  flowChannelId: string | null
  channelIdeas: VideoIdea[]
  channelResearchQuery: string
  isChannelsLoading: boolean
  isChannelResearching: boolean
  channelLiveStats: Record<string, ChannelLiveStats | null>
  isLiveStatsLoading: boolean

  setActiveView: (view: AppView) => void
  loadChannels: () => Promise<void>
  createChannel: (payload: ChannelCreatePayload) => Promise<ChannelItem | null>
  deleteChannel: (id: string) => Promise<void>
  selectChannel: (id: string | null) => void
  updateChannel: (channelId: string, patch: { name?: string; description?: string }) => Promise<boolean>
  updateChannelSummary: (channelId: string, aiSummary: string) => Promise<void>
  fetchChannelLiveStats: (channelId: string, refresh?: boolean, silent?: boolean) => Promise<ChannelLiveStats | null>
  refreshChannelInspirations: (channelId: string) => Promise<ChannelLiveStats | null>
  researchChannelContent: (channelId: string, query: string, opts?: DiscoveryFilterOpts) => Promise<void>
  selectIdeaFromChannelAndStartFlow: (channelId: string, idea: DiscoveryItem | VideoIdea) => void
}

type SliceSet = Parameters<StateCreator<FlowState, [], [], ChannelSlice>>[0]

/** RFC 9457 Problem Details yanıtını modal veya toast olarak yüzeye çıkarır. */
function surfaceError(set: SliceSet, source: unknown): string {
  const err = parseProblemDetails(source)
  if (err.mode === 'modal') set({ activeModalError: err })
  else set((s) => ({ toasts: [...s.toasts, err] }))
  return err.message
}

function isFailed(resp: ProxyResponse<unknown> | undefined): boolean {
  return !resp || resp.status >= 400
}

const inFlightLiveStats = new Map<string, Promise<ChannelLiveStats | null>>()

export function mapDiscoveryItemsToIdeas(items: DiscoveryItem[], topic: string): VideoIdea[] {
  return items.map((item, idx) => ({
    id: item.video_id ?? item.id ?? `idea_${idx + 1}`,
    title: item.title || `${topic} #${idx + 1}`,
    hook: item.hook ?? item.description ?? item.title ?? topic,
    score: typeof item.score === 'number' ? item.score : 85,
    viewCount: item.view_count ?? 0,
    likeCount: item.like_count ?? 0,
    duration: item.duration,
    durationText: item.duration_text,
    format: item.format,
    channelName: item.channel_name,
    url: item.url,
  }))
}

export const createChannelSlice: StateCreator<FlowState, [], [], ChannelSlice> = (set, get) => ({
  activeView: 'channels',
  channels: [],
  activeChannelId: null,
  flowChannelId: null,
  channelIdeas: [],
  channelResearchQuery: '',
  isChannelsLoading: false,
  isChannelResearching: false,
  channelLiveStats: {},
  isLiveStatsLoading: false,

  setActiveView: (view: AppView) => {
    set({ activeView: view })
  },

  loadChannels: async () => {
    const client = getIpcClient()
    if (!client.listChannels) return
    set({ isChannelsLoading: true })
    try {
      const resp = await client.listChannels()
      if (isFailed(resp)) {
        surfaceError(set, resp)
        set({ isChannelsLoading: false })
        return
      }
      const rawChannels = Array.isArray(resp.body) ? resp.body : []
      const channels = rawChannels.map((ch: ChannelItem) => ({
        ...ch,
        ai_summary: ch.ai_summary || generateDefaultAiSummary(ch.name, ch.description, ch.channel_url),
      }))
      const { activeChannelId } = get()
      const stillExists = activeChannelId ? channels.some((c) => c.id === activeChannelId) : true
      set({
        channels,
        isChannelsLoading: false,
        ...(stillExists ? {} : { activeChannelId: null, channelIdeas: [] }),
      })
    } catch (err: unknown) {
      surfaceError(set, err)
      set({ isChannelsLoading: false })
    }
  },

  createChannel: async (payload: ChannelCreatePayload) => {
    const client = getIpcClient()
    if (!client.createChannel) return null
    try {
      const resp = await client.createChannel({
        name: payload.name.trim(),
        channel_url: payload.channel_url.trim(),
        description: payload.description.trim(),
      })
      if (isFailed(resp)) {
        surfaceError(set, resp)
        return null
      }
      const rawCreated = resp.body
      const created: ChannelItem = {
        ...rawCreated,
        ai_summary: rawCreated.ai_summary || generateDefaultAiSummary(payload.name, payload.description, payload.channel_url),
      }
      set((s) => ({
        channels: [created, ...s.channels.filter((c) => c.id !== created.id)],
        activeChannelId: created.id,
      }))
      void get().fetchChannelLiveStats(created.id, true)
      get().addToast({ title: 'Kanal Oluşturuldu', message: `"${created.name}" eklendi.`, code: 'CHANNEL_CREATED' })
      return created
    } catch (err: unknown) {
      surfaceError(set, err)
      return null
    }
  },

  updateChannel: async (channelId: string, patch: { name?: string; description?: string }) => {
    const cleanPatch = {
      ...(patch.name !== undefined ? { name: patch.name.trim() } : {}),
      ...(patch.description !== undefined ? { description: patch.description.trim() } : {}),
    }
    const prevChannels = get().channels
    set((s) => ({
      channels: s.channels.map((c) => (c.id === channelId ? { ...c, ...cleanPatch } : c)),
    }))
    const client = getIpcClient()
    if (!client.proxyRequest) return true
    try {
      const resp = await client.proxyRequest('PATCH', `/api/v1/channels/${encodeURIComponent(channelId)}`, cleanPatch)
      if (isFailed(resp)) {
        set({ channels: prevChannels })
        surfaceError(set, resp)
        return false
      }
      const updated = resp.body as Partial<ChannelItem> | undefined
      if (updated && updated.id) {
        set((s) => ({
          channels: s.channels.map((c) => (c.id === channelId ? { ...c, ...updated } : c)),
        }))
      }
      get().addToast({ title: 'Kanal Güncellendi', message: 'Kanal bilgileri SQLite veritabanına kaydedildi.', code: 'CHANNEL_UPDATED' })
      return true
    } catch (err: unknown) {
      set({ channels: prevChannels })
      surfaceError(set, err)
      return false
    }
  },

  updateChannelSummary: async (channelId: string, aiSummary: string) => {
    set((s) => ({ channels: s.channels.map((c) => (c.id === channelId ? { ...c, ai_summary: aiSummary } : c)) }))
    const client = getIpcClient()
    if (!client.proxyRequest) return
    try {
      const resp = await client.proxyRequest('PATCH', `/api/v1/channels/${encodeURIComponent(channelId)}`, {
        ai_summary: aiSummary,
      })
      if (isFailed(resp)) {
        surfaceError(set, resp)
        return
      }
      get().addToast({ title: 'AI Algısı Güncellendi', message: 'Kanal profili SQLite veritabanına kaydedildi.', code: 'CHANNEL_SUMMARY_UPDATED' })
    } catch (err: unknown) {
      surfaceError(set, err)
    }
  },

  deleteChannel: async (id: string) => {
    const client = getIpcClient()
    if (!client.deleteChannel) return
    try {
      const resp = await client.deleteChannel(id)
      if (isFailed(resp)) {
        surfaceError(set, resp)
        return
      }
      set((s) => ({
        channels: s.channels.filter((c) => c.id !== id),
        activeChannelId: s.activeChannelId === id ? null : s.activeChannelId,
        flowChannelId: s.flowChannelId === id ? null : s.flowChannelId,
        channelIdeas: s.activeChannelId === id ? [] : s.channelIdeas,
      }))
    } catch (err: unknown) {
      surfaceError(set, err)
    }
  },

  selectChannel: (id: string | null) => {
    const changed = get().activeChannelId !== id
    set({
      activeChannelId: id,
      ...(changed ? { channelIdeas: [], channelResearchQuery: '' } : {}),
    })
    if (id && !get().channelLiveStats[id]) {
      void get().fetchChannelLiveStats(id, false)
    }
  },

  fetchChannelLiveStats: async (channelId: string, refresh = false, silent = false) => {
    const client = getIpcClient()
    if (!client.proxyRequest) return null
    const reqKey = `${channelId}:${refresh ? '1' : '0'}`
    const existing = inFlightLiveStats.get(reqKey)
    if (existing) return existing

    const reqPromise = (async (): Promise<ChannelLiveStats | null> => {
      if (!silent) set({ isLiveStatsLoading: true })
      try {
        const resp = await client.proxyRequest!(
          'GET',
          `/api/v1/channels/${channelId}/live-stats${refresh ? '?refresh=true' : ''}`
        )
        if (isFailed(resp) || !resp.body) {
          if (!silent) set({ isLiveStatsLoading: false })
          return null
        }
        const data = resp.body as { live_data?: ChannelLiveStats }
        const liveStats = data.live_data ?? null
        if (liveStats) {
          set((s) => ({
            channelLiveStats: { ...s.channelLiveStats, [channelId]: liveStats },
            ...(silent ? {} : { isLiveStatsLoading: false }),
            channels: s.channels.map((c) =>
              c.id === channelId && liveStats.avatar_url
                ? { ...c, avatar_url: liveStats.avatar_url }
                : c
            ),
          }))
          const staleSec = typeof liveStats.cached_at === 'number' && liveStats.cached_at > 0
            ? Date.now() / 1000 - liveStats.cached_at
            : 0
          if (!refresh && staleSec > 1800) {
            void get().fetchChannelLiveStats(channelId, true, true)
          }
          return liveStats
        }
        if (!silent) set({ isLiveStatsLoading: false })
        return null
      } catch (err: unknown) {
        if (!silent) surfaceError(set, err)
        if (!silent) set({ isLiveStatsLoading: false })
        return null
      } finally {
        inFlightLiveStats.delete(reqKey)
      }
    })()

    inFlightLiveStats.set(reqKey, reqPromise)
    return reqPromise
  },

  refreshChannelInspirations: async (channelId: string) => {
    const client = getIpcClient()
    if (!client.proxyRequest) return null
    set({ isLiveStatsLoading: true })
    try {
      const resp = await client.proxyRequest('POST', `/api/v1/channels/${channelId}/refresh-inspirations`, {})
      if (isFailed(resp) || !resp.body) {
        set({ isLiveStatsLoading: false })
        return null
      }
      const liveStats = (resp.body as { live_data?: ChannelLiveStats }).live_data ?? null
      if (liveStats) {
        set((s) => ({
          channelLiveStats: { ...s.channelLiveStats, [channelId]: liveStats },
          isLiveStatsLoading: false,
        }))
        return liveStats
      }
      set({ isLiveStatsLoading: false })
      return null
    } catch (err: unknown) {
      surfaceError(set, err)
      set({ isLiveStatsLoading: false })
      return null
    }
  },

  researchChannelContent: async (channelId: string, query: string, opts?: DiscoveryFilterOpts) => {
    const topic = query.trim()
    if (topic.length < 2) {
      get().addToast({
        title: 'Geçersiz Arama',
        message: 'Araştırma konusu en az 2 karakter olmalıdır.',
        code: 'CHANNEL_RESEARCH_INVALID',
      })
      return
    }

    set({ isChannelResearching: true, channelResearchQuery: topic })
    try {
      const resp = await getIpcClient().runDiscovery(topic, channelId, opts)
      if (isFailed(resp)) {
        surfaceError(set, resp)
        set({ isChannelResearching: false })
        return
      }
      if (resp.body?.degraded) {
        get().addToast({
          title: 'Kurtarma Modu (Degraded)',
          message: resp.body.warning ?? 'Sonuçlar yerel önbellek veya deterministik şablondan üretildi.',
          code: 'DISCOVERY_DEGRADED',
        })
      }
      const items = Array.isArray(resp.body?.results) ? resp.body.results : []
      set({ channelIdeas: mapDiscoveryItemsToIdeas(items, topic), isChannelResearching: false })
      // Gerçek araştırma metriğini yenile (SQLite COUNT)
      void get().loadChannels()
    } catch (err: unknown) {
      surfaceError(set, err)
      set({ isChannelResearching: false })
    }
  },

  selectIdeaFromChannelAndStartFlow: (channelId: string, idea: DiscoveryItem | VideoIdea) => {
    const videoIdea: VideoIdea = {
      id: ('video_id' in idea && idea.video_id) ? idea.video_id : (idea.id || `idea_${Date.now()}`),
      title: idea.title,
      hook: ('hook' in idea && idea.hook) ? idea.hook : (('description' in idea && idea.description) ? idea.description : idea.title),
      score: typeof idea.score === 'number' ? idea.score : 85,
      viewCount: ('view_count' in idea && idea.view_count) ? idea.view_count : (('viewCount' in idea && idea.viewCount) ? idea.viewCount : 150000),
    }

    const { channelIdeas, channelResearchQuery } = get()
    const topic = channelResearchQuery.trim().length >= 3 ? channelResearchQuery.trim() : videoIdea.title

    set({
      activeChannelId: channelId,
      flowChannelId: channelId,
      topic,
      ideas: channelIdeas.length > 0 ? channelIdeas : [videoIdea],
      selectedIdea: videoIdea,
      script: null,
      audio: null,
      assets: createInitialAssetsData(),
      preview: createInitialPreviewData(),
      render: createInitialRenderData(),
      currentStep: 'SCRIPT',
      activeView: 'channels',
      errorMessage: null,
    })

    // Seçilen içerik için senaryo üretimini başlat; ardından kanal metriklerini tazele
    void get()
      .generateScriptForIdea()
      .then(() => get().loadChannels())
  },
})
