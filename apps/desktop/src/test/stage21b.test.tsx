import { createRef } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { ChannelsScreen } from '../components/channels/ChannelsScreen'
import { ShortsProductionStudio } from '../components/channels/ShortsProductionStudio'
import { StudioContextPopover } from '../components/channels/studio/StudioContextPopover'
import { StudioStatsTab } from '../components/channels/studio/StudioStatsTab'
import { StudioTemplateDnaCard } from '../components/channels/studio/StudioTemplateDnaCard'
import { DEFAULT_MIX, DEFAULT_SUB_STYLE } from '../components/channels/studio/studioShared'
import type { ChannelShortsTemplate } from '../components/channels/channelTypes'
import { resetIpcClient, setIpcClient, type FlowIpcClient } from '../lib/ipc'
import { useFlowStore } from '../store/flowStore'

describe('Aşama 21B: Format Reçetesi Çekirdeği & Blueprint Emekliliği UI', () => {
  afterEach(() => {
    resetIpcClient()
    useFlowStore.setState({ activeChannelId: null, channels: [], channelLiveStats: {} })
  })

  it('Formatlarım -> Bu Formatla Başlat POST .../instantiate çağırır ve Ekran 2 FORMAT REÇETESİ kartını gösterir', async () => {
    const recipe = {
      rhythm: { total_sec: 18, scene_count: 3, avg_cut_sec: 2.2, first_cut_sec: 1.8, cut_ratios: [0.2, 0.5, 0.3] },
      beats: [{ role: 'hook', ratio: 0.2 }, { role: 'proof', ratio: 0.5 }, { role: 'payoff_loop', ratio: 0.3 }],
      visual_language: [{ shot_type: 'hook_focus', motion: 'zoom_in', transition: 'zoom', layout: 'fullscreen' }],
      caption_dna: { font: 'mono', size: 'xl', color: '#00F0FF', active_color: '#FFFFFF', yPct: 76, bgMode: 'box', words_per_cue: 1 },
      pace: { wpm: 162, words_per_scene: 12, pacing_label: 'Hızlı' },
    }
    const proxyMock = vi.fn(async (method: string, route: string) => {
      if (method === 'GET' && route === '/api/v1/channels/ch_21b/templates') {
        return {
          status: 200,
          body: {
            templates: [{
              id: 'tpl_src', title: 'Viral Bilim Formatı', base_video_path: 'assets/ref.mp4', duration_sec: 18, mode: 'broll',
              slots: [{ slot_id: 's1', label: '#1 Kanca', media_type: 'image', media_path: '', start_sec: 0, end_sec: 4, layout: 'fullscreen' }],
              template_dna: { recipe },
            }],
            presets: [],
          },
        }
      }
      if (method === 'POST' && route === '/api/v1/channels/ch_21b/templates/tpl_src/instantiate') {
        return {
          status: 200,
          body: {
            template: {
              id: 'tpl_new_recipe', title: 'Viral Bilim Formatı — Yeni Video', base_video_path: '', duration_sec: 18, mode: 'broll',
              slots: [
                { slot_id: 'slot_1', label: '#1 Kanca', media_type: 'image', media_path: '', start_sec: 0, end_sec: 3.6, layout: 'fullscreen' },
                { slot_id: 'slot_2', label: '#2 Kanıt', media_type: 'image', media_path: '', start_sec: 3.6, end_sec: 12.6, layout: 'fullscreen' },
                { slot_id: 'slot_3', label: '#3 Kapanış & Döngü', media_type: 'image', media_path: '', start_sec: 12.6, end_sec: 18, layout: 'fullscreen' },
              ],
              subtitle_style: recipe.caption_dna, template_dna: { recipe, source_template_id: 'tpl_src' },
            },
          },
        }
      }
      return { status: 200, body: {} }
    })
    setIpcClient({ proxyRequest: proxyMock } as unknown as FlowIpcClient)
    useFlowStore.setState({
      channels: [{ id: 'ch_21b', name: 'Bilim Kanalı', channel_url: 'https://youtube.com/@b21', description: '', created_at: 1, metrics: { total_scripts: 0, total_research: 0, avg_viral_score: 0 } }],
      activeChannelId: 'ch_21b', activeView: 'channels',
      channelLiveStats: {
        ch_21b: { channel_id: 'ch_21b', channel_name: 'Bilim Kanalı', channel_url: 'https://youtube.com/@b21', avatar_url: null, description: '', subscribers: 1000, subscribers_formatted: '1K', videos: [], shorts: [], niche_benchmarks: [], total_fetched_videos: 0, total_fetched_shorts: 0, avg_views_sample: 0, avg_views_formatted: '0', is_live: true, fetched_at: Date.now() },
      },
    })

    render(<ChannelsScreen />)
    fireEvent.click(screen.getByText('Üretim Stüdyosu'))
    await waitFor(() => expect(screen.getByText('Viral Bilim Formatı')).toBeInTheDocument())
    fireEvent.click(screen.getByRole('button', { name: 'Formatlarım' }))
    const btn = screen.getByTestId('recipe-instantiate-btn')
    fireEvent.click(btn)

    await waitFor(() => expect(proxyMock).toHaveBeenCalledWith('POST', '/api/v1/channels/ch_21b/templates/tpl_src/instantiate', {}))
    await waitFor(() => expect(screen.getByTestId('stitch-infinite-canvas')).toBeInTheDocument())
    const card = screen.getByTestId('stitch-format-recipe-card')
    expect(card.textContent).toContain('2.2s')
    expect(card.textContent).toContain('mono')
    expect(screen.getByTestId('stitch-scenes-card').textContent).toContain('Kanca')
    expect(screen.getByTestId('stitch-infinite-canvas').querySelector('video')).toBeNull()
  })

  it('Stüdyo kaynak video katmanı, Blueprint/Orijinal Ses kontrolleri kaldırılmıştır ve DNA kartı reçeteyi gösterir', () => {
    const noop = () => undefined
    const tpl: ChannelShortsTemplate = {
      id: 'tpl_21b_studio', channelId: 'ch_21b', title: 'Temiz İskelet', filePath: 'assets/unused_ref.mp4',
      format: '9:16', addedAt: 1, durationSec: 15, mode: 'broll',
      slots: [{ slot_id: 's1', label: '#1 Kanca', media_type: 'image', media_path: '', start_sec: 0, end_sec: 15, layout: 'fullscreen' }],
      templateDna: {
        recipe: {
          rhythm: { total_sec: 15, scene_count: 3, avg_cut_sec: 2.5, first_cut_sec: 1.5, cut_ratios: [0.2, 0.5, 0.3] },
          beats: [{ role: 'hook' }, { role: 'tension' }, { role: 'payoff_loop' }],
          caption_dna: { font: 'impact', color: '#FFE600', yPct: 80, bgMode: 'box', words_per_cue: 1 },
          pace: { wpm: 150, words_per_scene: 10, pacing_label: 'Hızlı' },
        },
      },
    }
    const { container } = render(
      <>
        <ShortsProductionStudio
          template={tpl} voices={[{ voice_id: 'v1', name: 'Rachel' }]} topic="" isAnalyzing={false} isRendering={false}
          onTopicChange={noop} onBack={noop} onUpdate={noop} onPickSlotMedia={noop} onClearSlotMedia={noop} onAnalyze={noop} onRender={noop}
        />
        <StudioContextPopover
          popover={{ kind: 'clip', x: 10, y: 10, slotIdx: 0 }} template={tpl} slots={tpl.slots!} voices={[]}
          subStyle={DEFAULT_SUB_STYLE} mix={DEFAULT_MIX} mode="broll" hasOrigAudio={false} autoDuck
          onClose={noop} onUpdate={noop} onUpdateSubStyle={noop} onSetMix={noop} onUpdateSlot={noop}
          onPickSlotMedia={noop} onClearSlotMedia={noop} onApplyAllTransitions={noop} onSplitSceneAt={noop}
          onAddSceneAfter={noop} onResizeSceneAt={noop} onDeleteSceneAt={noop}
        />
        <StudioStatsTab
          template={tpl} duration={15} slots={tpl.slots!} cues={[]} subStyle={DEFAULT_SUB_STYLE}
          wordCount={10} speechRate={1.5} isSpeechFast={false} speechRateLabel="İdeal"
          mediaReadyPercent={0} filledSlotsCount={0} isAudioReady={false} onUpdate={noop}
        />
      </>,
    )
    expect(container.querySelector('video')).toBeNull()
    expect(screen.queryByText(/Orijinal Sesi Koru/i)).toBeNull()
    expect(screen.queryByText(/Blueprint/i)).toBeNull()
    expect(screen.getByTestId('dna-recipe-summary').textContent).toContain('3 sahne')

    render(
      <StudioTemplateDnaCard
        channelId="ch_21b" dna={tpl.templateDna} slots={tpl.slots} currentSubStyle={DEFAULT_SUB_STYLE}
        onApplyDnaStyle={noop}
      />,
    )
    expect(screen.getAllByTestId('dna-recipe-summary').length).toBeGreaterThanOrEqual(2)
    void createRef
  })

  it('Ekran 1 prompt kutusunda Format seçilince POST .../instantiate çağrılır ve yeni prompt kaynak STT tarafından ezilmez', async () => {
    const proxyMock = vi.fn(async (method: string, route: string, body?: unknown) => {
      if (method === 'GET' && route === '/api/v1/channels/ch_21b/templates') {
        return {
          status: 200,
          body: {
            templates: [{
              id: 'tpl_src', title: 'Viral Bilim Formatı', base_video_path: 'assets/ref.mp4',
              audio_path: 'old.wav', bgm_path: 'old_bgm.wav', narration_script: 'Eski kaynak STT metni',
              duration_sec: 18, mode: 'broll',
              slots: [{ slot_id: 'old_1', label: 'Eski Slot', media_type: 'video', media_path: 'assets/ref.mp4', start_sec: 0, end_sec: 18, layout: 'fullscreen' }],
            }],
            presets: [],
          },
        }
      }
      if (method === 'POST' && route === '/api/v1/channels/ch_21b/produce') {
        const b = (body ?? {}) as { prompt?: string; template_id?: string | null; duration_sec?: number }
        return {
          status: 200,
          body: {
            job_id: null,
            template: {
              id: 'tpl_inst_prompt', title: b.prompt || 'Yeni Proje', base_video_path: '', audio_path: '', bgm_path: '',
              narration_script: b.prompt || '', duration_sec: b.duration_sec ?? 35, mode: 'broll',
              slots: [{ slot_id: 'slot_1', label: '#1 Kanca', media_type: 'image', media_path: '', start_sec: 0, end_sec: 5, layout: 'fullscreen' }],
            },
          },
        }
      }
      return { status: 200, body: {} }
    })
    setIpcClient({ proxyRequest: proxyMock } as unknown as FlowIpcClient)
    useFlowStore.setState({
      channels: [{ id: 'ch_21b', name: 'Bilim Kanalı', channel_url: 'https://youtube.com/@b21', description: '', created_at: 1, metrics: { total_scripts: 0, total_research: 0, avg_viral_score: 0 } }],
      activeChannelId: 'ch_21b', activeView: 'channels',
      channelLiveStats: {
        ch_21b: { channel_id: 'ch_21b', channel_name: 'Bilim Kanalı', channel_url: 'https://youtube.com/@b21', avatar_url: null, description: '', subscribers: 1000, subscribers_formatted: '1K', videos: [], shorts: [], niche_benchmarks: [], total_fetched_videos: 0, total_fetched_shorts: 0, avg_views_sample: 0, avg_views_formatted: '0', is_live: true, fetched_at: Date.now() },
      },
    })

    render(<ChannelsScreen />)
    fireEvent.click(screen.getByText('Üretim Stüdyosu'))
    await waitFor(() => expect(screen.getByTestId('studio-format-select')).toBeInTheDocument())
    fireEvent.change(screen.getByTestId('studio-format-select'), { target: { value: 'tpl_src' } })
    fireEvent.change(screen.getByTestId('studio-duration-select'), { target: { value: '35' } })
    fireEvent.change(screen.getByTestId('studio-prompt-input'), { target: { value: 'Yeni Özgün Prompt Fikri' } })
    fireEvent.click(screen.getByTestId('studio-prompt-submit'))

    await waitFor(() =>
      expect(proxyMock).toHaveBeenCalledWith('POST', '/api/v1/channels/ch_21b/produce', {
        prompt: 'Yeni Özgün Prompt Fikri',
        template_id: 'tpl_src',
        duration_sec: 35,
        mode: 'balanced',
      }),
    )
    await waitFor(() => expect(screen.getByTestId('stitch-infinite-canvas')).toBeInTheDocument())
    fireEvent.click(screen.getByTestId('stitch-tool-script'))
    const scriptInput = screen.getByPlaceholderText('Senaryo metni...') as HTMLTextAreaElement
    expect(scriptInput.value).toBe('Yeni Özgün Prompt Fikri')
    expect(scriptInput.value).not.toContain('Eski kaynak STT metni')
    expect(screen.getByTestId('stitch-infinite-canvas').querySelector('video')).toBeNull()
  })
})
