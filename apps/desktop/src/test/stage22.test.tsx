import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { ChannelsScreen } from '../components/channels/ChannelsScreen'
import { resetEventBridge, setEventBridge, type EventHandler, type HustlerEvent } from '../lib/events'
import { resetIpcClient, setIpcClient, openExternalUrl, type FlowIpcClient } from '../lib/ipc'
import { copyTextNative } from '../lib/clipboard'
import { useFlowStore } from '../store/flowStore'

vi.mock('../lib/clipboard', () => ({ copyTextNative: vi.fn(async () => {}) }))
vi.mock('../lib/ipc', async () => {
  const actual = await vi.importActual<typeof import('../lib/ipc')>('../lib/ipc')
  return { ...actual, openExternalUrl: vi.fn(async () => {}) }
})

describe('Aşama 22: Çok Aşamalı Otonom Üretim Hattı (Ekran 1 -> Canlı AI Yönetmen)', () => {
  afterEach(() => {
    resetIpcClient()
    resetEventBridge()
    vi.clearAllMocks()
    useFlowStore.setState({ activeChannelId: null, channels: [], channelLiveStats: {}, toasts: [] })
  })

  it('Ekran 1 prompt -> POST .../produce -> canlı 5 adım ilerlemesi -> tamamlanınca kaynak rozetleri ve sahneler görünür', async () => {
    let pollStep = 0
    const proxyMock = vi.fn(async (method: string, route: string) => {
      if (method === 'GET' && route === '/api/v1/channels/ch_22/templates') {
        return { status: 200, body: { templates: [], presets: [] } }
      }
      if (method === 'POST' && route === '/api/v1/channels/ch_22/produce') {
        return {
          status: 200,
          body: {
            job_id: 'job_22_live',
            status: 'GENERATING',
            progress_pct: 5,
            template: {
              id: 'tpl_22_new', title: 'Elektrikli batarya teknolojisi', base_video_path: '', duration_sec: 30, mode: 'broll',
              slots: [{ slot_id: 'slot_1', label: '#1 Kanca', media_type: 'image', media_path: '', start_sec: 0, end_sec: 6, layout: 'fullscreen' }],
            },
          },
        }
      }
      if (method === 'GET' && route === '/api/v1/channels/ch_22/produce/job_22_live') {
        pollStep += 1
        if (pollStep === 1) {
          return {
            status: 200,
            body: {
              job: { job_id: 'job_22_live', status: 'GENERATING', progress_pct: 35, current_step: '2/5 • Web Araştırma' },
              template: null,
            },
          }
        }
        return {
          status: 200,
          body: {
            job: { job_id: 'job_22_live', status: 'COMPLETED', progress_pct: 100, current_step: '5/5 • Ses & Hizalama' },
            template: {
              id: 'tpl_22_new', title: 'Elektrikli batarya teknolojisi', base_video_path: '', duration_sec: 28, mode: 'broll',
              audio_path: 'cache_audio/tpl_22_new.wav',
              narration_script: 'Katı hal bataryalar menzili iki katına çıkarabilir.',
              slots: [
                { slot_id: 'slot_1', label: '#1 Kanca', media_type: 'image', media_path: '', start_sec: 0, end_sec: 5, layout: 'fullscreen', subtitle: 'Katı hal bataryalar geliyor' },
                { slot_id: 'slot_2', label: '#2 Kanıt', media_type: 'image', media_path: '', start_sec: 5, end_sec: 28, layout: 'fullscreen', subtitle: 'Enerji yoğunluğu yüzde altmış arttı' },
              ],
              template_dna: {
                research: {
                  summary: 'Güncel katı hal batarya araştırması tamamlandı.',
                  facts: ['Enerji yoğunluğu %60 artıyor.'],
                  sources: [{ title: 'Battery Digest', url: 'https://example.org/battery-digest' }],
                  provider: 'gemini_grounding',
                },
              },
            },
          },
        }
      }
      return { status: 200, body: {} }
    })
    setIpcClient({ proxyRequest: proxyMock } as unknown as FlowIpcClient)
    useFlowStore.setState({
      channels: [{ id: 'ch_22', name: 'Teknoloji', channel_url: 'https://youtube.com/@t22', description: '', created_at: 1, metrics: { total_scripts: 0, total_research: 0, avg_viral_score: 0 } }],
      activeChannelId: 'ch_22', activeView: 'channels',
      channelLiveStats: {
        ch_22: { channel_id: 'ch_22', channel_name: 'Teknoloji', channel_url: 'https://youtube.com/@t22', avatar_url: null, description: '', subscribers: 1000, subscribers_formatted: '1K', videos: [], shorts: [], niche_benchmarks: [], total_fetched_videos: 0, total_fetched_shorts: 0, avg_views_sample: 0, avg_views_formatted: '0', is_live: true, fetched_at: Date.now() },
      },
    })

    render(<ChannelsScreen />)
    fireEvent.click(screen.getByText('Üretim Stüdyosu'))
    await waitFor(() => expect(screen.getByTestId('studio-prompt-input')).toBeInTheDocument())
    fireEvent.change(screen.getByTestId('studio-prompt-input'), { target: { value: 'Elektrikli batarya teknolojisi nasıl değişiyor?' } })
    fireEvent.click(screen.getByTestId('studio-prompt-submit'))

    await waitFor(() => expect(screen.getByTestId('stitch-infinite-canvas')).toBeInTheDocument())
    await waitFor(() => expect(screen.getByTestId('stitch-produce-progress')).toBeInTheDocument())
    expect(screen.getByTestId('stitch-produce-progress').textContent).toContain('2. Web Araştırma')

    await waitFor(() => expect(screen.getByTestId('stitch-research-sources')).toBeInTheDocument(), { timeout: 3000 })
    expect(screen.getByTestId('stitch-research-sources').textContent).toContain('Battery Digest')
    expect(screen.getByTestId('stitch-scenes-card').textContent).toContain('SAHNE AKIŞI (2)')
    expect(screen.getByTestId('stitch-ai-chat').textContent).toContain('Ses: Hazır')

    const sourceBtn = screen.getByRole('button', { name: /Battery Digest/i })
    expect(sourceBtn).toHaveAttribute('title', 'https://example.org/battery-digest')
    fireEvent.click(sourceBtn)
    await waitFor(() => expect(copyTextNative).toHaveBeenCalledWith('https://example.org/battery-digest'))
    expect(openExternalUrl).not.toHaveBeenCalled()
    expect(useFlowStore.getState().toasts.some((t) => t.title === 'Kaynak Bağlantısı Kopyalandı')).toBe(true)
  })

  it('EventBridge { event: produce.progress } paketi geldiğinde canlı adım ve yüzdeyi günceller', async () => {
    const handlers: EventHandler[] = []
    setEventBridge({
      onEvent: async (h) => {
        handlers.push(h)
        return () => {}
      },
      onConnectionState: async () => () => {},
    })

    const proxyMock = vi.fn(async (method: string, route: string) => {
      if (method === 'GET' && route === '/api/v1/channels/ch_22/templates') {
        return { status: 200, body: { templates: [], presets: [] } }
      }
      if (method === 'POST' && route === '/api/v1/channels/ch_22/produce') {
        return {
          status: 200,
          body: {
            job_id: 'job_22_evt',
            status: 'GENERATING',
            progress_pct: 5,
            template: {
              id: 'tpl_22_evt', title: 'Canlı SSE Testi', base_video_path: '', duration_sec: 15, mode: 'broll',
              slots: [{ slot_id: 'slot_1', label: '#1 Kanca', media_type: 'image', media_path: '', start_sec: 0, end_sec: 5, layout: 'fullscreen' }],
            },
          },
        }
      }
      if (method === 'GET' && route === '/api/v1/channels/ch_22/produce/job_22_evt') {
        return {
          status: 200,
          body: {
            job: { job_id: 'job_22_evt', status: 'GENERATING', progress_pct: 15, current_step: '1/5 • Brief & Reçete' },
            template: null,
          },
        }
      }
      return { status: 200, body: {} }
    })
    setIpcClient({ proxyRequest: proxyMock } as unknown as FlowIpcClient)
    useFlowStore.setState({
      channels: [{ id: 'ch_22', name: 'Teknoloji', channel_url: 'https://youtube.com/@t22', description: '', created_at: 1, metrics: { total_scripts: 0, total_research: 0, avg_viral_score: 0 } }],
      activeChannelId: 'ch_22', activeView: 'channels',
      channelLiveStats: {
        ch_22: { channel_id: 'ch_22', channel_name: 'Teknoloji', channel_url: 'https://youtube.com/@t22', avatar_url: null, description: '', subscribers: 1000, subscribers_formatted: '1K', videos: [], shorts: [], niche_benchmarks: [], total_fetched_videos: 0, total_fetched_shorts: 0, avg_views_sample: 0, avg_views_formatted: '0', is_live: true, fetched_at: Date.now() },
      },
    })

    render(<ChannelsScreen />)
    fireEvent.click(screen.getByText('Üretim Stüdyosu'))
    await waitFor(() => expect(screen.getByTestId('studio-prompt-input')).toBeInTheDocument())
    fireEvent.change(screen.getByTestId('studio-prompt-input'), { target: { value: 'Canlı olay testi' } })
    fireEvent.click(screen.getByTestId('studio-prompt-submit'))

    await waitFor(() => expect(screen.getByTestId('stitch-produce-progress')).toBeInTheDocument())
    await waitFor(() => expect(handlers.length).toBeGreaterThan(0))

    act(() => {
      for (const h of handlers) {
        h({ event: 'produce.progress', job_id: 'job_22_evt', step: 3, progress_pct: 60, label: 'Senarist', status: 'GENERATING' } as unknown as HustlerEvent)
      }
    })

    await waitFor(() => {
      const text = screen.getByTestId('stitch-produce-progress').textContent || ''
      expect(text).toContain('%60')
      expect(text).toContain('▶ 3. Senarist')
    })
  })
})
