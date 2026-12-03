import { createRef } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { ShortsProductionStudio } from '../components/channels/ShortsProductionStudio'
import { StudioTimeline } from '../components/channels/studio/StudioTimeline'
import { splitSlotAtTime } from '../components/channels/studio/studioSceneHelpers'
import type { ChannelShortsTemplate, TemplateSlotItem } from '../components/channels/channelTypes'

const baseSlots: TemplateSlotItem[] = [
  { slot_id: 's1', label: '#1 Kanca', media_type: 'image', media_path: '', start_sec: 0, end_sec: 4, layout: 'fullscreen', transition: 'cut', motionEffect: 'none' },
  { slot_id: 's2', label: '#2 Gelişme', media_type: 'image', media_path: '', start_sec: 4, end_sec: 12, layout: 'fullscreen', transition: 'whip', motionEffect: 'zoom_in' },
]

const noop = () => {}

function mockScrollMetrics(sc: HTMLElement, tl: HTMLElement, opts = { viewW: 400, totalW: 1200 }) {
  Object.defineProperty(sc, 'clientWidth', { value: opts.viewW, configurable: true })
  Object.defineProperty(sc, 'scrollWidth', { value: opts.totalW, configurable: true })
  Object.defineProperty(tl, 'scrollWidth', { value: opts.totalW, configurable: true })
  Object.defineProperty(sc, 'getBoundingClientRect', {
    value: () => ({ left: 0, right: opts.viewW, top: 0, bottom: 220, width: opts.viewW, height: 220 }),
    configurable: true,
  })
  Object.defineProperty(tl, 'getBoundingClientRect', {
    value: () => ({ left: 0, right: opts.totalW, top: 0, bottom: 200, width: opts.totalW, height: 200 }),
    configurable: true,
  })
}

