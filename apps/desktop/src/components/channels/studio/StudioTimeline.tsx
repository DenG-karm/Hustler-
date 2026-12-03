import { useRef, useState, type FC, type MouseEvent as ReactMouseEvent, type MutableRefObject, type PointerEvent as ReactPointerEvent, type RefObject, type SyntheticEvent } from 'react'
import { toSafeAssetUrl } from '../../../lib/securityGuard'
import { AppIcon } from '../../ui/AppIcon'
import type { TemplateSlotItem, TtsMode } from '../channelTypes'
import type { StudioPopoverState } from './StudioContextPopover'
import { CIRC_BTN, TR_SHORT, T_BLOCK, baseName, cleanSlotBadge, fmt, type AudioMix, type StudioSharedCue } from './studioShared'
import type { TimelineDragState } from './useTimelineDrag'

import { useTimelineViewport } from './useTimelineViewport'

interface StudioTimelineProps {
  timelineRef: RefObject<HTMLDivElement | null>
  scrollRef?: RefObject<HTMLDivElement | null>
  timelineHeight?: number
  zoom?: number
  onZoomChange?: (z: number) => void
  duration: number
  time: number
  isPlaying: boolean
  slots: TemplateSlotItem[]
  cues: StudioSharedCue[]
  activeCue?: StudioSharedCue
  previewIdx: number
  safeSelectedIdx: number
  mediaReadyPercent: number
  isAudioReady: boolean
  hasOrigAudio: boolean
  autoDuck: boolean
  audioPath?: string
  extractedAudioPath?: string
  bgmPath?: string
  waveformPeaks?: number[]
  mix: AudioMix
  ttsMode?: TtsMode
  voiceDurationSec?: number
  hideSubtitles?: boolean
  mutedTracks?: { voice: boolean; bgm: boolean }
  onSeek: (t: number) => void
  onTogglePlay: () => void
  onSelectScene: (idx: number) => void
  onOpenFxTab: (idx: number) => void
  onPointerSeek: (e: ReactPointerEvent<HTMLDivElement>) => void
  onResizeSceneAt?: (idx: number, deltaSec: number) => void
  onTrimLeftAt?: (idx: number, deltaSec: number) => void
  onReorderScene?: (fromIdx: number, toIdx: number) => void
  onResizeCueEnd?: (cueIdx: number, nextEndSec: number) => void
  onSetBgmOffset?: (offsetSec: number) => void
  visualTrackRef?: RefObject<HTMLDivElement | null>
  dragState?: TimelineDragState | null
  isPointerBusyRef?: MutableRefObject<boolean>
  onStartClipDrag?: (e: ReactPointerEvent, idx: number, label: string) => void
  consumeJustDragged?: () => boolean
  fileDropHoverSlot?: number | null
  onToggleHideSubtitles?: () => void
  onToggleMuteTrack?: (track: 'voice' | 'bgm') => void
  onOpenPopover?: (pop: StudioPopoverState) => void
  onTriggerFxPreview?: (idx: number) => void
}

