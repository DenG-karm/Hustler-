import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'

vi.mock('@tauri-apps/api/core', () => ({ invoke: vi.fn(), convertFileSrc: vi.fn((p: string) => p) }))

import { invoke } from '@tauri-apps/api/core'
import { ShortsProductionStudio } from '../components/channels/ShortsProductionStudio'
import { ChannelsScreen, type ChannelShortsTemplate } from '../components/channels/ChannelsScreen'
import { TimeFilterBar, VideoPerformanceTable, ProtoCard } from '../components/channels/ChannelWorkspaceCards'
import { ChannelMediaPoolCard } from '../components/channels/ChannelMediaPoolCard'
import { ChannelPrototypesTab } from '../components/channels/ChannelPrototypesTab'
import { ChannelProfileSidebar, ChannelAnalyticsTab } from '../components/channels/ChannelProfileSidebar'
import { computeDurationBrackets } from '../components/channels/charts/ChannelPerformanceCharts'
import { DraggableChannelCard } from '../components/channels/DraggableChannelCard'
import { StatusBar } from '../components/ui/StatusBar/StatusBar'
import { HustlerAiWidget } from '../components/assistant/HustlerAiWidget'
import { resetEventBridge, setEventBridge, type JobProgressEvent } from '../lib/events'
import { resetIpcClient, setIpcClient, openExternalUrl, type FlowIpcClient, type ProxyResponse } from '../lib/ipc'
import { useFlowStore } from '../store/flowStore'
import { clearMockListeners, emitMockEvent, mockEventBridge } from './mockEvents'

const baseTemplate: ChannelShortsTemplate = {
  id: 'tpl_1',
  channelId: 'ch_1',
  title: 'Deneme Şablonu',
  filePath: '',
  format: '9:16',
  addedAt: 1,
}

const noop = () => undefined

const renderStudio = (template: ChannelShortsTemplate) =>
  render(
    <ShortsProductionStudio
      template={template}
      voices={[{ voice_id: 'v1', name: 'Rachel' }]}
      topic=""
      isAnalyzing={false}
      isRendering={false}
      onTopicChange={noop}
      onBack={noop}
      onUpdate={noop}
      onPickSlotMedia={noop}
      onClearSlotMedia={noop}
      onAnalyze={noop}
      onRender={noop}
    />,
  )

describe('Sonuç oynatıcı', () => {
  it('render çıktısı yoksa "Sonucu Oynat" düğmesi görünmez', () => {
    renderStudio(baseTemplate)
    expect(screen.queryByText('Sonucu Oynat')).toBeNull()
  })

  it('düğme oynatıcıyı açar, indirme bağlantısı mp4 adı taşır, Escape kapatır', () => {
    renderStudio({ ...baseTemplate, renderedOutputPath: 'renders/tpl_1_reels.mp4' })
    fireEvent.click(screen.getByText('Sonucu Oynat'))
    const dialog = screen.getByTestId('result-player')
    expect(dialog.querySelector('video')?.getAttribute('src')).toContain('tpl_1_reels.mp4')
    expect(screen.getByText('MP4 İndir').getAttribute('download')).toBe('Deneme Şablonu.mp4')
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(screen.queryByTestId('result-player')).toBeNull()
  })

  it('yeni render tamamlanınca (renderedAt değişince) oynatıcı kendiliğinden açılır', () => {
    const tpl = { ...baseTemplate, renderedOutputPath: 'renders/tpl_1_reels.mp4' }
    const { rerender } = renderStudio(tpl)
    expect(screen.queryByTestId('result-player')).toBeNull()
    rerender(
      <ShortsProductionStudio
        template={{ ...tpl, renderedAt: 123 }}
        voices={[]}
        topic=""
        isAnalyzing={false}
        isRendering={false}
        onTopicChange={noop}
        onBack={noop}
        onUpdate={noop}
        onPickSlotMedia={noop}
        onClearSlotMedia={noop}
        onAnalyze={noop}
        onRender={noop}
      />,
    )
    expect(screen.getByTestId('result-player')).not.toBeNull()
  })

  it('kalite seçici 540p Taslak / 1080p HD değişimini tetikler', () => {
    const onProfileChange = vi.fn<(profile: 'DRAFT' | 'FINAL') => void>()
    render(
      <ShortsProductionStudio
        template={baseTemplate}
        voices={[{ voice_id: 'v1', name: 'Rachel' }]}
        topic=""
        isAnalyzing={false}
        isRendering={false}
        onTopicChange={noop}
        onBack={noop}
        onUpdate={noop}
        onPickSlotMedia={noop}
        onClearSlotMedia={noop}
        onAnalyze={noop}
        onRender={noop}
        renderProfile="FINAL"
        onRenderProfileChange={onProfileChange}
      />,
    )
    const profileSelector = screen.getByTestId('studio-render-profile')
    expect(profileSelector).not.toBeNull()
    fireEvent.click(screen.getByText('540p Taslak'))
    expect(onProfileChange).toHaveBeenCalledWith('DRAFT')
    fireEvent.click(screen.getByText('1080p HD'))
    expect(onProfileChange).toHaveBeenCalledWith('FINAL')
  })

  it('canlı render ilerlemesi %64 gösterir ve İptal butonu onCancelRender tetikler', () => {
    const cancelSpy = vi.fn<() => void>()
    render(
      <ShortsProductionStudio
        template={baseTemplate}
        voices={[{ voice_id: 'v1', name: 'Rachel' }]}
        topic=""
        isAnalyzing={false}
        isRendering={true}
        onTopicChange={noop}
        onBack={noop}
        onUpdate={noop}
        onPickSlotMedia={noop}
        onClearSlotMedia={noop}
        onAnalyze={noop}
        onRender={noop}
        renderProfile="FINAL"
        onRenderProfileChange={noop}
        renderProgress={64}
        renderStep="Kareler işleniyor: %64"
        onCancelRender={cancelSpy}
      />,
    )
    expect(screen.getByText('540p Taslak')).toBeDisabled()
    expect(screen.getByText('1080p HD')).toBeDisabled()
    const progressEl = screen.getByTestId('studio-render-progress')
    expect(progressEl.textContent).toContain('%64')
    const cancelBtn = screen.getByTestId('studio-cancel-render')
    fireEvent.click(cancelBtn)
    expect(cancelSpy).toHaveBeenCalledTimes(1)
  })
})

