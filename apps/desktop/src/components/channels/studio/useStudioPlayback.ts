import { useCallback, useEffect, useRef, useState, type MouseEvent as ReactMouseEvent, type PointerEvent as ReactPointerEvent, type RefObject, type SyntheticEvent } from 'react'
import type { ChannelShortsTemplate, TemplateSlotItem } from '../channelTypes'
import type { AudioMix } from './studioShared'

const LEFT_W_KEY = 'hustler_studio_rail_w_v3'
const DEFAULT_RAIL_W = 420
const TL_H_KEY = 'hustler_studio_tl_h'
const DEFAULT_TL_H = 264

function maxRailWidth(): number {
  const vw = typeof window !== 'undefined' && window.innerWidth > 0 ? window.innerWidth : 1440
  return Math.max(DEFAULT_RAIL_W, Math.min(820, vw - 360))
}

function readStoredNum(key: string, fallback: number, min: number, max: number): number {
  try {
    const raw = window.localStorage.getItem(key)
    const parsed = raw ? Number(raw) : NaN
    if (Number.isFinite(parsed)) return Math.max(min, Math.min(max, parsed))
  } catch { /* ignore storage read errors */ }
  return fallback
}

function writeStoredNum(key: string, val: number): void {
  try { window.localStorage.setItem(key, String(Math.round(val))) } catch { /* ignore storage write errors */ }
}

function startDragResize(
  isResizingRef: RefObject<boolean>,
  startPos: number,
  startVal: number,
  min: number,
  max: number,
  axis: 'x' | 'y',
  setter: (v: number) => void,
  storageKey: string,
): void {
  isResizingRef.current = true
  let latest = startVal
  const onMove = (ev: MouseEvent) => {
    if (!isResizingRef.current) return
    const delta = axis === 'x' ? ev.clientX - startPos : startPos - ev.clientY
    latest = Math.max(min, Math.min(max, startVal + delta))
    setter(latest)
  }
  const onUp = () => {
    isResizingRef.current = false
    if (latest !== startVal) writeStoredNum(storageKey, latest)
    window.removeEventListener('mousemove', onMove)
    window.removeEventListener('mouseup', onUp)
  }
  window.addEventListener('mousemove', onMove)
  window.addEventListener('mouseup', onUp)
}