describe('Aşama 20: NLE Zaman Çizelgesi Pro Revizyonu', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('Auto-Follow: oynatmada zoom > 1 iken imleç sağ %85 sınırını geçince ve başa sarınca scrollLeft otomatik güncellenir', () => {
    const timelineRef = createRef<HTMLDivElement>()
    const scrollRef = createRef<HTMLDivElement>()
    const common = {
      timelineRef, scrollRef, zoom: 3, duration: 30, slots: baseSlots, cues: [], previewIdx: 0, safeSelectedIdx: 0,
      mediaReadyPercent: 0, isAudioReady: true, hasOrigAudio: false, autoDuck: true, audioPath: 'voice.wav',
      mix: { template: 80, voice: 100, speed: 1 }, onSeek: noop, onTogglePlay: noop, onSelectScene: noop,
      onOpenFxTab: noop, onPointerSeek: noop,
    }
    const { rerender } = render(<StudioTimeline {...common} time={0} isPlaying={false} />)
    mockScrollMetrics(scrollRef.current!, timelineRef.current!)
    scrollRef.current!.scrollLeft = 0

    rerender(<StudioTimeline {...common} time={20} isPlaying />)
    expect(scrollRef.current!.scrollLeft).toBeGreaterThan(200)

    rerender(<StudioTimeline {...common} time={0.2} isPlaying />)
    expect(scrollRef.current!.scrollLeft).toBe(0)

    fireEvent.click(screen.getByTestId('timeline-autofollow-btn'))
    rerender(<StudioTimeline {...common} time={22} isPlaying />)
    expect(scrollRef.current!.scrollLeft).toBe(0)
  })

  it('timeline-playhead-handle sürüklemede onSeek çağırır, sağ kenarda scrollLeft artırır ve wheel ile yatay pan yapar', () => {
    const rafQueue: FrameRequestCallback[] = []
    vi.spyOn(window, 'requestAnimationFrame').mockImplementation((cb) => { rafQueue.push(cb); return rafQueue.length })
    vi.spyOn(window, 'cancelAnimationFrame').mockImplementation(() => {})

    const timelineRef = createRef<HTMLDivElement>()
    const scrollRef = createRef<HTMLDivElement>()
    const onSeek = vi.fn()
    render(
      <StudioTimeline
        timelineRef={timelineRef} scrollRef={scrollRef} zoom={3} duration={30} time={2} isPlaying={false}
        slots={baseSlots} cues={[]} previewIdx={0} safeSelectedIdx={0} mediaReadyPercent={0} isAudioReady={false}
        hasOrigAudio={false} autoDuck mix={{ template: 80, voice: 100, speed: 1 }}
        onSeek={onSeek} onTogglePlay={noop} onSelectScene={noop} onOpenFxTab={noop} onPointerSeek={noop}
      />,
    )
    mockScrollMetrics(scrollRef.current!, timelineRef.current!)
    scrollRef.current!.scrollLeft = 0

    const handle = screen.getByTestId('timeline-playhead-handle')
    fireEvent.pointerDown(handle, { clientX: 200, button: 0 })
    expect(onSeek).toHaveBeenCalled()

    onSeek.mockClear()
    fireEvent.pointerMove(window, { clientX: 390 })
    rafQueue.shift()?.(16)
    expect(scrollRef.current!.scrollLeft).toBeGreaterThan(0)
    expect(onSeek.mock.calls.at(-1)?.[0]).toBeGreaterThan(5)
    fireEvent.pointerUp(window)

    const beforeWheel = scrollRef.current!.scrollLeft
    fireEvent.wheel(screen.getByTestId('timeline-scroll-container'), { deltaY: 90 })
    expect(scrollRef.current!.scrollLeft).toBe(beforeWheel + 90)
  })

  it('üst bar sadedir ve timeline-actions-btn ile Sahne + Zaman Çizelgesi menüsünü açar', () => {
    const tpl: ChannelShortsTemplate = {
      id: 'tpl_20', channelId: 'ch_20', title: 'Sade Bar', filePath: '', format: '9:16', addedAt: 1, durationSec: 12,
      voiceId: 'edge:tr-TR-EmelNeural', narrationScript: 'Test metni bir iki', slots: baseSlots,
    }
    render(
      <ShortsProductionStudio
        template={tpl} voices={[{ voice_id: 'edge:tr-TR-EmelNeural', name: 'Emel' }]} topic=""
        isAnalyzing={false} isRendering={false} onTopicChange={noop} onBack={noop} onUpdate={noop}
        onPickSlotMedia={noop} onClearSlotMedia={noop} onAnalyze={noop} onRender={noop}
      />,
    )
    const bar = screen.getByTestId('timeline-transport-bar')
    expect(bar.textContent).not.toContain('Sese Hizala')
    expect(bar.textContent).not.toContain('-0.5s')
    expect(bar.textContent).not.toContain('+0.5s')
    expect(bar.textContent).not.toContain('✂ Böl')

    fireEvent.click(screen.getByTestId('timeline-actions-btn'))
    const pop = screen.getByTestId('studio-context-popover')
    expect(screen.getByTestId('popover-split-btn')).toBeInTheDocument()
    expect(screen.getByTestId('timeline-dup-btn')).toBeInTheDocument()
    expect(screen.getByTestId('timeline-add-btn')).toBeInTheDocument()
    expect(pop.textContent).toContain('Sese Hizala')
    expect(screen.getByRole('button', { name: 'Ekrana Sığdır (1x)' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Panel Yüksekliğini Sıfırla' })).toBeInTheDocument()
  })

  it('splitSlotAtTime playhead saniyesinden böler, video mediaOffsetSec değerini kaydırır ve sınır dışında ortadan böler', () => {
    const vid: TemplateSlotItem = {
      slot_id: 'v1', label: 'Klip', media_type: 'video', media_path: 'clip.mp4',
      start_sec: 0, end_sec: 6, layout: 'fullscreen', clipSpeed: 1.5, mediaOffsetSec: 1, source_start_sec: 2,
      subtitle: 'bir iki uc dort bes alti',
    }
    const split = splitSlotAtTime([vid], 0, 2)
    expect(split).toHaveLength(2)
    expect(split[0]).toMatchObject({ start_sec: 0, end_sec: 2, subtitle: 'bir iki' })
    expect(split[1]).toMatchObject({ start_sec: 2, end_sec: 6, mediaOffsetSec: 4, source_start_sec: 5, subtitle: 'uc dort bes alti' })

    const fallback = splitSlotAtTime([vid], 0, 0.2)
    expect(fallback[0]).toMatchObject({ start_sec: 0, end_sec: 3 })
    expect(fallback[1]).toMatchObject({ start_sec: 3, end_sec: 6 })
  })

  it('gerçek waveformPeaks, sade CUT, dinamik cetvel ve kenar kırpmada imlece snap çalışır', () => {
    const timelineRef = createRef<HTMLDivElement>()
    const onResizeSceneAt = vi.fn()
    render(
      <StudioTimeline
        timelineRef={timelineRef} zoom={1} duration={12} time={2.5} isPlaying={false}
        slots={baseSlots} cues={[]} previewIdx={0} safeSelectedIdx={0} mediaReadyPercent={0} isAudioReady
        hasOrigAudio={false} autoDuck audioPath="voice.wav" waveformPeaks={[10, 95, 20, 80]}
        mix={{ template: 80, voice: 100, speed: 1 }} onSeek={noop} onTogglePlay={noop} onSelectScene={noop}
        onOpenFxTab={noop} onPointerSeek={noop} onResizeSceneAt={onResizeSceneAt}
      />,
    )
    const svg = screen.getByTestId('timeline-waveform-svg')
    expect(svg.dataset.waveformSource).toBe('real')
    expect(svg.querySelectorAll('rect')).toHaveLength(4)

    const tlText = screen.getByTestId('studio-timeline').textContent || ''
    expect(tlText).toContain('CUT')
    expect(tlText).not.toContain('CUT • none')

    const rulerText = screen.getByTestId('timeline-ruler').textContent || ''
    expect(rulerText).toContain('1s')
    expect(rulerText).toContain('2s')

    Object.defineProperty(timelineRef.current!, 'getBoundingClientRect', {
      value: () => ({ left: 0, right: 1096, top: 0, bottom: 200, width: 1096, height: 200 }),
      configurable: true,
    })
    fireEvent.pointerDown(screen.getByTestId('timeline-trim-0'), { clientX: 500, button: 0 })
    fireEvent.pointerMove(window, { clientX: 384 })
    fireEvent.pointerUp(window, { clientX: 384 })
    expect(onResizeSceneAt).toHaveBeenCalledWith(0, -1.5)
  })
})