describe('ChannelsScreen /render-job ve SSE entegrasyonu', () => {
  let proxyRequestMock: ReturnType<typeof vi.fn<FlowIpcClient['proxyRequest']>>

  beforeEach(() => {
    clearMockListeners()
    useFlowStore.getState().resetFlow()
    resetIpcClient()
    setEventBridge(mockEventBridge)

    proxyRequestMock = vi.fn<FlowIpcClient['proxyRequest']>(async (method, route): Promise<ProxyResponse<unknown>> => {
      if (method === 'GET' && route === '/api/v1/channels/ch_1/templates') {
        return {
          status: 200,
          body: {
            templates: [{ id: 'tpl_1', title: 'Test Şablonu', base_video_path: '', duration_sec: 15 }],
          },
        }
      }
      if (method === 'POST' && route === '/api/v1/channels/ch_1/templates/tpl_1/render-job') {
        return {
          status: 202,
          body: { job_id: 'job_99', status: 'RENDERING', progress: 5 },
        }
      }
      if (method === 'POST' && route === '/api/v1/jobs/job_99/cancel') {
        return {
          status: 200,
          body: { job_id: 'job_99', status: 'CANCELLED' },
        }
      }
      return { status: 200, body: {} }
    })

    const mockClient: FlowIpcClient = {
      runDiscovery: vi.fn().mockResolvedValue({ status: 200, body: { results: [] } }),
      generateScript: vi.fn().mockResolvedValue({ status: 200, body: {} }),
      saveScript: vi.fn().mockResolvedValue({ status: 200, body: { status: 'SAVED' } }),
      generateAudio: vi.fn().mockResolvedValue({ status: 200, body: {} }),
      prepareAssets: vi.fn().mockResolvedValue({ status: 200, body: {} }),
      generatePreview: vi.fn().mockResolvedValue({ status: 200, body: {} }),
      triggerRender: vi.fn().mockResolvedValue({ status: 200, body: {} }),
      getJobStatus: vi.fn().mockResolvedValue({ status: 200, body: {} }),
      cancelJob: vi.fn().mockResolvedValue({ status: 200, body: {} }),
      getActiveSession: vi.fn().mockResolvedValue({ status: 200, body: { session: null } }),
      saveActiveSession: vi.fn().mockResolvedValue({ status: 200, body: { status: 'SAVED' } }),
      proxyRequest: proxyRequestMock,
    }

    setIpcClient(mockClient)
    useFlowStore.setState({
      channels: [
        {
          id: 'ch_1',
          name: 'Test Kanalı',
          channel_url: 'https://youtube.com/@test',
          description: 'Açıklama',
          created_at: 1,
          metrics: { total_scripts: 0, total_research: 0, avg_viral_score: 0 },
        },
      ],
      activeChannelId: 'ch_1',
      activeView: 'channels',
    })
  })

  afterEach(() => {
    resetEventBridge()
    resetIpcClient()
    clearMockListeners()
  })

  const openStudioAndStartRender = async () => {
    render(<ChannelsScreen />)
    fireEvent.click(screen.getByText('Şablonlar'))
    await waitFor(() => expect(screen.getByText('Test Şablonu')).toBeInTheDocument())
    fireEvent.click(screen.getByText('Test Şablonu'))
    await waitFor(() => expect(screen.getByText('Dışa Aktar')).toBeInTheDocument())
    fireEvent.click(screen.getByText('Dışa Aktar'))
    await waitFor(() =>
      expect(proxyRequestMock).toHaveBeenCalledWith(
        'POST',
        '/api/v1/channels/ch_1/templates/tpl_1/render-job',
        expect.objectContaining({ profile: 'FINAL' }),
      ),
    )
    await waitFor(() => expect(screen.getByTestId('studio-render-progress')).toBeInTheDocument())
  }

  it('render-job başlatır, SSE job_progress (%55) gösterir ve İptal isteği gönderir', async () => {
    await openStudioAndStartRender()

    act(() => {
      emitMockEvent({
        type: 'job_progress',
        job_id: 'job_99',
        progress: 55,
        step: 'Kareler işleniyor: %55',
      })
    })
    expect(screen.getByTestId('studio-render-progress').textContent).toContain('%55')

    fireEvent.click(screen.getByTestId('studio-cancel-render'))
    await waitFor(() =>
      expect(proxyRequestMock).toHaveBeenCalledWith('POST', '/api/v1/jobs/job_99/cancel'),
    )
  })

  it('SSE job_completed olayında sonuç oynatıcısını (result-player) açar', async () => {
    await openStudioAndStartRender()

    act(() => {
      emitMockEvent({
        type: 'job_completed',
        job_id: 'job_99',
        output_path: 'renders/tpl_1_reels.mp4',
      })
    })

    await waitFor(() => expect(screen.getByTestId('result-player')).toBeInTheDocument())
  })

  it('erken template_id SSE yakalar, HTTP 202 öncesi İptal gönderir ve geç 202 yanıtında asılı kalmaz', async () => {
    let resolveRenderPost: ((res: ProxyResponse<unknown>) => void) | undefined
    proxyRequestMock.mockImplementation(async (method, route): Promise<ProxyResponse<unknown>> => {
      if (method === 'GET' && route === '/api/v1/channels/ch_1/templates') {
        return {
          status: 200,
          body: {
            templates: [{ id: 'tpl_1', title: 'Test Şablonu', base_video_path: '', duration_sec: 15 }],
          },
        }
      }
      if (method === 'POST' && route === '/api/v1/channels/ch_1/templates/tpl_1/render-job') {
        return new Promise<ProxyResponse<unknown>>((resolve) => {
          resolveRenderPost = resolve
        })
      }
      if (method === 'POST' && route === '/api/v1/jobs/job_early/cancel') {
        return {
          status: 200,
          body: { job_id: 'job_early', status: 'CANCELLED' },
        }
      }
      return { status: 200, body: {} }
    })

    render(<ChannelsScreen />)
    fireEvent.click(screen.getByText('Şablonlar'))
    await waitFor(() => expect(screen.getByText('Test Şablonu')).toBeInTheDocument())
    fireEvent.click(screen.getByText('Test Şablonu'))
    await waitFor(() => expect(screen.getByText('Dışa Aktar')).toBeInTheDocument())
    fireEvent.click(screen.getByText('Dışa Aktar'))
    await waitFor(() => expect(resolveRenderPost).toBeDefined())

    act(() => {
      emitMockEvent({
        type: 'job_progress',
        job_id: 'job_early',
        template_id: 'tpl_1',
        progress: 42,
        step: 'Erken kare: %42',
      } as JobProgressEvent & { template_id: string })
    })
    expect(screen.getByTestId('studio-render-progress').textContent).toContain('%42')

    fireEvent.click(screen.getByTestId('studio-cancel-render'))
    await waitFor(() =>
      expect(proxyRequestMock).toHaveBeenCalledWith('POST', '/api/v1/jobs/job_early/cancel'),
    )

    await act(async () => {
      resolveRenderPost?.({
        status: 202,
        body: { job_id: 'job_early', status: 'RENDERING', progress: 5 },
      })
    })
    expect(screen.queryByTestId('studio-render-progress')).toBeNull()
  })

  it('540p Taslak (DRAFT) profili gönderir ve job_failed / job_cancelled SSE dallarını temizler', async () => {
    render(<ChannelsScreen />)
    fireEvent.click(screen.getByText('Şablonlar'))
    await waitFor(() => expect(screen.getByText('Test Şablonu')).toBeInTheDocument())
    fireEvent.click(screen.getByText('Test Şablonu'))
    await waitFor(() => expect(screen.getByText('540p Taslak')).toBeInTheDocument())

    fireEvent.click(screen.getByText('540p Taslak'))
    fireEvent.click(screen.getByText('Dışa Aktar'))
    await waitFor(() =>
      expect(proxyRequestMock).toHaveBeenCalledWith(
        'POST',
        '/api/v1/channels/ch_1/templates/tpl_1/render-job',
        expect.objectContaining({ profile: 'DRAFT' }),
      ),
    )
    await waitFor(() => expect(screen.getByTestId('studio-render-progress')).toBeInTheDocument())

    act(() => {
      emitMockEvent({
        type: 'job_failed',
        job_id: 'job_99',
        error: 'FFmpeg çöktü',
      })
    })
    await waitFor(() => expect(screen.queryByTestId('studio-render-progress')).toBeNull())
    expect(useFlowStore.getState().toasts.some((t) => t.code === 'ERR_RENDER')).toBe(true)

    await waitFor(() => expect(screen.getByText('Dışa Aktar')).toBeEnabled())
    fireEvent.click(screen.getByText('Dışa Aktar'))
    await waitFor(() => expect(screen.getByTestId('studio-render-progress')).toBeInTheDocument())

    act(() => {
      emitMockEvent({
        type: 'job_cancelled',
        job_id: 'job_99',
      })
    })
    await waitFor(() => expect(screen.queryByTestId('studio-render-progress')).toBeNull())
    expect(useFlowStore.getState().toasts.some((t) => t.code === 'JOB_CANCELLED')).toBe(true)
  })

  it('Masayı Hizala (reset-desk-positions-btn) kart pozisyonlarını sıfırlar ve DraggableChannelCard sınır içinde kalır', () => {
    useFlowStore.setState({ activeChannelId: null })
    render(<ChannelsScreen />)
    expect(screen.getByTestId('channels-canvas')).toBeInTheDocument()

    const card = screen.getByTestId('channel-card-ch_1')
    expect(card.style.transform).toBe('translate3d(56px, 72px, 0)')

    fireEvent.mouseDown(card, { clientX: 60, clientY: 80 })
    fireEvent.mouseMove(window, { clientX: 5000, clientY: 5000 })
    fireEvent.mouseUp(window)

    expect(card.style.transform).toBe('translate3d(2200px, 1200px, 0)')

    fireEvent.click(screen.getByTestId('reset-desk-positions-btn'))
    expect(card.style.transform).toBe('translate3d(56px, 72px, 0)')
  })
})

