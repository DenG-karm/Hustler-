import { useCallback, useEffect, useRef, useState } from 'react'
import type { ChannelShortsTemplate } from '../channelTypes'

const MAX_HISTORY = 30
const COALESCE_MS = 350
const COALESCE_KEYS = new Set(['narrationScript', 'audioMix', 'subtitleStyle'])

export interface StudioUndoSnapshot {
  slots?: ChannelShortsTemplate['slots']
  subtitleStyle?: ChannelShortsTemplate['subtitleStyle']
  subtitleCues?: ChannelShortsTemplate['subtitleCues']
  narrationScript?: string
  audioMix?: ChannelShortsTemplate['audioMix']
  durationSec?: number
  autoDucking?: boolean
  bgmPath?: string
  voiceId?: string
  mode?: ChannelShortsTemplate['mode']
}

function takeSnapshot(t: ChannelShortsTemplate): StudioUndoSnapshot {
  return {
    slots: t.slots ? t.slots.map((s) => ({ ...s })) : undefined,
    subtitleStyle: t.subtitleStyle ? { ...t.subtitleStyle } : undefined,
    subtitleCues: t.subtitleCues ? t.subtitleCues.map((c) => ({ ...c })) : undefined,
    narrationScript: t.narrationScript,
    audioMix: t.audioMix ? { ...t.audioMix } : undefined,
    durationSec: t.durationSec,
    autoDucking: t.autoDucking,
    bgmPath: t.bgmPath,
    voiceId: t.voiceId,
    mode: t.mode,
  }
}

export function useStudioUndo(
  template: ChannelShortsTemplate,
  onUpdate: (patch: Partial<ChannelShortsTemplate>) => void,
) {
  const pastRef = useRef<StudioUndoSnapshot[]>([])
  const futureRef = useRef<StudioUndoSnapshot[]>([])
  const coalesceRef = useRef<{ key: string; at: number } | null>(null)
  const templateRef = useRef(template)
  const onUpdateRef = useRef(onUpdate)
  const [, setVersion] = useState(0)

  templateRef.current = template
  onUpdateRef.current = onUpdate

  useEffect(() => {
    pastRef.current = []
    futureRef.current = []
    coalesceRef.current = null
    setVersion((v) => v + 1)
  }, [template.id])

  const updateWithUndo = useCallback((patch: Partial<ChannelShortsTemplate>) => {
    const keys = Object.keys(patch)
    const singleKey = keys.length === 1 && COALESCE_KEYS.has(keys[0]) ? keys[0] : null
    const now = Date.now()
    const canCoalesce = Boolean(
      singleKey &&
      pastRef.current.length > 0 &&
      coalesceRef.current?.key === singleKey &&
      now - coalesceRef.current.at <= COALESCE_MS,
    )

    if (!canCoalesce) {
      pastRef.current.push(takeSnapshot(templateRef.current))
      if (pastRef.current.length > MAX_HISTORY) pastRef.current.shift()
    }
    coalesceRef.current = singleKey ? { key: singleKey, at: now } : null
    futureRef.current = []
    setVersion((v) => v + 1)
    onUpdateRef.current(patch)
  }, [])

  const undo = useCallback(() => {
    const prev = pastRef.current.pop()
    if (!prev) return
    futureRef.current.push(takeSnapshot(templateRef.current))
    coalesceRef.current = null
    setVersion((v) => v + 1)
    onUpdateRef.current(prev)
  }, [])

  const redo = useCallback(() => {
    const next = futureRef.current.pop()
    if (!next) return
    pastRef.current.push(takeSnapshot(templateRef.current))
    coalesceRef.current = null
    setVersion((v) => v + 1)
    onUpdateRef.current(next)
  }, [])

  return {
    updateWithUndo,
    undo,
    redo,
    canUndo: pastRef.current.length > 0,
    canRedo: futureRef.current.length > 0,
  }
}
