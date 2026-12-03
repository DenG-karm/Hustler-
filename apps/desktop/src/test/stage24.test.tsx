import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { ChannelProfileSidebar } from '../components/channels/ChannelProfileSidebar'
import { ChannelStudioHub } from '../components/channels/ChannelStudioHub'
import { ChannelsScreen } from '../components/channels/ChannelsScreen'
import { StudioStitchCanvas } from '../components/channels/studio/StudioStitchCanvas'
import { StudioInspirationModal } from '../components/channels/studio/StudioInspirationModal'
import { StudioPreviewStage } from '../components/channels/studio/StudioPreviewStage'
import { StudioSceneControls } from '../components/channels/studio/StudioSceneControls'
import { DEFAULT_SUB_STYLE } from '../components/channels/studio/studioShared'
import type { GlobalViralPrototype } from '../components/channels/globalPrototypes'
import { resetEventBridge, setEventBridge, type EventBridgeClient, type EventHandler } from '../lib/events'
import { resetIpcClient, setIpcClient, type FlowIpcClient } from '../lib/ipc'
import { useFlowStore } from '../store/flowStore'
import type { ChannelItem, ChannelLiveStats } from '../store/flowTypes'

const baseChannel: ChannelItem = {
  id: 'ch_24',
  name: 'Kuantum',
  channel_url: 'https://youtube.com/@kuantum24',
  description: 'Bilim kanalı',
  created_at: 1,
  metrics: { total_scripts: 0, total_research: 0, avg_viral_score: 0 },
}

const baseLive: ChannelLiveStats = {
  channel_id: 'ch_24', channel_name: 'Kuantum', channel_url: 'https://youtube.com/@kuantum24',
  avatar_url: null, description: 'Bilim kanalı', subscribers: 10000, subscribers_formatted: '10K',
  videos: [], shorts: [], niche_benchmarks: [], total_fetched_videos: 0, total_fetched_shorts: 0,
  avg_views_sample: 0, avg_views_formatted: '0', is_live: true, fetched_at: Date.now(),
}

