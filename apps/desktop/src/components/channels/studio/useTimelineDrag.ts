import { useCallback, useEffect, useRef, useState, type PointerEvent as ReactPointerEvent, type RefObject } from 'react'
import type { ChannelMediaAsset, TemplateSlotItem } from '../channelTypes'

export type TimelineDragState =
  | { kind: 'clip'; fromIdx: number; label: string; x: number; y: number; targetIdx: number | null; indicatorPct: number | null }
  | {
      kind: 'pool'
      asset: ChannelMediaAsset
      label: string
      x: number
      y: number
      mode: 'replace' | 'insert' | null
      targetIdx: number | null
      insertIdx: number | null
      indicatorPct: number | null
    }

interface UseTimelineDragOpts {
  timelineRef: RefObject<HTMLDivElement | null>
  scrollRef?: RefObject<HTMLDivElement | null>
  slots: TemplateSlotItem[]
  duration: number
  onSelectScene: (idx: number) => void
  onReorderScene: (fromIdx: number, toIdx: number) => void
  onAssignPoolMedia: (slotIdx: number, asset: ChannelMediaAsset) => void
  onInsertPoolMedia: (insertIdx: number, asset: ChannelMediaAsset) => void
}

function slotHitFromTime(cx: number, left: number, width: number, slots: TemplateSlotItem[], duration: number) {
  const t = Math.max(0, Math.min(1, (cx - left) / width)) * Math.max(0.1, duration)
  for (let i = 0; i < slots.length; i++) {
    const s = slots[i]
    if (t <= s.end_sec || i === slots.length - 1) {
      return { idx: i, ratio: Math.max(0, Math.min(1, (t - s.start_sec) / Math.max(0.1, s.end_sec - s.start_sec))) }
    }
  }
  return null
}

function inBox(cx: number, cy: number, r: DOMRect, requireY: boolean, pad: number) {
  return r.width > 0 && cx >= r.left && cx <= r.right && (!requireY || r.height === 0 || (cy >= r.top - pad && cy <= r.bottom + pad))
}

function edgeScroll(clientX: number, sc: HTMLDivElement | null) {
  if (!sc || sc.scrollWidth <= sc.clientWidth) return
  const r = sc.getBoundingClientRect()
  if (r.width <= 0) return
  const maxScroll = sc.scrollWidth - sc.clientWidth
  if (clientX > r.right - 44) sc.scrollLeft = Math.min(maxScroll, sc.scrollLeft + 14)
  else if (clientX < r.left + 44) sc.scrollLeft = Math.max(0, sc.scrollLeft - 14)
}

export function resolveSlotHit(
  cx: number,
  cy: number,
  trackEl: HTMLDivElement | null,
  tlEl: HTMLDivElement | null,
  slots: TemplateSlotItem[],
  duration: number,
  requireY: boolean,
): { idx: number; ratio: number } | null {
  if (!slots.length) return null
  const el = typeof document.elementFromPoint === 'function' ? document.elementFromPoint(cx, cy) : null
  const slotEl = el?.closest<HTMLElement>('[data-slot-idx]')
  if (slotEl) {
    const idx = Number(slotEl.dataset.slotIdx)
    if (Number.isInteger(idx) && idx >= 0 && idx < slots.length) {
      const r = slotEl.getBoundingClientRect()
      return { idx, ratio: r.width > 0 ? Math.max(0, Math.min(1, (cx - r.left) / r.width)) : 0.5 }
    }
  }
  const nodes = trackEl?.querySelectorAll<HTMLElement>('[data-slot-idx]')
  if (nodes) {
    for (let i = 0; i < nodes.length; i++) {
      const r = nodes[i].getBoundingClientRect()
      const idx = Number(nodes[i].dataset.slotIdx)
      if (Number.isInteger(idx) && idx >= 0 && idx < slots.length && inBox(cx, cy, r, requireY, 12)) {
        return { idx, ratio: Math.max(0, Math.min(1, (cx - r.left) / r.width)) }
      }
    }
  }
  const tr = trackEl?.getBoundingClientRect()
  if (tr && inBox(cx, cy, tr, requireY, 16)) return slotHitFromTime(cx, tr.left, tr.width, slots, duration)
  const tl = tlEl?.getBoundingClientRect()
  if (tl && tl.width > 120 && cx >= tl.left + 96 && cx <= tl.right && (!requireY || tl.height === 0 || (cy >= tl.top - 16 && cy <= tl.bottom + 16))) {
    return slotHitFromTime(cx, tl.left + 96, Math.max(1, tl.width - 96), slots, duration)
  }
  return null
}

