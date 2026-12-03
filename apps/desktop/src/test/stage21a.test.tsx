import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { ChannelsScreen } from '../components/channels/ChannelsScreen'
import { resetIpcClient, setIpcClient, type FlowIpcClient } from '../lib/ipc'
import { useFlowStore } from '../store/flowStore'

describe('Aşama 21A: 3 Sekmeli Kanal Çalışma Alanı ve Stitch Giriş Ekranı', () => {
  beforeEach(() => {
    setIpcClient({
      proxyRequest: vi.fn(async (method: string, route: string) => {
        if (method === 'GET' && route === '/api/v1/channels/ch_21a/templates') {
          return {
            status: 200,
            body: {
              templates: [
                {
                  id: 'tpl_21a',
                  title: 'Kayıtlı Shorts Projesi',
                  base_video_path: 'assets/ref.mp4',
                  duration_sec: 18,
                  slots: [{ slot_id: 's1', label: '#1 Kanca', media_type: 'image', media_path: '', start_sec: 0, end_sec: 4, layout: 'fullscreen' }],
                },
                {
                  id: 'tpl_21b',
                  title: 'İkinci Kurgu Taslağı',
                  base_video_path: '',
                  duration_sec: 24,
                  slots: [{ slot_id: 's2', label: '#1 Giriş', media_type: 'image', media_path: '', start_sec: 0, end_sec: 6, layout: 'fullscreen' }],
                },
              ],
              presets: [
                { id: 'pre_1', title: 'Hızlı Kanca Kalıbı', category: 'Belgesel', duration_sec: 30, description: 'Yüksek tempolu kesimler', slots: [] },
              ],
            },
          }
        }
        if (method === 'POST' && route === '/api/v1/channels/ch_21a/produce') {
          return {
            status: 200,
            body: {
              job_id: null,
              template: {
                id: 'tpl_inst_21a',
                title: 'Yapay Zeka Çipleri Neden Isınır?',
                base_video_path: '',
                duration_sec: 35,
                mode: 'broll',
                slots: [{ slot_id: 'slot_1', label: '#1 Kanca', media_type: 'image', media_path: '', start_sec: 0, end_sec: 5, layout: 'fullscreen' }],
              },
            },
          }
        }
        return { status: 200, body: {} }
      }),
      getActiveSession: vi.fn().mockResolvedValue({ status: 200, body: null }),
      saveActiveSession: vi.fn().mockResolvedValue({ status: 200, body: null }),
    } as unknown as FlowIpcClient)

    useFlowStore.setState({
      channels: [
        {
          id: 'ch_21a',
          name: 'Deney Kanalı',
          channel_url: 'https://youtube.com/@deney21a',
          description: 'Geniş düzen testi',
          created_at: 1,
          metrics: { total_scripts: 2, total_research: 3, avg_viral_score: 88 },
        },
      ],
      activeChannelId: null,
      activeView: 'channels',
      channelLiveStats: {
        ch_21a: {
          channel_id: 'ch_21a',
          channel_name: 'Deney Kanalı',
          channel_url: 'https://youtube.com/@deney21a',
          avatar_url: null,
          description: 'Geniş düzen testi',
          subscribers: 50000,
          subscribers_formatted: '50K',
          videos: [{ id: 'v1', title: 'Uzun Analiz Videosu', url: 'https://youtube.com/watch?v=1', view_count: 12000, type: 'video', duration: 180 }],
          shorts: [{ id: 's1', title: 'Hızlı Shorts', url: 'https://youtube.com/shorts/2', view_count: 25000, type: 'short', duration: 30 }],
          niche_benchmarks: [
            { video_id: 'ext_low_62', title: 'Düşük İzlenmeli Video 62', url: 'https://youtube.com/shorts/abcdefghijk', view_count: 62, like_count: 3, format: 'short', channel_name: 'Küçük Kanal', duration: 25 },
            { video_id: 'ext_insp_1', title: 'Kuantum Zaman Kancası', url: 'https://youtube.com/shorts/dQw4w9WgXcQ', view_count: 210000, like_count: 8500, format: 'short', channel_name: 'Dış Bilim', duration: 32 },
            { video_id: 'ext_insp_2', title: 'Karadelik Bükülmesi', url: 'https://youtube.com/shorts/M7lc1UVf-VE', view_count: 145000, like_count: 6100, format: 'short', channel_name: 'Evren Lab', duration: 28 },
          ],
          total_fetched_videos: 1,
          total_fetched_shorts: 1,
          avg_views_sample: 18500,
          avg_views_formatted: '18.5K',
          is_live: true,
          fetched_at: Date.now(),
        },
      },
      channelIdeas: [],
      isChannelsLoading: false,
      isLiveStatsLoading: false,
    })
  })

  afterEach(() => {
    resetIpcClient()
    useFlowStore.setState({ activeChannelId: null, channels: [], channelLiveStats: {}, channelIdeas: [] })
  })

  it('Kanal Masaları görünür, 3 sekmeli düzen çalışır ve Stitch giriş ekranından prompt ile Stüdyo açılır', async () => {
    render(<ChannelsScreen />)
    expect(screen.getByTestId('channels-canvas')).toBeInTheDocument()
    fireEvent.click(screen.getByTestId('channel-card-ch_21a'))

    await waitFor(() => expect(screen.getByTestId('workspace-analytics-panel')).toBeInTheDocument())
    expect(screen.getByTestId('channel-hero-strip')).toHaveClass('ch-hero-grid')
    expect(screen.getByText('Analitik')).toBeInTheDocument()
    expect(screen.getByText('Tablolar')).toBeInTheDocument()
    expect(screen.getByText('Üretim Stüdyosu')).toBeInTheDocument()
    expect(screen.queryByText('Prototip')).toBeNull()
    expect(screen.queryByText('Şablonlar')).toBeNull()

    fireEvent.click(screen.getByText('Tablolar'))
    expect(screen.getByTestId('workspace-tables-panel')).toHaveClass('w-full')
    expect(screen.getByTestId('channel-hero-strip')).toBeInTheDocument()
    expect(screen.getByText('Uzun Analiz Videosu')).toBeInTheDocument()
    expect(screen.queryByTestId('table-clone-tpl-btn')).toBeNull()

    fireEvent.click(screen.getByText('Üretim Stüdyosu'))
    await waitFor(() => expect(screen.getByTestId('channel-studio-hub')).toBeInTheDocument())
    expect(screen.queryByTestId('channel-hero-strip')).toBeNull()

    // Sol panel arama & Projelerim / Formatlarım sekme geçişi
    expect(screen.getByText('Kayıtlı Shorts Projesi')).toBeInTheDocument()
    expect(screen.getByText('İkinci Kurgu Taslağı')).toBeInTheDocument()
    fireEvent.change(screen.getByTestId('studio-hub-search'), { target: { value: 'İkinci' } })
    expect(screen.queryByText('Kayıtlı Shorts Projesi')).toBeNull()
    expect(screen.getByText('İkinci Kurgu Taslağı')).toBeInTheDocument()
    fireEvent.change(screen.getByTestId('studio-hub-search'), { target: { value: '' } })

    fireEvent.click(screen.getByRole('button', { name: 'Formatlarım' }))
    expect(screen.getByText('Hızlı Kanca Kalıbı')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Projelerim' }))

    // Merkez Prompt Kartı, + Referansla Başla popover ve gerçek YouTube kapaklı İlham şeridi
    expect(screen.getByTestId('studio-prompt-box')).toBeInTheDocument()
    expect(screen.queryByPlaceholderText(/YouTube Shorts URL yapıştırın/i)).toBeNull()
    fireEvent.click(screen.getByTestId('studio-start-ref-btn'))
    expect(screen.getByTestId('studio-ref-panel')).toBeInTheDocument()
    expect(screen.getByPlaceholderText(/YouTube Shorts URL yapıştırın/i)).toBeInTheDocument()
    fireEvent.change(screen.getByTestId('studio-format-select'), { target: { value: 'tpl_21a' } })
    fireEvent.change(screen.getByTestId('studio-duration-select'), { target: { value: '35' } })
    fireEvent.change(screen.getByTestId('studio-mode-select'), { target: { value: 'deep' } })

    const strip = screen.getByTestId('studio-inspiration-strip')
    expect(strip).toBeInTheDocument()
    expect(screen.queryByText(/Duraklat|Akışı Aç/)).toBeNull()
    expect(screen.getByText('Global 100K+ Viral • Önizlemek için üzerine gel')).toBeInTheDocument()
    expect(screen.queryByText(/Düşük İzlenmeli Video 62/)).toBeNull()
    const marquee = screen.getByTestId('studio-insp-marquee')
    expect(marquee).toHaveClass('ch-st-insp-track')
    const half0 = screen.getByTestId('studio-insp-half-0')
    const half1 = screen.getByTestId('studio-insp-half-1')
    expect(half0.querySelectorAll('.ch-st-insp-card').length).toBeGreaterThanOrEqual(12)
    expect(half1.querySelectorAll('.ch-st-insp-card').length).toBeGreaterThanOrEqual(12)
    const card0 = screen.getByTestId('studio-insp-card-0')
    expect(card0.textContent?.trim()).toBe('')
    const coverImg = card0.querySelector('img[alt*="Kuantum Zaman Kancası"]')
    expect(coverImg?.getAttribute('src')).toContain('i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg')

    // 220ms hover debounce ile youtube-nocookie iframe oynatımı ve mouseLeave'de sıfırlama
    fireEvent.mouseEnter(card0)
    expect(screen.queryByTestId('insp-hover-video')).toBeNull()
    const hoverFrame = await waitFor(() => screen.getByTestId('insp-hover-video'), { timeout: 1000 })
    expect(hoverFrame.getAttribute('src')).toContain('https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ')
    fireEvent.mouseLeave(card0)
    expect(screen.queryByTestId('insp-hover-video')).toBeNull()

    fireEvent.click(card0)
    const modal = screen.getByTestId('studio-insp-modal')
    expect(modal).toBeInTheDocument()
    expect(modal.textContent).toContain('Kuantum Zaman Kancası')
    fireEvent.click(screen.getByTestId('studio-insp-modal-use-prompt'))
    expect(screen.queryByTestId('studio-insp-modal')).toBeNull()
    const promptInput = screen.getByTestId('studio-prompt-input') as HTMLTextAreaElement
    expect(promptInput.value).toContain('Kuantum Zaman Kancası')

    // Özel prompt gönderilince Ekran 2 (Stitch Sonsuz Tuval) açılır ve NLE varsayılan kapalıdır
    fireEvent.change(promptInput, { target: { value: 'Yapay Zeka Çipleri Neden Isınır?' } })
    fireEvent.click(screen.getByTestId('studio-prompt-submit'))
    await waitFor(() => expect(screen.getByTestId('shorts-production-studio')).toBeInTheDocument())
    expect(screen.getByTestId('stitch-infinite-canvas')).toBeInTheDocument()
    expect(screen.getByTestId('stitch-ai-chat')).toBeInTheDocument()
    expect(screen.getByTestId('stitch-right-tools')).toBeInTheDocument()
    expect(screen.getByTestId('stitch-context-bar')).toBeInTheDocument()
    expect(screen.getByTestId('stitch-video-card').querySelector('.st-stitch-preview-box')).not.toBeNull()
    expect(screen.getByTestId('stitch-scenes-card')).toBeInTheDocument()
    expect(screen.queryByTestId('studio-timeline')).toBeNull()

    // Sahne Akışı ve AI Yönetmen hızlı öneri çipi kontrolü
    fireEvent.click(screen.getAllByText('#1 Kanca')[0])
    fireEvent.click(screen.getByTestId('stitch-quick-chip-0'))
    expect((screen.getByPlaceholderText('Seçili videoda ne değiştirelim?') as HTMLTextAreaElement).value).toBe('Kancayı güçlendir')

    // Tuval kartına tıklayınca sol chat chip bağlanır; Özelleştir (NLE) alt çekmeceyi açar/kapatır
    fireEvent.click(screen.getByTestId('stitch-video-card'))
    expect(screen.getByTestId('stitch-selected-chip')).toHaveTextContent('Yapay Zeka Çipleri Neden Isınır?')
    fireEvent.click(screen.getByTestId('stitch-toggle-nle-btn'))
    expect(screen.getByTestId('studio-timeline')).toBeInTheDocument()
    fireEvent.click(screen.getByTestId('stitch-toggle-nle-btn'))
    expect(screen.queryByTestId('studio-timeline')).toBeNull()

    // Sağ araç çubuğundan Senaryo panelini açınca prompt konu olarak görünür
    fireEvent.click(screen.getByTestId('stitch-tool-script'))
    expect((screen.getByPlaceholderText('Konu veya fikre tıklayın...') as HTMLInputElement).value).toBe('Yapay Zeka Çipleri Neden Isınır?')

    fireEvent.click(screen.getByRole('button', { name: /Stüdyoya Dön/i }))
    await waitFor(() => expect(screen.getByTestId('channel-studio-hub')).toBeInTheDocument())
    fireEvent.click(screen.getByTestId('open-free-studio-btn'))
    await waitFor(() => expect(screen.getByTestId('stitch-infinite-canvas')).toBeInTheDocument())
  })
})