describe('Aşama 24: Avatar + Stüdyo Kategori + Sohbet Spec Yaması & Eleştirmen', () => {
  afterEach(() => {
    resetIpcClient()
    resetEventBridge()
    vi.clearAllMocks()
    useFlowStore.setState({ activeChannelId: null, channels: [], channelLiveStats: {}, toasts: [] })
  })

  it('ChannelProfileSidebar ilk avatar hatası sonrası gelen liveStats.avatar_url ile tekrar yüklenir', () => {
    const analytics = { has_data: false, summary: {}, recent_video_trend: [], recent_short_trend: [] } as unknown as NonNullable<ChannelLiveStats['analytics']>
    const { rerender } = render(
      <ChannelProfileSidebar
        activeChannel={baseChannel} liveStats={baseLive} isLiveStatsLoading={false}
        totalContent={0} videoRatio={50} shortsRatio={50} channelProfile={null}
        isProfileLoading={false} isEditingProfile={false} editProfileForm={{}}
        setEditProfileForm={() => {}} setIsEditingProfile={() => {}}
        onRefreshProfile={() => {}} onStartEditProfile={() => {}} onSaveProfileOverride={() => {}}
        activeWorkspaceTab="analytics" effectiveAnalytics={analytics}
      />,
    )
    const firstImg = screen.getByAltText('Kuantum') as HTMLImageElement
    expect(firstImg.getAttribute('referrerpolicy') || firstImg.referrerPolicy).toBe('no-referrer')
    fireEvent.error(firstImg)
    expect(screen.queryByAltText('Kuantum')).toBeNull()

    rerender(
      <ChannelProfileSidebar
        activeChannel={baseChannel}
        liveStats={{ ...baseLive, avatar_url: 'https://yt3.ggpht.com/real-24.jpg' }}
        isLiveStatsLoading={false}
        totalContent={0} videoRatio={50} shortsRatio={50} channelProfile={null}
        isProfileLoading={false} isEditingProfile={false} editProfileForm={{}}
        setEditProfileForm={() => {}} setIsEditingProfile={() => {}}
        onRefreshProfile={() => {}} onStartEditProfile={() => {}} onSaveProfileOverride={() => {}}
        activeWorkspaceTab="analytics" effectiveAnalytics={analytics}
      />,
    )
    const nextImg = screen.getByAltText('Kuantum') as HTMLImageElement
    expect(nextImg.src).toContain('https://yt3.ggpht.com/real-24.jpg')
    expect(nextImg.getAttribute('referrerpolicy') || nextImg.referrerPolicy).toBe('no-referrer')
  })

  it('ChannelStudioHub Shorts 9:16 yalnız dikey Shorts gösterir, 16:9 kilitli kalır, Projelerim durum/kaynak gösterir', () => {
    const protos: GlobalViralPrototype[] = [
      { id: 'sh_1', format: 'short', globalTitle: 'Dikey Kanca 24', globalUrl: 'https://youtube.com/shorts/dQw4w9WgXcQ', viewCount: 55000, likeCount: 2000, globalViewsFormatted: '55K', likesFormatted: '2K', sourceChannelName: 'A', retentionBadge: '90', durationText: '0:30', hookAnalysis: '', prototypeTitle: 'Dikey Kanca 24', prototypeHook: 'Neden?', viralScore: 92, categoryLabel: 'Shorts' },
      { id: 'vid_1', format: 'video', globalTitle: 'Yatay Uzun Video 24', globalUrl: 'https://youtube.com/watch?v=M7lc1UVf-VE', viewCount: 80000, likeCount: 3000, globalViewsFormatted: '80K', likesFormatted: '3K', sourceChannelName: 'B', retentionBadge: '85', durationText: '12:00', hookAnalysis: '', prototypeTitle: 'Yatay Uzun Video 24', prototypeHook: 'Detay', viralScore: 88, categoryLabel: 'Video' },
    ]
    render(
      <ChannelStudioHub
        activeChannel={baseChannel} channelProfile={null}
        templates={[{
          id: 'tpl_p1', channelId: 'ch_24', title: 'Taslak Proje', filePath: '', format: '9:16', addedAt: 10, durationSec: 15,
          slots: [{ slot_id: 's1', label: 'Kanca', media_type: 'image', media_path: '', start_sec: 0, end_sec: 5, layout: 'fullscreen', visual_source: 'data_card' }],
          templateDna: { visual_summary: { data_card: 1 } },
        }]}
        prototypes={protos} nlePresets={[]}
        onStartNewStudio={() => {}} onOpenTemplate={() => {}} onDeleteTemplate={() => {}}
      />,
    )

    const strip = screen.getByTestId('studio-inspiration-strip')
    expect(strip.querySelector('img[alt*="Dikey Kanca 24"]')).not.toBeNull()
    expect(strip.querySelector('img[alt*="Yatay Uzun Video 24"]')).toBeNull()
    const card0 = screen.getByTestId('studio-insp-card-0')
    expect(card0.textContent?.trim()).toBe('')
    fireEvent.click(card0)
    const modal = screen.getByTestId('studio-insp-modal')
    expect(modal.textContent).toContain('Dikey Kanca 24')
    expect(modal.textContent).toContain('55K')
    expect(modal.textContent).toContain('A')
    fireEvent.click(screen.getByLabelText('Kapat'))
    expect(screen.queryByTestId('studio-insp-modal')).toBeNull()

    const projItem = screen.getByTestId('studio-hub-tpl-tpl_p1')
    expect(projItem.textContent).toContain('Taslak')
    expect(projItem.textContent).toContain('Veri Kartı')

    fireEvent.click(screen.getByTestId('studio-cat-video'))
    expect(strip.querySelector('img[alt*="Yatay Uzun Video 24"]')).not.toBeNull()
    expect(strip.querySelector('img[alt*="Dikey Kanca 24"]')).toBeNull()
    expect(screen.getByTestId('studio-video-soon-notice')).toBeInTheDocument()
    expect(screen.getByTestId('studio-prompt-submit')).toBeDisabled()
  })

  it('ChannelStudioHub dış benchmark yokken kendi kanal videosunu (liveStats.shorts) ASLA göstermez ve pasif senkron mesajı gösterir', () => {
    const preset = { id: 'pre_1', title: 'Boş Şablon', category: 'Test', duration_sec: 30, description: 'Deneme', slots: [] }
    render(
      <ChannelStudioHub
        activeChannel={baseChannel} channelProfile={null}
        liveStats={{ ...baseLive, shorts: [{ id: 'abcDEF12345', title: 'Kendi Viral Short', url: 'https://youtube.com/shorts/abcDEF12345', view_count: 95000, type: 'short', duration: 28 }] }}
        templates={[]} prototypes={[]} nlePresets={[preset]}
        onStartNewStudio={() => {}} onOpenTemplate={() => {}} onDeleteTemplate={() => {}}
      />,
    )
    expect(document.querySelectorAll('.ch-st-insp-card').length).toBe(0)
    expect(screen.getByTestId('studio-inspiration-strip').querySelector('img[alt*="Kendi Viral Short"]')).toBeNull()
    expect(screen.queryByTestId('studio-scan-niche-btn')).toBeNull()
    expect(screen.queryByTestId('studio-refresh-insp-btn')).toBeNull()
    expect(screen.getByTestId('studio-insp-syncing-note')).toHaveTextContent('Global 100K+ viral içerikler arka planda taranıyor...')
  })

  it('channel.live_stats_updated SSE olayı kanalı sessizce (?refresh=true olmadan) tazeler', async () => {
    let bridgeCb: EventHandler | null = null
    setEventBridge({
      onEvent: vi.fn(async (cb: EventHandler) => { bridgeCb = cb; return () => { bridgeCb = null } }),
      onConnectionState: vi.fn(async () => () => {}),
    } as unknown as EventBridgeClient)

    const updatedLive: ChannelLiveStats = {
      ...baseLive,
      niche_benchmarks: [
        { video_id: 'glob_1', title: 'Global SSE Viral Short', url: 'https://youtube.com/shorts/dQw4w9WgXcQ', view_count: 320_000, like_count: 14_000, format: 'short', channel_name: 'GlobalLab' },
      ],
    }
    const proxyMock = vi.fn(async (method: string, route: string) => {
      if (method === 'GET' && route === '/api/v1/channels/ch_24/live-stats') {
        return { status: 200, body: { live_data: updatedLive } }
      }
      if (method === 'GET' && route === '/api/v1/channels/ch_24/templates') {
        return { status: 200, body: { templates: [], presets: [] } }
      }
      return { status: 200, body: {} }
    })
    setIpcClient({ proxyRequest: proxyMock } as unknown as FlowIpcClient)
    useFlowStore.setState({
      channels: [baseChannel], activeChannelId: 'ch_24', activeView: 'channels',
      channelLiveStats: { ch_24: baseLive },
    })

    render(<ChannelsScreen />)
    fireEvent.click(screen.getByText('Üretim Stüdyosu'))
    await waitFor(() => expect(screen.getByTestId('channel-studio-hub')).toBeInTheDocument())
    expect(screen.queryByRole('button', { name: 'Yenile' })).toBeNull()

    act(() => {
      bridgeCb?.({ type: 'channel.live_stats_updated', event: 'channel.live_stats_updated', channel_id: 'ch_24' } as unknown as Parameters<EventHandler>[0])
    })
    await waitFor(() => expect(proxyMock).toHaveBeenCalledWith('GET', '/api/v1/channels/ch_24/live-stats'))
    await waitFor(() => expect(useFlowStore.getState().channelLiveStats.ch_24?.niche_benchmarks?.[0]?.video_id).toBe('glob_1'))
  })

  it('Ekran 2 sohbetten "2. sahneyi komik yap" -> POST .../chat-edit -> Neler değişti? + Eleştirmen skoru + Geri Al', async () => {
    const origSlots = [
      { slot_id: 's1', label: 'Kanca', media_type: 'image', media_path: 'a.png', start_sec: 0, end_sec: 4, layout: 'fullscreen', subtitle: 'İlk sahne' },
      { slot_id: 's2', label: 'Gelişme', media_type: 'image', media_path: 'b.png', start_sec: 4, end_sec: 8, layout: 'fullscreen', subtitle: 'İkinci sahne eski' },
      { slot_id: 's3', label: 'Kapanış', media_type: 'image', media_path: 'c.png', start_sec: 8, end_sec: 12, layout: 'fullscreen', subtitle: 'Üçüncü sahne' },
    ]
    const proxyMock = vi.fn(async (method: string, route: string) => {
      if (method === 'GET' && route === '/api/v1/channels/ch_24/templates') {
        return {
          status: 200,
          body: {
            templates: [{
              id: 'tpl_24', title: 'Eleştirmen Projesi', base_video_path: '', duration_sec: 12, mode: 'broll',
              slots: origSlots, narration_script: 'İlk sahne İkinci sahne eski Üçüncü sahne',
              subtitle_cues: [
                { index: 1, start_sec: 0, end_sec: 4, text: 'İlk sahne' },
                { index: 2, start_sec: 4, end_sec: 8, text: 'İkinci sahne eski' },
                { index: 3, start_sec: 8, end_sec: 12, text: 'Üçüncü sahne' },
              ],
              template_dna: { critic: { overall: 86, passed: true, axes: { hook: 90, pacing: 85, visual_relevance: 88, recipe_fidelity: 85, accuracy: 85, loop: 83 }, issues: [] } },
            }],
            presets: [],
          },
        }
      }
      if (method === 'POST' && route === '/api/v1/channels/ch_24/templates/tpl_24/chat-edit') {
        return {
          status: 200,
          body: {
            changes: ['Sahne #2 güncellendi: Şaka bir yana sürpriz burada!'],
            touched_slots: [1],
            critic: { overall: 91, passed: true, axes: { hook: 90, pacing: 92, visual_relevance: 90, recipe_fidelity: 90, accuracy: 90, loop: 94 }, issues: [] },
            template: {
              id: 'tpl_24', title: 'Eleştirmen Projesi', base_video_path: '', duration_sec: 12, mode: 'broll',
              slots: [
                origSlots[0],
                { ...origSlots[1], subtitle: 'Şaka bir yana sürpriz burada!' },
                origSlots[2],
              ],
              subtitle_cues: [
                { index: 1, start_sec: 0, end_sec: 4, text: 'İlk sahne' },
                { index: 2, start_sec: 4, end_sec: 8, text: 'Şaka bir yana sürpriz burada!' },
                { index: 3, start_sec: 8, end_sec: 12, text: 'Üçüncü sahne' },
              ],
              narration_script: 'İlk sahne Şaka bir yana sürpriz burada! Üçüncü sahne',
              template_dna: { critic: { overall: 91, passed: true, axes: { hook: 90, pacing: 92, visual_relevance: 90, recipe_fidelity: 90, accuracy: 90, loop: 94 }, issues: [] } },
            },
          },
        }
      }
      return { status: 200, body: {} }
    })
    setIpcClient({ proxyRequest: proxyMock } as unknown as FlowIpcClient)
    useFlowStore.setState({
      channels: [baseChannel], activeChannelId: 'ch_24', activeView: 'channels',
      channelLiveStats: { ch_24: baseLive },
    })

    render(<ChannelsScreen />)
    fireEvent.click(screen.getByText('Üretim Stüdyosu'))
    await waitFor(() => expect(screen.getByTestId('studio-hub-tpl-tpl_24')).toBeInTheDocument())
    fireEvent.click(screen.getByTestId('studio-hub-tpl-tpl_24'))

    await waitFor(() => expect(screen.getByTestId('stitch-critic-card')).toBeInTheDocument())
    expect(screen.getByTestId('stitch-critic-card').textContent).toContain('86/100')

    const chatInp = screen.getByPlaceholderText('Seçili videoda ne değiştirelim?')
    fireEvent.change(chatInp, { target: { value: '2. sahneyi komik yap' } })
    fireEvent.click(screen.getByLabelText('Komutu Uygula'))

    await waitFor(() =>
      expect(proxyMock).toHaveBeenCalledWith('POST', '/api/v1/channels/ch_24/templates/tpl_24/chat-edit', {
        instruction: '2. sahneyi komik yap',
        mode: 'balanced',
      }),
    )
    await waitFor(() => expect(screen.getByText('Neler değişti?')).toBeInTheDocument())
    expect(screen.getByText(/Sahne #2 güncellendi/)).toBeInTheDocument()
    expect(screen.getByTestId('stitch-critic-card').textContent).toContain('91/100')

    // Undo ile önceki sahneye dönüş
    fireEvent.click(screen.getByTestId('stitch-tool-script'))
    await waitFor(() => expect(screen.getByDisplayValue(/Şaka bir yana sürpriz burada!/)).toBeInTheDocument())
    fireEvent.click(screen.getByTitle('Geri Al'))
    await waitFor(() => expect(screen.getByDisplayValue(/İkinci sahne eski/)).toBeInTheDocument())
  })

  it('Ekran 1 prompt doğrudan Ekran 2 açar (studio-director-tray yok), brainstorm kartları beyaz panelde açılır ve Bunu Üret /produce başlatır', async () => {
    const proxyMock = vi.fn(async (method: string, route: string) => {
      if (method === 'GET' && route === '/api/v1/channels/ch_24/templates') {
        return { status: 200, body: { templates: [], presets: [] } }
      }
      if (method === 'POST' && route === '/api/v1/channels/ch_24/studio-chat') {
        return {
          status: 200,
          body: {
            intent: 'brainstorm',
            reply: 'Kuantum kanalına özel 3 fikir hazırladım:',
            ideas: [
              { title: 'Çift Yarık Sırrı', hook: 'Bakınca değişiyor!', prompt: 'Çift yarık deneyi 35s', reason: 'Viral potansiyel' },
              { title: 'Zaman Durur mu?', hook: 'Işık hızında yaşlanmazsın', prompt: 'Işık hızı zaman 30s', reason: 'Merak' },
              { title: 'Dolanıklık Etkisi', hook: 'Evrenin iki ucu bağlı', prompt: 'Kuantum dolanıklık 35s', reason: 'Paylaşım' },
            ],
          },
        }
      }
      if (method === 'POST' && route === '/api/v1/channels/ch_24/produce') {
        return {
          status: 200,
          body: {
            job_id: null,
            template: {
              id: 'tpl_idea_24', title: 'Çift yarık deneyi 35s', base_video_path: '', duration_sec: 35, mode: 'broll',
              slots: [{ slot_id: 's1', label: '#1 Kanca', media_type: 'image', media_path: '', start_sec: 0, end_sec: 4, layout: 'fullscreen' }],
            },
          },
        }
      }
      return { status: 200, body: {} }
    })
    setIpcClient({ proxyRequest: proxyMock } as unknown as FlowIpcClient)
    useFlowStore.setState({
      channels: [baseChannel], activeChannelId: 'ch_24', activeView: 'channels',
      channelLiveStats: { ch_24: baseLive },
    })

    render(<ChannelsScreen />)
    fireEvent.click(screen.getByText('Üretim Stüdyosu'))
    await waitFor(() => expect(screen.getByTestId('studio-prompt-input')).toBeInTheDocument())

    const box = screen.getByPlaceholderText(/nişinde yeni bir Shorts fikri yaz/i)
    fireEvent.change(box, { target: { value: 'kanal için fikir ver' } })
    fireEvent.click(screen.getByTestId('studio-prompt-submit'))

    await waitFor(() => expect(screen.getByTestId('stitch-infinite-canvas')).toBeInTheDocument())
    expect(screen.queryByTestId('studio-director-tray')).toBeNull()
    await waitFor(() => expect(screen.getByText('Kuantum kanalına özel 3 fikir hazırladım:')).toBeInTheDocument())
    const chatCallCount = proxyMock.mock.calls.filter((c) => c[1] === '/api/v1/channels/ch_24/studio-chat').length
    expect(chatCallCount).toBe(1)

    const card0 = screen.getByTestId('director-idea-0')
    expect(card0).toHaveTextContent('Çift Yarık Sırrı')
    expect(card0.className).toContain('bg-[#F8FAFC]')
    fireEvent.click(card0.querySelector('button') as HTMLButtonElement)
    await waitFor(() => expect(screen.getByText('"Çift Yarık Sırrı" için 5 adımlı üretim başlatıldı...')).toBeInTheDocument())
    await waitFor(() => expect(proxyMock).toHaveBeenCalledWith('POST', '/api/v1/channels/ch_24/produce', {
      prompt: 'Çift yarık deneyi 35s', template_id: null, duration_sec: 0, mode: 'balanced',
    }))
  })

  it('StudioInspirationModal beyaz 60-30-10 temadadır, ⚡ içermez; isCloningUrl iken banner görünür', () => {
    render(
      <>
        <ChannelStudioHub
          activeChannel={baseChannel} channelProfile={null} isCloningUrl={true}
          templates={[]} prototypes={[]} nlePresets={[]}
          onStartNewStudio={() => {}} onOpenTemplate={() => {}} onDeleteTemplate={() => {}}
        />
        <StudioInspirationModal
          item={{
            key: 'p2', ytId: 'dQw4w9WgXcQ', format: 'short', title: 'Beyaz Modal Testi',
            views: '250K İzlenme', likes: '12K Beğeni', durationText: '0:34', viralScore: 91,
            sourceChannel: 'PsikoLab', hook: 'Beyaz Modal Testi', url: 'https://youtube.com/shorts/dQw4w9WgXcQ',
            thumbUrl: null, prompt: 'Beyaz Modal Testi',
          }}
          onClose={() => {}} onUsePrompt={() => {}} onCloneUrl={() => {}}
        />
      </>,
    )
    expect(screen.getByTestId('studio-cloning-banner')).toHaveTextContent('Referans video indiriliyor ve sahne kurgusu çözümleniyor...')
    const modal = screen.getByTestId('studio-insp-modal')
    expect(modal.firstElementChild?.className).toContain('bg-white')
    const cloneBtn = screen.getByTestId('studio-insp-modal-clone')
    expect(cloneBtn.textContent?.trim()).toBe('Referans Olarak Klonla')
    expect(modal.textContent).not.toContain('⚡')
  })

  it('Ekran 2 AI Yönetmen chat -> sahnelere dokunmaz; edit -> Neler değişti? + Geri Al çalışır', async () => {
    const origSlots = [
      { slot_id: 's1', label: 'Kanca', media_type: 'image', media_path: 'a.png', start_sec: 0, end_sec: 4, layout: 'fullscreen', subtitle: 'İlk sahne' },
      { slot_id: 's2', label: 'Gelişme', media_type: 'image', media_path: 'b.png', start_sec: 4, end_sec: 8, layout: 'fullscreen', subtitle: 'İkinci sahne eski' },
    ]
    const proxyMock = vi.fn(async (method: string, route: string, body?: unknown) => {
      if (method === 'GET' && route === '/api/v1/channels/ch_24/templates') {
        return {
          status: 200,
          body: {
            templates: [{
              id: 'tpl_24', title: 'Yönetmen Projesi', base_video_path: '', duration_sec: 8, mode: 'broll',
              slots: origSlots, narration_script: 'İlk sahne İkinci sahne eski',
              subtitle_cues: [
                { index: 1, start_sec: 0, end_sec: 4, text: 'İlk sahne' },
                { index: 2, start_sec: 4, end_sec: 8, text: 'İkinci sahne eski' },
              ],
            }],
            presets: [],
          },
        }
      }
      if (method === 'POST' && route === '/api/v1/channels/ch_24/studio-chat') {
        const msg = (body as { message?: string } | undefined)?.message || ''
        if (msg.includes('nasıl')) {
          return { status: 200, body: { intent: 'chat', reply: 'Bu sahnenin ritmi dengeli.', ideas: [] } }
        }
        return {
          status: 200,
          body: {
            intent: 'edit',
            reply: '2. sahneyi güncelledim.',
            changes: ['Mevcut kurgu korundu', 'Sahne #2 güncellendi'],
            touched_slots: [1],
            template: {
              id: 'tpl_24', title: 'Yönetmen Projesi', base_video_path: '', duration_sec: 8, mode: 'broll',
              slots: [origSlots[0], { ...origSlots[1], subtitle: 'İkinci sahne yeni!' }],
              narration_script: 'İlk sahne İkinci sahne yeni!',
              subtitle_cues: [
                { index: 1, start_sec: 0, end_sec: 4, text: 'İlk sahne' },
                { index: 2, start_sec: 4, end_sec: 8, text: 'İkinci sahne yeni!' },
              ],
            },
          },
        }
      }
      return { status: 200, body: {} }
    })
    setIpcClient({ proxyRequest: proxyMock } as unknown as FlowIpcClient)
    useFlowStore.setState({
      channels: [baseChannel], activeChannelId: 'ch_24', activeView: 'channels',
      channelLiveStats: { ch_24: baseLive },
    })

    render(<ChannelsScreen />)
    fireEvent.click(screen.getByText('Üretim Stüdyosu'))
    await waitFor(() => expect(screen.getByTestId('studio-hub-tpl-tpl_24')).toBeInTheDocument())
    fireEvent.click(screen.getByTestId('studio-hub-tpl-tpl_24'))

    const chatInp = await screen.findByPlaceholderText('Seçili videoda ne değiştirelim?')
    fireEvent.change(chatInp, { target: { value: 'Bu kanca nasıl?' } })
    fireEvent.click(screen.getByLabelText('Komutu Uygula'))

    await waitFor(() => expect(screen.getByText('Bu sahnenin ritmi dengeli.')).toBeInTheDocument())
    expect(screen.queryByText('Neler değişti?')).toBeNull()

    fireEvent.change(chatInp, { target: { value: '2. sahneyi yenile' } })
    fireEvent.click(screen.getByLabelText('Komutu Uygula'))

    await waitFor(() => expect(screen.getByText('2. sahneyi güncelledim.')).toBeInTheDocument())
    expect(screen.queryByText('Neler değişti?')).toBeNull()
    expect(screen.queryByText(/Mevcut kurgu korundu/)).toBeNull()
    expect(screen.getByText(/Sahne #2 güncellendi/)).toBeInTheDocument()
    fireEvent.click(screen.getByTestId('stitch-tool-script'))
    await waitFor(() => expect(screen.getByDisplayValue(/İkinci sahne yeni!/)).toBeInTheDocument())
    fireEvent.click(screen.getByTitle('Geri Al'))
    await waitFor(() => expect(screen.getByDisplayValue(/İkinci sahne eski/)).toBeInTheDocument())
  })

  it('StudioStitchCanvas tek #1 Kanca gösterir (#1 #1 yapmaz), kardeş 9:16 kartları gizler ve kompakt Aa hapını taşır', () => {
    const mainTpl = {
      id: 'tpl_main', channelId: 'ch_24', title: 'Ana Proje', filePath: '', format: '9:16' as const, addedAt: 1, durationSec: 12,
      slots: [
        { slot_id: 's1', label: '#1 Kanca', media_type: 'image' as const, media_path: 'a.png', start_sec: 0, end_sec: 4, layout: 'fullscreen' as const },
        { slot_id: 's2', label: 'Kanıt', media_type: 'image' as const, media_path: 'b.png', start_sec: 4, end_sec: 12, layout: 'fullscreen' as const },
      ],
    }
    const siblingTpl = { ...mainTpl, id: 'tpl_sib', title: 'Kardeş Boş Kart' }
    render(
      <StudioStitchCanvas
        template={mainTpl} availableTemplates={[mainTpl, siblingTpl]}
        topic="Kuantum" slots={mainTpl.slots} duration={12} subStyle={DEFAULT_SUB_STYLE}
        isPlaying={false} isAudioReady={true} isAnalyzing={false} isRendering={false}
        renderProfile="FINAL" canUndo={false} canRedo={false} activePanel={null}
        onSetActivePanel={() => {}} onTogglePlay={() => {}} onTopicChange={() => {}}
        onAnalyze={() => {}} onBack={() => {}} onUndo={() => {}} onRedo={() => {}}
        onRender={() => {}} onOpenResult={() => {}}
        previewNode={<div>Önizleme</div>} timelineNode={<div>NLE</div>} inspectorNode={<div>Müfettiş</div>}
      />,
    )
    const scenesCard = screen.getByTestId('stitch-scenes-card')
    expect(scenesCard.textContent).toContain('#1 Kanca')
    expect(scenesCard.textContent).not.toContain('#1 #1 Kanca')
    expect(scenesCard.textContent).toContain('#2 Kanıt')
    expect(document.querySelectorAll('.st-stitch-sib').length).toBe(0)
    expect(document.querySelectorAll('.st-stitch-corner').length).toBe(0)
    expect(screen.getByTestId('stitch-video-card').className).not.toContain('st-stitch-card-focus')
    expect(screen.getByTestId('stitch-video-card').contains(screen.getByTestId('stitch-format-recipe-card'))).toBe(true)
  })

  it('StudioInspirationModal 4 metrik gösterir ve title===hook iken tekrarlı açıklama basmaz', () => {
    render(
      <StudioInspirationModal
        item={{
          key: 'p1', ytId: 'dQw4w9WgXcQ', format: 'short', title: 'Sessiz Güç Kuralı',
          views: '250K İzlenme', likes: '12K Beğeni', durationText: '0:34', viralScore: 91,
          sourceChannel: 'PsikoLab', hook: 'Sessiz Güç Kuralı', url: 'https://youtube.com/shorts/dQw4w9WgXcQ',
          thumbUrl: null, prompt: 'Sessiz güç kuralı 35s',
        }}
        onClose={() => {}} onUsePrompt={() => {}} onCloneUrl={() => {}}
      />,
    )
    const modal = screen.getByTestId('studio-insp-modal')
    expect(modal.textContent).toContain('250K')
    expect(modal.textContent).toContain('12K')
    expect(modal.textContent).toContain('0:34')
    expect(modal.textContent).toContain('91/100')
    expect(modal.querySelectorAll('p').length).toBe(0)
    expect(screen.getByTestId('studio-insp-modal-clone')).toBeInTheDocument()
    expect(screen.getByTestId('studio-insp-modal-use-prompt')).toBeInTheDocument()
  })

  it('Ekran 2 sohbette intent=produce -> POST /produce; intent=fill_media -> POST .../auto-fill-media tetikler', async () => {
    const origSlots = [
      { slot_id: 's1', label: 'Kanca', media_type: 'image', media_path: '', start_sec: 0, end_sec: 4, layout: 'fullscreen', subtitle: 'İlk sahne' },
    ]
    const proxyMock = vi.fn(async (method: string, route: string, body?: unknown) => {
      if (method === 'GET' && route === '/api/v1/channels/ch_24/templates') {
        return { status: 200, body: { templates: [{ id: 'tpl_24', title: 'Ajantik Proje', base_video_path: '', duration_sec: 12, mode: 'broll', slots: origSlots }], presets: [] } }
      }
      if (method === 'POST' && route === '/api/v1/channels/ch_24/studio-chat') {
        const msg = (body as { message?: string } | undefined)?.message || ''
        if (msg.includes('görsel')) return { status: 200, body: { intent: 'fill_media', reply: 'Sahneler görsel katmanıyla dolduruluyor...' } }
        return { status: 200, body: { intent: 'produce', refined_prompt: 'Dark psikoloji 35s', reply: 'Üretim hattını başlattım...' } }
      }
      if (method === 'POST' && route === '/api/v1/channels/ch_24/produce') {
        return { status: 200, body: { job_id: null, template: { id: 'tpl_24', title: 'Dark psikoloji 35s', base_video_path: '', duration_sec: 35, mode: 'broll', slots: origSlots } } }
      }
      if (method === 'POST' && route === '/api/v1/channels/ch_24/templates/tpl_24/auto-fill-media') {
        return { status: 200, body: { visual_summary: { data_card: 1 }, template: { id: 'tpl_24', title: 'Dark psikoloji 35s', base_video_path: '', duration_sec: 35, mode: 'broll', slots: [{ ...origSlots[0], media_path: 'card.png', visual_source: 'data_card' }] } } }
      }
      return { status: 200, body: {} }
    })
    setIpcClient({ proxyRequest: proxyMock } as unknown as FlowIpcClient)
    useFlowStore.setState({ channels: [baseChannel], activeChannelId: 'ch_24', activeView: 'channels', channelLiveStats: { ch_24: baseLive } })

    render(<ChannelsScreen />)
    fireEvent.click(screen.getByText('Üretim Stüdyosu'))
    await waitFor(() => expect(screen.getByTestId('studio-hub-tpl-tpl_24')).toBeInTheDocument())
    fireEvent.click(screen.getByTestId('studio-hub-tpl-tpl_24'))

    const chatInp = await screen.findByPlaceholderText('Seçili videoda ne değiştirelim?')
    fireEvent.change(chatInp, { target: { value: 'dark psikoloji videosu üret' } })
    fireEvent.click(screen.getByLabelText('Komutu Uygula'))
    await waitFor(() => expect(proxyMock).toHaveBeenCalledWith('POST', '/api/v1/channels/ch_24/produce', {
      prompt: 'Dark psikoloji 35s', template_id: null, duration_sec: 0, mode: 'balanced',
    }))

    fireEvent.change(chatInp, { target: { value: 'görselleri doldur' } })
    fireEvent.click(screen.getByLabelText('Komutu Uygula'))
    await waitFor(() => expect(proxyMock).toHaveBeenCalledWith('POST', '/api/v1/channels/ch_24/templates/tpl_24/auto-fill-media', {
      mode: 'balanced', allow_ai_images: true,
    }))
  })

  it('Kayıtlı template_dna.chat_history Ekran 2 açılışında yüklenir ve hustler:close-ai olayı tetiklenir', async () => {
    const closeListener = vi.fn()
    window.addEventListener('hustler:close-ai', closeListener)
    const origSlots = [
      { slot_id: 's1', label: 'Kanca', media_type: 'image', media_path: 'a.png', start_sec: 0, end_sec: 4, layout: 'fullscreen', subtitle: 'İlk sahne' },
    ]
    const proxyMock = vi.fn(async (method: string, route: string) => {
      if (method === 'GET' && route === '/api/v1/channels/ch_24/templates') {
        return {
          status: 200,
          body: {
            templates: [{
              id: 'tpl_hist_24', title: 'Kalıcı Sohbet Projesi', base_video_path: '', duration_sec: 8, mode: 'broll', slots: origSlots,
              template_dna: {
                chat_history: [
                  { id: 'u_1', role: 'user', text: 'Önceki kullanıcı sorusu' },
                  { id: 'd_2', role: 'director', text: 'Önceki yönetmen cevabı', changes: ['Sahne #1 cilalandı'] },
                ],
              },
            }],
            presets: [],
          },
        }
      }
      return { status: 200, body: {} }
    })
    setIpcClient({ proxyRequest: proxyMock } as unknown as FlowIpcClient)
    useFlowStore.setState({ channels: [baseChannel], activeChannelId: 'ch_24', activeView: 'channels', channelLiveStats: { ch_24: baseLive } })

    try {
      render(<ChannelsScreen />)
      fireEvent.click(screen.getByText('Üretim Stüdyosu'))
      await waitFor(() => expect(screen.getByTestId('studio-hub-tpl-tpl_hist_24')).toBeInTheDocument())
      fireEvent.click(screen.getByTestId('studio-hub-tpl-tpl_hist_24'))

      await waitFor(() => expect(screen.getByTestId('stitch-ai-chat')).toBeInTheDocument())
      expect(screen.getByText('Önceki kullanıcı sorusu')).toBeInTheDocument()
      expect(screen.getByText('Önceki yönetmen cevabı')).toBeInTheDocument()
      expect(screen.getByText(/Sahne #1 cilalandı/)).toBeInTheDocument()
      expect(closeListener).toHaveBeenCalled()
    } finally {
      window.removeEventListener('hustler:close-ai', closeListener)
    }
  })

  it('StudioSceneControls kadraj modu + replace-media çalışır ve StudioPreviewStage contain bulanık arka plan gösterir', async () => {
    const updatedSlot = {
      slot_id: 's1', label: 'Kanca', media_type: 'video' as const, media_path: 'media/channels/ch_24/broll/yt_new_0.mp4',
      start_sec: 0, end_sec: 4, layout: 'fullscreen' as const, fitMode: 'contain' as const, prompt: 'Garen ulti sinematik',
    }
    const proxyMock = vi.fn(async (method: string, route: string) => {
      if (method === 'POST' && route === '/api/v1/channels/ch_24/templates/tpl_24/slots/0/replace-media') {
        return {
          status: 200,
          body: { slot_index: 0, template: { id: 'tpl_24', title: 'LoL', duration_sec: 4, mode: 'broll', slots: [updatedSlot] } },
        }
      }
      return { status: 200, body: {} }
    })
    setIpcClient({ proxyRequest: proxyMock } as unknown as FlowIpcClient)
    const onUpdateSlot = vi.fn()
    const onReplaceTemplate = vi.fn()
    render(
      <StudioSceneControls
        slot={{ ...updatedSlot, fitMode: 'cover' }}
        slotIdx={0}
        channelId="ch_24"
        templateId="tpl_24"
        durationSec={4}
        onUpdateSlot={onUpdateSlot}
        onReplaceTemplate={onReplaceTemplate}
      />,
    )
    fireEvent.click(screen.getByTestId('scene-fit-contain-btn'))
    expect(onUpdateSlot).toHaveBeenCalledWith(0, { fitMode: 'contain' })
    fireEvent.click(screen.getByTestId('scene-fit-cover-btn'))
    expect(onUpdateSlot).toHaveBeenCalledWith(0, { fitMode: 'cover' })

    fireEvent.change(screen.getByLabelText('Sahne B-Roll Arama Sorgusu'), { target: { value: 'Garen Demacia kılıç' } })
    fireEvent.click(screen.getByTestId('scene-replace-media-btn'))
    await waitFor(() =>
      expect(proxyMock).toHaveBeenCalledWith('POST', '/api/v1/channels/ch_24/templates/tpl_24/slots/0/replace-media', {
        query: 'Garen Demacia kılıç',
      }),
    )
    expect(onReplaceTemplate).toHaveBeenCalledTimes(1)

    render(
      <StudioPreviewStage
        template={{ id: 'tpl_24', channelId: 'ch_24', title: 'LoL', filePath: '', format: '9:16', addedAt: 1, durationSec: 4, slots: [updatedSlot] }}
        duration={4}
        previewSlot={updatedSlot}
        previewIdx={0}
        activeSubtitle=""
        subStyle={DEFAULT_SUB_STYLE}
        time={0}
        videoLoadError={false}
        canvasRef={{ current: null }}
        voiceRef={{ current: null }}
        bgmRef={{ current: null }}
        isDraggingSubRef={{ current: false }}
        onTogglePlay={() => {}}
        onUpdateSubtitleDrag={() => {}}
      />,
    )
    const blurBg = screen.getByTestId('studio-contain-blur-bg')
    expect(blurBg.className).toContain('blur-xl')
    expect(blurBg.className).toContain('brightness-50')
    expect(blurBg.className).toContain('scale-110')
    expect(blurBg.className).toContain('object-cover')
  })
})