export function useStudioPlayback(
  template: ChannelShortsTemplate,
  slots: TemplateSlotItem[],
  duration: number,
  mix: AudioMix,
  baseVideoPath: string,
  hasOrigAudio: boolean,
  autoDuck: boolean,
  onUpdateDurationIfDefault: (nextDur: number) => void,
) {
  const videoRef = useRef<HTMLVideoElement>(null)
  const voiceRef = useRef<HTMLAudioElement>(null)
  const bgmRef = useRef<HTMLAudioElement>(null)
  const timelineRef = useRef<HTMLDivElement>(null)
  const timelineScrollRef = useRef<HTMLDivElement>(null)
  const canvasRef = useRef<HTMLDivElement>(null)
  const isDraggingSubRef = useRef(false)
  const isResizingRef = useRef(false)

  const [time, setTime] = useState(0)
  const [seekVersion, setSeekVersion] = useState(0)
  const timeRef = useRef(0)
  timeRef.current = time
  const [isPlaying, setIsPlaying] = useState(false)
  const [panelWidth, setPanelWidth] = useState(() => readStoredNum(LEFT_W_KEY, DEFAULT_RAIL_W, 340, maxRailWidth()))
  const panelWidthRef = useRef(panelWidth)
  panelWidthRef.current = panelWidth
  const [timelineHeight, setTimelineHeight] = useState(() => readStoredNum(TL_H_KEY, DEFAULT_TL_H, 185, 520))
  const [mutedTracks, setMutedTracks] = useState<{ voice: boolean; bgm: boolean }>({ voice: false, bgm: false })
  const [selectedSceneIdx, setSelectedSceneIdx] = useState(0)
  const [isResultOpen, setIsResultOpen] = useState(false)
  const [videoLoadError, setVideoLoadError] = useState(!baseVideoPath)
  const lastRenderedAtRef = useRef(template.renderedAt)

  const activeIdx = slots.findIndex((s) => time >= s.start_sec && time < s.end_sec)
  const activeSlot = activeIdx >= 0 ? slots[activeIdx] : undefined
  const safeSelectedIdx = Math.max(0, Math.min(selectedSceneIdx, Math.max(0, slots.length - 1)))
  const previewIdx = isPlaying ? (activeIdx >= 0 ? activeIdx : safeSelectedIdx) : safeSelectedIdx

  useEffect(() => {
    timeRef.current = 0
    setTime(0)
    setSeekVersion((v) => v + 1)
    setIsPlaying(false)
    setSelectedSceneIdx(0)
    setIsResultOpen(false)
    setVideoLoadError(!baseVideoPath)
  }, [template.id])

  useEffect(() => {
    if (template.renderedAt && template.renderedAt !== lastRenderedAtRef.current) setIsResultOpen(true)
    lastRenderedAtRef.current = template.renderedAt
  }, [template.renderedAt])

  useEffect(() => { setVideoLoadError(!baseVideoPath) }, [baseVideoPath])
  useEffect(() => { if (isPlaying && activeIdx >= 0) setSelectedSceneIdx(activeIdx) }, [isPlaying, activeIdx])
  useEffect(() => { if (typeof voiceRef.current?.load === 'function') voiceRef.current.load() }, [template.audioPath])
  useEffect(() => { if (typeof bgmRef.current?.load === 'function') bgmRef.current.load() }, [template.bgmPath])

  useEffect(() => {
    if (!isPlaying) return
    let rafId = 0
    let lastTs = typeof performance !== 'undefined' ? performance.now() : Date.now()
    const resetLoop = () => {
      if (voiceRef.current) {
        voiceRef.current.currentTime = 0
        void voiceRef.current.play().catch(() => {})
      }
      if (videoRef.current && !videoLoadError) videoRef.current.currentTime = 0
      if (bgmRef.current && template.bgmPath) {
        const d = bgmRef.current.duration
        const off = mix.bgm_offset_sec ?? 0
        bgmRef.current.currentTime = Number.isFinite(d) && d > 0 ? off % d : off
      }
      timeRef.current = 0
      setTime(0)
      setSeekVersion((v) => v + 1)
    }
    const tick = (now: number) => {
      const dt = Math.max(0, Math.min(0.25, (now - lastTs) / 1000))
      lastTs = now
      const a = voiceRef.current
      const v = videoRef.current
      let next: number
      if (template.audioPath && a && !a.paused && Number.isFinite(a.currentTime)) {
        if (a.ended || a.currentTime >= duration) { resetLoop(); rafId = requestAnimationFrame(tick); return }
        next = a.currentTime
      } else if (!template.audioPath && v && !v.paused && !videoLoadError && Number.isFinite(v.currentTime)) {
        if (v.ended || v.currentTime >= duration) { resetLoop(); rafId = requestAnimationFrame(tick); return }
        next = v.currentTime
      } else {
        next = timeRef.current + dt * mix.speed
        if (next >= duration) { resetLoop(); rafId = requestAnimationFrame(tick); return }
      }
      if (Math.abs(next - timeRef.current) >= 0.032) {
        timeRef.current = next
        setTime(next)
      }
      rafId = requestAnimationFrame(tick)
    }
    rafId = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(rafId)
  }, [isPlaying, template.audioPath, template.bgmPath, videoLoadError, duration, mix.speed, mix.bgm_offset_sec])

  useEffect(() => {
    for (const el of [videoRef.current, voiceRef.current, bgmRef.current]) if (el) el.playbackRate = mix.speed
    const duckFactor = autoDuck && Boolean(template.audioPath && isPlaying) ? (mix.duck_level ?? 0.2) : 1
    const curSlot = slots[previewIdx] ?? activeSlot
    if (videoRef.current) {
      const muteBg = Boolean(template.audioPath) || Boolean(curSlot?.media_path) || !hasOrigAudio || curSlot?.keepTemplateAudio === false
      videoRef.current.muted = muteBg
      videoRef.current.volume = muteBg ? 0 : (mix.template / 100) * duckFactor
    }
    if (voiceRef.current) voiceRef.current.volume = mutedTracks.voice ? 0 : mix.voice / 100
    if (bgmRef.current) bgmRef.current.volume = mutedTracks.bgm ? 0 : ((mix.bgm ?? 35) / 100) * duckFactor
  }, [mix, mutedTracks, template.audioPath, autoDuck, hasOrigAudio, activeSlot?.keepTemplateAudio, slots[previewIdx]?.media_path, slots[previewIdx]?.keepTemplateAudio, isPlaying])

  const syncAndPlayAudio = (atSec: number) => {
    const a = voiceRef.current
    if (a && template.audioPath) {
      const vd = a.duration
      if (Number.isFinite(vd) && vd > 0 && atSec >= vd - 0.05) {
        a.pause()
      } else {
        if (a.paused && Math.abs(a.currentTime - atSec) > 0.15) a.currentTime = atSec
        void a.play().catch(() => {})
      }
    }
    const b = bgmRef.current
    if (b && template.bgmPath && b.paused) {
      const raw = atSec + (mix.bgm_offset_sec ?? 0)
      const bd = b.duration
      b.currentTime = Number.isFinite(bd) && bd > 0 ? raw % bd : raw
      void b.play().catch(() => {})
    }
  }

  const seek = (t: number) => {
    const next = Math.min(Math.max(0, t), duration)
    if (videoRef.current && !videoLoadError) videoRef.current.currentTime = next
    const a = voiceRef.current
    if (a) {
      const vd = a.duration
      const pastEnd = Number.isFinite(vd) && vd > 0 && next >= vd - 0.05
      a.currentTime = Number.isFinite(vd) && vd > 0 ? Math.min(next, vd) : next
      if (isPlaying) {
        if (pastEnd) a.pause()
        else if (template.audioPath && a.paused) void a.play().catch(() => {})
      }
    }
    if (bgmRef.current && template.bgmPath) {
      const raw = next + (mix.bgm_offset_sec ?? 0)
      const bd = bgmRef.current.duration
      bgmRef.current.currentTime = Number.isFinite(bd) && bd > 0 ? raw % bd : raw
    }
    timeRef.current = next
    setTime(next)
    setSeekVersion((v) => v + 1)
  }

  const togglePlay = () => {
    const v = videoRef.current
    if (!v || videoLoadError) {
      const next = !isPlaying
      setIsPlaying(next)
      if (next) {
        syncAndPlayAudio(timeRef.current)
      } else {
        voiceRef.current?.pause()
        bgmRef.current?.pause()
      }
      return
    }
    if (v.paused) {
      void v.play().then(() => setIsPlaying(true)).catch(() => setIsPlaying(true))
      syncAndPlayAudio(timeRef.current)
    } else {
      v.pause()
      voiceRef.current?.pause()
      bgmRef.current?.pause()
      setIsPlaying(false)
    }
  }

  const handleVideoLoadedData = (e: SyntheticEvent<HTMLVideoElement>) => {
    setVideoLoadError(false)
    const v = e.currentTarget
    if (v.currentTime === 0) {
      const target = timeRef.current > 0.05 ? timeRef.current : 0.05
      v.currentTime = Number.isFinite(v.duration) && v.duration > 0.05 ? Math.min(target, v.duration) : target
    }
    if (Number.isFinite(v.duration) && v.duration > 1 && (template.durationSec === undefined || template.durationSec === 15)) {
      onUpdateDurationIfDefault(Math.round(v.duration))
    }
  }

  const toggleMuteTrack = (track: 'voice' | 'bgm') => setMutedTracks((prev) => ({ ...prev, [track]: !prev[track] }))

  const onPointerSeek = (e: ReactPointerEvent<HTMLDivElement>, offsetLeft = 96) => {
    if (!timelineRef.current || (e.type === 'pointermove' && e.buttons !== 1)) return
    const r = timelineRef.current.getBoundingClientRect()
    const w = Math.max(1, r.width - offsetLeft)
    const relX = Math.max(0, Math.min(e.clientX - (r.left + offsetLeft), w))
    const nextTime = (relX / w) * duration
    seek(nextTime)
    const seekIdx = slots.findIndex((s) => nextTime >= s.start_sec && nextTime < s.end_sec)
    if (seekIdx >= 0) setSelectedSceneIdx(seekIdx)
    else if (slots.length > 0 && nextTime >= duration) setSelectedSceneIdx(slots.length - 1)
  }

  const handleResizeStart = useCallback((e: ReactMouseEvent) => {
    e.preventDefault()
    startDragResize(isResizingRef, e.clientX, panelWidthRef.current, 340, maxRailWidth(), 'x', setPanelWidth, LEFT_W_KEY)
  }, [])

  const resetLeftWidth = useCallback(() => {
    setPanelWidth(DEFAULT_RAIL_W)
    writeStoredNum(LEFT_W_KEY, DEFAULT_RAIL_W)
  }, [])

  const handleTimelineResizeStart = (e: ReactMouseEvent) => {
    e.preventDefault()
    startDragResize(isResizingRef, e.clientY, timelineHeight, 185, 520, 'y', setTimelineHeight, TL_H_KEY)
  }

  const resetTimelineHeight = () => {
    setTimelineHeight(DEFAULT_TL_H)
    writeStoredNum(TL_H_KEY, DEFAULT_TL_H)
  }

  const getActualVoiceDuration = () => {
    const d = voiceRef.current?.duration
    return d && Number.isFinite(d) && d > 0.5 ? Number(d.toFixed(1)) : duration
  }

  return {
    videoRef, voiceRef, bgmRef, timelineRef, timelineScrollRef, canvasRef, isDraggingSubRef,
    time, setTime, seekVersion, isPlaying, panelWidth, timelineHeight, mutedTracks, toggleMuteTrack,
    selectedSceneIdx, setSelectedSceneIdx, isResultOpen, setIsResultOpen, videoLoadError, setVideoLoadError,
    activeIdx, safeSelectedIdx, previewIdx,
    seek, togglePlay, handleVideoLoadedData, onPointerSeek,
    handleResizeStart, resetLeftWidth, handleTimelineResizeStart, resetTimelineHeight, getActualVoiceDuration,
  }
}
