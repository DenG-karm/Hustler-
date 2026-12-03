import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react'

vi.mock('@tauri-apps/api/core', () => ({
  invoke: vi.fn().mockResolvedValue(undefined),
  convertFileSrc: vi.fn((p: string) => p),
}))

import { App } from '../App'
import { useFlowStore } from '../store/flowStore'
import { setIpcClient, resetIpcClient, type FlowIpcClient, type ProxyResponse } from '../lib/ipc'
import { setEventBridge, resetEventBridge } from '../lib/events'
import {
  clearMockListeners,
  mockEventBridge,
  emitMockEvent,
  emitMockConnectionState,
} from './mockEvents'

describe('K-703: Tauri Event System, Hard-Cancel ve Yeniden Bağlanma (Resilience) Testleri', () => {
  let proxyRequestMock: ReturnType<typeof vi.fn<(method: string, path: string, body?: unknown) => Promise<ProxyResponse>>>
  let mockIpc: FlowIpcClient
  let cancelledJobId: string | null = null

  beforeEach(() => {
    useFlowStore.getState().resetFlow()
    resetIpcClient()
    clearMockListeners()
    setEventBridge(mockEventBridge)
    cancelledJobId = null

    proxyRequestMock = vi.fn(async (method: string, path: string): Promise<ProxyResponse> => {
      if (path === '/api/v1/channels/system-config') {
        return {
          status: 200,
          body: {
            gemini_configured: true,
            gemini_masked: '***',
            groq_configured: false,
            groq_masked: '',
            elevenlabs_configured: true,
            elevenlabs_masked: '***',
            ffmpeg_ready: true,
            ffprobe_ready: true,
            ytdlp_ready: true,
          },
        }
      }
      if (method === 'GET' && path === '/api/v1/channels/ch_1/templates') {
        return {
          status: 200,
          body: {
            templates: [
              {
                id: 'tpl_1',
                title: 'Test Şablonu',
                duration_sec: 15,
                slots: [{ slot_id: 's1', label: 'Kanca', media_type: 'image', media_path: 'a.png', start_sec: 0, end_sec: 15 }],
              },
            ],
            presets: [],
            voices: [{ voice_id: 'v1', name: 'Rachel' }],
          },
        }
      }
      if (method === 'POST' && path.endsWith('/render-job')) {
        return {
          status: 202,
          body: {
            job_id: 'job_resilience_99',
            profile: 'FINAL',
            status: 'RENDERING',
            progress: 5,
            step: 'Kareler hazırlanıyor',
          },
        }
      }
      if (method === 'POST' && path.startsWith('/api/v1/jobs/') && path.endsWith('/cancel')) {
        cancelledJobId = path.split('/')[4] ?? null
        return { status: 200, body: { job_id: cancelledJobId, status: 'CANCELLED' } }
      }
      return { status: 200, body: {} }
    })

    mockIpc = {
      runDiscovery: vi.fn().mockResolvedValue({ status: 200, body: [] }),
      generateScript: vi.fn().mockResolvedValue({ status: 200, body: {} }),
      saveScript: vi.fn().mockResolvedValue({ status: 200, body: {} }),
      generateAudio: vi.fn().mockResolvedValue({ status: 200, body: {} }),
      prepareAssets: vi.fn().mockResolvedValue({ status: 200, body: {} }),
      generatePreview: vi.fn().mockResolvedValue({ status: 200, body: {} }),
      triggerRender: vi.fn().mockResolvedValue({ status: 200, body: {} }),
      getJobStatus: vi.fn().mockResolvedValue({ status: 200, body: {} }),
      cancelJob: vi.fn().mockResolvedValue({ status: 200, body: {} }),
      getActiveSession: vi.fn().mockResolvedValue({ status: 200, body: { session: null } }),
      saveActiveSession: vi.fn().mockResolvedValue({ status: 200, body: { status: 'SAVED' } }),
      listChannels: vi.fn().mockResolvedValue({
        status: 200,
        body: [
          {
            id: 'ch_1',
            name: 'Test Kanalı',
            channel_url: 'https://youtube.com/@test',
            description: 'Açıklama',
            created_at: 1,
            metrics: { total_scripts: 0, total_research: 0, avg_viral_score: 0 },
          },
        ],
      }),
      proxyRequest: proxyRequestMock,
    }

    setIpcClient(mockIpc)
  })

  afterEach(() => {
    resetEventBridge()
    resetIpcClient()
    clearMockListeners()
  })

  const openStudioFromApp = async () => {
    useFlowStore.setState({ activeChannelId: 'ch_1', activeView: 'channels' })
    render(<App />)
    await waitFor(() => expect(screen.getByText('Üretim Stüdyosu')).toBeInTheDocument())
    fireEvent.click(screen.getByText('Üretim Stüdyosu'))
    await waitFor(() => expect(screen.getByText('Test Şablonu')).toBeInTheDocument())
    fireEvent.click(screen.getByText('Test Şablonu'))
    await waitFor(() => expect(screen.getByTestId('shorts-production-studio')).toBeInTheDocument())
  }

  it('1. Tauri Event System: Asenkron ilerleme SSE/Event mekanizması ile Tek Stüdyo UI\'a aktarılmalı (Sıfır Polling)', async () => {
    await openStudioFromApp()

    fireEvent.click(screen.getByText('Dışa Aktar'))
    await waitFor(() => expect(screen.getByTestId('studio-render-progress')).toBeInTheDocument())

    act(() => {
      emitMockEvent({
        type: 'job_progress',
        job_id: 'job_resilience_99',
        progress: 55,
        step: 'Encoding frame 120/240',
      })
    })

    await waitFor(() => {
      expect(screen.getByTestId('studio-render-progress')).toHaveTextContent('%55')
    })

    act(() => {
      emitMockEvent({
        type: 'job_completed',
        job_id: 'job_resilience_99',
        output_path: 'renders/final_output.mp4',
      })
    })

    await waitFor(() => {
      expect(screen.getByTestId('result-player')).toBeInTheDocument()
      expect(screen.getByText('Sonucu Oynat')).toBeInTheDocument()
    })

    expect(mockIpc.getJobStatus).not.toHaveBeenCalled()
  })

  it('2. Hard-Cancel: Tek Stüdyo İptal butonuna basıldığında iptal sinyali gönderilmeli', async () => {
    await openStudioFromApp()

    fireEvent.click(screen.getByText('Dışa Aktar'))
    const cancelBtn = await waitFor(() => screen.getByTestId('studio-cancel-render'))
    fireEvent.click(cancelBtn)

    await waitFor(() => {
      expect(proxyRequestMock).toHaveBeenCalledWith('POST', '/api/v1/jobs/job_resilience_99/cancel')
      expect(cancelledJobId).toBe('job_resilience_99')
    })

    act(() => {
      emitMockEvent({ type: 'job_cancelled', job_id: 'job_resilience_99' })
    })

    await waitFor(() => {
      expect(screen.queryByTestId('studio-render-progress')).toBeNull()
    })
  })

  it('3. Resilience (Yeniden Bağlanma): Bağlantı koptuğunda Exponential Backoff uyarısı gösterilmeli ve UI kilitlenmemeli', async () => {
    render(<App />)

    await waitFor(() => {
      expect(screen.getByTestId('connection-status-indicator')).toBeInTheDocument()
    })

    act(() => {
      emitMockConnectionState({ state: 'reconnecting', attempt: 3 })
    })

    await waitFor(() => {
      expect(screen.getByTestId('connection-status-indicator')).toHaveTextContent('Yeniden Bağlanılıyor (3)')
      expect(screen.getByTestId('status-pill-sidecar')).toHaveTextContent('Yeniden Bağlanılıyor (3)')
    })

    act(() => {
      emitMockConnectionState({ state: 'connected' })
    })

    await waitFor(() => {
      expect(screen.getByTestId('connection-status-indicator')).toHaveTextContent('Event Stream Bağlı')
      expect(screen.getByTestId('status-pill-sidecar')).toHaveTextContent('Sidecar Çevrimiçi')
    })
  })

  it('4. LLM Loop Uyarısı: Döngü uyarısı geldiğinde Toast bildirimi gösterilmeli', async () => {
    render(<App />)
    await waitFor(() => expect(screen.getByTestId('app-root')).toBeInTheDocument())

    act(() => {
      emitMockEvent({
        type: 'llm_loop_warning',
        message: 'LLM döngü limiti uyarısı: 3. tekrarda düzeltme sağlandı.',
        iteration: 3,
      })
    })

    await waitFor(() => {
      expect(screen.getByTestId('toast-container')).toBeInTheDocument()
      expect(screen.getByText('LLM Döngü Uyarısı')).toBeInTheDocument()
      expect(screen.getByText('LLM döngü limiti uyarısı: 3. tekrarda düzeltme sağlandı.')).toBeInTheDocument()
    })
  })

  it('5. Kritik Problem Details hatası geldiğinde ErrorModal açılmalı ve ham 500 sızmamalı', async () => {
    useFlowStore.setState({
      currentStep: 'RENDER',
      render: {
        jobId: 'job_fatal_77',
        profile: 'FINAL',
        status: 'RENDERING',
        progress: 80,
        outputPath: null,
        error: null,
      },
    })

    render(<App />)
    await waitFor(() => expect(screen.getByTestId('app-root')).toBeInTheDocument())

    act(() => {
      emitMockEvent({
        type: 'job_failed',
        job_id: 'job_fatal_77',
        error: {
          type: 'https://hustler.local/errors/encoder-fatal',
          title: 'Donanım Kodlayıcı Hatası',
          status: 500,
          detail: 'FFmpeg donanım ivmelendirici (NVENC) beklenmedik şekilde çöktü.',
          code: 'ENCODER_FATAL',
        },
      })
    })

    await waitFor(() => {
      expect(screen.getByTestId('error-modal')).toBeInTheDocument()
      expect(screen.getByTestId('error-modal-title')).toHaveTextContent('Donanım Kodlayıcı Hatası')
      expect(screen.getByTestId('error-modal-message')).toHaveTextContent(
        'FFmpeg donanım ivmelendirici (NVENC) beklenmedik şekilde çöktü.'
      )
    })

    fireEvent.click(screen.getByTestId('error-modal-dismiss-btn'))

    await waitFor(() => {
      expect(screen.queryByTestId('error-modal')).not.toBeInTheDocument()
    })
  })
})
