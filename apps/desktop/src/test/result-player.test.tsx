import { Profiler, useState } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'

vi.mock('@tauri-apps/api/core', () => ({ invoke: vi.fn(), convertFileSrc: vi.fn((p: string) => p) }))
const inspectorProfiler = vi.hoisted(() => ({ enabled: false, renders: 0 }))
vi.mock('../components/channels/studio/StudioScriptTab', async () => {
  const actual = await vi.importActual<typeof import('../components/channels/studio/StudioScriptTab')>(
    '../components/channels/studio/StudioScriptTab',
  )
  return {
    StudioScriptTab: (props: Parameters<typeof actual.StudioScriptTab>[0]) =>
      inspectorProfiler.enabled ? (
        <Profiler id="StudioSceneInspectorSubtree" onRender={() => { inspectorProfiler.renders += 1 }}>
          <actual.StudioScriptTab {...props} />
        </Profiler>
      ) : (
        <actual.StudioScriptTab {...props} />
      ),
  }
})

import { invoke } from '@tauri-apps/api/core'
import { ShortsProductionStudio } from '../components/channels/ShortsProductionStudio'
import { ChannelsScreen, type ChannelShortsTemplate } from '../components/channels/ChannelsScreen'
import { TimeFilterBar, VideoPerformanceTable, ProtoCard, ShortsTemplateCard } from '../components/channels/ChannelWorkspaceCards'
import { ChannelMediaPoolCard } from '../components/channels/ChannelMediaPoolCard'
import { ChannelPrototypesTab } from '../components/channels/ChannelPrototypesTab'
import { deriveGlobalViralPrototypes } from '../components/channels/globalPrototypes'
import { ChannelTemplatesTab } from '../components/channels/ChannelTemplatesTab'
import { useChannelTemplates } from '../components/channels/useChannelTemplates'
import { StudioTemplateDnaCard } from '../components/channels/studio/StudioTemplateDnaCard'
import { StudioMediaPoolSelect } from '../components/channels/studio/StudioMediaPoolSelect'
import { StudioSceneInspector } from '../components/channels/studio/StudioSceneInspector'
import { SlotPreview, groupCueWordsForPreview } from '../components/channels/studio/studioShared'
import { StudioPreviewStage } from '../components/channels/studio/StudioPreviewStage'
import { DEFAULT_VOICES, PROTO_THRESHOLDS, mapTpl, toSubStylePayload, type ProtoThresholdKey } from '../components/channels/channelTypes'
import { ChannelProfileSidebar, ChannelAnalyticsTab } from '../components/channels/ChannelProfileSidebar'
import { computeDurationBrackets } from '../components/channels/charts/ChannelPerformanceCharts'
import { DraggableChannelCard } from '../components/channels/DraggableChannelCard'
import { StatusBar } from '../components/ui/StatusBar/StatusBar'
import { ToastContainer } from '../components/ui/ToastContainer'
import { HustlerAiWidget } from '../components/assistant/HustlerAiWidget'
import { AiMessageRenderer } from '../components/assistant/AiMessageRenderer'
import { resetEventBridge, setEventBridge, type JobProgressEvent } from '../lib/events'
import { resetIpcClient, setIpcClient, openExternalUrl, createOriginalFromPrototype, type FlowIpcClient, type ProxyResponse } from '../lib/ipc'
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
    fireEvent.click(screen.getByText('Üretim Stüdyosu'))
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
    fireEvent.click(screen.getByText('Üretim Stüdyosu'))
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
    fireEvent.click(screen.getByText('Üretim Stüdyosu'))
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

    fireEvent.click(screen.getByTestId('timeline-slot-1'))
    fireEvent.click(screen.getByRole('button', { name: 'Sahne' }))

    expect(screen.getByTestId('studio-preview-hud').textContent).toContain('Sahne #2 (8s)')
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
    fireEvent.click(screen.getByText('Üretim Stüdyosu'))
    await waitFor(() => expect(screen.getByText('Test Şablonu')).toBeInTheDocument())
    fireEvent.click(screen.getByText('Test Şablonu'))

    await waitFor(() => expect(screen.getByTestId('stitch-infinite-canvas')).toBeInTheDocument())
    fireEvent.contextMenu(screen.getByTestId('studio-subtitle-overlay'))
    fireEvent.click(screen.getByText('Sinematik Belgesel'))
    fireEvent.click(screen.getByTestId('stitch-toggle-nle-btn'))
    fireEvent.contextMenu(screen.getByTestId('timeline-track-voice'))
    fireEvent.click(screen.getByText('Auto-Ducking (Akıllı Müzik Kısma)'))
    fireEvent.click(screen.getByRole('button', { name: /Stüdyoya Dön/i }))

    await waitFor(() => {
      const patch = patchCalls.find(
        (c) => c.method === 'PATCH' && c.route === '/api/v1/channels/ch_1/templates/tpl_1',
      )
      expect(patch).toBeDefined()
      expect(patch?.body).toMatchObject({
        mode: 'broll',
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
              viewCount: 90000,
              likeCount: 3400,
              globalViewsFormatted: '90.0K İzlenme',
              likesFormatted: '3.4K Beğeni',
              sourceChannelName: 'Deniz Bilim',
              retentionBadge: 'Deniz Bilim',
              durationText: '0:38',
              hookAnalysis: 'Deniz Bilim: 90.0K',
              prototypeTitle: 'Prototip Shorts Öğesi',
              prototypeHook: 'Merak kancası',
              viralScore: 91,
              categoryLabel: 'Dış Referans',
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

      expect(screen.getByRole('button', { name: 'Şablon Çıkart' })).toBeInTheDocument()
      fireEvent.click(screen.getByRole('button', { name: 'Yapıyı Sök' }))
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
            activeWorkspaceTab="analytics"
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

    fireEvent.contextMenu(screen.getByTestId('studio-subtitle-overlay'))
    fireEvent.click(screen.getByRole('button', { name: '2-3 Kelime' }))
    expect(onUpdate).toHaveBeenLastCalledWith(
      expect.objectContaining({
        subtitleStyle: expect.objectContaining({ wordsPerCue: 2 }),
      }),
    )

    fireEvent.contextMenu(screen.getByTestId('timeline-track-bgm'))
    fireEvent.click(screen.getByLabelText('Vokal Bastırıcı (Karşı Faz)'))
    expect(onUpdate).toHaveBeenLastCalledWith(
      expect.objectContaining({
        audioMix: expect.objectContaining({ suppress_vocals: true }),
      }),
    )

    fireEvent.click(screen.getByTestId('timeline-cut-1'))
    expect(screen.queryByLabelText('Geçiş SFX')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Tüm Sahnelere Uygula' }))
    expect(onUpdate).toHaveBeenLastCalledWith({
      slots: expect.arrayContaining([
        expect.objectContaining({ slot_id: 's2' }),
      ]),
    })

    fireEvent.click(screen.getByTestId('timeline-actions-btn'))
    fireEvent.click(screen.getByTestId('popover-split-btn'))
    expect(onUpdate).toHaveBeenLastCalledWith(
      expect.objectContaining({
        slots: expect.arrayContaining([
          expect.objectContaining({ slot_id: 's2', start_sec: 5, end_sec: 7.5 }),
          expect.objectContaining({ start_sec: 7.5, end_sec: 10, sfx: 'none' }),
        ]),
        subtitleCues: expect.arrayContaining([expect.objectContaining({ start_sec: 7.5, end_sec: 10 })]),
      }),
    )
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
    await waitFor(() => expect(onResearch).toHaveBeenCalledWith('kara delikler #shorts', { min_views: 10000, min_likes: 250, shorts_only: true }))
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

  it('Hafta 15: TemplateDna eşlemesi, StudioTemplateDnaCard stil uygulama, maske kaydırıcıları ve .json içe aktarma', async () => {
    const mapped = mapTpl(
      {
        id: 'tpl_h15',
        title: 'H15 DNA',
        duration_sec: 22,
        mode: 'broll',
        subtitle_style: { font: 'serif', size: 'lg', color: '#00FFAA', yPct: 72, bgMode: 'box', mask_source_caption: true, mask_y_pct: 68, mask_height_pct: 18 },
        template_dna: { cuts_count: 4, avg_cut_sec: 5.5, wpm: 145, width: 1080, height: 1920, fps: 60, has_burned_captions: true, mask_y_pct: 68, mask_height_pct: 18, caption_font: 'mono', caption_color: '#FFFFFF' },
      },
      'ch_1',
    )
    expect(mapped.subtitleStyle?.maskYPct).toBe(68)
    expect(mapped.subtitleStyle?.maskHeightPct).toBe(18)
    expect(toSubStylePayload(mapped.subtitleStyle)?.mask_y_pct).toBe(68)

    const applySpy = vi.fn()
    const importSpy = vi.fn()
    render(
      <div>
        <StudioTemplateDnaCard dna={mapped.templateDna} currentSubStyle={mapped.subtitleStyle} onApplyDnaStyle={applySpy} />
        <ChannelTemplatesTab
          activeChannel={{ id: 'ch_1', name: 'Bilim', channel_url: 'https://youtube.com/@b', description: '', created_at: 1, metrics: { total_scripts: 0, total_research: 0 } }}
          tplFileRef={{ current: null }}
          templateSubTab="gallery"
          setTemplateSubTab={noop}
          isPickingFile={false}
          onPickShortsTemplate={noop}
          onUploadFilePicked={noop}
          pendingProto={null}
          setPendingProto={noop}
          activeTemplates={[mapped]}
          onSelectTemplate={noop}
          onDeleteTemplate={noop}
          onSetTplTopic={noop}
          onSelectShortsTemplate={noop}
          cloneShortUrl=""
          setCloneShortUrl={noop}
          isCloningUrl={false}
          onCloneTemplateFromUrl={noop}
          nlePresets={[]}
          onImportTemplateJson={importSpy}
        />
      </div>,
    )

    fireEvent.click(screen.getByRole('button', { name: 'Altyazı Stilini Uygula' }))
    expect(applySpy).toHaveBeenCalledWith(expect.objectContaining({ font: 'mono', maskSourceCaption: true, maskYPct: 68, maskHeightPct: 18 }))

    const jsonInput = screen.getByTestId('template-json-import-input') as HTMLInputElement
    const file = new File([JSON.stringify({ title: 'Dış Şablon', slots: [{ slot_id: 's1', media_path: 'C:/secret/clip.mp4' }] })], 'tpl.json', { type: 'application/json' })
    Object.defineProperty(file, 'text', { value: () => Promise.resolve(JSON.stringify({ title: 'Dış Şablon', slots: [{ slot_id: 's1', media_path: 'C:/secret/clip.mp4' }] })) })
    fireEvent.change(jsonInput, { target: { files: [file] } })
    await waitFor(() => expect(importSpy).toHaveBeenCalledWith(expect.objectContaining({ title: 'Dış Şablon' })))
  })

  it('Hafta 15: createTemplateFromStored gerçek durationSec, hasOriginalAudio ve mode broll gönderir', async () => {
    const proxySpy = vi.fn(async (_method: string, route: string): Promise<ProxyResponse> => {
      if (route.endsWith('/templates')) return { status: 201, body: { template: { id: 'tpl_stored', title: 'demo', duration_sec: 42.5, mode: 'broll', has_original_audio: false } } }
      return { status: 200, body: [] }
    })
    setIpcClient({ proxyRequest: proxySpy } as unknown as FlowIpcClient)
    function Harness() {
      const hook = useChannelTemplates({ id: 'ch_1', name: 'Bilim', channel_url: 'https://youtube.com/@b', description: '', created_at: 1, metrics: { total_scripts: 0, total_research: 0 } }, null, noop)
      return <button type="button" onClick={() => void hook.createTemplateFromStored('demo.mp4', 'cache_media/demo.mp4', 42.5, false)}>Kayıttan Ekle</button>
    }
    render(<Harness />)
    fireEvent.click(screen.getByRole('button', { name: 'Kayıttan Ekle' }))
    await waitFor(() =>
      expect(proxySpy).toHaveBeenCalledWith('POST', '/api/v1/channels/ch_1/templates', expect.objectContaining({
        base_video_path: 'cache_media/demo.mp4',
        duration_sec: 42.5,
        mode: 'broll',
        has_original_audio: false,
      })),
    )
  })

  it('Hafta 15.4: imported JSON base_video_path boş ve mode broll gider; ShortsTemplateCard video istemez ve .json dışa aktar çalışır', async () => {
    const proxySpy = vi.fn(async (): Promise<ProxyResponse> => ({
      status: 201,
      body: { template: { id: 'tpl_imp', title: 'Dış İskelet', duration_sec: 12, base_video_path: '', mode: 'broll', slots: [{ slot_id: 's1', label: 'Kanca', start_sec: 0, end_sec: 12 }] } },
    }))
    setIpcClient({ proxyRequest: proxySpy } as unknown as FlowIpcClient)
    const exportSpy = vi.fn()

    function ImportHarness() {
      const hook = useChannelTemplates({ id: 'ch_1', name: 'Bilim', channel_url: 'https://youtube.com/@b', description: '', created_at: 1, metrics: { total_scripts: 0, total_research: 0 } }, null, noop)
      return (
        <div>
          <button type="button" onClick={() => void hook.handleImportTemplateJson({ title: 'Dış İskelet', mode: 'blueprint', duration_sec: 12, slots: [{ slot_id: 's1', media_path: 'C:/bad/a.mp4' }] })}>İçe Aktar Test</button>
          <ShortsTemplateCard template={{ id: 'tpl_imp', channelId: 'ch_1', title: 'Dış İskelet', filePath: '', format: '9:16', addedAt: 1, durationSec: 12 }} onSelect={noop} onDelete={noop} onExportJson={exportSpy} />
        </div>
      )
    }

    const { container } = render(<ImportHarness />)
    expect(container.querySelector('video')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'JSON Dışa Aktar' }))
    expect(exportSpy).toHaveBeenCalledWith(expect.objectContaining({ id: 'tpl_imp', title: 'Dış İskelet' }))

    fireEvent.click(screen.getByRole('button', { name: 'İçe Aktar Test' }))
    await waitFor(() =>
      expect(proxySpy).toHaveBeenCalledWith('POST', '/api/v1/channels/ch_1/templates', expect.objectContaining({
        base_video_path: '',
        mode: 'broll',
      })),
    )

    const createObjSpy = vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:tpl')
    const revokeSpy = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => undefined)
    renderStudio({ id: 'tpl_imp', channelId: 'ch_1', title: 'Dış İskelet', filePath: '', format: '9:16', addedAt: 1, durationSec: 12 })
    fireEvent.click(screen.getByRole('button', { name: 'Paket' }))
    const studioJsonBtn = screen.getByRole('button', { name: '.JSON Şablon İndir' })
    fireEvent.click(studioJsonBtn)
    expect(createObjSpy).toHaveBeenCalled()
    createObjSpy.mockRestore()
    revokeSpy.mockRestore()
  })

  it('Hafta 16: senaryo slot altyazısını ezmez, maskSourceCaption kutuyu korur, SlotPreview seek eder ve flush->render sıralanır', async () => {
    const updateSpy = vi.fn()
    render(
      <ShortsProductionStudio
        template={{
          ...baseTemplate,
          subtitleStyle: { font: 'impact', size: 'lg', color: '#FFE600', yPct: 75, bgMode: 'box', bgAlpha: 80, maskSourceCaption: true },
          slots: [
            { slot_id: 's1', label: '#1 A', media_type: 'image', media_path: '', start_sec: 0, end_sec: 4, layout: 'fullscreen', subtitle: 'Korumalı Slot 1' },
            { slot_id: 's2', label: '#2 B', media_type: 'image', media_path: '', start_sec: 4, end_sec: 8, layout: 'fullscreen', subtitle: 'Korumalı Slot 2' },
          ],
          subtitleCues: [{ index: 1, start_sec: 0, end_sec: 4, text: 'Korumalı Slot 1' }],
        }}
        voices={[{ voice_id: 'v1', name: 'Rachel' }]}
        channelAssets={[{ id: 'ast_1', channel_id: 'ch_1', asset_kind: 'broll_video', file_path: 'assets/channel_media/pool.mp4', label: 'Havuz Klibi', duration_sec: 4, has_audio: true, tags: [], created_at: 1 }]}
        topic=""
        isAnalyzing={false}
        isRendering={false}
        onTopicChange={noop}
        onBack={noop}
        onUpdate={updateSpy}
        onPickSlotMedia={noop}
        onClearSlotMedia={noop}
        onAnalyze={noop}
        onRender={noop}
      />,
    )
    expect(screen.getByTestId('studio-subtitle-overlay').style.backgroundColor).toContain('rgba(0, 0, 0')
    fireEvent.change(screen.getByPlaceholderText('Senaryo metni...'), { target: { value: 'Yalnızca ana metin değişir.' } })
    expect(updateSpy).toHaveBeenCalledWith({ narrationScript: 'Yalnızca ana metin değişir.' })
    fireEvent.contextMenu(screen.getByTestId('studio-preview-canvas'))
    fireEvent.change(screen.getByLabelText('Havuzdan Seç'), { target: { value: 'ast_1' } })
    expect(updateSpy).toHaveBeenCalledWith(expect.objectContaining({
      slots: expect.arrayContaining([expect.objectContaining({ slot_id: 's1', media_path: 'assets/channel_media/pool.mp4', media_type: 'video' })]),
    }))

    const pauseSpy = vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => undefined)
    const { container } = render(<SlotPreview type="video" path="assets/clip.mp4" label="Klip" isPlaying={false} initialRelSec={2} slotStartSec={4} mediaOffsetSec={1} />)
    const vidEl = container.querySelector('video')
    expect(vidEl?.autoplay).toBe(false)
    expect(vidEl?.currentTime).toBe(3)
    expect(pauseSpy).toHaveBeenCalled()
    pauseSpy.mockRestore()

    const callLog: string[] = []
    setIpcClient({
      proxyRequest: vi.fn(async (m: string, route: string): Promise<ProxyResponse> => {
        if (m !== 'GET') callLog.push(`${m}:${route}`)
        return { status: route.includes('render-job') ? 202 : 200, body: { job_id: 'j1', output_path: 'renders/tpl_1_reels.mp4' } }
      }),
    } as unknown as FlowIpcClient)
    function FlushHarness() {
      const hook = useChannelTemplates({ id: 'ch_1', name: 'Bilim', channel_url: 'https://youtube.com/@b', description: '', created_at: 1, metrics: { total_scripts: 0, total_research: 0 } }, null, noop)
      return (
        <div>
          <button type="button" onClick={() => hook.setSelectedShortsTemplate({ ...baseTemplate, slots: [{ slot_id: 's1', label: 'A', media_type: 'image', media_path: 'a.png', start_sec: 0, end_sec: 5, layout: 'fullscreen' }] })}>Seç</button>
          <button type="button" onClick={() => hook.updateActiveTemplate({ narrationScript: 'Bekleyen kayıt' })}>Değiştir</button>
          <button type="button" onClick={() => void hook.handleRenderTemplate()}>Renderla</button>
        </div>
      )
    }
    render(<FlushHarness />)
    fireEvent.click(screen.getByRole('button', { name: 'Seç' }))
    fireEvent.click(screen.getByRole('button', { name: 'Değiştir' }))
    fireEvent.click(screen.getByRole('button', { name: 'Renderla' }))
    await waitFor(() => expect(callLog).toEqual([
      'PATCH:/api/v1/channels/ch_1/templates/tpl_1',
      'POST:/api/v1/channels/ch_1/templates/tpl_1/render-job',
    ]))
  })

  it('Aşama 1.1: StudioHeader Medya rozeti, ScriptTab B-Roll etiketi, Timeline WAVE_BARS gizleme ve zoom modu', () => {
    const { container } = render(
      <ShortsProductionStudio
        template={{
          ...baseTemplate,
          mode: 'broll',
          durationSec: 50,
          hasOriginalAudio: true,
          slots: [
            { slot_id: 's1', label: '#1 Hook', media_type: 'image', media_path: '', start_sec: 0, end_sec: 25, layout: 'fullscreen' },
            { slot_id: 's2', label: '#2 Son', media_type: 'image', media_path: '', start_sec: 25, end_sec: 50, layout: 'fullscreen' },
          ],
        }}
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
    expect(screen.getByText(/%0 Medya/)).toBeTruthy()
    expect(screen.queryByText('0/2 Medya')).toBeNull()
    expect(screen.queryByText('B-Roll • Temiz İskelet')).toBeNull()
    expect(screen.queryByText('Orijinal Ses Aktif')).toBeNull()
    expect(container.querySelectorAll('svg rect').length).toBe(0)
    fireEvent.change(screen.getByLabelText('Zaman Çizelgesi Zoom'), { target: { value: '2' } })
    expect(screen.getByText('2.0x')).toBeTruthy()
    fireEvent.contextMenu(screen.getByTestId('timeline-ruler'))
    fireEvent.click(screen.getByRole('button', { name: 'Ekrana Sığdır (1x)' }))
    expect(screen.getByText('1.0x')).toBeTruthy()
  })

  it('Aşama 2: Header şablon/Tab1 ses seçici, DNA kart konumu, zero-outline WYSIWYG, cropX odak & boş havuz', () => {
    const onUpdate = vi.fn()
    const onBind = vi.fn()
    const onAddPool = vi.fn()
    const brollTpl: ChannelShortsTemplate = {
      ...baseTemplate,
      id: 'tpl_a2',
      title: 'Aşama 2 Test',
      filePath: '',
      mode: 'broll',
      hasOriginalAudio: true,
      durationSec: 8,
      narrationScript: 'Bir iki uc dort',
      subtitleCues: [{ index: 1, start_sec: 0, end_sec: 8, text: 'Bir iki uc dort' }],
      templateDna: { cuts_count: 2, avg_cut_sec: 4, wpm: 120, caption_font: 'mono', caption_color: '#FFFFFF' },
      subtitleStyle: { font: 'impact', size: 'lg', color: '#FFE600', yPct: 80, bgMode: 'outline', outlinePx: 0 },
      slots: [
        { slot_id: 's1', label: '#1 Hook', media_type: 'image', media_path: 'assets/a.png', fitMode: 'cover', cropX: 85, start_sec: 0, end_sec: 4, layout: 'fullscreen' },
        { slot_id: 's2', label: '#2 Final', media_type: 'image', media_path: '', start_sec: 4, end_sec: 8, layout: 'fullscreen' },
      ],
    }

    const { rerender, container } = render(
      <ShortsProductionStudio
        template={brollTpl}
        voices={[{ voice_id: 'v1', name: 'Rachel — Net' }, { voice_id: 'v2', name: 'Adam — Derin' }]}
        availableTemplates={[brollTpl, { ...brollTpl, id: 'tpl_ref', filePath: 'ref.mp4', title: 'Ref Video' }]}
        onBindTemplate={onBind}
        channelAssets={[{ id: 'pool_1', channel_id: 'ch_1', asset_kind: 'broll_video', label: 'Klip 1', tags: [], file_path: 'pool/k1.mp4', duration_sec: 4, has_audio: false, created_at: 1 }]}
        onAddPoolAsset={onAddPool}
        topic="test"
        isAnalyzing={false}
        isRendering={false}
        onTopicChange={noop}
        onBack={noop}
        onUpdate={onUpdate}
        onPickSlotMedia={noop}
        onClearSlotMedia={noop}
        onAnalyze={noop}
        onSynthesizeVoice={noop}
        onRender={noop}
      />,
    )

    expect(screen.getByText('Kaynak Ses: Kapalı')).toBeTruthy()
    expect(screen.getByTestId('studio-subtitle-overlay').style.textShadow).toBe('')
    const previewImg = container.querySelector('img[alt="#1 Hook"]') as HTMLImageElement | null
    expect(previewImg?.style.objectPosition).toBe('85% 50%')
    expect((screen.getByLabelText('Aktif Şablon') as HTMLSelectElement).value).toBe('tpl_a2')

    fireEvent.change(screen.getByLabelText('Aktif Şablon'), { target: { value: 'tpl_ref' } })
    expect(onBind).toHaveBeenCalledWith('tpl_ref')

    fireEvent.change(screen.getByLabelText('Aktif Ses'), { target: { value: 'v2' } })
    expect(onUpdate).toHaveBeenLastCalledWith({ voiceId: 'v2' })

    fireEvent.contextMenu(screen.getByTestId('timeline-slot-0'))
    expect(screen.queryByLabelText(/Orijinal Sesi Koru/i)).toBeNull()
    fireEvent.contextMenu(screen.getByTestId('studio-preview-canvas'))
    fireEvent.click(screen.getByRole('button', { name: 'Sol (%15)' }))
    expect(onUpdate).toHaveBeenLastCalledWith({
      slots: expect.arrayContaining([expect.objectContaining({ slot_id: 's1', cropX: 15 })]),
    })
    fireEvent.click(screen.getByRole('button', { name: 'Havuz' }))
    fireEvent.click(screen.getByRole('button', { name: 'Boş Sahneleri Doldur' }))
    expect(onUpdate).toHaveBeenLastCalledWith({
      slots: expect.arrayContaining([
        expect.objectContaining({ slot_id: 's1', media_path: 'assets/a.png' }),
        expect.objectContaining({ slot_id: 's2', media_path: 'pool/k1.mp4', media_type: 'video' }),
      ]),
    })

    fireEvent.contextMenu(screen.getByTestId('studio-subtitle-overlay'))
    expect(screen.getByLabelText('Ana Metin')).toBeTruthy()
    expect(screen.getByLabelText('Aktif Kelime')).toBeTruthy()
    expect(screen.getByLabelText('Dikey Konum')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Altyazı Stilini Uygula' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Kalın Kontur / Şeffaf' }))
    expect(onUpdate).toHaveBeenLastCalledWith(
      expect.objectContaining({ subtitleStyle: expect.objectContaining({ bgMode: 'outline', outlinePx: 6 }) }),
    )

    fireEvent.click(screen.getByRole('button', { name: 'Paket' }))
    expect(screen.getByRole('button', { name: 'Altyazı Stilini Uygula' })).toBeTruthy()

    rerender(
      <ShortsProductionStudio
        template={{ ...brollTpl, subtitleStyle: { ...brollTpl.subtitleStyle!, outlinePx: 6 } }}
        voices={[{ voice_id: 'v1', name: 'Rachel — Net' }]}
        topic="test"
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
    expect(screen.getByTestId('studio-subtitle-overlay').style.textShadow).toContain('2px 0 0 #000')

    const addPoolSpy = vi.fn()
    render(
      <div>
        <StudioMediaPoolSelect
          assets={[]}
          kinds={['broll_video', 'broll_image']}
          placeholder="Havuzdan Seç"
          onSelectAsset={noop}
          onAddPoolAsset={addPoolSpy}
        />
        <StudioMediaPoolSelect
          assets={[]}
          kinds={['bgm']}
          placeholder="Havuzdan BGM"
          onSelectAsset={noop}
          onAddPoolAsset={addPoolSpy}
        />
      </div>,
    )
    expect(screen.getAllByText('Havuzda uygun medya yok')).toHaveLength(2)
    fireEvent.click(screen.getByRole('button', { name: '+ Video' }))
    expect(addPoolSpy).toHaveBeenLastCalledWith('broll_video')
    fireEvent.click(screen.getByRole('button', { name: '+ Görsel' }))
    expect(addPoolSpy).toHaveBeenLastCalledWith('broll_image')
    fireEvent.click(screen.getByRole('button', { name: '+ Havuza Ekle' }))
    expect(addPoolSpy).toHaveBeenLastCalledWith('bgm')
  })

  it('Aşama 2.3: fillEmptyScenes split_vertical sahnede mevcut üst medyayı koruyup alt medyayı doldurur', () => {
    const onUpdateSplit = vi.fn()
    render(
      <ShortsProductionStudio
        template={{
          ...baseTemplate,
          mode: 'broll',
          durationSec: 6,
          slots: [
            {
              slot_id: 'sv_1',
              label: '#1 Split',
              media_type: 'video',
              media_path: 'existing/top.mp4',
              media_type_b: 'image',
              media_path_b: '',
              start_sec: 0,
              end_sec: 6,
              layout: 'split_vertical',
            },
          ],
        }}
        voices={[{ voice_id: 'v1', name: 'Rachel' }]}
        channelAssets={[{ id: 'pool_b', channel_id: 'ch_1', asset_kind: 'broll_image', label: 'Alt Görsel', tags: [], file_path: 'pool/alt.png', duration_sec: 4, has_audio: false, created_at: 1 }]}
        topic=""
        isAnalyzing={false}
        isRendering={false}
        onTopicChange={noop}
        onBack={noop}
        onUpdate={onUpdateSplit}
        onPickSlotMedia={noop}
        onClearSlotMedia={noop}
        onAnalyze={noop}
        onRender={noop}
      />,
    )
    fireEvent.click(screen.getByRole('button', { name: 'Havuz' }))
    fireEvent.click(screen.getByRole('button', { name: 'Boş Sahneleri Doldur' }))
    expect(onUpdateSplit).toHaveBeenCalledWith({
      slots: [
        expect.objectContaining({
          slot_id: 'sv_1',
          media_path: 'existing/top.mp4',
          media_path_b: 'pool/alt.png',
          media_type_b: 'image',
        }),
      ],
    })
  })

  it('Aşama 3: Neural TTS Hazır rozeti, Dinle önizleme (/tts-preview) ve tek-tık AI Görsel Üret (/generate-slot-image)', async () => {
    const proxySpy = vi.fn(async (method: string, route: string): Promise<ProxyResponse> => {
      if (route === '/api/v1/channels/tts-preview') {
        return { status: 200, body: { audio_path: 'cache_audio/preview_1.mp3', tts_mode: 'edge_tts', tts_notice: 'ok' } }
      }
      if (route.endsWith('/generate-slot-image')) {
        return {
          status: 200,
          body: {
            image_path: 'assets/channel_media/ch_1/ai_s1_1.png',
            model: 'gemini-3.1-flash-image-preview',
            template: {
              id: 'tpl_a3',
              title: 'Aşama 3',
              duration_sec: 6,
              slots: [{ slot_id: 's1', label: '#1 Kanca', media_type: 'image', media_path: 'assets/channel_media/ch_1/ai_s1_1.png', prompt: 'Neon lab', start_sec: 0, end_sec: 6, layout: 'fullscreen' }],
            },
            asset: { id: 'ast_ai_1', channel_id: 'ch_1', asset_kind: 'broll_image', label: 'AI #1 Kanca', tags: ['ai'], file_path: 'assets/channel_media/ch_1/ai_s1_1.png', duration_sec: 0, has_audio: false, created_at: 1 },
          },
        }
      }
      return { status: 200, body: { method, route } }
    })
    setIpcClient({ proxyRequest: proxySpy } as unknown as FlowIpcClient)
    const audioPlaySpy = vi.fn(() => Promise.resolve())
    const origAudio = globalThis.Audio
    vi.stubGlobal('Audio', class { src: string; onended: (() => void) | null = null; constructor(s = '') { this.src = s }; play = audioPlaySpy; pause = vi.fn() })

    try {
      render(
        <ShortsProductionStudio
          template={{
            ...baseTemplate,
            id: 'tpl_a3',
            audioPath: 'cache_audio/a.mp3',
            voiceId: 'edge:tr-TR-EmelNeural',
            durationSec: 6,
            slots: [{ slot_id: 's1', label: '#1 Kanca', media_type: 'image', media_path: '', prompt: 'Neon lab', start_sec: 0, end_sec: 6, layout: 'fullscreen' }],
          }}
          voices={[{ voice_id: 'edge:tr-TR-EmelNeural', name: 'Emel — Ücretsiz Neural TR (Akıcı)' }]}
          ttsMode="edge_tts"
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
      expect(screen.getByText('Neural TTS Hazır')).toBeTruthy()
      expect(screen.getByText('Neural TTS Hazır (%100)')).toBeTruthy()
      expect(screen.queryByText('Geçici Sessiz Ses')).toBeNull()

      fireEvent.contextMenu(screen.getByTestId('timeline-track-voice'))
      fireEvent.click(screen.getByRole('button', { name: 'Dinle' }))
      await waitFor(() =>
        expect(proxySpy).toHaveBeenCalledWith('POST', '/api/v1/channels/tts-preview', { voice_id: 'edge:tr-TR-EmelNeural' }),
      )
      expect(audioPlaySpy).toHaveBeenCalled()

      function AiImgHarness() {
        const hook = useChannelTemplates({ id: 'ch_1', name: 'Bilim', channel_url: 'https://youtube.com/@b', description: '', created_at: 1, metrics: { total_scripts: 0, total_research: 0 } }, null, noop)
        return (
          <div>
            <button
              type="button"
              onClick={() => hook.setSelectedShortsTemplate({ ...baseTemplate, id: 'tpl_a3', slots: [{ slot_id: 's1', label: '#1 Kanca', media_type: 'image', media_path: '', prompt: 'Neon lab', start_sec: 0, end_sec: 6, layout: 'fullscreen' }] })}
            >
              Şablon Seç
            </button>
            <button type="button" onClick={() => hook.updateActiveTemplate({ narrationScript: 'Bekleyen değişiklik' })}>Değiştir A3</button>
            {hook.selectedShortsTemplate && (
              <StudioSceneInspector
                panelWidth={310}
                activeLeftTab="scene"
                setActiveLeftTab={noop}
                onCloseLeftPanel={noop}
                onResizeStart={noop}
                template={hook.selectedShortsTemplate}
                voices={hook.voices}
                topic=""
                isAnalyzing={false}
                duration={6}
                slots={hook.selectedShortsTemplate.slots || []}
                cues={[]}
                curSlot={hook.selectedShortsTemplate.slots?.[0]}
                safeSelectedIdx={0}
                slotCountChoice={0}
                setSlotCountChoice={noop}
                slotInstruction=""
                setSlotInstruction={noop}
                copiedSlotId={null}
                subStyle={{ font: 'impact', size: 'lg', color: '#FFE600', yPct: 80, bgMode: 'box' }}
                mode="broll"
                hasOrigAudio={false}
                wordCount={0}
                speechRate={0}
                isSpeechFast={false}
                speechRateLabel="Metin Yok"
                mediaReadyPercent={0}
                filledSlotsCount={0}
                isAudioReady={false}
                onTopicChange={noop}
                onAnalyze={noop}
                onGenerateSlotImage={hook.handleGenerateSlotImage}
                isGeneratingSlotImage={hook.isGeneratingSlotImage}
                onUpdate={hook.updateActiveTemplate}
                onSelectScene={noop}
                onUpdateSlot={noop}
                onNarrationScriptChange={noop}
                onCopyPrompt={noop}
                channelAssets={hook.channelAssets}
              />
            )}
            <span data-testid="a3-slot-path">{hook.selectedShortsTemplate?.slots?.[0]?.media_path || ''}</span>
            <span data-testid="a3-pool-count">{hook.channelAssets.length}</span>
          </div>
        )
      }

      proxySpy.mockClear()
      render(<AiImgHarness />)
      fireEvent.click(screen.getByRole('button', { name: 'Şablon Seç' }))
      fireEvent.click(screen.getByRole('button', { name: 'Değiştir A3' }))
      fireEvent.click(screen.getByRole('button', { name: 'AI Görsel Üret' }))

      await waitFor(() => expect(screen.getByTestId('a3-slot-path').textContent).toBe('assets/channel_media/ch_1/ai_s1_1.png'))
      expect(Number(screen.getByTestId('a3-pool-count').textContent)).toBeGreaterThanOrEqual(1)
      const mutCalls = proxySpy.mock.calls.filter(([m]) => m !== 'GET').map(([m, r]) => `${m}:${r}`)
      expect(mutCalls.slice(0, 2)).toEqual([
        'PATCH:/api/v1/channels/ch_1/templates/tpl_a3',
        'POST:/api/v1/channels/ch_1/templates/tpl_a3/generate-slot-image',
      ])
    } finally {
      vi.stubGlobal('Audio', origAudio)
    }
  })

  it('Aşama 4.1: useStudioUndo (Ctrl+Z / Ctrl+Shift+Z), useStudioShortcuts, sağ-tık Split A/B medya & çift-tık inline altyazı', () => {
    function ControlledStudio({ initial }: { initial: ChannelShortsTemplate }) {
      const [tpl, setTpl] = useState(initial)
      return (
        <div>
          <ShortsProductionStudio
            template={tpl}
            voices={[{ voice_id: 'v1', name: 'Emel' }]}
            topic=""
            isAnalyzing={false}
            isRendering={false}
            onTopicChange={noop}
            onBack={noop}
            onUpdate={(patch) => setTpl((cur) => ({ ...cur, ...patch }))}
            onPickSlotMedia={noop}
            onClearSlotMedia={(idx, z) =>
              setTpl((cur) => ({
                ...cur,
                slots: (cur.slots || []).map((s, i) => (i === idx ? { ...s, ...(z === 'b' ? { media_path_b: '' } : { media_path: '' }) } : s)),
              }))
            }
            onAnalyze={noop}
            onRender={noop}
            channelAssets={[{ id: 'p1', channel_id: 'ch_1', asset_kind: 'broll_image', label: 'Havuz A', tags: [], file_path: 'pool/a.png', duration_sec: 3, has_audio: false, created_at: 1 }]}
          />
          <span data-testid="ctrl-len">{tpl.slots?.length ?? 0}</span>
          <span data-testid="ctrl-b">{tpl.slots?.[0]?.media_path_b || ''}</span>
          <span data-testid="ctrl-sub">{tpl.slots?.[0]?.subtitle || ''}</span>
        </div>
      )
    }

    const initTpl: ChannelShortsTemplate = {
      ...baseTemplate,
      durationSec: 8,
      narrationScript: 'Birinci sahne',
      slots: [
        { slot_id: 's1', label: '#1 Split', media_type: 'image', media_path: 'a.png', start_sec: 0, end_sec: 4, layout: 'split_vertical', subtitle: 'İlk Altyazı' },
        { slot_id: 's2', label: '#2 Son', media_type: 'image', media_path: 'b.png', start_sec: 4, end_sec: 8, layout: 'fullscreen', subtitle: 'İkinci' },
      ],
      subtitleCues: [
        { index: 1, start_sec: 0, end_sec: 4, text: 'İlk Altyazı' },
        { index: 2, start_sec: 4, end_sec: 8, text: 'İkinci' },
      ],
    }

    render(<ControlledStudio initial={initTpl} />)
    expect(screen.getByTestId('ctrl-len').textContent).toBe('2')

    const scriptTa = screen.getByPlaceholderText('Senaryo metni...')
    scriptTa.focus()
    fireEvent.keyDown(scriptTa, { key: 's', code: 'KeyS' })
    expect(screen.getByTestId('ctrl-len').textContent).toBe('2')
    scriptTa.blur()

    fireEvent.keyDown(window, { key: 's', code: 'KeyS' })
    expect(screen.getByTestId('ctrl-len').textContent).toBe('3')

    fireEvent.keyDown(window, { key: 'z', ctrlKey: true })
    expect(screen.getByTestId('ctrl-len').textContent).toBe('2')

    fireEvent.keyDown(window, { key: 'z', ctrlKey: true, shiftKey: true })
    expect(screen.getByTestId('ctrl-len').textContent).toBe('3')

    fireEvent.keyDown(window, { key: 'Delete' })
    expect(screen.getByTestId('ctrl-len').textContent).toBe('2')

    fireEvent.keyDown(window, { key: '?' })
    expect(screen.getByTestId('studio-context-popover').getAttribute('data-popover-kind')).toBe('shortcuts')
    fireEvent.keyDown(scriptTa, { key: 'Escape' })
    expect(screen.queryByTestId('studio-context-popover')).toBeNull()

    const canvas = screen.getByTestId('studio-preview-canvas')
    Object.defineProperty(canvas, 'getBoundingClientRect', {
      value: () => ({ top: 0, left: 0, width: 225, height: 400, right: 225, bottom: 400 }),
    })
    fireEvent.contextMenu(canvas, { clientX: 100, clientY: 320 })
    expect(screen.getByTestId('studio-context-popover').getAttribute('data-popover-kind')).toBe('media')
    expect(screen.getByText(/Alt B/)).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Havuzdan Seç'), { target: { value: 'p1' } })
    expect(screen.getByTestId('ctrl-b').textContent).toBe('pool/a.png')

    fireEvent.doubleClick(screen.getByTestId('studio-subtitle-overlay'))
    const inlineInp = screen.getByTestId('studio-subtitle-inline-input')
    fireEvent.change(inlineInp, { target: { value: 'Canlı Güncel Altyazı' } })
    fireEvent.keyDown(inlineInp, { key: 'Enter' })
    expect(screen.getByTestId('ctrl-sub').textContent).toBe('Canlı Güncel Altyazı')
  })

  it('Aşama 4.2: Timeline göz/mute, edge-trim, drag-reorder, Dinle hata uyarısı ve Şablon Çıkart tek-buton durumu', async () => {
    const proxyMock = vi.fn(async (_m: string, route: string): Promise<ProxyResponse> => {
      if (route === '/api/v1/channels/tts-preview') {
        return { status: 200, body: { audio_path: 'cache_audio/fb.wav', tts_mode: 'fallback', tts_notice: 'Sessiz WAV uyarı testi' } }
      }
      return { status: 500, body: {} }
    })
    setIpcClient({ proxyRequest: proxyMock } as unknown as FlowIpcClient)
    const origAudio = globalThis.Audio
    vi.stubGlobal('Audio', class { src: string; onended: (() => void) | null = null; constructor(s = '') { this.src = s }; play = vi.fn(() => Promise.resolve()); pause = vi.fn() })
    const onUpdate = vi.fn()

    try {
      render(
        <ShortsProductionStudio
          template={{
            ...baseTemplate,
            durationSec: 8,
            audioPath: 'cache_audio/a.mp3',
            slots: [
              { slot_id: 's1', label: '#1 İlk', media_type: 'image', media_path: '', start_sec: 0, end_sec: 4, layout: 'fullscreen', subtitle: 'Alt1' },
              { slot_id: 's2', label: '#2 İkinci', media_type: 'image', media_path: '', start_sec: 4, end_sec: 8, layout: 'fullscreen', subtitle: 'Alt2' },
            ],
            subtitleCues: [{ index: 1, start_sec: 0, end_sec: 4, text: 'Alt1' }],
          }}
          voices={[{ voice_id: 'edge:tr-TR-EmelNeural', name: 'Emel' }]}
          topic=""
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

      expect(screen.getByTestId('studio-subtitle-overlay')).toBeInTheDocument()
      fireEvent.click(screen.getByRole('button', { name: 'Altyazı Görünürlüğü' }))
      expect(screen.queryByTestId('studio-subtitle-overlay')).toBeNull()
      fireEvent.click(screen.getByRole('button', { name: 'Konuşma Sessize Al' }))
      expect(screen.getByRole('button', { name: 'Konuşma Sessize Al' }).className).toContain('bg-red-500/20')

      fireEvent.click(screen.getByRole('button', { name: 'Ses Mikseri' }))
      fireEvent.click(screen.getByRole('button', { name: 'Dinle' }))
      await waitFor(() => expect(screen.getByTestId('tts-preview-warning').textContent).toContain('Sessiz WAV uyarı testi'))

      const gridEl = screen.getByTestId('timeline-slot-0').parentElement?.parentElement
      if (gridEl) {
        Object.defineProperty(gridEl, 'getBoundingClientRect', {
          value: () => ({ left: 0, top: 0, width: 496, height: 140, right: 496, bottom: 140 }),
        })
      }
      fireEvent.pointerDown(screen.getByTestId('timeline-trim-0'), { clientX: 200, button: 0 })
      fireEvent.pointerMove(window, { clientX: 300 })
      fireEvent.pointerUp(window, { clientX: 300 })
      expect(onUpdate).toHaveBeenCalledWith(expect.objectContaining({
        durationSec: 10,
        slots: expect.arrayContaining([expect.objectContaining({ slot_id: 's1', end_sec: 6 })]),
      }))

      onUpdate.mockClear()
      fireEvent.pointerDown(screen.getByTestId('timeline-slot-0'), { clientX: 150, clientY: 50, button: 0 })
      fireEvent.pointerMove(window, { clientX: 400, clientY: 50 })
      expect(screen.getByTestId('timeline-drop-indicator')).toBeInTheDocument()
      fireEvent.pointerUp(window, { clientX: 400, clientY: 50 })
      expect(onUpdate).toHaveBeenCalledWith(expect.objectContaining({
        slots: [
          expect.objectContaining({ slot_id: 's2', start_sec: 0, end_sec: 4 }),
          expect.objectContaining({ slot_id: 's1', start_sec: 4, end_sec: 8 }),
        ],
      }))

      const protoBase = {
        format: 'short' as const, viewCount: 10000, likeCount: 300, likesFormatted: '300 Beğeni',
        globalViewsFormatted: '10K', sourceChannelName: 'Test',
        retentionBadge: 'Test', durationText: '0:20', hookAnalysis: 'Test',
        prototypeHook: 'Hook', viralScore: 90, categoryLabel: 'Shorts',
      }
      render(
        <div>
          <ProtoCard proto={{ ...protoBase, id: 'p1', globalTitle: 'P1', prototypeTitle: 'P1', globalUrl: 'https://www.youtube.com/shorts/p1' }} cloningUrl="https://www.youtube.com/shorts/p1" onOpenStudio={noop} onCloneAsTemplate={noop} />
          <ProtoCard proto={{ ...protoBase, id: 'p2', globalTitle: 'P2', prototypeTitle: 'P2', globalUrl: 'https://www.youtube.com/shorts/p2' }} cloningUrl="https://www.youtube.com/shorts/p1" onOpenStudio={noop} onCloneAsTemplate={noop} />
        </div>,
      )
      const busyBtn = screen.getByRole('button', { name: 'Çıkarılıyor...' }) as HTMLButtonElement
      const idleBtn = screen.getByRole('button', { name: 'Yapıyı Sök' }) as HTMLButtonElement
      expect(busyBtn.disabled).toBe(true)
      expect(idleBtn.disabled).toBe(true)
    } finally {
      vi.stubGlobal('Audio', origAudio)
    }
  })

  it('Aşama 5: Gemini Stüdyo TTS rozeti, sağ-tık Sığdır temizliği, HUD geçis/efekt testi ve canlı @keyframes sınıfları', () => {
    expect(DEFAULT_VOICES.some((v) => v.voice_id === 'gemini:Kore:shorts_energetic')).toBe(true)
    const sfxPlaySpy = vi.fn(() => Promise.resolve())
    const origPlay = HTMLMediaElement.prototype.play
    HTMLMediaElement.prototype.play = sfxPlaySpy

    function A5Studio() {
      const [tpl, setTpl] = useState<ChannelShortsTemplate>({
        ...baseTemplate,
        durationSec: 10,
        audioPath: 'cache_audio/gem.wav',
        voiceId: 'gemini:Kore:shorts_energetic',
        slots: [
          { slot_id: 's1', label: '#1 Kanca', media_type: 'image', media_path: 'a.png', start_sec: 0, end_sec: 5, layout: 'fullscreen', transition: 'whip', motionEffect: 'zoom_in', sfx: 'whoosh' },
          { slot_id: 's2', label: '#2 Sonuç', media_type: 'image', media_path: 'b.png', start_sec: 5, end_sec: 10, layout: 'fullscreen', transition: 'fade_black', motionEffect: 'pulse', sfx: 'impact' },
        ],
      })
      return (
        <ShortsProductionStudio
          template={tpl}
          voices={DEFAULT_VOICES}
          ttsMode="gemini_tts"
          topic=""
          isAnalyzing={false}
          isRendering={false}
          onTopicChange={noop}
          onBack={noop}
          onUpdate={(patch) => setTpl((cur) => ({ ...cur, ...patch }))}
          onPickSlotMedia={noop}
          onClearSlotMedia={noop}
          onAnalyze={noop}
          onRender={noop}
        />
      )
    }

    try {
      render(<A5Studio />)
      expect(screen.getByText('Stüdyo TTS Hazır')).toBeInTheDocument()
      expect(screen.getByText('Stüdyo TTS Hazır (%100)')).toBeInTheDocument()

      const hud = screen.getByTestId('studio-preview-hud')
      expect(hud.textContent).not.toContain('Dolgu')
      expect(screen.queryByRole('button', { name: 'Sığdır' })).toBeNull()

      fireEvent.contextMenu(screen.getByTestId('studio-preview-canvas'))
      expect(screen.getByRole('button', { name: 'Sığdır' })).toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Dolgu' })).toBeInTheDocument()
      fireEvent.click(screen.getByRole('button', { name: /Geçiş & Efekt/i }))
      expect(screen.getByTestId('studio-context-popover').getAttribute('data-popover-kind')).toBe('cut')

      fireEvent.click(screen.getByTestId('timeline-cut-1'))
      expect(screen.getByTestId('studio-fx-stage').className).toContain('st-tr-fade-black')
      expect(screen.getByTestId('studio-fx-stage').className).not.toContain('st-mot-pulse')
      expect(screen.getByTestId('studio-mot-stage').className).toContain('st-mot-pulse')
      expect(screen.getByTestId('studio-mot-stage').className).not.toContain('st-tr-fade-black')
      expect(sfxPlaySpy).not.toHaveBeenCalled()

      fireEvent.click(screen.getByRole('button', { name: '▶ Önizlemede Test Et' }))
      fireEvent.contextMenu(screen.getByTestId('timeline-ruler'))
      expect(screen.getByTestId('studio-context-popover').getAttribute('data-popover-kind')).toBe('timeline')
      fireEvent.click(screen.getByRole('button', { name: '2x Detay' }))
      expect(screen.getByText('2.0x')).toBeInTheDocument()
      fireEvent.contextMenu(screen.getByTestId('timeline-ruler'))
      fireEvent.click(screen.getByRole('button', { name: 'Ekrana Sığdır (1x)' }))
      expect(screen.getByText('1.0x')).toBeInTheDocument()
      fireEvent.click(screen.getByTestId('studio-hud-fx-btn'))
      expect(screen.getByTestId('studio-context-popover').getAttribute('data-popover-kind')).toBe('cut')
      fireEvent.click(screen.getByTestId('studio-hud-test-fx'))
      expect(screen.getByTestId('studio-fx-stage').className).toContain('st-tr-fade-black')
      expect(screen.getByTestId('studio-mot-stage').className).toContain('st-mot-pulse')
    } finally {
      HTMLMediaElement.prototype.play = origPlay
    }
  })

  it('Aşama 6.1: Tam genişlik NLE timeline, odak çekmece genişliği, CSS animasyon ayrımı ve kaynak video katmansız oynatma', () => {
    window.localStorage.removeItem('hustler_studio_rail_w_v3')
    try {
      const { container } = render(
        <ShortsProductionStudio
          template={{
            ...baseTemplate,
            id: 'tpl_a6',
            filePath: 'renders/ref.mp4',
            mode: 'broll',
            durationSec: 12,
            slots: [
              { slot_id: 's1', label: 'Kanca', media_type: 'image', media_path: 'a.png', start_sec: 0, end_sec: 5, layout: 'fullscreen', transition: 'whip', motionEffect: 'zoom_in' },
              { slot_id: 's2', label: 'Çözüm', media_type: 'image', media_path: 'b.png', start_sec: 5, end_sec: 12, layout: 'fullscreen', transition: 'fade_black', motionEffect: 'pulse' },
            ],
          }}
          voices={DEFAULT_VOICES}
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

      const drawer = screen.getByTestId('studio-focus-drawer')
      expect(drawer.style.width).toBe('420px')
      expect(drawer.style.maxWidth).toBe('64vw')
      expect(screen.getByTitle('Metni Sahnelere Dağıt').textContent).toBe('Dağıt')

      const studioRoot = screen.getByTestId('shorts-production-studio')
      const resizer = screen.getByTestId('studio-timeline-resizer')
      const timeline = screen.getByTestId('studio-timeline')
      expect(resizer.className).toContain('w-full')
      expect(timeline.className).toContain('w-full')
      expect(resizer.parentElement).toBe(studioRoot)
      expect(timeline.parentElement).toBe(studioRoot)

      fireEvent.click(screen.getByTestId('timeline-slot-1'))
      fireEvent.click(screen.getByTestId('studio-hud-test-fx'))

      expect(screen.getByTestId('studio-fx-stage').className).toContain('st-tr-fade-black')
      expect(screen.getByTestId('studio-fx-stage').className).not.toContain('st-mot-pulse')
      expect(screen.getByTestId('studio-mot-stage').className).toContain('st-mot-pulse')
      expect(screen.getByTestId('studio-mot-stage').className).not.toContain('st-tr-fade-black')
      expect(container.querySelector('video')).toBeNull()
    } finally {
      window.localStorage.removeItem('hustler_studio_rail_w_v3')
    }
  })

  it('Aşama 7.1: ToastContainer top-14 right-4 konumunda render edilir, DISCOVERY_DEGRADED elle ve 6000ms zamanlayıcıyla kapanır', () => {
    useFlowStore.setState({ toasts: [] })
    vi.useFakeTimers()
    const { unmount } = render(<ToastContainer />)
    try {
      act(() => {
        useFlowStore.getState().addToast({
          id: 't_deg_manual',
          title: 'Keşif Yedeği',
          message: 'Arama geçici yedeğe alındı.',
          code: 'DISCOVERY_DEGRADED',
          status: 200,
        })
      })
      const containerEl = screen.getByTestId('toast-container')
      expect(containerEl.className).toContain('top-14')
      expect(containerEl.className).toContain('right-4')
      expect(containerEl.className).not.toContain('bottom-9')
      expect(screen.getByTestId('toast-t_deg_manual')).toBeInTheDocument()

      fireEvent.click(screen.getByTestId('toast-close-t_deg_manual'))
      expect(screen.queryByTestId('toast-t_deg_manual')).toBeNull()

      act(() => {
        useFlowStore.getState().addToast({
          id: 't_deg_auto',
          title: 'Uyarı',
          message: 'Otomatik kapanmalı.',
          code: 'DISCOVERY_DEGRADED',
          status: 200,
        })
        useFlowStore.getState().addToast({
          id: 't_info_auto',
          title: 'Bilgi',
          message: 'Durum 200 bildirim.',
          code: 'NOTIFICATION',
          status: 200,
        })
        useFlowStore.getState().addToast({
          id: 't_fatal_stay',
          title: 'Kritik Hata',
          message: 'Kalıcı hata mesajı.',
          code: 'FATAL_ERR',
          status: 500,
        })
      })

      expect(screen.getByTestId('toast-t_deg_auto')).toBeInTheDocument()
      expect(screen.getByTestId('toast-t_info_auto')).toBeInTheDocument()
      expect(screen.getByTestId('toast-t_fatal_stay')).toBeInTheDocument()

      act(() => {
        vi.advanceTimersByTime(6050)
      })
      expect(screen.queryByTestId('toast-t_deg_auto')).toBeNull()
      expect(screen.queryByTestId('toast-t_info_auto')).toBeNull()
      expect(screen.getByTestId('toast-t_fatal_stay')).toBeInTheDocument()
    } finally {
      unmount()
      act(() => {
        useFlowStore.setState({ toasts: [] })
      })
      vi.useRealTimers()
    }
  })

  it('Aşama 7.2: Aydınlık sistem stüdyosu 48px ikon rail, tek odak paneli, çentiksiz monitör, sticky timeline & kısayol popover', async () => {
    const proxyMock = vi.fn(async (): Promise<ProxyResponse> => ({ status: 200, body: { audio_path: 'cache_audio/p.mp3', tts_mode: 'edge_tts' } }))
    setIpcClient({ proxyRequest: proxyMock } as unknown as FlowIpcClient)
    const origAudio = globalThis.Audio
    vi.stubGlobal('Audio', class { onended: (() => void) | null = null; play = vi.fn(() => Promise.resolve()); pause = vi.fn() })
    const onUpdate = vi.fn()

    try {
      render(
        <ShortsProductionStudio
          template={{
            ...baseTemplate,
            id: 'tpl_cloned_99',
            title: 'Klonlanan Şablon',
            durationSec: 16,
            slots: [
              { slot_id: 's16', label: '#16 Kapanış', media_type: 'image', media_path: '', start_sec: 0, end_sec: 16, layout: 'fullscreen', transition: 'whip', motionEffect: 'zoom_in' },
            ],
          }}
          availableTemplates={[baseTemplate]}
          onBindTemplate={noop}
          voices={DEFAULT_VOICES}
          channelAssets={[{ id: 'ast_72', channel_id: 'ch_1', asset_kind: 'broll_image', label: 'Koyu Stüdyo Kare', tags: [], file_path: 'pool/dark.png', duration_sec: 0, has_audio: false, created_at: 1 }]}
          topic=""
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

      expect(screen.getByTestId('shorts-production-studio').className).toContain('st-studio')
      expect(screen.getByTestId('shorts-production-studio').className).not.toContain('st-cinema')
      expect((screen.getByLabelText('Aktif Şablon') as HTMLSelectElement).value).toBe('tpl_cloned_99')
      expect(screen.getByRole('button', { name: 'Dışa Aktar' }).className).toContain('st-cta')

      const hudText = screen.getByTestId('studio-preview-hud').textContent || ''
      expect(hudText).toContain('Sahne #1 (16s)')
      expect(hudText).not.toContain('#1: #16')
      const canvasEl = screen.getByTestId('studio-preview-canvas')
      expect(canvasEl.querySelector('div.w-16.h-3\\.5.rounded-full')).toBeNull()

      fireEvent.click(screen.getByRole('button', { name: 'Sesi Önizle' }))
      await waitFor(() => expect(proxyMock).toHaveBeenCalledWith('POST', '/api/v1/channels/tts-preview', expect.anything()))

      const rail = screen.getByTestId('studio-icon-rail')
      expect(rail).toBeInTheDocument()
      fireEvent.click(screen.getByRole('button', { name: 'Sahne' }))
      expect(screen.getByText('AI Görsel Prompt')).toBeInTheDocument()
      expect(screen.queryByPlaceholderText('Senaryo metni...')).toBeNull()

      fireEvent.click(screen.getByRole('button', { name: 'Havuz' }))
      fireEvent.click(screen.getByTestId('pool-assign-ast_72'))
      expect(onUpdate).toHaveBeenLastCalledWith({
        slots: [expect.objectContaining({ slot_id: 's16', media_path: 'pool/dark.png', media_type: 'image' })],
      })

      fireEvent.click(screen.getByRole('button', { name: 'Paket' }))
      expect(screen.getByRole('button', { name: '.SRT Altyazı İndir' })).toBeInTheDocument()
      fireEvent.click(screen.getByRole('button', { name: 'Paket' }))
      expect(screen.queryByTestId('studio-focus-drawer')).toBeNull()

      fireEvent.contextMenu(canvasEl)
      fireEvent.click(screen.getByRole('button', { name: 'Altyazı Ayarları ▸' }))
      expect(screen.getByTestId('studio-context-popover').getAttribute('data-popover-kind')).toBe('subtitle')

      const stickyLabels = screen.getAllByTestId('timeline-sticky-label')
      expect(stickyLabels).toHaveLength(6)
      expect(stickyLabels[0].className).toContain('sticky')
      expect(stickyLabels[0].className).toContain('left-0')
    } finally {
      vi.stubGlobal('Audio', origAudio)
      resetIpcClient()
    }
  })

  it('Aşama 8: AiMessageRenderer yapısal Markdown, HustlerAiWidget Kısa/Detaylı, Shift+Enter, followups ve StudioScriptTab fikir toggle', async () => {
    const invokeMock = vi.mocked(invoke).mockResolvedValue(undefined)
    invokeMock.mockClear()

    render(
      <AiMessageRenderer
        text={'### Özet\n- **Kanca:** İlk `2sn` içinde vurgu.\n1. Kesimi hızlandır.\n```prompt\nDark studio portrait\n```'}
      />,
    )
    expect(screen.getByRole('heading', { name: 'Özet' })).toBeInTheDocument()
    expect(screen.getByText('Kanca:').tagName).toBe('STRONG')
    expect(screen.getByText('2sn').tagName).toBe('CODE')
    expect(screen.getByText('Kesimi hızlandır.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Kopyala' }))
    await waitFor(() => expect(invokeMock).toHaveBeenCalledWith('copy_text_native', { text: 'Dark studio portrait' }))

    const chatPayloads: unknown[] = []
    const proxyMock = vi.fn(async (method: string, route: string, body?: unknown): Promise<ProxyResponse> => {
      if (method === 'GET' && route.startsWith('/api/v1/channels/ai-chat')) {
        return { status: 200, body: { channel_id: 'ch_8', chat_json: JSON.stringify([{ id: 't8', title: 'Sohbet', updatedAt: 1, messages: [{ sender: 'ai', text: 'Hazır.' }] }]) } }
      }
      if (method === 'POST' && route === '/api/v1/pipeline/chat') {
        chatPayloads.push(body)
        return {
          status: 200,
          body: {
            reply: '### Aksiyonlar\n- **Tempoyu Artır:** 1.8 sn kesim.',
            provider: 'gemini-2.5-flash',
            followups: ['3 Kanca Öner', 'Ritim Analizi Yap'],
          },
        }
      }
      return { status: 200, body: {} }
    })
    setIpcClient({ proxyRequest: proxyMock } as unknown as FlowIpcClient)
    useFlowStore.setState({ activeChannelId: 'ch_8' })
    const { unmount: unmountWidget } = render(<HustlerAiWidget isOpen />)

    try {
      await waitFor(() => expect(screen.getByText('Hazır.')).toBeInTheDocument())

      const ta = screen.getByPlaceholderText('Hustler AI ile konuşun...')
      fireEvent.change(ta, { target: { value: 'İlk satır' } })
      fireEvent.keyDown(ta, { key: 'Enter', shiftKey: true })
      expect(chatPayloads).toHaveLength(0)

      fireEvent.keyDown(ta, { key: 'Enter', shiftKey: false })
      await waitFor(() => expect(chatPayloads).toHaveLength(1))
      expect(chatPayloads[0]).toMatchObject({ message: 'İlk satır', detail_level: 'concise' })
      await waitFor(() => expect(screen.getByTestId('ai-followups')).toBeInTheDocument())

      fireEvent.click(screen.getByRole('button', { name: 'Detaylı' }))
      fireEvent.click(screen.getByRole('button', { name: '3 Kanca Öner' }))
      await waitFor(() => expect(chatPayloads).toHaveLength(2))
      expect(chatPayloads[1]).toMatchObject({ message: '3 Kanca Öner', detail_level: 'detailed' })
      await waitFor(() => expect(screen.getByTestId('ai-followups')).toBeInTheDocument())

      const copyMsgs = screen.getAllByRole('button', { name: 'Mesajı Kopyala' })
      invokeMock.mockClear()
      fireEvent.click(copyMsgs[copyMsgs.length - 1])
      await waitFor(() => expect(invokeMock).toHaveBeenCalledWith('copy_text_native', { text: '### Aksiyonlar\n- **Tempoyu Artır:** 1.8 sn kesim.' }))

      unmountWidget()
      render(
        <ShortsProductionStudio
          template={baseTemplate}
          voices={DEFAULT_VOICES}
          topic=""
          compatibleIdeas={[{ id: 'i1', title: 'Fikir Bir', hook: 'Kanca', viralScore: 95, viewsText: '100K' }]}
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
      expect(screen.queryByText('Fikir Bir')).toBeNull()
      fireEvent.click(screen.getByTitle('Fikir Listesi'))
      expect(screen.getByText('Fikir Bir')).toBeInTheDocument()
      fireEvent.click(screen.getByTitle('Fikir Listesi'))
      expect(screen.queryByText('Fikir Bir')).toBeNull()
    } finally {
      resetIpcClient()
      useFlowStore.setState({ activeChannelId: null })
    }
  })

  it('Aşama 9: Aydınlık beyaz sistem stüdyosu (.st-studio), 420px çekmece, sade header (? yok) ve insan dili HUD', () => {
    window.localStorage.setItem('hustler_studio_rail_w', '260')
    window.localStorage.removeItem('hustler_studio_rail_w_v3')
    try {
      render(
        <ShortsProductionStudio
          channelName="Teknoloji Kanalım"
          template={{
            ...baseTemplate,
            id: 'tpl_a9',
            title: 'Aydınlık Stüdyo',
            mode: 'broll',
            hasOriginalAudio: true,
            durationSec: 12,
            slots: [
              { slot_id: 's1', label: 'Kanca', media_type: 'image', media_path: '', start_sec: 0, end_sec: 0.9, layout: 'fullscreen', transition: 'zoom', motionEffect: 'zoom_in' },
              { slot_id: 's2', label: 'Çözüm', media_type: 'image', media_path: 'b.png', start_sec: 0.9, end_sec: 12, layout: 'fullscreen' },
            ],
          }}
          availableTemplates={[baseTemplate]}
          onBindTemplate={noop}
          voices={DEFAULT_VOICES}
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

      const root = screen.getByTestId('shorts-production-studio')
      expect(root.className).toContain('st-studio')
      expect(root.className).not.toContain('st-cinema')

      const drawer = screen.getByTestId('studio-focus-drawer')
      expect(drawer.style.width).toBe('420px')
      expect(screen.queryByText('B-Roll • Temiz İskelet')).toBeNull()
      expect(screen.queryByText('Orijinal Ses Aktif')).toBeNull()

      expect(screen.queryByRole('heading', { level: 1 })).toBeNull()
      expect(screen.queryByRole('button', { name: 'Klavye Kısayolları' })).toBeNull()
      expect(screen.getByRole('button', { name: 'Geri' })).toBeInTheDocument()
      expect(screen.getByLabelText('Aktif Şablon')).toBeInTheDocument()

      fireEvent.keyDown(window, { key: '?' })
      expect(screen.getByTestId('studio-context-popover').getAttribute('data-popover-kind')).toBe('shortcuts')
      fireEvent.keyDown(window, { key: 'Escape' })
      expect(screen.queryByTestId('studio-context-popover')).toBeNull()

      const hud = screen.getByTestId('studio-preview-hud')
      const hudText = hud.textContent || ''
      expect(hudText).toContain('Sahne #1 (0.9s)')
      expect(hudText).toContain('▶ Efekt')
      expect(hudText).not.toContain('ZOOM_IN')
      expect(hudText).not.toContain('FULLSCREEN')
      expect(hudText).not.toContain('ZOOM')

      fireEvent.click(screen.getByTestId('studio-hud-fx-btn'))
      expect(screen.getByTestId('studio-context-popover').getAttribute('data-popover-kind')).toBe('cut')
    } finally {
      window.localStorage.removeItem('hustler_studio_rail_w')
      window.localStorage.removeItem('hustler_studio_rail_w_v3')
    }
  })

  it('Aşama 10: Pointer NLE sol/sağ kırpma, Havuz->Timeline değiştir/ekle, temiz filmstrip ve altyazı/BGM sürükleme', () => {
    function A10Studio() {
      const [tpl, setTpl] = useState<ChannelShortsTemplate>({
        ...baseTemplate,
        durationSec: 10,
        bgmPath: 'pool/beat.mp3',
        audioMix: { template: 80, voice: 100, speed: 1, bgm: 35, sfx: 80, bgm_offset_sec: 0 },
        slots: [
          { slot_id: 's1', label: 'Kanca', media_type: 'image', media_path: 'pool/broll_image_Ekran_g_r_nt_s_2026.png', start_sec: 0, end_sec: 4, layout: 'fullscreen', subtitle: 'Alt 1' },
          { slot_id: 's2', label: 'broll_image_Ekran_g_r_nt_s_2.png', media_type: 'image', media_path: 'pool/img2.png', start_sec: 4, end_sec: 10, layout: 'fullscreen', subtitle: 'Alt 2' },
        ],
        subtitleCues: [
          { index: 1, start_sec: 0, end_sec: 4, text: 'Alt 1' },
          { index: 2, start_sec: 4, end_sec: 10, text: 'Alt 2' },
        ],
      })
      return (
        <ShortsProductionStudio
          template={tpl}
          voices={DEFAULT_VOICES}
          channelAssets={[
            { id: 'ast_p1', channel_id: 'ch_1', asset_kind: 'broll_image', label: 'Yeni Kare', tags: [], file_path: 'pool/new_img.png', duration_sec: 0, has_audio: false, created_at: 1 },
            { id: 'ast_p2', channel_id: 'ch_1', asset_kind: 'broll_video', label: 'Ara Klip', tags: [], file_path: 'pool/cutaway.mp4', duration_sec: 3, has_audio: false, created_at: 2 },
          ]}
          topic=""
          isAnalyzing={false}
          isRendering={false}
          onTopicChange={noop}
          onBack={noop}
          onUpdate={(patch) => setTpl((p) => ({ ...p, ...patch }))}
          onPickSlotMedia={noop}
          onClearSlotMedia={noop}
          onAnalyze={noop}
          onRender={noop}
        />
      )
    }

    render(<A10Studio />)
    fireEvent.click(screen.getByRole('button', { name: 'Havuz' }))

    const slot0 = screen.getByTestId('timeline-slot-0')
    const slot1 = screen.getByTestId('timeline-slot-1')
    const poolCard1 = screen.getByTestId('pool-assign-ast_p1')
    expect(slot0.getAttribute('draggable')).toBeNull()
    expect(poolCard1.getAttribute('draggable')).toBeNull()

    expect(slot0.textContent).toContain('#1 Kanca')
    expect(slot0.textContent).toContain('GÖRSEL')
    expect(slot0.textContent).not.toContain('broll_image_Ekran')
    expect(slot0.getAttribute('title')).toContain('broll_image_Ekran_g_r_nt_s_2026.png')
    expect(slot1.textContent).toContain('#2 Sahne')

    const trackEl = slot0.parentElement
    const gridEl = trackEl?.parentElement
    if (gridEl) {
      Object.defineProperty(gridEl, 'getBoundingClientRect', {
        value: () => ({ left: 0, top: 0, width: 496, height: 180, right: 496, bottom: 180 }),
      })
    }
    if (trackEl) {
      Object.defineProperty(trackEl, 'getBoundingClientRect', {
        value: () => ({ left: 96, top: 20, width: 400, height: 40, right: 496, bottom: 60 }),
      })
    }

    fireEvent.pointerDown(screen.getByTestId('timeline-trim-left-0'), { clientX: 100, button: 0 })
    fireEvent.pointerMove(window, { clientX: 140 })
    expect(screen.getByTestId('timeline-trim-live').textContent).toBe('3.0s')
    fireEvent.pointerUp(window, { clientX: 140 })
    expect(screen.getByTestId('studio-timeline').textContent).toContain('9s')

    fireEvent.pointerDown(poolCard1, { clientX: 30, clientY: 120, button: 0 })
    fireEvent.pointerMove(window, { clientX: 360, clientY: 40 })
    expect(screen.getByTestId('timeline-slot-1').className).toContain('ring-sky-500')
    expect(screen.getByTestId('timeline-drag-ghost').textContent).toContain('Değiştir:')
    fireEvent.pointerUp(window, { clientX: 360, clientY: 40 })
    expect(screen.getByTestId('timeline-slot-1').getAttribute('title')).toContain('new_img.png')

    fireEvent.pointerDown(screen.getByTestId('pool-assign-ast_p2'), { clientX: 30, clientY: 150, button: 0 })
    fireEvent.pointerMove(window, { clientX: 104, clientY: 40 })
    expect(screen.getByTestId('timeline-drop-indicator')).toBeInTheDocument()
    expect(screen.getByTestId('timeline-drag-ghost').textContent).toContain('+ Ekle:')
    fireEvent.pointerUp(window, { clientX: 104, clientY: 40 })
    expect(screen.getByTestId('timeline-slot-0').textContent).toContain('Ara Klip')
    expect(screen.getByTestId('timeline-slot-0').textContent).toContain('VİDEO')
    expect(screen.getByTestId('timeline-slot-2')).toBeInTheDocument()

    fireEvent.pointerDown(screen.getByTestId('timeline-cue-trim-0'), { clientX: 120, button: 0 })
    fireEvent.pointerMove(window, { clientX: 160 })
    fireEvent.pointerUp(window, { clientX: 160 })

    fireEvent.doubleClick(screen.getByTestId('timeline-cue-1'))
    expect(screen.getByTestId('studio-context-popover').getAttribute('data-popover-kind')).toBe('subtitle')

    fireEvent.pointerDown(screen.getByTestId('timeline-track-bgm'), { clientX: 150, button: 0 })
    fireEvent.pointerMove(window, { clientX: 185 })
    expect(screen.getByTestId('timeline-bgm-offset').textContent).toBe('Ofset: +3.5s')
    fireEvent.pointerUp(window, { clientX: 185 })
    expect(screen.getByTestId('timeline-bgm-offset').textContent).toBe('Ofset: +3.5s')
  })

  it('Aşama 11: StudioSceneControls Zoom/Hız/X-Y/Ses/Altyazı, Kaynak Klibe Dön, Videoyu Yeniden Sök ve canlı önizleme transform', async () => {
    const proxyMock = vi.fn(async (method: string, route: string): Promise<ProxyResponse> => {
      if (method === 'POST' && route.endsWith('/deconstruct')) {
        return {
          status: 200,
          body: {
            extracted_cuts: 1,
            transcript_found: true,
            template: {
              id: 'tpl_1',
              title: 'Sökülen Şablon',
              base_video_path: 'assets/source.mp4',
              duration_sec: 6,
              narration_script: 'Sökülen konuşma',
              slots: [{ slot_id: 'slot_1', label: '#1 Sökülen', media_type: 'video', media_path: 'assets/source.mp4', start_sec: 0, end_sec: 6, layout: 'fullscreen', scale: 100, cropX: 50, cropY: 50, clipSpeed: 1, clipVolume: 100, subtitle: 'Sökülen konuşma' }],
              subtitle_cues: [{ index: 1, start_sec: 0, end_sec: 6, text: 'Sökülen konuşma' }],
            },
          },
        }
      }
      return { status: 200, body: {} }
    })
    setIpcClient({ proxyRequest: proxyMock } as unknown as FlowIpcClient)

    function A11Studio() {
      const [tpl, setTpl] = useState<ChannelShortsTemplate>({
        ...baseTemplate,
        filePath: 'assets/source.mp4',
        durationSec: 6,
        slots: [
          {
            slot_id: 's1',
            label: '#1 Kanca',
            media_type: 'image',
            media_path: 'pool/alt.png',
            start_sec: 0,
            end_sec: 6,
            source_start_sec: 1.5,
            source_end_sec: 7.5,
            layout: 'fullscreen',
            scale: 100,
            cropX: 50,
            cropY: 50,
            clipSpeed: 1,
            clipVolume: 100,
            subtitle: 'Eski alt',
          },
        ],
        subtitleCues: [{ index: 1, start_sec: 0, end_sec: 6, text: 'Eski alt' }],
      })
      return (
        <ShortsProductionStudio
          template={tpl}
          voices={DEFAULT_VOICES}
          topic=""
          isAnalyzing={false}
          isRendering={false}
          onTopicChange={noop}
          onBack={noop}
          onUpdate={(patch) => setTpl((p) => ({ ...p, ...patch }))}
          onPickSlotMedia={noop}
          onClearSlotMedia={noop}
          onAnalyze={noop}
          onRender={noop}
        />
      )
    }

    try {
      render(<A11Studio />)
      fireEvent.click(screen.getByRole('button', { name: 'Sahne' }))

      expect(screen.getByTestId('studio-scene-controls')).toBeInTheDocument()
      fireEvent.change(screen.getByLabelText('Sahne Zoom'), { target: { value: '140' } })
      fireEvent.change(screen.getByLabelText('Yatay X'), { target: { value: '25' } })
      fireEvent.change(screen.getByLabelText('Dikey Y'), { target: { value: '75' } })

      const img = screen.getByAltText('#1 Kanca') as HTMLImageElement
      expect(img.style.objectPosition).toBe('25% 75%')
      expect(img.style.transform).toBe('scale(1.4)')

      fireEvent.click(screen.getByTestId('scene-reset-frame-btn'))
      expect(img.style.objectPosition).toBe('50% 50%')
      expect(img.style.transform).toBe('')

      fireEvent.change(screen.getByLabelText('Sahne Altyazısı'), { target: { value: 'Yeni Senkron Altyazı' } })
      expect(screen.getByTestId('studio-subtitle-overlay').textContent).toContain('YENİ')

      fireEvent.change(screen.getByLabelText('Sahne Sesi'), { target: { value: '0' } })
      fireEvent.change(screen.getByLabelText('Sahne Hızı'), { target: { value: '1.5' } })

      fireEvent.click(screen.getByTestId('scene-restore-source-btn'))
      expect(screen.getByTestId('timeline-slot-0').textContent).toContain('VİDEO')

      fireEvent.click(screen.getByTestId('scene-deconstruct-btn'))
      await waitFor(() => expect(proxyMock).toHaveBeenCalledWith('POST', '/api/v1/channels/ch_1/templates/tpl_1/deconstruct', undefined))
      await waitFor(() => expect(screen.getByLabelText<HTMLTextAreaElement>('Sahne Altyazısı').value).toBe('Sökülen konuşma'))
    } finally {
      resetIpcClient()
    }
  })

  it('Aşama 11.3: hasOrigAudio=false iken SlotPreview <video> sessiz olur ve slot.media_path varken arka plan videoRef yankı yapmaz', () => {
    const { container, rerender } = render(
      <ShortsProductionStudio
        template={{
          ...baseTemplate,
          filePath: 'assets/source.mp4',
          hasOriginalAudio: false,
          slots: [
            { slot_id: 's1', label: '#1 Klip', media_type: 'video', media_path: 'assets/source.mp4', start_sec: 0, end_sec: 5, layout: 'fullscreen', clipVolume: 100 },
          ],
        }}
        voices={DEFAULT_VOICES}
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
    const videosMuted = Array.from(container.querySelectorAll('video'))
    expect(videosMuted).toHaveLength(1)
    expect(videosMuted[0].muted).toBe(true)

    rerender(
      <ShortsProductionStudio
        template={{
          ...baseTemplate,
          filePath: 'assets/source.mp4',
          hasOriginalAudio: true,
          audioMix: { template: 80, voice: 100, speed: 1 },
          slots: [
            { slot_id: 's1', label: '#1 Klip', media_type: 'video', media_path: 'assets/source.mp4', start_sec: 0, end_sec: 5, layout: 'fullscreen', clipVolume: 100 },
          ],
        }}
        voices={DEFAULT_VOICES}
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
    const videosEchoGuard = Array.from(container.querySelectorAll('video'))
    expect(videosEchoGuard).toHaveLength(1)
    expect(videosEchoGuard[0].muted).toBe(true)
  })

  it('Aşama 12: Model seçici + Auto hover tooltip, rozetsiz Hustler AI, görünmez sınırlar, 820px sol panel ve temiz fikir seçimi', async () => {
    const proxyMock = vi.fn(async (method: string): Promise<ProxyResponse> => {
      if (method === 'GET') return { status: 200, body: { chat_json: '' } }
      return { status: 200, body: { reply: '### Özet\n- **Tamam:** Hazır.', routed_mode: 'deep', followups: [] } }
    })
    setIpcClient({ proxyRequest: proxyMock } as unknown as FlowIpcClient)

    const { unmount: unmountAi } = render(<HustlerAiWidget isOpen />)
    try {
      expect(screen.queryByText(/Gemini 2\.5/i)).toBeNull()
      expect(screen.getByText('Hustler AI')).toBeInTheDocument()

      vi.useFakeTimers()
      try {
        const picker = screen.getByTestId('ai-model-picker')
        fireEvent.mouseEnter(picker)
        act(() => {
          vi.advanceTimersByTime(350)
        })
        expect(screen.getByTestId('ai-auto-tooltip').textContent).toContain('Auto Modu:')
        fireEvent.mouseLeave(picker)
        expect(screen.queryByTestId('ai-auto-tooltip')).toBeNull()
      } finally {
        vi.useRealTimers()
      }

      fireEvent.click(screen.getByTestId('ai-model-picker'))
      fireEvent.click(screen.getByRole('menuitem', { name: /Derin Analiz/i }))
      fireEvent.change(screen.getByPlaceholderText('Hustler AI ile konuşun...'), { target: { value: 'Kanca stratejisi' } })
      fireEvent.click(screen.getByTitle('Send'))

      await waitFor(() =>
        expect(proxyMock).toHaveBeenCalledWith(
          'POST',
          '/api/v1/pipeline/chat',
          expect.objectContaining({ model_mode: 'deep' }),
        ),
      )
    } finally {
      unmountAi()
      resetIpcClient()
    }

    const origWidth = window.innerWidth
    Object.defineProperty(window, 'innerWidth', { value: 1440, configurable: true })
    window.localStorage.removeItem('hustler_studio_rail_w_v3')
    const topicSpy = vi.fn()
    try {
      render(
        <ShortsProductionStudio
          template={baseTemplate}
          voices={DEFAULT_VOICES}
          compatibleIdeas={[
            {
              id: 'idea_meta',
              title: 'Gece Uyku Hikayesi',
              hook: 'SleepNomad • 200:02 (Video 16:9)',
              viralScore: 95,
              viewsText: '50K',
            },
          ]}
          topic=""
          isAnalyzing={false}
          isRendering={false}
          onTopicChange={topicSpy}
          onBack={noop}
          onUpdate={noop}
          onPickSlotMedia={noop}
          onClearSlotMedia={noop}
          onAnalyze={noop}
          onRender={noop}
        />,
      )

      const tlResizer = screen.getByTestId('studio-timeline-resizer')
      expect(tlResizer.textContent).toBe('')

      const drawer = screen.getByTestId('studio-focus-drawer')
      expect(drawer.style.width).toBe('420px')
      expect(drawer.style.maxWidth).toBe('64vw')

      const leftResizer = screen.getByTestId('studio-left-resizer')
      fireEvent.mouseDown(leftResizer, { clientX: 420 })
      fireEvent.mouseMove(window, { clientX: 920 })
      fireEvent.mouseUp(window)
      expect(drawer.style.width).toBe('820px')

      fireEvent.doubleClick(leftResizer)
      expect(drawer.style.width).toBe('420px')

      fireEvent.click(screen.getByRole('button', { name: /1 Fikir/i }))
      fireEvent.click(screen.getByText('Gece Uyku Hikayesi'))
      expect(topicSpy).toHaveBeenCalledWith('Gece Uyku Hikayesi')
    } finally {
      Object.defineProperty(window, 'innerWidth', { value: origWidth, configurable: true })
      window.localStorage.removeItem('hustler_studio_rail_w_v3')
    }
  })

  it('Aşama 13: Timeline Çoğalt / + Sahne, Ctrl+C/V/D/Z sahne panosu ve Tam Metrikli StudioTemplateDnaCard', async () => {
    const proxyMock = vi.fn(async (): Promise<ProxyResponse> => ({ status: 200, body: { status: 'ok' } }))
    setIpcClient({ proxyRequest: proxyMock } as unknown as FlowIpcClient)

    function A13Studio() {
      const [tpl, setTpl] = useState<ChannelShortsTemplate>({
        ...baseTemplate,
        channelId: 'ch_13',
        durationSec: 6,
        slots: [
          { slot_id: 's1', label: '#1 Kanca', media_type: 'video', media_path: 'a.mp4', start_sec: 0, end_sec: 3, layout: 'fullscreen', transition: 'whip_left', sfx: 'whoosh', subtitle: 'İlk kanca' },
          { slot_id: 's2', label: '#2 Gövde', media_type: 'image', media_path: 'b.png', start_sec: 3, end_sec: 6, layout: 'fullscreen', transition: 'zoom', sfx: 'impact', subtitle: 'Gövde' },
        ],
        subtitleCues: [
          { index: 1, start_sec: 0, end_sec: 3, text: 'İlk kanca' },
          { index: 2, start_sec: 3, end_sec: 6, text: 'Gövde' },
        ],
        templateDna: {
          cuts_count: 2,
          min_cut_sec: 1.8,
          avg_cut_sec: 2.1,
          max_cut_sec: 2.4,
          wpm: 168,
          cps: 14.5,
          words_per_cue: 2,
          avg_words_per_cue: 2.2,
          avg_cue_duration_sec: 1.35,
          dominant_transition: 'whip_left',
          transition_counts: { whip_left: 2, zoom: 1 },
          transition_sequence: ['cut', 'whip_left'],
          dominant_sfx: 'whoosh',
          sfx_sequence: ['none', 'whoosh'],
          pacing_label: 'Hızlı',
          caption_font: 'pop',
          caption_color: '#FFE600',
          caption_active_color: '#00F0FF',
          detected_caption_y_pct: 78,
          caption_bg_alpha: 85,
          caption_outline_px: 5,
        },
      })
      return (
        <ShortsProductionStudio
          template={tpl}
          voices={DEFAULT_VOICES}
          topic=""
          isAnalyzing={false}
          isRendering={false}
          onTopicChange={noop}
          onBack={noop}
          onUpdate={(patch) => setTpl((p) => ({ ...p, ...patch }))}
          onPickSlotMedia={noop}
          onClearSlotMedia={noop}
          onAnalyze={noop}
          onRender={noop}
        />
      )
    }

    try {
      render(<A13Studio />)

      fireEvent.click(screen.getByTestId('timeline-actions-btn'))
      fireEvent.click(screen.getByTestId('timeline-dup-btn'))
      expect(screen.getByTestId('timeline-slot-2')).toBeInTheDocument()
      expect(screen.getByTestId('studio-timeline').textContent).toContain('9s')

      fireEvent.click(screen.getByTestId('timeline-actions-btn'))
      fireEvent.click(screen.getByTestId('timeline-add-btn'))
      expect(screen.getByTestId('timeline-slot-3')).toBeInTheDocument()
      expect(screen.getByTestId('studio-timeline').textContent).toContain('11.5s')

      fireEvent.keyDown(window, { key: 'c', ctrlKey: true })
      fireEvent.keyDown(window, { key: 'v', ctrlKey: true })
      expect(screen.getByTestId('timeline-slot-4')).toBeInTheDocument()

      fireEvent.keyDown(window, { key: 'd', ctrlKey: true })
      expect(screen.getByTestId('timeline-slot-5')).toBeInTheDocument()

      fireEvent.keyDown(window, { key: 'z', ctrlKey: true })
      expect(screen.queryByTestId('timeline-slot-5')).toBeNull()

      fireEvent.click(screen.getByRole('button', { name: 'Paket' }))
      const dnaCard = screen.getByTestId('studio-template-dna-card')
      const dnaText = dnaCard.textContent || ''
      expect(dnaText).toContain('168')
      expect(dnaText).toContain('14.5')
      expect(dnaText).toContain('1.35s')
      expect(dnaText).toContain('2 WHPL')

      fireEvent.click(screen.getByTestId('save-channel-dna-btn'))
      await waitFor(() =>
        expect(proxyMock).toHaveBeenCalledWith(
          'POST',
          '/api/v1/channels/ch_13/style-dna',
          expect.objectContaining({ dominant_transition: 'whip_left' }),
        ),
      )
    } finally {
      resetIpcClient()
    }
  })

  it('Aşama 14: proto-threshold-picker baraj seçimi ve create-original-short-btn özgün şablonu Stüdyoda açar', async () => {
    const runDiscoverySpy = vi.fn().mockResolvedValue({ status: 200, body: { results: [] } })
    const proxyMock = vi.fn(async (method: string, route: string) => {
      if (method === 'POST' && route === '/api/v1/channels/ch_14/prototypes/create-original') {
        return {
          status: 201,
          body: {
            applied_channel_dna: true,
            pool_matched_slots: 9,
            ai_mode: 'local',
            template: {
              id: 'tpl_orig_14',
              channel_id: 'ch_14',
              title: 'Kuantum Sıçraması: Perde Arkası',
              base_video_path: '',
              duration_sec: 24,
              mode: 'broll',
              has_original_audio: false,
              narration_script: 'Özgün Türkçe anlatım.',
              slots: [
                { slot_id: 'slot_1', label: '#1 Kanca', media_type: 'video', media_path: 'assets/pool/space.mp4', start_sec: 0, end_sec: 2.5, layout: 'fullscreen', subtitle: 'İlk sahne' },
              ],
            },
          },
        }
      }
      if (method === 'GET' && route.includes('/live-stats')) {
        return {
          status: 200,
          body: {
            live_data: {
              channel_id: 'ch_14',
              channel_name: 'Bilim Lab',
              channel_url: 'https://youtube.com/@bilimlab',
              avatar_url: null,
              description: 'Bilim',
              subscribers: 12000,
              subscribers_formatted: '12K',
              videos: [],
              shorts: [],
              niche_benchmarks: [
                { video_id: 'ext_mid', title: 'Orta Viral', view_count: 15000, like_count: 300, format: 'short', channel_name: 'Dış A', duration: 30 },
                { video_id: 'ext_high', title: 'Yüksek Viral', view_count: 140000, like_count: 5000, format: 'short', channel_name: 'Dış B', duration: 35 },
              ],
              total_fetched_videos: 0,
              total_fetched_shorts: 0,
              avg_views_sample: 0,
              avg_views_formatted: null,
              is_live: true,
              fetched_at: Date.now(),
            },
          },
        }
      }
      return { status: 200, body: { templates: [], presets: [], assets: [], sfx: [] } }
    })

    setIpcClient({
      runDiscovery: runDiscoverySpy,
      generateScript: vi.fn(),
      saveScript: vi.fn(),
      generateAudio: vi.fn(),
      prepareAssets: vi.fn(),
      generatePreview: vi.fn(),
      triggerRender: vi.fn(),
      getJobStatus: vi.fn(),
      cancelJob: vi.fn(),
      getActiveSession: vi.fn().mockResolvedValue({ status: 200, body: null }),
      saveActiveSession: vi.fn().mockResolvedValue({ status: 200, body: null }),
      proxyRequest: proxyMock,
    })

    const ch14 = {
      id: 'ch_14',
      name: 'Bilim Lab',
      channel_url: 'https://youtube.com/@bilimlab',
      description: 'Bilim',
      created_at: 1,
      metrics: { total_scripts: 0, total_research: 0 },
    }
    const benchStats = {
      channel_id: 'ch_14',
      channel_name: 'Bilim Lab',
      channel_url: 'https://youtube.com/@bilimlab',
      avatar_url: null,
      description: 'Bilim',
      subscribers: 12000,
      subscribers_formatted: '12K',
      videos: [],
      shorts: [],
      niche_benchmarks: [
        { video_id: 'ext_mid', title: 'Orta Viral', view_count: 15000, like_count: 300, format: 'short' as const, channel_name: 'Dış A', duration: 30 },
        { video_id: 'ext_high', title: 'Yüksek Viral', view_count: 140000, like_count: 5000, format: 'short' as const, channel_name: 'Dış B', duration: 35 },
      ],
      total_fetched_videos: 0,
      total_fetched_shorts: 0,
      avg_views_sample: 0,
      avg_views_formatted: null,
      is_live: true,
      fetched_at: Date.now(),
    }

    useFlowStore.setState({
      channels: [ch14],
      activeChannelId: 'ch_14',
      channelLiveStats: { ch_14: benchStats },
    })

    const A14PrototypesHarness = () => {
      const [protoThreshold, setProtoThreshold] = useState<ProtoThresholdKey>('10k')
      const [query, setQuery] = useState('')
      const [fmtFilter, setFmtFilter] = useState<'all' | 'short' | 'video'>('all')
      const [selectedTpl, setSelectedTpl] = useState<ChannelShortsTemplate | null>(null)
      const ideas = useFlowStore((s) => s.channelIdeas)
      const prototypes = deriveGlobalViralPrototypes(ch14.name, ch14.description, ch14.channel_url, ideas, benchStats)
      const thr = PROTO_THRESHOLDS[protoThreshold]
      const filtered = prototypes.filter((p) => (
        (fmtFilter === 'all' || p.format === fmtFilter)
        && p.viewCount >= thr.minViews
        && p.likeCount >= thr.minLikes
      ))

      if (selectedTpl) {
        return (
          <ShortsProductionStudio
            template={selectedTpl}
            voices={DEFAULT_VOICES}
            topic={selectedTpl.title}
            isAnalyzing={false}
            isRendering={false}
            onTopicChange={() => {}}
            onBack={() => setSelectedTpl(null)}
            onUpdate={() => {}}
            onPickSlotMedia={() => {}}
            onClearSlotMedia={() => {}}
            onAnalyze={() => {}}
            onRender={() => {}}
          />
        )
      }

      return (
        <ChannelPrototypesTab
          activeChannel={ch14}
          prototypesCount={prototypes.length}
          shortsPrototypesCount={prototypes.filter((p) => p.format === 'short').length}
          filteredCount={filtered.length}
          paginatedPrototypes={filtered}
          safePrototypePage={1}
          totalPrototypePages={1}
          prototypeFormatFilter={fmtFilter}
          setPrototypeFormatFilter={setFmtFilter}
          protoThreshold={protoThreshold}
          setProtoThreshold={setProtoThreshold}
          setPrototypePage={() => {}}
          query={query}
          setQuery={setQuery}
          hasChannelIdeas={ideas.length > 0}
          isLiveStatsLoading={false}
          isChannelResearching={false}
          onResearch={(q, opts) => useFlowStore.getState().researchChannelContent('ch_14', q, opts)}
          onCreateOriginalFromProto={(proto) => {
            void createOriginalFromPrototype('ch_14', {
              prototype_title: proto.globalTitle,
              prototype_hook: proto.prototypeHook,
              source_channel: proto.sourceChannelName,
              source_url: proto.globalUrl,
              view_count: proto.viewCount,
              like_count: proto.likeCount,
            }).then((res) => {
              if (res?.body?.template) setSelectedTpl(mapTpl(res.body.template, 'ch_14', 24))
            })
          }}
          onOpenStudioWithProto={() => {}}
        />
      )
    }

    try {
      render(<A14PrototypesHarness />)
      await waitFor(() => expect(screen.getByText('Orta Viral')).toBeInTheDocument())
      expect(screen.getByText('Yüksek Viral')).toBeInTheDocument()

      fireEvent.change(screen.getByTestId('proto-threshold-picker'), { target: { value: '100k' } })
      await waitFor(() => expect(screen.queryByText('Orta Viral')).toBeNull())
      expect(screen.getByText('Yüksek Viral')).toBeInTheDocument()

      fireEvent.change(screen.getByPlaceholderText('Dış niş ara...'), { target: { value: 'kuantum' } })
      fireEvent.click(screen.getByRole('button', { name: 'Ara' }))
      await waitFor(() =>
        expect(runDiscoverySpy).toHaveBeenCalledWith('kuantum', 'ch_14', {
          min_views: 100000,
          min_likes: 2500,
          shorts_only: false,
        }),
      )

      fireEvent.click(screen.getByTestId('create-original-short-btn'))
      await waitFor(() =>
        expect(proxyMock).toHaveBeenCalledWith(
          'POST',
          '/api/v1/channels/ch_14/prototypes/create-original',
          expect.objectContaining({ prototype_title: 'Yüksek Viral', view_count: 140000, like_count: 5000 }),
        ),
      )
      await waitFor(() => expect(screen.getByTestId('studio-timeline')).toBeInTheDocument())
    } finally {
      useFlowStore.setState({ activeChannelId: null, channels: [], channelLiveStats: {}, channelIdeas: [] })
      resetIpcClient()
    }
  })

  it('Aşama 15: Sol ray Altyazı sekmesi, delogo yanık altyazı silici, Türkçe BÜYÜK HARF ve tabloda sticky Şablon Çıkart', () => {
    const onUpdate = vi.fn()
    const cloneSpy = vi.fn()
    render(
      <div>
        <ShortsProductionStudio
          template={{
            ...baseTemplate,
            filePath: 'assets/vid/sample.mp4',
            durationSec: 6,
            subtitleStyle: {
              font: 'impact', size: 'lg', color: '#FFE600', yPct: 48, bgMode: 'outline',
              wordsPerCue: 0, uppercase: true, outlinePx: 6, bgAlpha: 80,
              maskSourceCaption: true, maskMode: 'delogo', maskXPct: 12, maskWPct: 76, maskYPct: 48, maskHeightPct: 14,
            },
            slots: [
              { slot_id: 's1', label: '#1 Kanca', media_type: 'image', media_path: 'a.png', start_sec: 0, end_sec: 3, layout: 'fullscreen', subtitle: 'taşımamak için' },
              { slot_id: 's2', label: '#2 Devam', media_type: 'image', media_path: 'b.png', start_sec: 3, end_sec: 6, layout: 'fullscreen', subtitle: 'ikinci satır' },
            ],
            subtitleCues: [
              { index: 1, start_sec: 0, end_sec: 3, text: 'taşımamak için' },
              { index: 2, start_sec: 3, end_sec: 6, text: 'ikinci satır' },
            ],
          }}
          voices={[{ voice_id: 'v1', name: 'Rachel' }]}
          topic=""
          isAnalyzing={false}
          isRendering={false}
          onTopicChange={noop}
          onBack={noop}
          onUpdate={onUpdate}
          onPickSlotMedia={noop}
          onClearSlotMedia={noop}
          onAnalyze={noop}
          onRender={noop}
        />
        <VideoPerformanceTable
          title="Uzun Videolar"
          subtitle="Yatay"
          countLabel="1 Video"
          badgeText="VİDEO"
          badgeColor="blue"
          videos={[{ id: 'v_sticky_1', type: 'video', title: 'Çok Uzun Başlık Testi Yatay Video', url: 'https://www.youtube.com/watch?v=v_sticky_1', view_count: 50000, duration: 240 }]}
          isLoading={false}
          emptyMessage="Yok"
          onCloneAsTemplate={cloneSpy}
        />
      </div>,
    )

    // Önizlemede Türkçe büyük harf dönüşümü (i -> İ, ı -> I) doğru uygulanmalı
    const previewOverlay = screen.getByTestId('studio-subtitle-overlay')
    expect(previewOverlay.textContent).toContain('TAŞIMAMAK İÇİN')

    // Sol rayda Altyazı sekmesini aç
    fireEvent.click(screen.getByRole('button', { name: 'Altyazı' }))
    expect(screen.getByTestId('studio-subtitle-editor')).toBeInTheDocument()
    expect(screen.getByTestId('extract-subtitles-btn')).toBeInTheDocument()

    // Delogo yanık altyazı silici modunu değiştir ve sahne altyazı satırını düzenle
    const cleanupSel = screen.getByTestId('caption-cleanup-mode') as HTMLSelectElement
    expect(cleanupSel.value).toBe('delogo')
    fireEvent.change(cleanupSel, { target: { value: 'blur' } })
    expect(onUpdate).toHaveBeenCalledWith(expect.objectContaining({
      subtitleStyle: expect.objectContaining({ maskMode: 'blur', maskSourceCaption: true }),
    }))

    fireEvent.change(screen.getByLabelText('Sahne #1 Altyazısı'), { target: { value: 'yeni türkçe metin' } })
    expect(onUpdate).toHaveBeenCalledWith(expect.objectContaining({
      slots: expect.arrayContaining([expect.objectContaining({ slot_id: 's1', subtitle: 'yeni türkçe metin' })]),
    }))

    // Tablo içindeki sticky Şablon Çıkart butonu görünür ve tıklanabilir
    const tableCloneBtn = screen.getByTestId('table-clone-tpl-btn')
    fireEvent.click(tableCloneBtn)
    expect(cloneSpy).toHaveBeenCalledTimes(1)
  })

  it('Aşama 16: cue.words milisaniye zamanlamalı aktif kelime vurgusu ve donanım ses saati kilidi', async () => {
    const cue = {
      index: 1,
      start_sec: 0.2,
      end_sec: 2.3,
      text: 'Friedrich bunu biliyordu',
      words: [
        { w: 'Friedrich', s: 0.2, e: 1.1 },
        { w: 'bunu', s: 1.4, e: 1.6 },
        { w: 'biliyordu', s: 1.6, e: 2.3 },
      ],
    }
    expect(groupCueWordsForPreview(cue.text, 0.5, cue, 0).activeWordIdx).toBe(0)
    expect(groupCueWordsForPreview(cue.text, 1.5, cue, 0).activeWordIdx).toBe(1)
    expect(groupCueWordsForPreview(cue.text, 1.9, cue, 0).activeWordIdx).toBe(2)

    const emptyRef = { current: null }
    const stageProps = {
      template: { ...baseTemplate, durationSec: 3, subtitleCues: [cue] },
      duration: 3,
      baseVideoPath: '',
      previewSlot: { slot_id: 's1', label: '#1', media_type: 'image' as const, media_path: '', start_sec: 0, end_sec: 3, layout: 'fullscreen' as const },
      previewIdx: 0,
      activeCue: cue,
      activeSubtitle: cue.text,
      subStyle: { font: 'impact' as const, size: 'lg' as const, color: '#FFFFFF', activeColor: '#FFE600', yPct: 50, bgMode: 'outline' as const, wordsPerCue: 0 as const, uppercase: false },
      videoLoadError: true,
      canvasRef: emptyRef,
      videoRef: emptyRef,
      voiceRef: emptyRef,
      bgmRef: emptyRef,
      isDraggingSubRef: { current: false },
      onTogglePlay: noop,
      onVideoLoadedData: noop,
      onTimeUpdate: noop,
      onVideoError: noop,
      onUpdateSubtitleDrag: noop,
    }
    const { rerender, unmount } = render(<StudioPreviewStage {...stageProps} time={0.5} />)
    expect(screen.getByTestId('studio-subtitle-overlay').querySelector('[data-active-word="true"]')?.textContent).toBe('Friedrich')
    rerender(<StudioPreviewStage {...stageProps} time={1.5} />)
    expect(screen.getByTestId('studio-subtitle-overlay').querySelector('[data-active-word="true"]')?.textContent).toBe('bunu')
    rerender(<StudioPreviewStage {...stageProps} time={1.9} />)
    expect(screen.getByTestId('studio-subtitle-overlay').querySelector('[data-active-word="true"]')?.textContent).toBe('biliyordu')
    unmount()

    const audioTpl: ChannelShortsTemplate = {
      ...baseTemplate,
      durationSec: 5,
      audioPath: 'cache_audio/tpl_sync_audio.wav',
      slots: [{ slot_id: 's1', label: '#1', media_type: 'image', media_path: '', start_sec: 0, end_sec: 5, layout: 'fullscreen' }],
    }
    const { container } = render(
      <ShortsProductionStudio
        template={audioTpl}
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
    const audioEl = container.querySelector('audio') as HTMLAudioElement
    Object.defineProperty(audioEl, 'paused', { value: false, configurable: true })
    Object.defineProperty(audioEl, 'ended', { value: false, configurable: true })
    Object.defineProperty(audioEl, 'currentTime', { value: 2.34, writable: true, configurable: true })
    Object.defineProperty(audioEl, 'play', { value: () => Promise.resolve(), configurable: true })

    fireEvent.click(screen.getByRole('button', { name: 'Oynat' }))
    await waitFor(() => expect(screen.getByTestId('timeline-transport-bar').textContent).toContain('0:02 / 0:05'))
  })

  it('Aşama 17: Geçiş SFX kontrolleri/sesi yok edilir, SlotPreview oynarken play() tekrarlamaz ve tek <video> ile sync sürer', () => {
    const playSpy = vi.fn(() => Promise.resolve())
    const origPlay = HTMLMediaElement.prototype.play
    HTMLMediaElement.prototype.play = playSpy

    try {
      const { container: c1, rerender: rerenderSlot, unmount: unmountSlot } = render(
        <SlotPreview
          type="video"
          path="assets/clip.mp4"
          label="Klip"
          fitMode="contain"
          referenceFrame="assets/thumb.jpg"
          isPlaying={true}
          initialRelSec={0}
          seekVersion={0}
          slotStartSec={0}
          mediaOffsetSec={0}
        />,
      )
      expect(c1.querySelectorAll('video')).toHaveLength(1)
      expect(playSpy).toHaveBeenCalledTimes(1)

      rerenderSlot(
        <SlotPreview type="video" path="assets/clip.mp4" label="Klip" fitMode="contain" referenceFrame="assets/thumb.jpg" isPlaying={true} initialRelSec={0.5} seekVersion={0} slotStartSec={0} mediaOffsetSec={0} />,
      )
      rerenderSlot(
        <SlotPreview type="video" path="assets/clip.mp4" label="Klip" fitMode="contain" referenceFrame="assets/thumb.jpg" isPlaying={true} initialRelSec={1.2} seekVersion={0} slotStartSec={0} mediaOffsetSec={0} />,
      )
      rerenderSlot(
        <SlotPreview type="video" path="assets/clip.mp4" label="Klip" fitMode="contain" referenceFrame="assets/thumb.jpg" isPlaying={true} initialRelSec={2.1} seekVersion={0} slotStartSec={0} mediaOffsetSec={0} />,
      )
      expect(playSpy).toHaveBeenCalledTimes(1)

      const vid = c1.querySelector('video') as HTMLVideoElement
      let curT = 3.02
      const ctSetSpy = vi.fn((val: number) => { curT = val })
      Object.defineProperty(vid, 'readyState', { value: 4, configurable: true })
      Object.defineProperty(vid, 'currentTime', { get: () => curT, set: ctSetSpy, configurable: true })

      rerenderSlot(
        <SlotPreview type="video" path="assets/clip.mp4" label="Klip" fitMode="contain" referenceFrame="assets/thumb.jpg" isPlaying={true} initialRelSec={0.02} seekVersion={0} slotStartSec={3} mediaOffsetSec={3} />,
      )
      expect(ctSetSpy).not.toHaveBeenCalled()

      rerenderSlot(
        <SlotPreview type="video" path="assets/clip.mp4" label="Klip" fitMode="contain" referenceFrame="assets/thumb.jpg" isPlaying={true} initialRelSec={0.02} seekVersion={0} slotStartSec={3} mediaOffsetSec={9} />,
      )
      expect(ctSetSpy).toHaveBeenCalledWith(9.02)

      ctSetSpy.mockClear()
      rerenderSlot(
        <SlotPreview type="video" path="assets/clip.mp4" label="Klip" fitMode="contain" referenceFrame="assets/thumb.jpg" isPlaying={true} initialRelSec={0.02} seekVersion={1} slotStartSec={3} mediaOffsetSec={9} />,
      )
      expect(ctSetSpy).toHaveBeenCalledWith(9.02)

      ctSetSpy.mockClear()
      curT = 0
      fireEvent.loadedMetadata(vid)
      expect(ctSetSpy).toHaveBeenCalledWith(9.02)
      unmountSlot()

      const onUpdate = vi.fn()
      const { container: c2, unmount: unmountStudio } = render(
        <ShortsProductionStudio
          template={{
            ...baseTemplate,
            filePath: '',
            mode: 'broll',
            durationSec: 6,
            audioPath: 'cache_audio/sync.wav',
            slots: [
              { slot_id: 's1', label: '#1 Kanca', media_type: 'image', media_path: 'a.png', start_sec: 0, end_sec: 3, layout: 'fullscreen', transition: 'whip', subtitle: 'İlk sahne' },
              { slot_id: 's2', label: '#2 Sonuç', media_type: 'image', media_path: 'b.png', start_sec: 3, end_sec: 6, layout: 'fullscreen', transition: 'cut', subtitle: 'İkinci sahne' },
            ],
            subtitleCues: [
              {
                index: 1,
                start_sec: 0,
                end_sec: 3,
                text: 'Hızlı kontrol testi',
                words: [
                  { w: 'Hızlı', s: 0, e: 0.9 },
                  { w: 'kontrol', s: 0.9, e: 2.0 },
                  { w: 'testi', s: 2.0, e: 3.0 },
                ],
              },
            ],
            templateDna: { cuts_count: 2, avg_cut_sec: 3, dominant_sfx: 'none', sfx_sequence: [] },
          }}
          voices={DEFAULT_VOICES}
          topic=""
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
      expect(c2.querySelectorAll('video')).toHaveLength(0)
      expect(screen.getByText('Arka Plan Müziği (BGM)')).toBeInTheDocument()
      expect(screen.getByTestId('studio-subtitle-overlay').querySelector('[data-active-word="true"]')?.textContent).toBe('HIZLI')

      fireEvent.click(screen.getByTestId('timeline-cut-1'))
      expect(screen.queryByLabelText('Geçiş SFX')).toBeNull()
      fireEvent.contextMenu(screen.getByTestId('timeline-track-bgm'))
      expect(screen.queryByText('SFX')).toBeNull()

      fireEvent.click(screen.getByRole('button', { name: 'Paket' }))
      expect(screen.getByTestId('studio-template-dna-card').textContent).not.toContain('SFX:')

      fireEvent.click(screen.getByTestId('timeline-actions-btn'))
    fireEvent.click(screen.getByTestId('popover-split-btn'))
      expect(onUpdate).toHaveBeenLastCalledWith(
        expect.objectContaining({
          slots: expect.arrayContaining([expect.objectContaining({ start_sec: 4.5, end_sec: 6, sfx: 'none' })]),
        }),
      )
      unmountStudio()
    } finally {
      HTMLMediaElement.prototype.play = origPlay
    }
  })

  it('Aşama 17.4: oynatma sırasında StudioSceneInspector memo kalkanı korunur ve ses süresinden uzun şablonda 0:00 ışınlanması engellenir', async () => {
    inspectorProfiler.enabled = true
    inspectorProfiler.renders = 0
    try {
      let hwTime = 0.2
      const { container, unmount } = render(
        <ShortsProductionStudio
          template={{
            ...baseTemplate,
            filePath: '',
            mode: 'broll',
            durationSec: 10,
            audioPath: 'cache_audio/sync174.wav',
            slots: [
              { slot_id: 's1', label: '#1 Kanca', media_type: 'image', media_path: 'a.png', start_sec: 0, end_sec: 5, layout: 'fullscreen' },
              { slot_id: 's2', label: '#2 Gövde', media_type: 'image', media_path: 'b.png', start_sec: 5, end_sec: 10, layout: 'fullscreen' },
            ],
          }}
          voices={DEFAULT_VOICES}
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
      const audioEl1 = container.querySelector('audio') as HTMLAudioElement
      Object.defineProperty(audioEl1, 'duration', { value: 10, configurable: true })
      Object.defineProperty(audioEl1, 'paused', { value: false, configurable: true })
      Object.defineProperty(audioEl1, 'ended', { value: false, configurable: true })
      Object.defineProperty(audioEl1, 'currentTime', { get: () => hwTime, set: (v: number) => { hwTime = v }, configurable: true })
      Object.defineProperty(audioEl1, 'play', { value: () => Promise.resolve(), configurable: true })

      fireEvent.click(screen.getByRole('button', { name: 'Oynat' }))
      await act(async () => { await new Promise((r) => setTimeout(r, 40)) })
      const baseRenders = inspectorProfiler.renders
      expect(baseRenders).toBeGreaterThanOrEqual(1)

      hwTime = 0.6
      await act(async () => { await new Promise((r) => setTimeout(r, 40)) })
      hwTime = 1.1
      await act(async () => { await new Promise((r) => setTimeout(r, 40)) })

      expect(screen.getByTestId('timeline-transport-bar').textContent).toContain('0:01 / 0:10')
      expect(inspectorProfiler.renders).toBe(baseRenders)
      unmount()
    } finally {
      inspectorProfiler.enabled = false
    }

    const { container: c2, unmount: unmount2 } = render(
      <ShortsProductionStudio
        template={{
          ...baseTemplate,
          filePath: '',
          mode: 'broll',
          durationSec: 10,
          audioPath: 'cache_audio/short6.wav',
          slots: [
            { slot_id: 's1', label: '#1 Kanca', media_type: 'image', media_path: 'a.png', start_sec: 0, end_sec: 5, layout: 'fullscreen' },
            { slot_id: 's2', label: '#2 Gövde', media_type: 'image', media_path: 'b.png', start_sec: 5, end_sec: 10, layout: 'fullscreen' },
          ],
        }}
        voices={DEFAULT_VOICES}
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
    const audioEl2 = c2.querySelector('audio') as HTMLAudioElement
    let paused2 = true
    let curAudioT2 = 0
    const playSpy2 = vi.fn(() => { paused2 = false; return Promise.resolve() })
    const pauseSpy2 = vi.fn(() => { paused2 = true })
    Object.defineProperty(audioEl2, 'duration', { value: 6, configurable: true })
    Object.defineProperty(audioEl2, 'paused', { get: () => paused2, configurable: true })
    Object.defineProperty(audioEl2, 'ended', { value: false, configurable: true })
    Object.defineProperty(audioEl2, 'currentTime', { get: () => curAudioT2, set: (v: number) => { curAudioT2 = v }, configurable: true })
    Object.defineProperty(audioEl2, 'play', { value: playSpy2, configurable: true })
    Object.defineProperty(audioEl2, 'pause', { value: pauseSpy2, configurable: true })

    const timelineGrid = screen.getByTestId('timeline-ruler').parentElement as HTMLDivElement
    timelineGrid.getBoundingClientRect = () => ({ left: 0, width: 196, top: 0, right: 196, bottom: 200, height: 200, x: 0, y: 0, toJSON: () => ({}) })

    fireEvent.pointerDown(timelineGrid, { clientX: 96 + 80 })
    expect(screen.getByTestId('timeline-transport-bar').textContent).toContain('0:08 / 0:10')

    playSpy2.mockClear()
    fireEvent.click(screen.getByRole('button', { name: 'Oynat' }))
    expect(playSpy2).not.toHaveBeenCalled()
    expect(screen.getByTestId('timeline-transport-bar').textContent).toContain('0:08 / 0:10')

    fireEvent.pointerDown(timelineGrid, { clientX: 96 + 20 })
    expect(curAudioT2).toBe(2)
    expect(playSpy2).toHaveBeenCalledTimes(1)
    unmount2()
  })
})