describe('Tek Stüdyo Sahne Senkronizasyonu ve WYSIWYG Tuval (Görev 5.3 - 5.4)', () => {
  const syncedTemplate: ChannelShortsTemplate = {
    id: 'tpl_sync',
    channelId: 'ch_1',
    title: 'Senkron Şablon',
    filePath: '',
    format: '9:16',
    addedAt: 1,
    durationSec: 12,
    narrationScript: 'İlk sahne metni. İkinci sahne metni.',
    slots: [
      { slot_id: 's1', label: 'Kanca', media_type: 'image', media_path: '', start_sec: 0, end_sec: 4, layout: 'fullscreen' },
      { slot_id: 's2', label: 'Çözüm', media_type: 'image', media_path: 'b.png', start_sec: 4, end_sec: 12, layout: 'split_vertical' },
    ],
  }

  it('Timeline veya sol panelden sahne seçildiğinde sol denetçi ve 9:16 önizleme aynı sahneye kilitlenir', () => {
    render(
      <ShortsProductionStudio
        template={syncedTemplate}
        voices={[{ voice_id: 'v1', name: 'Rachel' }]}
        topic="Test"
        isAnalyzing={false}
        isRendering={false}
        onTopicChange={noop}
        onBack={noop}
        onUpdate={noop}
        onPickSlotMedia={noop}
        onClearSlotMedia={noop}
        onAnalyze={noop}
        onRender={noop}
      />,
    )

    fireEvent.click(screen.getByText('2. Sahne & FX'))
    fireEvent.click(screen.getByTestId('timeline-slot-1'))

    expect(screen.getByTestId('studio-preview-hud').textContent).toContain('Sahne #2: Çözüm')
    expect(screen.getByRole('heading', { name: 'Çözüm' })).toBeInTheDocument()
    expect(screen.getByTestId('timeline-transport-bar').textContent).toContain('0:04 / 0:12')
  })

  it('9:16 tuval içinde HUD rozeti olmaz ve altyazı sürüklemesi subtitleStyle.yPct değerini canlı günceller', () => {
    const onUpdate = vi.fn<(patch: Partial<ChannelShortsTemplate>) => void>()
    render(
      <ShortsProductionStudio
        template={syncedTemplate}
        voices={[{ voice_id: 'v1', name: 'Rachel' }]}
        topic="Test"
        isAnalyzing={false}
        isRendering={false}
        onTopicChange={noop}
        onBack={noop}
        onUpdate={onUpdate}
        onPickSlotMedia={noop}
        onClearSlotMedia={noop}
        onAnalyze={noop}
        onRender={noop}
      />,
    )

    const canvas = screen.getByTestId('studio-preview-canvas')
    expect(canvas.textContent).not.toContain('Geçiş:')

    Object.defineProperty(canvas, 'getBoundingClientRect', {
      value: () => ({ top: 100, left: 0, width: 270, height: 400, right: 270, bottom: 500 }),
    })
    const sub = screen.getByTestId('studio-subtitle-overlay')
    fireEvent.pointerDown(sub, { clientY: 200, pointerId: 1 })
    fireEvent.pointerMove(sub, { clientY: 260, pointerId: 1 })
    fireEvent.pointerUp(sub, { clientY: 260, pointerId: 1 })

    expect(onUpdate).toHaveBeenCalledWith({
      subtitleStyle: expect.objectContaining({ yPct: 40 }),
    })
  })

  it('ResultPlayer Bilgisayara Farklı Kaydet butonu save_output_file IPC çağırır', async () => {
    const invokeMock = invoke as unknown as ReturnType<typeof vi.fn>
    invokeMock.mockResolvedValueOnce('C:\\Users\\Deniz\\Videos\\Senkron.mp4')
    renderStudio({ ...syncedTemplate, renderedOutputPath: 'renders/tpl_sync_reels.mp4' })
    fireEvent.click(screen.getByText('Sonucu Oynat'))
    fireEvent.click(screen.getByTestId('save-output-file-btn'))
    await waitFor(() => {
      expect(invokeMock).toHaveBeenCalledWith('save_output_file', {
        sourcePath: 'renders/tpl_sync_reels.mp4',
        suggestedName: 'Senkron Şablon.mp4',
      })
    })
  })

  it('Stüdyo ayarları (audio_mix, mode, subtitle_style, auto_ducking) PATCH ile SQLite API üzerinden kaydedilir', async () => {
    const setStorageSpy = vi.spyOn(Storage.prototype, 'setItem')
    const patchCalls: { method: string; route: string; body: unknown }[] = []
    const client = {
      runDiscovery: vi.fn(),
      generateScript: vi.fn(),
      saveScript: vi.fn(),
      generateAudio: vi.fn(),
      prepareAssets: vi.fn(),
      generatePreview: vi.fn(),
      triggerRender: vi.fn(),
      getJobStatus: vi.fn(),
      cancelJob: vi.fn(),
      getActiveSession: vi.fn(),
      saveActiveSession: vi.fn(),
      proxyRequest: vi.fn(async (method: string, route: string, body?: unknown) => {
        if (method === 'GET' && route === '/api/v1/channels/ch_1/templates') {
          return {
            status: 200,
            body: {
              templates: [
                {
                  id: 'tpl_1',
                  title: 'Test Şablonu',
                  base_video_path: 'assets/video/base.mp4',
                  duration_sec: 15,
                  mode: 'blueprint',
                  audio_mix: { template: 80, voice: 100, speed: 1 },
                  subtitle_style: { font: 'impact', size: 'lg', color: '#FFE600', yPct: 80, bgMode: 'box' },
                  has_original_audio: true,
                  auto_ducking: true,
                },
              ],
            },
          }
        }
        patchCalls.push({ method, route, body })
        return { status: 200, body: { template: { id: 'tpl_1', ...(body as object) } } }
      }),
    }
    setIpcClient(client as unknown as FlowIpcClient)
    useFlowStore.setState({
      channels: [
        {
          id: 'ch_1',
          name: 'Test Kanal',
          channel_url: 'https://youtube.com/@test',
          description: '',
          created_at: 1,
          metrics: { total_scripts: 0, total_research: 0, avg_viral_score: 0 },
        },
      ],
      activeChannelId: 'ch_1',
      activeView: 'channels',
    })

    render(<ChannelsScreen />)
    fireEvent.click(screen.getByText('Şablonlar'))
    await waitFor(() => expect(screen.getByText('Test Şablonu')).toBeInTheDocument())
    fireEvent.click(screen.getByText('Test Şablonu'))

    await waitFor(() => expect(screen.getByText('3. Altyazı & Ses')).toBeInTheDocument())
    fireEvent.click(screen.getByText('3. Altyazı & Ses'))
    fireEvent.click(screen.getByText('Sinematik Belgesel'))
    fireEvent.click(screen.getByText('Auto-Ducking (Akıllı Müzik Kısma)'))
    fireEvent.click(screen.getByText('Kanallara Dön'))

    await waitFor(() => {
      const patch = patchCalls.find(
        (c) => c.method === 'PATCH' && c.route === '/api/v1/channels/ch_1/templates/tpl_1',
      )
      expect(patch).toBeDefined()
      expect(patch?.body).toMatchObject({
        mode: 'blueprint',
        auto_ducking: false,
        subtitle_style: expect.objectContaining({ font: 'serif' }),
        audio_mix: expect.objectContaining({ template: 80, voice: 100, speed: 1 }),
      })
    })
    expect(setStorageSpy).not.toHaveBeenCalled()
    setStorageSpy.mockRestore()
    resetIpcClient()
  })

  it('HustlerAiWidget sohbet geçmişini localStorage yerine /api/v1/channels/ai-chat SQLite API üzerinden yükler ve kaydeder', async () => {
    const getStorageSpy = vi.spyOn(Storage.prototype, 'getItem')
    const setStorageSpy = vi.spyOn(Storage.prototype, 'setItem')
    const persisted = JSON.stringify([
      {
        id: 'thr_sqlite_1',
        title: 'Kayıtlı Sohbet',
        updatedAt: 100,
        messages: [{ sender: 'ai', text: 'SQLite hafızadan yüklendi.' }],
      },
    ])
    const proxyMock = vi.fn(async (method: string, route: string) => {
      if (method === 'GET' && route.startsWith('/api/v1/channels/ai-chat')) {
        return { status: 200, body: { channel_id: 'ch_1', chat_json: persisted } }
      }
      if (method === 'POST' && route === '/api/v1/pipeline/chat') {
        return { status: 200, body: { reply: 'Kanal stratejisi hazır.', provider: 'gemini-2.5-flash' } }
      }
      return { status: 200, body: { channel_id: 'ch_1', chat_json: persisted } }
    })
    setIpcClient({
      runDiscovery: vi.fn(),
      generateScript: vi.fn(),
      saveScript: vi.fn(),
      generateAudio: vi.fn(),
      prepareAssets: vi.fn(),
      generatePreview: vi.fn(),
      triggerRender: vi.fn(),
      getJobStatus: vi.fn(),
      cancelJob: vi.fn(),
      getActiveSession: vi.fn(),
      saveActiveSession: vi.fn(),
      proxyRequest: proxyMock,
    })
    useFlowStore.setState({ activeChannelId: 'ch_1' })

    render(<HustlerAiWidget isOpen />)
    await waitFor(() => expect(screen.getByText('SQLite hafızadan yüklendi.')).toBeInTheDocument())

    const input = screen.getByPlaceholderText('Hustler AI ile konuşun...')
    fireEvent.change(input, { target: { value: 'Shorts özeti ver' } })
    fireEvent.click(screen.getByTitle('Send'))

    await waitFor(() => expect(screen.getByText('Kanal stratejisi hazır.')).toBeInTheDocument())
    expect(proxyMock).toHaveBeenCalledWith(
      'PATCH',
      '/api/v1/channels/ai-chat',
      expect.objectContaining({
        channel_id: 'ch_1',
        chat_json: expect.stringContaining('Kanal stratejisi hazır.'),
      }),
    )
    expect(getStorageSpy).not.toHaveBeenCalled()
    expect(setStorageSpy).not.toHaveBeenCalled()
    getStorageSpy.mockRestore()
    setStorageSpy.mockRestore()
    resetIpcClient()
  })

  it('VideoPerformanceTable ve ProtoCard İzle ↗ (open_external_url IPC) ile Shorts Şablon Çıkart aksiyonunu tetikler', async () => {
    const invokeMock = vi.mocked(invoke).mockResolvedValue(undefined)
    invokeMock.mockClear()
    Object.defineProperty(window, '__TAURI_INTERNALS__', { value: {}, configurable: true })

    const tableCloneSpy = vi.fn()
    const protoCloneSpy = vi.fn()
    try {
      render(
        <div>
          <VideoPerformanceTable
            title="Shorts Tablosu"
            subtitle="Test"
            countLabel="1 Shorts"
            badgeText="SHORTS"
            badgeColor="cyan"
            videos={[
              {
                id: 'short_tbl_1',
                type: 'short',
                title: 'Tablo Shorts Öğesi',
                url: 'https://www.youtube.com/shorts/short_tbl_1',
                view_count: 15000,
                duration: 42,
                channel_name: 'Gerçek Kanal',
              },
            ]}
            isLoading={false}
            emptyMessage="Yok"
            onCloneAsTemplate={tableCloneSpy}
          />
          <ProtoCard
            proto={{
              id: 'proto_short_1',
              format: 'short',
              globalTitle: 'Prototip Shorts Öğesi',
              globalUrl: 'https://www.youtube.com/shorts/proto_short_1',
              globalViewsFormatted: '90.0K İzlenme',
              sourceChannelName: 'Deniz Bilim',
              retentionBadge: 'Deniz Bilim',
              durationText: '0:38',
              hookAnalysis: 'Deniz Bilim: 90.0K',
              prototypeTitle: 'Prototip Shorts Öğesi',
              prototypeHook: 'Merak kancası',
              viralScore: 91,
              categoryLabel: 'Kanal İçeriği',
            }}
            onOpenStudio={noop}
            onCloneAsTemplate={protoCloneSpy}
          />
        </div>,
      )

      expect(screen.getByText('Deniz Bilim')).toBeInTheDocument()
      const watchButtons = screen.getAllByRole('button', { name: 'İzle ↗' })
      expect(watchButtons).toHaveLength(2)
      fireEvent.click(watchButtons[0])
      fireEvent.click(watchButtons[1])

      await waitFor(() => {
        expect(invokeMock).toHaveBeenCalledWith('open_external_url', {
          url: 'https://www.youtube.com/shorts/short_tbl_1',
        })
        expect(invokeMock).toHaveBeenCalledWith('open_external_url', {
          url: 'https://www.youtube.com/shorts/proto_short_1',
        })
      })

      const cloneButtons = screen.getAllByRole('button', { name: 'Şablon Çıkart' })
      expect(cloneButtons).toHaveLength(2)
      fireEvent.click(cloneButtons[1])
      expect(protoCloneSpy).toHaveBeenCalledTimes(1)
    } finally {
      Reflect.deleteProperty(window, '__TAURI_INTERNALS__')
    }
  })

  it('ChannelProfileSidebar ve DraggableChannelCard kanal linkleri Tauri üzerinden tarayıcıya yönlendirir', async () => {
    const invokeMock = vi.mocked(invoke).mockResolvedValue(undefined)
    invokeMock.mockClear()
    Object.defineProperty(window, '__TAURI_INTERNALS__', { value: {}, configurable: true })

    const onSelectSpy = vi.fn()
    try {
      render(
        <div>
          <ChannelProfileSidebar
            activeChannel={{
              id: 'ch_prof_1',
              name: 'Bilim Profili',
              channel_url: 'https://youtube.com/@bilim_prof',
              description: 'Açıklama',
              created_at: 1710000000,
              metrics: { total_scripts: 0, total_research: 0 },
            }}
            liveStats={null}
            deskImgFailed={false}
            onDeskImgError={noop}
            totalContent={0}
            videoRatio={50}
            shortsRatio={50}
            channelProfile={null}
            isProfileLoading={false}
            isLiveStatsLoading={false}
            isEditingProfile={false}
            editProfileForm={{}}
            setEditProfileForm={noop}
            setIsEditingProfile={noop}
            onRefreshProfile={noop}
            onStartEditProfile={noop}
            onSaveProfileOverride={noop}
            activeWorkspaceTab="prototypes"
            effectiveAnalytics={{
              has_data: false,
              line_chart: { points: [], max_val: 0, min_val: 0, avg_val: 0, avg_val_formatted: '0', trend_direction: 'stable' },
              pie_chart: { slices: [], total_views: 0, total_views_formatted: '0' },
              summary: { median_views: 0, median_views_formatted: '0', max_views: 0, max_views_formatted: '0', min_views: 0, total_views: 0, total_views_formatted: '0', sample_count: 0 },
            }}
          />
          <DraggableChannelCard
            channel={{
              id: 'ch_card_1',
              name: 'Kart Kanalı',
              channel_url: '@drag_handle',
              description: 'Kart açıklama',
              created_at: 1710000000,
              metrics: { total_scripts: 2, total_research: 4 },
            }}
            initialPosition={{ x: 0, y: 0 }}
            onSelect={onSelectSpy}
          />
        </div>,
      )

      fireEvent.click(screen.getByTitle('https://youtube.com/@bilim_prof'))
      fireEvent.click(screen.getByTitle('@drag_handle'))

      await waitFor(() => {
        expect(invokeMock).toHaveBeenCalledWith('open_external_url', {
          url: 'https://youtube.com/@bilim_prof',
        })
        expect(invokeMock).toHaveBeenCalledWith('open_external_url', {
          url: 'https://www.youtube.com/@drag_handle',
        })
      })
      expect(onSelectSpy).not.toHaveBeenCalled()
    } finally {
      Reflect.deleteProperty(window, '__TAURI_INTERNALS__')
    }
  })

  it('ChannelAnalyticsTab yeni Süre Aralığı Verimliliği ve Eşik & Performans Dağılımı grafiklerini render eder', () => {
    const brackets = computeDurationBrackets([
      { id: 'v1', type: 'short', title: 'S1', url: null, view_count: 20000, duration: 24 },
      { id: 'v2', type: 'short', title: 'S2', url: null, view_count: 80000, duration: 38 },
      { id: 'v3', type: 'video', title: 'L1', url: null, view_count: 15000, duration: 420 },
    ])
    expect(brackets.find((b) => b.id === '31-45')?.avgViews).toBe(80000)

    render(
      <ChannelAnalyticsTab
        timeCategory="all"
        setTimeCategory={noop}
        TimeFilterComponent={() => <div>Zaman Filtresi</div>}
        avgViewsFormatted="38.3K"
        isLiveStatsLoading={false}
        allVideosCount={3}
        totalVideosCount={1}
        totalShortsCount={2}
        filteredVideos={[
          { id: 'v1', type: 'short', title: 'S1', url: null, view_count: 20000, duration: 24 },
          { id: 'v2', type: 'short', title: 'S2', url: null, view_count: 80000, duration: 38 },
          { id: 'v3', type: 'video', title: 'L1', url: null, view_count: 15000, duration: 420 },
        ]}
        effectiveAnalytics={{
          has_data: true,
          line_chart: { points: [], max_val: 80000, min_val: 15000, avg_val: 38333, avg_val_formatted: '38.3K', trend_direction: 'up' },
          videos_line_chart: { points: [], max_val: 15000, min_val: 15000, avg_val: 15000, avg_val_formatted: '15.0K', trend_direction: 'stable' },
          shorts_line_chart: { points: [], max_val: 80000, min_val: 20000, avg_val: 50000, avg_val_formatted: '50.0K', trend_direction: 'up' },
          pie_chart: { slices: [], total_views: 115000, total_views_formatted: '115.0K' },
          outliers: [],
          view_tiers: [],
          summary: {
            median_views: 20000,
            median_views_formatted: '20.0K',
            max_views: 80000,
            max_views_formatted: '80.0K',
            min_views: 15000,
            total_views: 115000,
            total_views_formatted: '115.0K',
            sample_count: 3,
          },
        }}
      />,
    )

    expect(screen.getByText('Süre Aralığı Verimliliği')).toBeInTheDocument()
    expect(screen.getByText('En Güçlü: 31–45 sn')).toBeInTheDocument()
    expect(screen.getByText('Eşik & Performans Dağılımı')).toBeInTheDocument()
    expect(screen.getByText('Tavan/Medyan: 4.0x')).toBeInTheDocument()
    expect(screen.getByText('Viral Çarpan Analizi')).toBeInTheDocument()
    expect(screen.getByText('İzlenme Kademesi Dağılımı')).toBeInTheDocument()
  })

  it('StatusBar SLA Hedefinde yazısını ve Tanılama Paketi düğmesini göstermez; DraggableChannelCard açıklamayı düzenler', async () => {
    const proxySpy = vi.fn().mockResolvedValue({
      status: 200,
      body: { id: 'ch_edit_1', description: 'Güncellenmiş niş açıklaması' },
    })
    setIpcClient({
      runDiscovery: vi.fn(),
      generateScript: vi.fn(),
      saveScript: vi.fn(),
      generateAudio: vi.fn(),
      prepareAssets: vi.fn(),
      generatePreview: vi.fn(),
      triggerRender: vi.fn(),
      getJobStatus: vi.fn(),
      cancelJob: vi.fn(),
      getActiveSession: vi.fn(),
      saveActiveSession: vi.fn(),
      proxyRequest: proxySpy,
    })
    useFlowStore.setState({
      channels: [
        {
          id: 'ch_edit_1',
          name: 'Düzenleme Testi',
          channel_url: 'https://youtube.com/@edit',
          description: 'Eski deneme açıklama',
          created_at: 1710000000,
          metrics: { total_scripts: 0, total_research: 0 },
        },
      ],
    })

    const onSelectSpy = vi.fn()
    render(
      <div>
        <StatusBar />
        <DraggableChannelCard
          channel={useFlowStore.getState().channels[0]}
          initialPosition={{ x: 0, y: 0 }}
          onSelect={onSelectSpy}
        />
      </div>,
    )

    expect(screen.queryByTestId('status-pill-timer')).toBeNull()
    expect(screen.queryByTestId('btn-export-diagnostics')).toBeNull()

    fireEvent.click(screen.getByLabelText('Açıklamayı Düzenle'))
    const box = screen.getByPlaceholderText('Kanal niş açıklaması girin...')
    fireEvent.change(box, { target: { value: 'Güncellenmiş niş açıklaması' } })
    fireEvent.click(screen.getByRole('button', { name: 'Kaydet' }))

    await waitFor(() =>
      expect(proxySpy).toHaveBeenCalledWith('PATCH', '/api/v1/channels/ch_edit_1', {
        description: 'Güncellenmiş niş açıklaması',
      }),
    )
    expect(onSelectSpy).not.toHaveBeenCalled()
    expect(useFlowStore.getState().channels[0].description).toBe('Güncellenmiş niş açıklaması')
    resetIpcClient()
  })

  it('ShortsProductionStudio v2 Pro Altyazı Maske Bandı, 3-Kanal Mikser ve 5-Katmanlı Timeline aksiyonlarını çalıştırır', () => {
    const onUpdate = vi.fn()
    const onPickBgm = vi.fn()
    const tpl: ChannelShortsTemplate = {
      ...baseTemplate,
      durationSec: 10,
      audioPath: 'voice.mp3',
      bgmPath: 'music/beat.mp3',
      narrationScript: 'Bir iki uc dort bes',
      subtitleCues: [{ index: 1, start_sec: 0, end_sec: 10, text: 'Bir iki uc dort bes' }],
      slots: [
        { slot_id: 's1', label: 'Kanca', media_type: 'image', media_path: 'a.png', start_sec: 0, end_sec: 5, layout: 'fullscreen' },
        { slot_id: 's2', label: 'Sonuç', media_type: 'image', media_path: 'b.png', start_sec: 5, end_sec: 10, layout: 'fullscreen' },
      ],
      subtitleStyle: { font: 'impact', size: 'lg', color: '#FFE600', yPct: 80, bgMode: 'box', wordsPerCue: 1, maskSourceCaption: true },
    }
    render(
      <ShortsProductionStudio
        template={tpl}
        voices={[{ voice_id: 'v1', name: 'Rachel' }]}
        topic="test"
        isAnalyzing={false}
        isRendering={false}
        onTopicChange={noop}
        onBack={noop}
        onUpdate={onUpdate}
        onPickSlotMedia={noop}
        onClearSlotMedia={noop}
        onAnalyze={noop}
        onPickBgm={onPickBgm}
        onRender={noop}
      />,
    )

    expect(screen.getByTestId('studio-source-caption-mask')).toBeInTheDocument()
    expect(screen.getByText('5 Katmanlı NLE Zaman Çizelgesi (10s)')).toBeInTheDocument()
    expect(screen.getByText('BGM: beat.mp3 (%35)')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '3. Altyazı & Ses' }))
    fireEvent.click(screen.getByRole('button', { name: '2-3 Kelime' }))
    expect(onUpdate).toHaveBeenLastCalledWith(
      expect.objectContaining({
        subtitleStyle: expect.objectContaining({ wordsPerCue: 2 }),
      }),
    )

    fireEvent.click(screen.getByLabelText('Vokal Bastırıcı (Karşı Faz)'))
    expect(onUpdate).toHaveBeenLastCalledWith(
      expect.objectContaining({
        audioMix: expect.objectContaining({ suppress_vocals: true }),
      }),
    )

    fireEvent.click(screen.getByRole('button', { name: 'Tüm Geçişlere Ata' }))
    expect(onUpdate).toHaveBeenLastCalledWith({
      slots: expect.arrayContaining([
        expect.objectContaining({ slot_id: 's2', sfx: 'whoosh' }),
      ]),
    })

    fireEvent.click(screen.getByRole('button', { name: '✂ Böl' }))
    expect(onUpdate).toHaveBeenLastCalledWith({
      slots: expect.arrayContaining([
        expect.objectContaining({ slot_id: 's1', end_sec: 2.5 }),
        expect.objectContaining({ start_sec: 2.5, end_sec: 5 }),
      ]),
    })
  })

  it('openExternalUrl yalnızca https:// protokolüne izin verir', async () => {
    const invokeMock = vi.mocked(invoke).mockResolvedValue(undefined)
    invokeMock.mockClear()
    Object.defineProperty(window, '__TAURI_INTERNALS__', { value: {}, configurable: true })
    try {
      await expect(openExternalUrl('ftp://youtube.com/@test')).rejects.toThrow('Yalnızca https://')
      await expect(openExternalUrl('javascript:alert(1)')).rejects.toThrow('Yalnızca https://')
      await expect(openExternalUrl('https://youtube.com/@test')).resolves.toBeUndefined()
      expect(invokeMock).toHaveBeenCalledWith('open_external_url', { url: 'https://youtube.com/@test' })
    } finally {
      delete (window as { __TAURI_INTERNALS__?: unknown }).__TAURI_INTERNALS__
    }
  })

  it('ChannelMediaPoolCard varlık ekler ve siler', () => {
    const onAddAsset = vi.fn()
    const onDeleteAsset = vi.fn()

    render(
      <ChannelMediaPoolCard
        assets={[
          {
            id: 'ast_1',
            channel_id: 'ch_1',
            asset_kind: 'broll_video',
            label: 'Uzay Döngüsü',
            tags: [],
            file_path: 'pool/space.mp4',
            duration_sec: 8.5,
            has_audio: false,
            created_at: 1,
          },
          {
            id: 'ast_2',
            channel_id: 'ch_1',
            asset_kind: 'bgm',
            label: 'Epik Synth',
            tags: [],
            file_path: 'pool/synth.mp3',
            duration_sec: 22,
            has_audio: true,
            created_at: 2,
          },
        ]}
        onAddAsset={onAddAsset}
        onDeleteAsset={onDeleteAsset}
      />,
    )

    fireEvent.click(screen.getByRole('button', { name: '+ BGM Müzik' }))
    expect(onAddAsset).toHaveBeenCalledWith('bgm')
    fireEvent.click(screen.getAllByLabelText('Varlığı Kaldır')[0])
    expect(onDeleteAsset).toHaveBeenCalledWith('ast_1')
  })

  it('ChannelPrototypesTab Shorts filtresindeyken Ara sorgusunu #shorts ile zenginleştirir', async () => {
    const onResearch = vi.fn().mockResolvedValue(undefined)
    render(
      <ChannelPrototypesTab
        activeChannel={{ id: 'ch_1', name: 'Bilim', channel_url: 'https://youtube.com/@bilim', description: 'Bilim', created_at: 1, metrics: { total_scripts: 0, total_research: 0 } }}
        prototypesCount={0}
        shortsPrototypesCount={0}
        filteredCount={0}
        paginatedPrototypes={[]}
        safePrototypePage={1}
        totalPrototypePages={1}
        prototypeFormatFilter="short"
        setPrototypeFormatFilter={noop}
        setPrototypePage={noop}
        query="kara delikler"
        setQuery={noop}
        hasChannelIdeas={false}
        isLiveStatsLoading={false}
        isChannelResearching={false}
        onResearch={onResearch}
        onOpenStudioWithProto={noop}
      />,
    )
    fireEvent.click(screen.getByRole('button', { name: 'Ara' }))
    await waitFor(() => expect(onResearch).toHaveBeenCalledWith('kara delikler #shorts'))
  })

  it('VideoPerformanceTable Son sıralamasını tarihsizleri sona atarak uygular, undatedCount notunu ve TimeFilterBar rozetini gösterir', () => {
    render(
      <div>
        <TimeFilterBar value="1_month" onChange={noop} />
        <VideoPerformanceTable
          title="Uzun Videolar"
          subtitle="Test"
          countLabel="3 Video"
          badgeText="VİDEO"
          badgeColor="blue"
          videos={[
            { id: 'v_nodate', type: 'video', title: 'Tarihsiz Yüksek', url: null, view_count: 90000, duration: 120 },
            { id: 'v_old', type: 'video', title: 'Eski Video', url: null, view_count: 50000, duration: 120, days_ago: 45, publish_date: '2026-10-04' },
            { id: 'v_new', type: 'video', title: 'Yeni Video', url: null, view_count: 10000, duration: 120, days_ago: 2, published_text: '2 gün önce' },
          ]}
          isLoading={false}
          emptyMessage="Seçili zaman aralığında eşleşen video yok."
          undatedCount={4}
          timeCategory="1_month"
        />
      </div>,
    )

    expect(screen.getByText('Son 30 Gün')).toBeTruthy()
    expect(screen.getByText('2026-10-04')).toBeTruthy()
    expect(screen.getByText('Tarihi doğrulanamayan 4 içerik bu aralık filtresi dışında tutuldu.')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Son' }))
    const rows = screen.getAllByRole('row').slice(1)
    expect(rows[0].textContent).toContain('Yeni Video')
    expect(rows[1].textContent).toContain('Eski Video')
    expect(rows[2].textContent).toContain('Tarihsiz Yüksek')
  })
})
