import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { act, render, screen, fireEvent, waitFor } from '@testing-library/react'

vi.mock('@tauri-apps/api/core', () => ({
  invoke: vi.fn().mockResolvedValue(undefined),
  convertFileSrc: vi.fn((p: string) => p),
}))

import { App } from '../App'
import { useFlowStore } from '../store/flowStore'
import { setIpcClient, resetIpcClient, type FlowIpcClient, type ProxyResponse } from '../lib/ipc'
import { setEventBridge, resetEventBridge } from '../lib/events'
import { clearMockListeners, emitMockEvent, mockEventBridge } from './mockEvents'

describe('Görev 5.1: Tek Stüdyo (ShortsProductionStudio) Uçtan Uca (E2E) Testi', () => {
  let fetchSpy: ReturnType<typeof vi.fn>
  let proxyRequestMock: ReturnType<typeof vi.fn<(method: string, path: string, body?: unknown) => Promise<ProxyResponse>>>

  beforeEach(() => {
    useFlowStore.getState().resetFlow()
    resetIpcClient()
    clearMockListeners()
    setEventBridge(mockEventBridge)

    fetchSpy = vi.fn().mockImplementation(() => {
      throw new Error('[Sıfır Ağ İhlali] UI fetch() çağırdı!')
    })
    vi.stubGlobal('fetch', fetchSpy)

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
      if (method === 'GET' && path === '/api/v1/channels/ch_e2e/templates') {
        return {
          status: 200,
          body: {
            templates: [
              {
                id: 'tpl_e2e_1',
                title: 'Antik Mısır Shorts Şablonu',
                duration_sec: 15,
                slots: [
                  { slot_id: 's1', label: 'Kanca', media_type: 'image', media_path: 'assets/hook.png', start_sec: 0, end_sec: 5 },
                  { slot_id: 's2', label: 'Gelişme', media_type: 'image', media_path: 'assets/body.png', start_sec: 5, end_sec: 15 },
                ],
              },
            ],
            presets: [],
            voices: [{ voice_id: 'v_rachel', name: 'Rachel' }],
          },
        }
      }
      if (method === 'POST' && path.endsWith('/analyze')) {
        return {
          status: 200,
          body: {
            ai_mode: 'llm',
            ai_notice: 'AI ile üretildi',
            template: {
              id: 'tpl_e2e_1',
              title: 'Antik Mısır Shorts Şablonu',
              duration_sec: 15,
              narration_script: 'Piramitlerin altında dev tüneller bulundu.',
              slots: [
                { slot_id: 's1', label: 'Kanca', media_type: 'image', media_path: 'assets/hook.png', start_sec: 0, end_sec: 5, subtitle: 'Dev tüneller!' },
                { slot_id: 's2', label: 'Gelişme', media_type: 'image', media_path: 'assets/body.png', start_sec: 5, end_sec: 15, subtitle: 'Yeni keşif.' },
              ],
            },
          },
        }
      }
      if (method === 'POST' && path.endsWith('/tts')) {
        return {
          status: 200,
          body: { audio_path: 'cache_audio/tpl_e2e_1.wav', duration_seconds: 14.5 },
        }
      }
      if (method === 'POST' && path.endsWith('/render-job')) {
        return {
          status: 202,
          body: { job_id: 'job_e2e_single', status: 'RENDERING', progress: 10 },
        }
      }
      return { status: 200, body: {} }
    })

    const mockIpc: FlowIpcClient = {
      runDiscovery: vi.fn().mockResolvedValue({ status: 200, body: { results: [] } }),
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
            id: 'ch_e2e',
            name: 'Antik Tarih',
            channel_url: 'https://youtube.com/@antik',
            description: 'Tarih ve arkeoloji',
            created_at: 1,
            metrics: { total_scripts: 2, total_research: 4, avg_viral_score: 91 },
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
    vi.unstubAllGlobals()
  })

  it('pipeline görünümü Tek Stüdyo çalışma alanına yönlendirilir ve kanal -> şablon -> AI kurgu -> TTS -> render -> oynatıcı akışı tamamlanır', async () => {
    useFlowStore.setState({ activeView: 'pipeline' })
    render(<App />)

    await waitFor(() => {
      expect(useFlowStore.getState().activeView).toBe('channels')
      expect(screen.getByTestId('channel-card-ch_e2e')).toBeInTheDocument()
    })
    expect(screen.queryByTestId('flow-container')).toBeNull()

    fireEvent.click(screen.getByTestId('channel-card-ch_e2e'))
    await waitFor(() => expect(screen.getByText('Üretim Stüdyosu')).toBeInTheDocument())

    fireEvent.click(screen.getByText('Üretim Stüdyosu'))
    await waitFor(() => expect(screen.getByText('Antik Mısır Shorts Şablonu')).toBeInTheDocument())
    fireEvent.click(screen.getByText('Antik Mısır Shorts Şablonu'))

    await waitFor(() => expect(screen.getByTestId('shorts-production-studio')).toBeInTheDocument())
    fireEvent.click(screen.getByTestId('stitch-tool-script'))

    fireEvent.click(screen.getByText('AI Kurgu Üret'))
    await waitFor(() => {
      expect(proxyRequestMock).toHaveBeenCalledWith(
        'POST',
        '/api/v1/channels/ch_e2e/templates/tpl_e2e_1/analyze',
        expect.anything(),
      )
    })

    fireEvent.click(screen.getByText('Seslendir (TTS)'))
    await waitFor(() => {
      expect(proxyRequestMock).toHaveBeenCalledWith(
        'POST',
        '/api/v1/channels/ch_e2e/templates/tpl_e2e_1/tts',
        expect.anything(),
      )
    })
    await waitFor(() => expect(screen.getByText('Ses Hazır')).toBeInTheDocument())

    fireEvent.click(screen.getByText('540p Taslak'))
    fireEvent.click(screen.getByText('Dışa Aktar'))
    await waitFor(() => {
      expect(proxyRequestMock).toHaveBeenCalledWith(
        'POST',
        '/api/v1/channels/ch_e2e/templates/tpl_e2e_1/render-job',
        expect.objectContaining({ profile: 'DRAFT' }),
      )
    })

    act(() => {
      emitMockEvent({
        type: 'job_completed',
        job_id: 'job_e2e_single',
        output_path: 'renders/tpl_e2e_1_reels.mp4',
      })
    })

    await waitFor(() => expect(screen.getByTestId('result-player')).toBeInTheDocument())
    expect(fetchSpy).not.toHaveBeenCalled()
  })
})
