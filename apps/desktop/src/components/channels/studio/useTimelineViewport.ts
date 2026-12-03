import { useCallback, useEffect, useRef, useState, type MutableRefObject, type PointerEvent as ReactPointerEvent, type RefObject, type WheelEvent as ReactWheelEvent } from 'react'

interface UseTimelineViewportOpts {
  timelineRef: RefObject<HTMLDivElement | null>
  scrollRef?: RefObject<HTMLDivElement | null>
  duration: number
  time: number
  isPlaying: boolean
  zoom: number
  onZoomChange: (fn: number | ((z: number) => number)) => void
  onSeek: (t: number) => void
  isBusyRef?: MutableRefObject<boolean>
}

const LABEL_OFFSET = 96
const EDGE_PX = 48

export function useTimelineViewport(opts: UseTimelineViewportOpts) {
  const localScrollRef = useRef<HTMLDivElement | null>(null)
  const scrollRef = opts.scrollRef ?? localScrollRef
  const [autoFollow, setAutoFollow] = useState(true)
  const latestRef = useRef(opts)
  latestRef.current = opts
  const cleanupRef = useRef<(() => void) | null>(null)

  useEffect(() => () => { cleanupRef.current?.() }, [])

  useEffect(() => {
    if (!opts.isPlaying || !autoFollow || opts.zoom <= 1) return
    const sc = scrollRef.current
    const tl = opts.timelineRef.current
    if (!sc || !tl) return
    const viewW = sc.clientWidth
    const maxScroll = sc.scrollWidth - viewW
    if (viewW <= 0 || maxScroll <= 0) return
    const totalW = Math.max(tl.scrollWidth, sc.scrollWidth)
    const trackW = Math.max(1, totalW - LABEL_OFFSET)
    const phX = LABEL_OFFSET + (Math.min(Math.max(0, opts.time), opts.duration) / Math.max(0.1, opts.duration)) * trackW
    if (phX > sc.scrollLeft + viewW * 0.85) {
      sc.scrollLeft = Math.min(maxScroll, Math.max(0, Math.round(phX - LABEL_OFFSET - (viewW - LABEL_OFFSET) * 0.2)))
    } else if (phX < sc.scrollLeft + LABEL_OFFSET) {
      sc.scrollLeft = Math.max(0, Math.round(phX - LABEL_OFFSET - 16))
    }
  }, [opts.isPlaying, autoFollow, opts.zoom, opts.time, opts.duration, opts.timelineRef, scrollRef])

  const seekFromX = useCallback((clientX: number) => {
    const { timelineRef, duration, onSeek } = latestRef.current
    const sc = scrollRef.current
    const tl = timelineRef.current
    const sr = sc?.getBoundingClientRect()
    const tr = tl?.getBoundingClientRect()
    let contentX = 0
    let trackW = 1
    if (sc && sr && sr.width > 0 && sc.scrollWidth > LABEL_OFFSET) {
      contentX = clientX - sr.left + sc.scrollLeft - LABEL_OFFSET
      trackW = Math.max(1, Math.max(tr?.width ?? 0, sc.scrollWidth) - LABEL_OFFSET)
    } else if (tr && tr.width > LABEL_OFFSET) {
      contentX = clientX - (tr.left + LABEL_OFFSET)
      trackW = Math.max(1, tr.width - LABEL_OFFSET)
    } else {
      return
    }
    onSeek(Math.max(0, Math.min(1, contentX / trackW)) * duration)
  }, [scrollRef])

  const startPlayheadScrub = useCallback((e: ReactPointerEvent) => {
    if (e.button !== 0) return
    e.preventDefault()
    e.stopPropagation()
    cleanupRef.current?.()
    if (latestRef.current.isBusyRef) latestRef.current.isBusyRef.current = true
    let lastX = e.clientX
    let rafId = 0
    seekFromX(lastX)
    const stepEdge = () => {
      const sc = scrollRef.current
      if (sc && sc.scrollWidth > sc.clientWidth) {
        const sr = sc.getBoundingClientRect()
        const maxScroll = sc.scrollWidth - sc.clientWidth
        const dist = sr.width <= 0 ? 0 : lastX > sr.right - EDGE_PX ? lastX - (sr.right - EDGE_PX) : lastX < sr.left + EDGE_PX ? -(sr.left + EDGE_PX - lastX) : 0
        if (dist !== 0) {
          const step = Math.sign(dist) * Math.max(4, Math.ceil((Math.abs(dist) / EDGE_PX) * 18))
          const next = Math.max(0, Math.min(maxScroll, sc.scrollLeft + step))
          if (next !== sc.scrollLeft) { sc.scrollLeft = next; seekFromX(lastX) }
        }
      }
      rafId = requestAnimationFrame(stepEdge)
    }
    const onMove = (ev: PointerEvent) => { lastX = ev.clientX; seekFromX(lastX) }
    const stop = () => {
      cleanupRef.current = null
      cancelAnimationFrame(rafId)
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerup', stop)
      window.removeEventListener('pointercancel', stop)
      if (latestRef.current.isBusyRef) latestRef.current.isBusyRef.current = false
    }
    cleanupRef.current = stop
    window.addEventListener('pointermove', onMove)
    window.addEventListener('pointerup', stop)
    window.addEventListener('pointercancel', stop)
    rafId = requestAnimationFrame(stepEdge)
  }, [scrollRef, seekFromX])

  const onTimelineWheel = useCallback((e: ReactWheelEvent<HTMLDivElement>) => {
    if (e.ctrlKey || e.metaKey) {
      e.preventDefault()
      latestRef.current.onZoomChange((z) => Math.max(1, Math.min(4, Number((z + (e.deltaY < 0 ? 0.25 : -0.25)).toFixed(2)))))
      return
    }
    const sc = scrollRef.current
    if (!sc || sc.scrollWidth <= sc.clientWidth) return
    const delta = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY
    if (delta !== 0) {
      e.preventDefault()
      sc.scrollLeft = Math.max(0, Math.min(sc.scrollWidth - sc.clientWidth, sc.scrollLeft + delta))
    }
  }, [scrollRef])

  return { scrollRef, autoFollow, setAutoFollow, startPlayheadScrub, onTimelineWheel }
}
