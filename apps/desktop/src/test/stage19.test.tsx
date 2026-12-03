import { createRef } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { StudioScriptTab } from '../components/channels/studio/StudioScriptTab'
import { StudioPreviewStage } from '../components/channels/studio/StudioPreviewStage'
import { StudioSubtitleEditor } from '../components/channels/studio/StudioSubtitleEditor'
import { StudioTimeline } from '../components/channels/studio/StudioTimeline'
import { DEFAULT_SUB_STYLE } from '../components/channels/studio/studioShared'
import { buildTemplatePatchBody, mapTpl, type ChannelShortsTemplate, type ElevenLabsVoiceSettings } from '../components/channels/channelTypes'
import { resetIpcClient, setIpcClient, type FlowIpcClient, type ProxyResponse } from '../lib/ipc'

const elTemplate: ChannelShortsTemplate = {
  id: 'tpl_s19',
  channelId: 'ch_19',
  title: 'ElevenLabs Test',
  filePath: '',
  format: '9:16',
  addedAt: 1,
  durationSec: 12,
  voiceId: 'cln_custom_1',
  narrationScript: 'Merhaba dünya test',
  slots: [{ slot_id: 's1', label: '#1 Kanca', media_type: 'image', media_path: '', start_sec: 0, end_sec: 12, layout: 'fullscreen' }],
}

describe('Aşama 19: Kaynak Ses Sökümü, Altyazı Maske Hizalama & Canlı ElevenLabs Ayarları', () => {
  afterEach(() => {
    resetIpcClient()
  })

  it('ElevenLabs sesi seçiliyken ayar paneli açılır, slider değişir, preview voice_settings iletir ve yenile butonu çalışır', async () => {
    const proxyMock = vi.fn(async (): Promise<ProxyResponse> => ({ status: 200, body: { audio_path: '', tts_mode: 'edge_tts' } }))
    setIpcClient({ proxyRequest: proxyMock } as unknown as FlowIpcClient)
    const onVoiceSettingsChange = vi.fn()
    const onRefreshVoices = vi.fn(async () => {})
    const noop = () => {}

    render(
      <StudioScriptTab
        template={elTemplate}
        voices={[{ voice_id: 'cln_custom_1', name: 'Benim Sesim — Klonlu (ElevenLabs)' }]}
        topic="Test"
        isAnalyzing={false}
        slotCountChoice={0}
        setSlotCountChoice={noop}
        onTopicChange={noop}
        onAnalyze={noop}
        onRefreshElevenLabsVoices={onRefreshVoices}
        onVoiceChange={noop}
        onVoiceSettingsChange={onVoiceSettingsChange}
        onNarrationScriptChange={noop}
      />,
    )

    const panel = screen.getByTestId('elevenlabs-settings-panel')
    expect(panel).toBeInTheDocument()
    fireEvent.click(screen.getByText(/ElevenLabs Ayarları/))
    fireEvent.change(screen.getByLabelText('Kararlılık'), { target: { value: '0.3' } })
    expect(onVoiceSettingsChange).toHaveBeenCalledWith(expect.objectContaining({ stability: 0.3 }))

    fireEvent.click(screen.getByTestId('refresh-elevenlabs-voices-btn'))
    expect(onRefreshVoices).toHaveBeenCalledTimes(1)

    fireEvent.click(screen.getByLabelText('Sesi Önizle'))
    await waitFor(() =>
      expect(proxyMock).toHaveBeenCalledWith(
        'POST',
        '/api/v1/channels/tts-preview',
        expect.objectContaining({ voice_id: 'cln_custom_1' }),
      ),
    )
  })

  it('delogo maskesi önizlemede opak/bulanık örtücü uygular ve Maskeyi Altyazıya Hizala maskYPct günceller', () => {
    const noop = () => {}
    const onUpdateSubStyle = vi.fn()
    const subStyle = { ...DEFAULT_SUB_STYLE, yPct: 72, maskSourceCaption: true, maskMode: 'delogo' as const, maskYPct: 82 }

    render(
      <>
        <StudioPreviewStage
          template={elTemplate}
          duration={12}
          baseVideoPath=""
          previewSlot={elTemplate.slots![0]}
          previewIdx={0}
          activeSubtitle="Test"
          subStyle={subStyle}
          time={0}
          videoLoadError={false}
          canvasRef={createRef()}
          videoRef={createRef()}
          voiceRef={createRef()}
          bgmRef={createRef()}
          isDraggingSubRef={{ current: false }}
          onTogglePlay={noop}
          onVideoLoadedData={noop}
          onTimeUpdate={noop}
          onVideoError={noop}
          onUpdateSubtitleDrag={noop}
        />
        <StudioSubtitleEditor subStyle={subStyle} onUpdateSubStyle={onUpdateSubStyle} />
      </>,
    )

    const mask = screen.getByTestId('studio-source-caption-mask')
    expect(mask).toHaveClass('backdrop-blur-2xl')
    fireEvent.click(screen.getByTestId('align-mask-to-caption-btn'))
    expect(onUpdateSubStyle).toHaveBeenCalledWith({ maskYPct: 72 })
  })

  it('sökülen kaynak ses varken StudioTimeline üzerinde Kaynak Ses Söküldü etiketi görünür', () => {
    const noop = () => {}
    render(
      <StudioTimeline
        timelineRef={createRef()}
        duration={12}
        time={0}
        isPlaying={false}
        slots={elTemplate.slots!}
        cues={[]}
        previewIdx={0}
        safeSelectedIdx={0}
        mediaReadyPercent={0}
        isAudioReady
        hasOrigAudio
        autoDuck
        audioPath="assets/channel_media/ch_19/stems/clip_source.wav"
        extractedAudioPath="assets/channel_media/ch_19/stems/clip_source.wav"
        mix={{ template: 80, voice: 100, speed: 1 }}
        onSeek={noop}
        onTogglePlay={noop}
        onSelectScene={noop}
        onOpenFxTab={noop}
        onPointerSeek={noop}
      />,
    )
    expect(screen.getByText(/Kaynak Ses Söküldü/)).toBeInTheDocument()
  })

  it('buildTemplatePatchBody -> mapTpl round-trip voiceSettings kalıcılığını korur ve yokken temizler', () => {
    const customVs: ElevenLabsVoiceSettings = {
      model_id: 'eleven_flash_v2_5',
      stability: 0.35,
      similarity_boost: 0.9,
      style: 0.45,
      speed: 1.1,
      use_speaker_boost: false,
    }
    const patch = buildTemplatePatchBody({ ...elTemplate, voiceSettings: customVs, templateDna: { avg_cut_sec: 2.1 } }, 'broll')
    expect(patch.template_dna).toEqual({ avg_cut_sec: 2.1, voice_settings: customVs })

    const reloaded = mapTpl({ id: 'tpl_s19', title: 'ElevenLabs Test', template_dna: patch.template_dna }, 'ch_19')
    expect(reloaded.voiceSettings).toEqual(customVs)

    const clearedPatch = buildTemplatePatchBody({ ...reloaded, voiceSettings: undefined }, 'broll')
    expect(clearedPatch.template_dna).toEqual({ avg_cut_sec: 2.1 })
  })
})