export function useTimelineDrag(opts: UseTimelineDragOpts) {
  const visualTrackRef = useRef<HTMLDivElement | null>(null)
  const isPointerBusyRef = useRef(false)
  const justDraggedRef = useRef(false)
  const cleanupRef = useRef<(() => void) | null>(null)
  const [dragState, setDragState] = useState<TimelineDragState | null>(null)
  const latestRef = useRef(opts)
  latestRef.current = opts

  useEffect(() => () => { cleanupRef.current?.() }, [])

  const consumeJustDragged = useCallback(() => {
    if (!justDraggedRef.current) return false
    justDraggedRef.current = false
    return true
  }, [])

  const runSession = useCallback((e: ReactPointerEvent, onStep: (ev: PointerEvent) => void, onEnd: (ev: PointerEvent, active: boolean) => void) => {
    cleanupRef.current?.()
    const [sx, sy] = [e.clientX, e.clientY]
    let active = false
    isPointerBusyRef.current = true
    const onMove = (ev: PointerEvent) => {
      if (!active && Math.hypot(ev.clientX - sx, ev.clientY - sy) < 5) return
      active = true
      edgeScroll(ev.clientX, latestRef.current.scrollRef?.current ?? null)
      onStep(ev)
    }
    const clear = () => {
      cleanupRef.current = null
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerup', stop)
      window.removeEventListener('pointercancel', stop)
      isPointerBusyRef.current = false
      setDragState(null)
    }
    const stop = (ev: PointerEvent) => {
      clear()
      if (active) { justDraggedRef.current = true; setTimeout(() => { justDraggedRef.current = false }, 0) }
      onEnd(ev, active)
    }
    cleanupRef.current = clear
    window.addEventListener('pointermove', onMove)
    window.addEventListener('pointerup', stop)
    window.addEventListener('pointercancel', stop)
  }, [])

  const startClipDrag = useCallback((e: ReactPointerEvent, fromIdx: number, label: string) => {
    if (e.button !== 0) return
    e.stopPropagation()
    let tgt: number | null = fromIdx
    runSession(
      e,
      (ev) => {
        const { slots, duration, timelineRef } = latestRef.current
        const hit = resolveSlotHit(ev.clientX, ev.clientY, visualTrackRef.current, timelineRef.current, slots, duration, false)
        tgt = hit?.idx ?? fromIdx
        const s = slots[tgt]
        const indicatorPct = s ? ((tgt > fromIdx ? s.end_sec : s.start_sec) / Math.max(0.1, duration)) * 100 : null
        setDragState({ kind: 'clip', fromIdx, label, x: ev.clientX, y: ev.clientY, targetIdx: tgt, indicatorPct })
      },
      (ev, active) => {
        if (!active) latestRef.current.onSelectScene(fromIdx)
        else if (ev.type === 'pointerup' && tgt !== null && tgt !== fromIdx) latestRef.current.onReorderScene(fromIdx, tgt)
      },
    )
  }, [runSession])

  const startPoolDrag = useCallback((e: ReactPointerEvent, asset: ChannelMediaAsset) => {
    if (e.button !== 0) return
    const label = asset.label || asset.file_path.split(/[\\/]/).pop() || 'Medya'
    let mode: 'replace' | 'insert' | null = null
    let targetIdx: number | null = null
    let insertIdx: number | null = null
    runSession(
      e,
      (ev) => {
        const { slots, duration, timelineRef } = latestRef.current
        const hit = resolveSlotHit(ev.clientX, ev.clientY, visualTrackRef.current, timelineRef.current, slots, duration, true)
        const s = hit ? slots[hit.idx] : undefined
        if (!hit || !s) {
          mode = null; targetIdx = null; insertIdx = null
          setDragState({ kind: 'pool', asset, label, x: ev.clientX, y: ev.clientY, mode: null, targetIdx: null, insertIdx: null, indicatorPct: null })
          return
        }
        if (hit.ratio < 0.2 || hit.ratio > 0.8) {
          mode = 'insert'; targetIdx = null; insertIdx = hit.ratio < 0.2 ? hit.idx : hit.idx + 1
          const pct = ((hit.ratio < 0.2 ? s.start_sec : s.end_sec) / Math.max(0.1, duration)) * 100
          setDragState({ kind: 'pool', asset, label, x: ev.clientX, y: ev.clientY, mode, targetIdx: null, insertIdx, indicatorPct: pct })
        } else {
          mode = 'replace'; targetIdx = hit.idx; insertIdx = null
          setDragState({ kind: 'pool', asset, label, x: ev.clientX, y: ev.clientY, mode, targetIdx, insertIdx: null, indicatorPct: null })
        }
      },
      (ev, active) => {
        if (!active || ev.type !== 'pointerup') return
        if (mode === 'replace' && targetIdx !== null) latestRef.current.onAssignPoolMedia(targetIdx, asset)
        else if (mode === 'insert' && insertIdx !== null) latestRef.current.onInsertPoolMedia(insertIdx, asset)
      },
    )
  }, [runSession])

  return { visualTrackRef, dragState, isPointerBusyRef, consumeJustDragged, startClipDrag, startPoolDrag }
}
