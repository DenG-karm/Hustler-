import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'

vi.mock('@tauri-apps/api/core', () => ({ invoke: vi.fn(), convertFileSrc: vi.fn((p: string) => p) }))

import { ShortsProductionStudio } from '../components/channels/ShortsProductionStudio'
import { ChannelsScreen, type ChannelShortsTemplate } from '../components/channels/ChannelsScreen'
import { resetEventBridge, setEventBridge, type JobProgressEvent } from '../lib/events'
import { resetIpcClient, setIpcClient, type FlowIpcClient, type ProxyResponse } from '../lib/ipc'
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
})