const WAVE_BARS = Array.from({ length: 48 }, (_, i) => 22 + Math.round(Math.abs(Math.sin(i * 0.65) * 65 + Math.cos(i * 1.1) * 13)))
const IMG_EXT_RE = /\.(png|jpe?g|webp|gif|bmp)(\?|#|$)/i
const STICKY_LBL = 'sticky left-0 st-tsticky'
const stopP = (e: SyntheticEvent) => e.stopPropagation()

export const StudioTimeline: FC<StudioTimelineProps> = ({
  timelineRef, scrollRef: propScrollRef, timelineHeight = 264, zoom: propZoom, onZoomChange, duration, time, isPlaying, slots, cues, activeCue,
  previewIdx, safeSelectedIdx, mediaReadyPercent, isAudioReady, hasOrigAudio, autoDuck,
  audioPath, extractedAudioPath, bgmPath, waveformPeaks, mix, ttsMode, voiceDurationSec, hideSubtitles = false,
  mutedTracks = { voice: false, bgm: false }, onSeek, onTogglePlay, onSelectScene, onOpenFxTab,
  onPointerSeek, onResizeSceneAt, onTrimLeftAt,
  onResizeCueEnd, onSetBgmOffset, visualTrackRef, dragState, isPointerBusyRef, onStartClipDrag,
  consumeJustDragged, fileDropHoverSlot, onToggleHideSubtitles, onToggleMuteTrack, onOpenPopover, onTriggerFxPreview,
}) => {
  const [localZoom, setLocalZoom] = useState(1)
  const zoom = propZoom ?? localZoom
  const setZoom = (fn: number | ((z: number) => number)) => {
    const next = typeof fn === 'function' ? fn(zoom) : fn
    if (onZoomChange) onZoomChange(next)
    else setLocalZoom(next)
  }
  const [trimState, setTrimState] = useState<{ idx: number; dur: number } | null>(null)
  const [cueTrim, setCueTrim] = useState<{ idx: number; end: number } | null>(null)
  const [bgmDragOffset, setBgmDragOffset] = useState<number | null>(null)
  const localBusyRef = useRef(false)
  const busyRef = isPointerBusyRef ?? localBusyRef
  const { scrollRef, autoFollow, setAutoFollow, startPlayheadScrub, onTimelineWheel } = useTimelineViewport({
    timelineRef, scrollRef: propScrollRef, duration, time, isPlaying, zoom, onZoomChange: setZoom, onSeek, isBusyRef: busyRef,
  })

  const pct = (s: number) => `${(Math.min(s, duration) / Math.max(0.1, duration)) * 100}%`
  const slotW = (s: { start_sec: number; end_sec: number }) => ({ left: pct(s.start_sec), width: `calc(${pct(Math.max(0.1, s.end_sec - s.start_sec))} - 2px)` })
  const duckPct = Math.round((mix.duck_level ?? 0.2) * 100)
  const isExtractedAudio = Boolean(audioPath && extractedAudioPath && audioPath === extractedAudioPath)
  const audioSummary = isAudioReady && bgmPath ? (isExtractedAudio ? 'Kaynak Ses + BGM' : 'TTS + BGM Hazır') : isAudioReady ? (isExtractedAudio ? 'Kaynak Ses' : 'TTS Hazır') : 'Ses Yok'
  const hasRealWave = Boolean(waveformPeaks && waveformPeaks.length > 0)
  const waveBars = hasRealWave && waveformPeaks ? waveformPeaks : WAVE_BARS
  const voiceFillRatio = isAudioReady ? Math.min(1, Math.max(0.15, (voiceDurationSec || duration) / Math.max(0.5, duration))) : 0
  const filledBarsCount = Math.round(waveBars.length * voiceFillRatio)

  const extra = Math.max(0, timelineHeight - 185)
  const visH = Math.round(30 + Math.min(36, extra * 0.18))
  const fxH = Math.round(18 + Math.min(10, extra * 0.05))
  const subH = Math.round(20 + Math.min(16, extra * 0.08))
  const audH = Math.round(22 + Math.min(16, extra * 0.08))
  const visDur = duration / Math.max(1, zoom)
  const step = visDur <= 12 ? 1 : visDur <= 25 ? 2 : visDur <= 55 ? 5 : 10
  const rulerTicks = Array.from({ length: Math.floor(duration / step) + 1 }, (_, i) => i * step)
  const trackStyle = zoom > 1 ? { width: `${Math.round(zoom * 100)}%`, minWidth: `${Math.max(520, slots.length * 140)}px` } : undefined

  const startHDrag = (e: ReactPointerEvent, onStep: (deltaSec: number, dx: number, trackPx: number) => void, onDone: () => void) => {
    if (e.button !== 0) return
    e.preventDefault()
    e.stopPropagation()
    const trackPx = Math.max(120, (timelineRef.current?.getBoundingClientRect().width ?? 600) - 96)
    const startX = e.clientX
    busyRef.current = true
    const onMove = (ev: PointerEvent) => {
      const dx = ev.clientX - startX
      onStep((dx / trackPx) * duration, dx, trackPx)
    }
    const stop = () => {
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerup', stop)
      window.removeEventListener('pointercancel', stop)
      busyRef.current = false
      onDone()
    }
    window.addEventListener('pointermove', onMove)
    window.addEventListener('pointerup', stop)
    window.addEventListener('pointercancel', stop)
  }

  const startEdgeTrim = (e: ReactPointerEvent, idx: number, baseDur: number, side: 'left' | 'right') => {
    let latestDelta = 0
    const baseStart = slots[idx]?.start_sec ?? 0
    const baseEnd = slots[idx]?.end_sec ?? baseStart + baseDur
    setTrimState({ idx, dur: baseDur })
    startHDrag(
      e,
      (deltaSec) => {
        let rawEdge = side === 'right' ? baseEnd + deltaSec : baseStart + deltaSec
        if (Math.abs(rawEdge - time) <= 0.18) rawEdge = time
        const nextDur = Math.max(0.5, Number((side === 'right' ? rawEdge - baseStart : baseEnd - rawEdge).toFixed(1)))
        latestDelta = Number((side === 'right' ? nextDur - baseDur : baseDur - nextDur).toFixed(1))
        setTrimState({ idx, dur: nextDur })
      },
      () => {
        setTrimState(null)
        if (latestDelta !== 0) {
          if (side === 'right') onResizeSceneAt?.(idx, latestDelta)
          else onTrimLeftAt?.(idx, latestDelta)
        }
      },
    )
  }

  const startCueTrim = (e: ReactPointerEvent, idx: number, startSec: number, baseEnd: number) => {
    let latestEnd = baseEnd
    setCueTrim({ idx, end: baseEnd })
    startHDrag(
      e,
      (deltaSec) => {
        latestEnd = Math.max(startSec + 0.5, Math.min(duration, Number((baseEnd + deltaSec).toFixed(1))))
        setCueTrim({ idx, end: latestEnd })
      },
      () => {
        setCueTrim(null)
        if (latestEnd !== baseEnd) onResizeCueEnd?.(idx, latestEnd)
      },
    )
  }

  const shownBgmOffset = bgmDragOffset ?? mix.bgm_offset_sec ?? 0
  const startBgmOffsetDrag = (e: ReactPointerEvent) => {
    if (!onSetBgmOffset) return
    const baseOff = mix.bgm_offset_sec ?? 0
    let latestOff = baseOff
    let moved = false
    setBgmDragOffset(baseOff)
    startHDrag(
      e,
      (_d, dx) => {
        if (Math.abs(dx) < 3 && !moved) return
        moved = true
        const step05 = Math.round(((baseOff + (dx / 10)) * 2)) / 2
        latestOff = Math.max(0, Math.min(60, Number(step05.toFixed(1))))
        setBgmDragOffset(latestOff)
      },
      () => {
        setBgmDragOffset(null)
        if (moved && latestOff !== baseOff) onSetBgmOffset(latestOff)
      },
    )
  }

  const openAudioAt = (x: number, y: number) => onOpenPopover?.({ kind: 'audio', x, y })
  const openTimelineMenu = (e: ReactMouseEvent) => { e.preventDefault(); onOpenPopover?.({ kind: 'timeline', x: e.clientX, y: e.clientY }) }

  return (
    <section data-testid="studio-timeline" style={{ height: `${timelineHeight}px` }} onContextMenu={openTimelineMenu} className="st-tl w-full">
      <div className="st-row st-tl-hdr">
        <div className="st-tl-row">
          <span className="st-tl-title">5 Katmanlı NLE Zaman Çizelgesi ({duration}s)</span>
          {autoDuck && <span className="st-tl-duck">Auto-Ducking %{duckPct}</span>}
        </div>
        <div data-testid="timeline-transport-bar" className="st-tl-row">
          <button type="button" onClick={() => onSeek(0)} className={`st-tl-rw ${CIRC_BTN}`} aria-label="Başa sar"><AppIcon name="rewind" className="w-3.5 h-3.5" /></button>
          <button type="button" onClick={onTogglePlay} className={`st-tl-play ${CIRC_BTN}`} aria-label={isPlaying ? 'Duraklat' : 'Oynat'}><AppIcon name={isPlaying ? 'pause' : 'play'} className="w-3.5 h-3.5" /></button>
          <span className="st-tl-time">{fmt(time)} / {fmt(duration)}</span>
          <button type="button" data-testid="timeline-actions-btn" onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); onOpenPopover?.({ kind: 'clip', x: r.left, y: Math.max(12, r.top - 360), slotIdx: safeSelectedIdx }) }} className="st-tl-act-btn">⋮ İşlemler</button>
        </div>
        <div className="st-tl-row">
          <button type="button" data-testid="timeline-autofollow-btn" aria-pressed={autoFollow} onClick={() => setAutoFollow((v) => !v)} className={`st-tl-follow ${autoFollow ? 'st-tl-follow-on' : ''}`}>Takip</button>
          <div className="st-tl-zoom">
            <button type="button" aria-label="Uzaklaş" onClick={() => setZoom((z) => Math.max(1, Number((z - 0.5).toFixed(2))))} className="st-tl-zbtn">−</button>
            <input type="range" aria-label="Zaman Çizelgesi Zoom" min={1} max={4} step={0.25} value={zoom} onChange={(e) => setZoom(Number(e.target.value))} className="st-tl-zrng" />
            <button type="button" aria-label="Yakınlaş" onClick={() => setZoom((z) => Math.min(4, Number((z + 0.5).toFixed(2))))} className="st-tl-zbtn">+</button>
            <span className="st-tl-zval">{zoom.toFixed(1)}x</span>
          </div>
          <span className="st-ok-pill">%{mediaReadyPercent} Medya • {audioSummary}</span>
        </div>
      </div>

      <div ref={scrollRef} data-testid="timeline-scroll-container" className="st-tl-scroll" onWheel={onTimelineWheel}>
        <div
          ref={timelineRef}
          onPointerDown={onPointerSeek}
          onPointerMove={(e) => { if (!busyRef.current && !dragState && !trimState && bgmDragOffset === null) onPointerSeek(e) }}
          style={trackStyle}
          className="st-tl-grid"
        >
          <span data-testid="timeline-sticky-label" className={`${STICKY_LBL} text-[9px]`}>Cetvel</span>
          <div data-testid="timeline-ruler" onPointerDown={startPlayheadScrub} onContextMenu={(e) => { stopP(e); openTimelineMenu(e) }} className="st-tl-ruler">
            {rulerTicks.map((s) => (
              <button key={s} type="button" onPointerDown={stopP} onClick={(e) => { stopP(e); onSeek(s) }} style={{ left: pct(s) }} className={`st-tl-tick ${s === 0 ? 'translate-x-0' : s >= duration - 1 ? '-translate-x-full' : '-translate-x-1/2'}`}>{s}s</button>
            ))}
            <span data-testid="timeline-playhead-handle" onPointerDown={startPlayheadScrub} className="st-tl-cur" style={{ left: pct(time) }}>{fmt(time)}</span>
          </div>

          <span data-testid="timeline-sticky-label" className={STICKY_LBL}>Görsel</span>
          <div ref={visualTrackRef} style={{ height: `${visH}px` }} className="st-trk">
            {slots.map((s, idx) => {
              const thumb = IMG_EXT_RE.test(s.media_path) ? s.media_path : s.reference_frame || ''
              const segDur = Math.max(0.5, Number((s.end_sec - s.start_sec).toFixed(1)))
              const badge = cleanSlotBadge(s, idx)
              const poolReplaceHi = dragState?.kind === 'pool' && dragState.mode === 'replace' && dragState.targetIdx === idx
              const draggingSelf = dragState?.kind === 'clip' && dragState.fromIdx === idx
              return (
                <div
                  key={s.slot_id || idx}
                  data-testid={`timeline-slot-${idx}`}
                  data-slot-idx={idx}
                  title={s.media_path ? `${badge.title} — ${baseName(s.media_path)}` : badge.title}
                  style={slotW(s)}
                  onPointerDown={(e) => onStartClipDrag?.(e, idx, badge.title)}
                  onClick={(e) => { stopP(e); if (!consumeJustDragged?.()) onSelectScene(idx) }}
                  onContextMenu={(e) => { e.preventDefault(); stopP(e); onSelectScene(idx); onOpenPopover?.({ kind: 'clip', x: e.clientX, y: e.clientY, slotIdx: idx }) }}
                  className={`${T_BLOCK} st-seg group ${s.media_path ? 'text-[#07090E]' : 'bg-[#F7F9FC] border-dashed text-[#64748B]'} ${idx === previewIdx ? 'st-seg-sel ring-2 ring-[#0A192F]' : ''} ${poolReplaceHi || fileDropHoverSlot === idx ? 'ring-2 ring-sky-500' : ''} ${draggingSelf ? 'opacity-50' : ''}`}
                >
                  {thumb && (
                    <>
                      <img src={toSafeAssetUrl(thumb)} alt="" aria-hidden="true" className="st-thumb-img" />
                      <span aria-hidden="true" className="st-thumb-grad" />
                    </>
                  )}
                  {onTrimLeftAt && <span data-testid={`timeline-trim-left-${idx}`} title="Sol kenardan kırp" onPointerDown={(e) => startEdgeTrim(e, idx, segDur, 'left')} onClick={stopP} className="st-trim-h st-trim-l" />}
                  <span className={`st-tl-slbl ${thumb ? 'text-white drop-shadow-xs' : s.media_path ? 'text-[#07090E]' : 'text-[#64748B]'}`}>{badge.title}</span>
                  {badge.mediaBadge && <span className="st-mtag">{badge.mediaBadge}</span>}
                  {trimState?.idx === idx && <span data-testid="timeline-trim-live" className="st-trim-pill">{trimState.dur.toFixed(1)}s</span>}
                  {onResizeSceneAt && <span data-testid={`timeline-trim-${idx}`} title="Süreyi uzat/kısalt" onPointerDown={(e) => startEdgeTrim(e, idx, segDur, 'right')} onClick={stopP} className="st-trim-h st-trim-r" />}
                </div>
              )
            })}
            {dragState && dragState.indicatorPct !== null && (
              <div data-testid="timeline-drop-indicator" style={{ left: `${dragState.indicatorPct}%` }} className="st-drop-line" />
            )}
            <div className="st-ph" style={{ left: pct(time) }} />
          </div>

          <span data-testid="timeline-sticky-label" className={STICKY_LBL}>Geçiş</span>
          <div style={{ height: `${fxH}px` }} className="st-trk overflow-visible">
            {slots.map((s, idx) => {
              const trKey = s.transition || 'crossfade'
              const tr = TR_SHORT[trKey] || 'FADE'
              const mot = s.motionEffect
              const fxLabel = trKey === 'cut' && (!mot || mot === 'none') ? 'CUT' : `${tr} • ${mot || 'zoom_in'}`
              const openCut = (e: ReactMouseEvent) => { e.preventDefault(); stopP(e); onOpenFxTab(idx); onOpenPopover?.({ kind: 'cut', x: e.clientX, y: e.clientY, slotIdx: idx }) }
              return (
                <div key={`fx_${s.slot_id || idx}`} style={slotW(s)} onPointerDown={stopP} onClick={openCut} onContextMenu={openCut} title={fxLabel} className={`${T_BLOCK} st-seg ${safeSelectedIdx === idx ? 'st-seg-on' : ''}`}>
                  <span className="truncate w-full px-3">{fxLabel}</span>
                </div>
              )
            })}
            {slots.map((s, idx) => s.start_sec > 0 ? (
              <button
                key={`cut_${s.slot_id || idx}`} type="button" data-testid={`timeline-cut-${idx}`} style={{ left: pct(s.start_sec) }}
                aria-label={`Kesim ${idx} Geçişi`} title="Kesim & Geçiş Ayarları"
                onPointerDown={stopP}
                onClick={(e) => { stopP(e); onTriggerFxPreview?.(idx); onOpenPopover?.({ kind: 'cut', x: e.clientX, y: e.clientY, slotIdx: idx }) }}
                onContextMenu={(e) => { e.preventDefault(); stopP(e); onOpenPopover?.({ kind: 'cut', x: e.clientX, y: e.clientY, slotIdx: idx }) }}
                className="st-cut-btn"
              ><AppIcon name="bolt" className="w-2.5 h-2.5" /></button>
            ) : null)}
            <div className="st-ph" style={{ left: pct(time) }} />
          </div>

          <div data-testid="timeline-sticky-label" className={STICKY_LBL}>
            <button type="button" aria-label="Altyazı Görünürlüğü" title={hideSubtitles ? 'Altyazıyı Göster' : 'Altyazıyı Gizle'} onPointerDown={stopP} onClick={onToggleHideSubtitles} className={`st-eye ${hideSubtitles ? 'st-eye-off' : ''}`}>{hideSubtitles ? 'G' : 'A'}</button>
            <span>Altyazı</span>
          </div>
          <div style={{ height: `${subH}px` }} onContextMenu={(e) => { e.preventDefault(); stopP(e); onOpenPopover?.({ kind: 'subtitle', x: e.clientX, y: e.clientY }) }} className="st-trk">
            {cues.map((c, idx) => {
              const liveEnd = cueTrim?.idx === idx ? cueTrim.end : c.end_sec
              return (
                <div
                  key={c.index || idx}
                  data-testid={`timeline-cue-${idx}`}
                  style={slotW({ start_sec: c.start_sec, end_sec: liveEnd })}
                  onPointerDown={stopP}
                  onClick={(e) => { stopP(e); onSelectScene(Math.min(idx, Math.max(0, slots.length - 1))) }}
                  onDoubleClick={(e) => { stopP(e); onSelectScene(Math.min(idx, Math.max(0, slots.length - 1))); onOpenPopover?.({ kind: 'subtitle', x: e.clientX, y: e.clientY }) }}
                  className={`${T_BLOCK} st-seg group text-[9px] ${activeCue?.index === c.index ? 'st-seg-on' : ''}`}
                >
                  <span className="truncate w-full pr-1">{c.text}</span>
                  {onResizeCueEnd && (
                    <span data-testid={`timeline-cue-trim-${idx}`} title="Altyazı bitiş süresini ayarla" onPointerDown={(e) => startCueTrim(e, idx, c.start_sec, c.end_sec)} onClick={stopP} className="st-trim-h st-trim-r" />
                  )}
                </div>
              )
            })}
            <div className="st-ph" style={{ left: pct(time) }} />
          </div>

          <div data-testid="timeline-sticky-label" className={STICKY_LBL}>
            <button type="button" aria-label="Konuşma Sessize Al" onPointerDown={stopP} onClick={() => onToggleMuteTrack?.('voice')} className={`st-mute ${mutedTracks.voice ? 'bg-red-500/20 st-mute-on' : ''}`}>M</button>
            <button type="button" aria-label="Ses Mikseri" title="Ses Mikseri" onPointerDown={stopP} onClick={(e) => openAudioAt(e.clientX, e.clientY)} className="st-tl-gear"><AppIcon name="settings" className="w-3 h-3" /></button>
            <span>Konuşma</span>
          </div>
          <div data-testid="timeline-track-voice" style={{ height: `${audH}px` }} onContextMenu={(e) => { e.preventDefault(); stopP(e); openAudioAt(e.clientX, e.clientY) }} className="st-trk st-row st-tl-aud">
            {audioPath && (
              <svg data-testid="timeline-waveform-svg" data-waveform-source={hasRealWave ? 'real' : 'fallback'} viewBox={`0 0 ${waveBars.length * 5} 20`} preserveAspectRatio="none" aria-hidden="true" className="st-tl-wav">
                {waveBars.map((h, i) => {
                  const active = i < filledBarsCount
                  const barColor = !active ? '#CBD5E1' : ttsMode === 'fallback' ? '#D97706' : '#0A192F'
                  const barH = Math.max(2, (active ? h : Math.round(h * 0.45)) * 0.18)
                  return <rect key={i} x={i * 5 + 1} y={(20 - barH) / 2} width={3} height={barH} rx={1} fill={barColor} />
                })}
              </svg>
            )}
            <span className={`st-tl-tag ${!audioPath ? 'text-[#64748B]' : ttsMode === 'fallback' ? 'text-amber-700 font-semibold' : 'text-[#0A192F] font-semibold'}`}>
              {`${!audioPath ? 'TTS: Yok' : isExtractedAudio ? 'Kaynak Ses Söküldü' : ttsMode === 'fallback' ? 'TTS: Geçici Sessiz' : ttsMode === 'gemini_tts' ? 'Stüdyo TTS Hazır' : ttsMode === 'edge_tts' ? 'Neural TTS Hazır' : 'TTS: Hazır'} (%${mix.voice})`}
            </span>
            <span className={`st-tl-tag ${hasOrigAudio ? 'text-emerald-700' : 'text-[#64748B]'}`}>{hasOrigAudio ? `Kaynak Ses: %${mix.template}` : 'Kaynak Ses: Kapalı'}</span>
            <div className="st-ph" style={{ left: pct(time) }} />
          </div>

          <div data-testid="timeline-sticky-label" className={STICKY_LBL}>
            <button type="button" aria-label="BGM Sessize Al" onPointerDown={stopP} onClick={() => onToggleMuteTrack?.('bgm')} className={`st-mute ${mutedTracks.bgm ? 'bg-red-500/20 st-mute-on' : ''}`}>M</button>
            <span>Arka Plan Müziği (BGM)</span>
          </div>
          <div data-testid="timeline-track-bgm" style={{ height: `${audH}px` }} title="Yatay sürükle: BGM başlangıç ofseti" onPointerDown={startBgmOffsetDrag} onContextMenu={(e) => { e.preventDefault(); stopP(e); openAudioAt(e.clientX, e.clientY) }} className="st-trk st-tl-bgm">
            <div className={`st-bgm-bar ${bgmPath ? 'opacity-100' : 'opacity-40'}`} />
            <span className={`relative z-10 ${bgmPath ? 'text-emerald-800 font-semibold truncate max-w-[38%]' : 'text-[#64748B]'}`}>{`${bgmPath ? `BGM: ${baseName(bgmPath)}` : 'BGM: Yok'} (%${mix.bgm ?? 35})`}</span>
            <span data-testid="timeline-bgm-offset" className="st-tl-off">Ofset: +{shownBgmOffset.toFixed(1)}s</span>
            {mix.suppress_vocals && <span className="relative z-10 text-emerald-700">• Vokal Bastırıcı</span>}
            <div className="st-ph" style={{ left: pct(time) }} />
          </div>
        </div>
      </div>
    </section>
  )
}
