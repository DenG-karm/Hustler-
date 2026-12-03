import { afterEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { ChannelsScreen } from '../components/channels/ChannelsScreen'
import { resetIpcClient, setIpcClient, type FlowIpcClient } from '../lib/ipc'
import { useFlowStore } from '../store/flowStore'

describe('Aşama 23: Evrensel Görsel Kaynak Katmanı & Ekran 2 Görselleri Doldur', () => {
  afterEach(() => {
    resetIpcClient()
    vi.clearAllMocks()
    useFlowStore.setState({ activeChannelId: null, channels: [], channelLiveStats: {}, toasts: [] })
  })

  it('Ekran 2 Sahne Akışında Havuz/Veri Kartı/Pexels rozetleri görünür ve Görselleri Doldur POST .../auto-fill-media çağırır', async () => {
    const proxyMock = vi.fn(async (method: string, route: string, _body?: unknown) => {
      if (method === 'GET' && route === '/api/v1/channels/ch_23/templates') {
        return { status: 200, body: { templates: [], presets: [] } }
      }
      if (method === 'POST' && route === '/api/v1/channels/ch_23/produce') {
        return {
          status: 200,
          body: {
            job_id: 'job_23',
            status: 'COMPLETED',
            progress_pct: 100,
            template: {
              id: 'tpl_23',
              title: 'Katı hal batarya verimi',
              base_video_path: '',
              duration_sec: 15,
              mode: 'broll',
              slots: [
                { slot_id: 's1', label: 'Kanca', media_type: 'video', media_path: 'assets/pool1.mp4', start_sec: 0, end_sec: 4, layout: 'fullscreen', visual_source: 'pool' },
                { slot_id: 's2', label: 'Kanıt', media_type: 'image', media_path: 'assets/card2.png', start_sec: 4, end_sec: 9, layout: 'fullscreen', visual_source: 'data_card' },
                { slot_id: 's3', label: 'Kırılma', media_type: 'video', media_path: 'cache_media/pexels/p3.mp4', start_sec: 9, end_sec: 13, layout: 'fullscreen', visual_source: 'pexels' },
                { slot_id: 's4', label: 'Döngü', media_type: 'image', media_path: '', start_sec: 13, end_sec: 15, layout: 'fullscreen' },
              ],
              template_dna: { visual_summary: { pool: 1, data_card: 1, pexels: 1, ai_image: 0 } },
            },
          },
        }
      }
      if (method === 'GET' && route === '/api/v1/channels/ch_23/produce/job_23') {
        return { status: 200, body: { job: { job_id: 'job_23', status: 'COMPLETED', progress_pct: 100 }, template: null } }
      }
      if (method === 'POST' && route === '/api/v1/channels/ch_23/templates/tpl_23/auto-fill-media') {
        return {
          status: 200,
          body: {
            visual_summary: { pool: 1, data_card: 1, pexels: 1, ai_image: 1 },
            template: {
              id: 'tpl_23',
              title: 'Katı hal batarya verimi',
              base_video_path: '',
              duration_sec: 15,
              mode: 'broll',
              slots: [
                { slot_id: 's1', label: 'Kanca', media_type: 'video', media_path: 'assets/pool1.mp4', start_sec: 0, end_sec: 4, layout: 'fullscreen', visual_source: 'pool' },
                { slot_id: 's2', label: 'Kanıt', media_type: 'image', media_path: 'assets/card2.png', start_sec: 4, end_sec: 9, layout: 'fullscreen', visual_source: 'data_card' },
                { slot_id: 's3', label: 'Kırılma', media_type: 'video', media_path: 'cache_media/pexels/p3.mp4', start_sec: 9, end_sec: 13, layout: 'fullscreen', visual_source: 'pexels' },
                { slot_id: 's4', label: 'Döngü', media_type: 'image', media_path: 'assets/ai4.png', start_sec: 13, end_sec: 15, layout: 'fullscreen', visual_source: 'ai_image' },
              ],
              template_dna: { visual_summary: { pool: 1, data_card: 1, pexels: 1, ai_image: 1 } },
            },
          },
        }
      }
      return { status: 200, body: {} }
    })
    setIpcClient({ proxyRequest: proxyMock } as unknown as FlowIpcClient)
    useFlowStore.setState({
      channels: [{ id: 'ch_23', name: 'Bilim', channel_url: 'https://youtube.com/@b23', description: '', created_at: 1, metrics: { total_scripts: 0, total_research: 0, avg_viral_score: 0 } }],
      activeChannelId: 'ch_23', activeView: 'channels',
      channelLiveStats: {
        ch_23: { channel_id: 'ch_23', channel_name: 'Bilim', channel_url: 'https://youtube.com/@b23', avatar_url: null, description: '', subscribers: 1000, subscribers_formatted: '1K', videos: [], shorts: [], niche_benchmarks: [], total_fetched_videos: 0, total_fetched_shorts: 0, avg_views_sample: 0, avg_views_formatted: '0', is_live: true, fetched_at: Date.now() },
      },
    })

    render(<ChannelsScreen />)
    fireEvent.click(screen.getByText('Üretim Stüdyosu'))
    await waitFor(() => expect(screen.getByTestId('studio-prompt-input')).toBeInTheDocument())
    fireEvent.change(screen.getByTestId('studio-prompt-input'), { target: { value: 'Katı hal batarya verimi' } })
    fireEvent.click(screen.getByTestId('studio-prompt-submit'))

    await waitFor(() => expect(screen.getByTestId('stitch-scenes-card')).toBeInTheDocument())
    const cardText = screen.getByTestId('stitch-scenes-card').textContent || ''
    expect(cardText).toContain('Havuz')
    expect(cardText).toContain('Veri Kartı')
    expect(cardText).toContain('Pexels')
    expect(screen.getByTestId('stitch-visual-summary').textContent).toContain('1 Havuz')

    fireEvent.click(screen.getByTestId('stitch-auto-fill-media-btn'))
    await waitFor(() =>
      expect(proxyMock).toHaveBeenCalledWith('POST', '/api/v1/channels/ch_23/templates/tpl_23/auto-fill-media', {
        mode: 'balanced',
        allow_ai_images: true,
      })
    )
    await waitFor(() => expect(screen.getByTestId('stitch-visual-summary').textContent).toContain('1 AI'))
  })

  it('+ Boş Proje (free_...) üzerinde Görselleri Doldur önce POST /templates sonra POST .../auto-fill-media çağırır ve hatada toast gösterir', async () => {
    let failAutoFill = false
    const proxyMock = vi.fn(async (method: string, route: string, _body?: unknown) => {
      if (method === 'GET' && route === '/api/v1/channels/ch_23/templates') {
        return { status: 200, body: { templates: [], presets: [] } }
      }
      if (method === 'POST' && route === '/api/v1/channels/ch_23/templates') {
        return {
          status: 201,
          body: {
            template: {
              id: 'tpl_saved_free_23',
              title: 'Bilim Yeni Kurgu',
              base_video_path: '',
              duration_sec: 30,
              mode: 'broll',
              slots: [
                { slot_id: 's1', label: 'Kanca', media_type: 'image', media_path: '', start_sec: 0, end_sec: 5, layout: 'fullscreen' },
              ],
            },
          },
        }
      }
      if (method === 'POST' && route === '/api/v1/channels/ch_23/templates/tpl_saved_free_23/auto-fill-media') {
        if (failAutoFill) return { status: 500, body: { detail: 'Sunucu hatası' } }
        return {
          status: 200,
          body: {
            visual_summary: { pool: 0, data_card: 1, pexels: 0, ai_image: 0 },
            template: {
              id: 'tpl_saved_free_23',
              title: 'Bilim Yeni Kurgu',
              base_video_path: '',
              duration_sec: 30,
              mode: 'broll',
              slots: [
                { slot_id: 's1', label: 'Kanca', media_type: 'image', media_path: 'assets/card.png', start_sec: 0, end_sec: 5, layout: 'fullscreen', visual_source: 'data_card' },
              ],
              template_dna: { visual_summary: { pool: 0, data_card: 1, pexels: 0, ai_image: 0 } },
            },
          },
        }
      }
      return { status: 200, body: {} }
    })
    setIpcClient({ proxyRequest: proxyMock } as unknown as FlowIpcClient)
    useFlowStore.setState({
      channels: [{ id: 'ch_23', name: 'Bilim', channel_url: 'https://youtube.com/@b23', description: '', created_at: 1, metrics: { total_scripts: 0, total_research: 0, avg_viral_score: 0 } }],
      activeChannelId: 'ch_23', activeView: 'channels',
      channelLiveStats: {
        ch_23: { channel_id: 'ch_23', channel_name: 'Bilim', channel_url: 'https://youtube.com/@b23', avatar_url: null, description: '', subscribers: 1000, subscribers_formatted: '1K', videos: [], shorts: [], niche_benchmarks: [], total_fetched_videos: 0, total_fetched_shorts: 0, avg_views_sample: 0, avg_views_formatted: '0', is_live: true, fetched_at: Date.now() },
      },
    })

    render(<ChannelsScreen />)
    fireEvent.click(screen.getByText('Üretim Stüdyosu'))
    await waitFor(() => expect(screen.getByTestId('open-free-studio-btn')).toBeInTheDocument())
    fireEvent.click(screen.getByTestId('open-free-studio-btn'))
    await waitFor(() => expect(screen.getByTestId('stitch-auto-fill-media-btn')).toBeInTheDocument())

    fireEvent.click(screen.getByTestId('stitch-auto-fill-media-btn'))
    await waitFor(() => expect(screen.getByTestId('stitch-visual-summary').textContent).toContain('1 Veri'))

    const calls = proxyMock.mock.calls
    const createIdx = calls.findIndex((c) => c[0] === 'POST' && c[1] === '/api/v1/channels/ch_23/templates')
    const fillIdx = calls.findIndex((c) => c[0] === 'POST' && c[1] === '/api/v1/channels/ch_23/templates/tpl_saved_free_23/auto-fill-media')
    expect(createIdx).toBeGreaterThan(-1)
    expect(fillIdx).toBeGreaterThan(createIdx)
    expect(calls[createIdx][2]).toEqual({
      title: 'Bilim Yeni Kurgu',
      duration_sec: 30,
      slots: expect.any(Array),
      narration_script: '',
      mode: 'broll',
    })

    failAutoFill = true
    fireEvent.click(screen.getByTestId('stitch-auto-fill-media-btn'))
    await waitFor(() =>
      expect(useFlowStore.getState().toasts.some((t) => t.title === 'Görseller Doldurulamadı')).toBe(true),
    )
  })
})
