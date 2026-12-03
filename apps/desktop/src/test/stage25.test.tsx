import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { ChannelsScreen } from '../components/channels/ChannelsScreen'
import { StudioPreviewStage } from '../components/channels/studio/StudioPreviewStage'
import { ResultPlayer } from '../components/channels/studio/StudioResultPlayer'
import { DEFAULT_SUB_STYLE } from '../components/channels/studio/studioShared'
import { resetEventBridge, setEventBridge, type EventBridgeClient, type EventHandler } from '../lib/events'
import { resetIpcClient, setIpcClient, type FlowIpcClient } from '../lib/ipc'
import { useFlowStore } from '../store/flowStore'

describe('Aşama 25: Kanal Otomasyonu Çekmecesi & Canlı Taslak Bildirimi', () => {
  afterEach(() => {
    resetIpcClient()
    resetEventBridge()
    vi.clearAllMocks()
    useFlowStore.setState({ activeChannelId: null, channels: [], channelLiveStats: {}, toasts: [] })
  })

  it('Otomasyon rozeti, ack, Kaydet (PUT), Şimdi Çalıştır (run-now), Son Taslağı Aç ve SSE draft_ready toast çalışır', async () => {
    let bridgeCb: EventHandler | null = null
    setEventBridge({
      onEvent: vi.fn(async (cb: EventHandler) => { bridgeCb = cb; return () => { bridgeCb = null } }),
      onConnectionState: vi.fn(async () => () => {}),
    } as unknown as EventBridgeClient)

    const generatedTpl = {
      id: 'tpl_auto_25',
      title: 'Günlük AI Özeti',
      base_video_path: '',
      duration_sec: 35,
      mode: 'broll',
      slots: [{ slot_id: 's1', label: 'Kanca', media_type: 'image', media_path: '', start_sec: 0, end_sec: 5, layout: 'fullscreen' }],
    }

    const proxyMock = vi.fn(async (method: string, route: string) => {
      if (method === 'GET' && route === '/api/v1/channels/ch_25/templates') {
        return { status: 200, body: { templates: [generatedTpl], presets: [] } }
      }
      if (method === 'GET' && route === '/api/v1/channels/ch_25/automation') {
        return {
          status: 200,
          body: {
            automation: {
              channel_id: 'ch_25', enabled: true, brief_prompt: 'Eski brief', cadence: 'daily',
              run_hour: 9, run_minute: 0, interval_hours: 24, template_id: null, duration_sec: 35,
              mode: 'balanced', generate_audio: true, last_run_at: null, next_run_at: 1800000000,
              last_template_id: null, last_status: 'idle', last_error: '', unread_draft_count: 2,
            },
          },
        }
      }
      if (method === 'POST' && route === '/api/v1/channels/ch_25/automation/ack') {
        return { status: 200, body: { automation: { channel_id: 'ch_25', unread_draft_count: 0 } } }
      }
      if (method === 'PUT' && route === '/api/v1/channels/ch_25/automation') {
        return {
          status: 200,
          body: {
            automation: {
              channel_id: 'ch_25', enabled: true, brief_prompt: 'Haftalık kuantum özeti', cadence: 'weekly',
              run_hour: 9, run_minute: 0, interval_hours: 24, template_id: null, duration_sec: 35,
              mode: 'balanced', generate_audio: true, last_run_at: null, next_run_at: 1800000500,
              last_template_id: null, last_status: 'idle', last_error: '', unread_draft_count: 0,
            },
          },
        }
      }
      if (method === 'POST' && route === '/api/v1/channels/ch_25/automation/run-now') {
        return {
          status: 200,
          body: {
            status: 'completed',
            template: generatedTpl,
            automation: {
              channel_id: 'ch_25', enabled: true, brief_prompt: 'Haftalık kuantum özeti', cadence: 'weekly',
              run_hour: 9, run_minute: 0, interval_hours: 24, template_id: null, duration_sec: 35,
              mode: 'balanced', generate_audio: true, last_run_at: 1800000100, next_run_at: 1800000500,
              last_template_id: 'tpl_auto_25', last_status: 'completed', last_error: '', unread_draft_count: 1,
            },
          },
        }
      }
      return { status: 200, body: {} }
    })

    setIpcClient({ proxyRequest: proxyMock } as unknown as FlowIpcClient)
    useFlowStore.setState({
      channels: [{ id: 'ch_25', name: 'Bilim 25', channel_url: 'https://youtube.com/@b25', description: '', created_at: 1, metrics: { total_scripts: 0, total_research: 0, avg_viral_score: 0 } }],
      activeChannelId: 'ch_25',
      activeView: 'channels',
      channelLiveStats: {
        ch_25: { channel_id: 'ch_25', channel_name: 'Bilim 25', channel_url: 'https://youtube.com/@b25', avatar_url: null, description: '', subscribers: 1000, subscribers_formatted: '1K', videos: [], shorts: [], niche_benchmarks: [], total_fetched_videos: 0, total_fetched_shorts: 0, avg_views_sample: 0, avg_views_formatted: '0', is_live: true, fetched_at: Date.now() },
      },
    })

    render(<ChannelsScreen />)
    fireEvent.click(screen.getByText('Üretim Stüdyosu'))
    await waitFor(() => expect(screen.getByTestId('studio-automation-badge')).toHaveTextContent('2'))

    fireEvent.click(screen.getByTestId('studio-automation-btn'))
    await waitFor(() => expect(screen.getByTestId('studio-automation-drawer')).toBeInTheDocument())
    expect(proxyMock).toHaveBeenCalledWith('POST', '/api/v1/channels/ch_25/automation/ack', {})

    fireEvent.change(screen.getByTestId('automation-brief-input'), { target: { value: 'Haftalık kuantum özeti' } })
    fireEvent.change(screen.getByTestId('automation-cadence-select'), { target: { value: 'weekly' } })
    fireEvent.click(screen.getByTestId('automation-save-btn'))

    await waitFor(() =>
      expect(proxyMock).toHaveBeenCalledWith('PUT', '/api/v1/channels/ch_25/automation', expect.objectContaining({
        brief_prompt: 'Haftalık kuantum özeti',
        cadence: 'weekly',
      })),
    )

    fireEvent.click(screen.getByTestId('automation-run-now-btn'))
    await waitFor(() => expect(screen.getByTestId('automation-open-last-btn')).toBeInTheDocument())
    expect(proxyMock).toHaveBeenCalledWith('POST', '/api/v1/channels/ch_25/automation/run-now', {})

    // SSE automation.draft_ready olayı toast tetikler
    act(() => {
      bridgeCb?.({ type: 'automation.draft_ready', event: 'automation.draft_ready', channel_id: 'ch_25', channel_name: 'Bilim 25', template_id: 'tpl_auto_25', title: 'Günlük AI Özeti', unread_draft_count: 1 } as unknown as Parameters<EventHandler>[0])
    })
    await waitFor(() =>
      expect(useFlowStore.getState().toasts.some((t) => t.title === 'Otomatik Taslak Hazır')).toBe(true),
    )

    // Son Taslağı Aç -> Ekran 2
    fireEvent.click(screen.getByTestId('automation-open-last-btn'))
    await waitFor(() => expect(screen.getByTestId('shorts-production-studio')).toBeInTheDocument())
  })

  it('StudioPreviewStage HUD overlay konumundadır, çerçeveyi aşağı itmez ve video tam kaplama sınıflarını taşır', () => {
    const slot = {
      slot_id: 's1',
      label: '#1 Kanca',
      media_type: 'video' as const,
      media_path: 'assets/clip.mp4',
      fitMode: 'cover' as const,
      start_sec: 0,
      end_sec: 4,
      layout: 'fullscreen' as const,
    }
    const { container } = render(
      <div className="st-stitch-preview-box">
        <StudioPreviewStage
          template={{ id: 'tpl_fit', channelId: 'ch_25', title: 'Fit Test', filePath: '', format: '9:16', addedAt: 1, durationSec: 4, slots: [slot] }}
          duration={4}
          previewSlot={slot}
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
        />
      </div>,
    )
    const hud = screen.getByTestId('studio-preview-hud')
    const canvas = screen.getByTestId('studio-preview-canvas')
    expect(hud.className).toContain('absolute')
    expect(canvas.contains(hud)).toBe(false)
    expect(canvas.parentElement?.className).toContain('w-full')
    expect(canvas.parentElement?.className).toContain('h-full')
    const vid = container.querySelector('video')
    expect(vid).not.toBeNull()
    expect(vid?.className).toContain('block')
    expect(vid?.className).toContain('w-full')
    expect(vid?.className).toContain('h-full')
    expect(vid?.className).toContain('object-cover')
  })

  it('ResultPlayer YouTube Shorts Yayın Paketini yükler, 3 başlık/etiket/kapağı sıfır emojiyle gösterir ve Yenile çalışır', async () => {
    const packBody = (suffix = '') => ({
      titles: [
        `Garen Aslında Neden Yenilmez?${suffix}`,
        `Demacia Kalkanının Gizli Sırrı${suffix}`,
        `60 Saniyede Garen Gerçeği${suffix}`,
      ],
      description: 'Garen ve Demacia hikayesi.\n#shorts #leagueoflegends #garen',
      tags: ['garen', 'demacia', 'lol', 'shorts', 'hikaye', 'analiz', 'riot', 'oyun'],
      pinned_comment: 'Favori Demacia kahramanın kim?',
      cover_path: 'assets/channels/ch_25/covers/tpl_25_cover_1.jpg',
      generated_at: 1700000000000,
    })
    const proxyMock = vi.fn(async (method: string, route: string, body?: unknown) => {
      if (method === 'POST' && route === '/api/v1/channels/ch_25/templates/tpl_25/publish-pack') {
        const refresh = Boolean((body as { force_refresh?: boolean } | undefined)?.force_refresh)
        return { status: 200, body: { publish_pack: packBody(refresh ? ' v2' : ''), cached: !refresh } }
      }
      return { status: 200, body: {} }
    })
    setIpcClient({ proxyRequest: proxyMock } as unknown as FlowIpcClient)

    render(<ResultPlayer path="renders/demo.mp4" title="Garen Analizi" channelId="ch_25" templateId="tpl_25" onClose={() => {}} />)

    await waitFor(() =>
      expect(proxyMock).toHaveBeenCalledWith('POST', '/api/v1/channels/ch_25/templates/tpl_25/publish-pack', { force_refresh: false }),
    )
    const panel = await screen.findByTestId('studio-publish-pack')
    expect(screen.getByTestId('publish-pack-title-0').textContent).toContain('Garen Aslında Neden Yenilmez?')
    expect(screen.getByTestId('publish-pack-title-1')).toBeInTheDocument()
    expect(screen.getByTestId('publish-pack-title-2')).toBeInTheDocument()
    expect(screen.getByTestId('publish-pack-desc')).toHaveValue('Garen ve Demacia hikayesi.\n#shorts #leagueoflegends #garen')
    expect(screen.getByTestId('publish-pack-tags').textContent).toContain('demacia')
    expect(screen.getByTestId('publish-pack-comment').textContent).toContain('Favori Demacia kahramanın kim?')
    expect(screen.getByTestId('publish-pack-save-cover-btn')).toHaveTextContent('Kapağı Kaydet')
    expect(panel.textContent).not.toMatch(/[\u{1F300}-\u{1FAFF}]/u)

    fireEvent.click(screen.getByTestId('publish-pack-refresh-btn'))
    await waitFor(() =>
      expect(proxyMock).toHaveBeenCalledWith('POST', '/api/v1/channels/ch_25/templates/tpl_25/publish-pack', { force_refresh: true }),
    )
    await waitFor(() => expect(screen.getByTestId('publish-pack-title-0').textContent).toContain('v2'))
  })
})
