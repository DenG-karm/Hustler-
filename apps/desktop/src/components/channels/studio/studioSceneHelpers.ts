import type { StudioCueWord, TemplateSlotItem } from '../channelTypes'

export interface SharedCueItem {
  index: number
  start_sec: number
  end_sec: number
  text: string
  words?: StudioCueWord[]
}

export function alignCuesToSlots(
  slots: TemplateSlotItem[],
  prevCues?: SharedCueItem[],
): SharedCueItem[] {
  return slots.map((s, i) => ({
    index: i + 1,
    start_sec: s.start_sec,
    end_sec: s.end_sec,
    text: s.subtitle ?? prevCues?.[i]?.text ?? '',
    words: prevCues?.[i] && (s.subtitle === undefined || s.subtitle === prevCues[i].text) ? prevCues[i].words : undefined,
  }))
}

export function retimeSlotsSequential(slots: TemplateSlotItem[]): {
  slots: TemplateSlotItem[]
  totalDuration: number
} {
  let cursor = 0
  const next = slots.map((s) => {
    const dur = Math.max(0.5, Number((s.end_sec - s.start_sec).toFixed(1)))
    const start_sec = Number(cursor.toFixed(1))
    const end_sec = Number((cursor + dur).toFixed(1))
    cursor = end_sec
    return { ...s, start_sec, end_sec }
  })
  return { slots: next, totalDuration: next[next.length - 1]?.end_sec ?? 15 }
}

function buildSplitPair(
  slots: TemplateSlotItem[],
  idx: number,
  cur: TemplateSlotItem,
  splitSec: number,
  wordCut: number,
  srcShift: number,
): TemplateSlotItem[] {
  const words = (cur.subtitle || '').trim().split(/\s+/).filter(Boolean)
  const leftSub = words.length > 0 ? words.slice(0, wordCut).join(' ') : cur.subtitle
  const rightSub = words.length > 1 ? words.slice(wordCut).join(' ') : ''
  const keepVid = Boolean(cur.media_path) && cur.media_type === 'video'
  const left: TemplateSlotItem = { ...cur, end_sec: splitSec, subtitle: leftSub }
  const right: TemplateSlotItem = {
    ...cur,
    slot_id: `${cur.slot_id}_b_${slots.length + 1}`,
    label: `${cur.label} B`,
    start_sec: splitSec,
    subtitle: rightSub,
    media_path: keepVid ? cur.media_path : '',
    media_path_b: '',
    reference_frame: keepVid ? cur.reference_frame : '',
    ...(keepVid
      ? {
          media_type: 'video' as const,
          mediaOffsetSec: Number(((cur.mediaOffsetSec ?? 0) + (splitSec - cur.start_sec) * (cur.clipSpeed ?? 1)).toFixed(2)),
          source_start_sec: Number(((cur.source_start_sec ?? cur.start_sec) + srcShift).toFixed(2)),
          source_end_sec: cur.source_end_sec ?? cur.end_sec,
        }
      : {}),
    sfx: 'none',
  }
  return [...slots.slice(0, idx), left, right, ...slots.slice(idx + 1)]
}

export function splitSlotAtMidpoint(slots: TemplateSlotItem[], idx: number): TemplateSlotItem[] {
  const cur = slots[idx]
  if (!cur || Number((cur.end_sec - cur.start_sec).toFixed(1)) < 1.2) return slots
  const mid = Number(((cur.start_sec + cur.end_sec) / 2).toFixed(1))
  const words = (cur.subtitle || '').trim().split(/\s+/).filter(Boolean)
  return buildSplitPair(slots, idx, cur, mid, Math.ceil(words.length / 2), mid - cur.start_sec)
}

export function splitSlotAtTime(slots: TemplateSlotItem[], idx: number, splitTimeSec?: number): TemplateSlotItem[] {
  const cur = slots[idx]
  if (!cur) return slots
  if (splitTimeSec === undefined || !Number.isFinite(splitTimeSec) || splitTimeSec < cur.start_sec + 0.5 || splitTimeSec > cur.end_sec - 0.5) {
    return splitSlotAtMidpoint(slots, idx)
  }
  const splitSec = Math.max(cur.start_sec + 0.5, Math.min(cur.end_sec - 0.5, Number(splitTimeSec.toFixed(2))))
  const delta = splitSec - cur.start_sec
  const ratio = Math.max(0.05, Math.min(0.95, delta / Math.max(0.1, cur.end_sec - cur.start_sec)))
  const words = (cur.subtitle || '').trim().split(/\s+/).filter(Boolean)
  const wordCut = words.length > 1 ? Math.max(1, Math.min(words.length - 1, Math.round(words.length * ratio))) : words.length
  return buildSplitPair(slots, idx, cur, splitSec, wordCut, Number((delta * (cur.clipSpeed ?? 1)).toFixed(2)))
}

export function resizeSlotDuration(
  slots: TemplateSlotItem[],
  idx: number,
  deltaSec: number,
): { slots: TemplateSlotItem[]; totalDuration: number } {
  if (!slots[idx]) return { slots, totalDuration: slots.reduce((m, s) => Math.max(m, s.end_sec), 15) }
  const next = slots.map((s) => ({ ...s }))
  const cur = next[idx]
  const curDur = Math.max(0.5, Number((cur.end_sec - cur.start_sec + deltaSec).toFixed(1)))
  const actualDelta = Number((cur.start_sec + curDur - cur.end_sec).toFixed(1))
  cur.end_sec = Number((cur.start_sec + curDur).toFixed(1))
  for (let i = idx + 1; i < next.length; i++) {
    next[i].start_sec = Number((next[i].start_sec + actualDelta).toFixed(1))
    next[i].end_sec = Number((next[i].end_sec + actualDelta).toFixed(1))
  }
  return { slots: next, totalDuration: next[next.length - 1]?.end_sec ?? 15 }
}

export function alignSlotsToDuration(slots: TemplateSlotItem[], targetDuration: number): TemplateSlotItem[] {
  if (!slots.length || targetDuration <= 0) return slots
  const oldTotal = slots[slots.length - 1].end_sec || 1
  const ratio = targetDuration / Math.max(1, oldTotal)
  let cursor = 0
  return slots.map((s, idx) => {
    const seg = Math.max(0.5, (s.end_sec - s.start_sec) * ratio)
    const start_sec = Number(cursor.toFixed(1))
    const end_sec = idx === slots.length - 1 ? Number(targetDuration.toFixed(1)) : Number((cursor + seg).toFixed(1))
    cursor = end_sec
    return { ...s, start_sec, end_sec: Math.max(start_sec + 0.5, end_sec) }
  })
}

export function addSlotAfter(
  slots: TemplateSlotItem[],
  idx: number,
): { slots: TemplateSlotItem[]; totalDuration: number; newIndex: number } {
  const safeIdx = Math.max(0, Math.min(idx, slots.length - 1))
  const insertAt = slots.length > 0 ? safeIdx + 1 : 0
  const fresh: TemplateSlotItem = {
    slot_id: `slot_${Date.now()}_${slots.length + 1}`,
    label: `#${slots.length + 1} Yeni Sahne`,
    media_type: 'image',
    media_path: '',
    start_sec: 0,
    end_sec: 2.0,
    layout: 'fullscreen',
    transition: 'crossfade',
    motionEffect: 'zoom_in',
    keepTemplateAudio: true,
    fitMode: 'cover',
    sfx: 'none',
    sfxVolume: 0.8,
    subtitle: '',
  }
  const merged = [...slots.slice(0, insertAt), fresh, ...slots.slice(insertAt)]
  const res = retimeSlotsSequential(merged)
  return { ...res, newIndex: insertAt }
}

export function deleteSlotAt(
  slots: TemplateSlotItem[],
  idx: number,
): { slots: TemplateSlotItem[]; totalDuration: number; nextIndex: number } {
  if (slots.length <= 1 || idx < 0 || idx >= slots.length) {
    return { ...retimeSlotsSequential(slots), nextIndex: Math.max(0, idx) }
  }
  const filtered = slots.filter((_, i) => i !== idx)
  const res = retimeSlotsSequential(filtered)
  return { ...res, nextIndex: Math.min(idx, Math.max(0, filtered.length - 1)) }
}

export function moveSlot(
  slots: TemplateSlotItem[],
  idx: number,
  dir: -1 | 1,
): { slots: TemplateSlotItem[]; totalDuration: number; nextIndex: number } {
  const target = idx + dir
  if (idx < 0 || idx >= slots.length || target < 0 || target >= slots.length) {
    return { ...retimeSlotsSequential(slots), nextIndex: idx }
  }
  const next = [...slots]
  ;[next[idx], next[target]] = [next[target], next[idx]]
  return { ...retimeSlotsSequential(next), nextIndex: target }
}

export function reorderSlot(
  slots: TemplateSlotItem[],
  fromIdx: number,
  toIdx: number,
): { slots: TemplateSlotItem[]; totalDuration: number; nextIndex: number } {
  if (
    fromIdx === toIdx ||
    fromIdx < 0 ||
    fromIdx >= slots.length ||
    toIdx < 0 ||
    toIdx >= slots.length
  ) {
    return { ...retimeSlotsSequential(slots), nextIndex: Math.max(0, fromIdx) }
  }
  const next = [...slots]
  const [item] = next.splice(fromIdx, 1)
  next.splice(toIdx, 0, item)
  return { ...retimeSlotsSequential(next), nextIndex: toIdx }
}

export function distributeScriptToSlots(
  slots: TemplateSlotItem[],
  script: string,
): { slots: TemplateSlotItem[]; cues: SharedCueItem[] } {
  const clean = script.trim()
  if (!slots.length) return { slots, cues: [] }
  if (!clean) {
    const empty = slots.map((s) => ({ ...s, subtitle: '' }))
    return { slots: empty, cues: alignCuesToSlots(empty) }
  }
  const sentences = clean.split(/(?<=[.!?])\s+/).map((s) => s.trim()).filter(Boolean)
  let chunks: string[] = []
  if (sentences.length >= Math.min(2, slots.length)) {
    chunks = slots.map((_, i) => sentences[i] ?? '')
    if (sentences.length > slots.length) {
      chunks[slots.length - 1] = [chunks[slots.length - 1], ...sentences.slice(slots.length)].filter(Boolean).join(' ')
    }
  } else {
    const words = clean.split(/\s+/).filter(Boolean)
    const totalDur = Math.max(0.5, slots.reduce((sum, s) => sum + Math.max(0.5, s.end_sec - s.start_sec), 0))
    let wIdx = 0
    chunks = slots.map((s, i) => {
      if (i === slots.length - 1) return words.slice(wIdx).join(' ')
      const share = Math.max(1, Math.round((Math.max(0.5, s.end_sec - s.start_sec) / totalDur) * words.length))
      const part = words.slice(wIdx, wIdx + share).join(' ')
      wIdx += share
      return part
    })
  }
  const nextSlots = slots.map((s, i) => ({ ...s, subtitle: chunks[i] ?? '' }))
  return { slots: nextSlots, cues: alignCuesToSlots(nextSlots) }
}

export function trimSlotLeft(
  slots: TemplateSlotItem[],
  idx: number,
  deltaSec: number,
): { slots: TemplateSlotItem[]; totalDuration: number } {
  const cur = slots[idx]
  if (!cur) return retimeSlotsSequential(slots)
  const oldDur = Math.max(0.5, Number((cur.end_sec - cur.start_sec).toFixed(1)))
  const nextDur = Math.max(0.5, Number((oldDur - deltaSec).toFixed(1)))
  const actualTrim = Number((oldDur - nextDur).toFixed(1))
  const next = slots.map((s, i) =>
    i === idx
      ? {
          ...s,
          end_sec: Number((s.start_sec + nextDur).toFixed(1)),
          ...(s.media_type === 'video'
            ? { mediaOffsetSec: Math.max(0, Number(((s.mediaOffsetSec ?? 0) + actualTrim).toFixed(1))) }
            : {}),
        }
      : s,
  )
  return retimeSlotsSequential(next)
}

export function insertMediaSlotAt(
  slots: TemplateSlotItem[],
  insertIdx: number,
  media_path: string,
  media_type: 'image' | 'video',
  label?: string,
): { slots: TemplateSlotItem[]; totalDuration: number; newIndex: number } {
  const safeIdx = Math.max(0, Math.min(insertIdx, slots.length))
  const fresh: TemplateSlotItem = {
    slot_id: `slot_${Date.now()}_${slots.length + 1}`,
    label: label?.trim() || `#${safeIdx + 1} Sahne`,
    media_type,
    media_path,
    start_sec: 0,
    end_sec: 2.5,
    layout: 'fullscreen',
    transition: 'crossfade',
    motionEffect: 'zoom_in',
    keepTemplateAudio: true,
    fitMode: 'cover',
    sfx: 'none',
    sfxVolume: 0.8,
    subtitle: '',
  }
  const merged = [...slots.slice(0, safeIdx), fresh, ...slots.slice(safeIdx)]
  return { ...retimeSlotsSequential(merged), newIndex: safeIdx }
}

export function duplicateSlotAfter(
  slots: TemplateSlotItem[],
  insertAfterIdx: number,
  sourceSlot: TemplateSlotItem,
): { slots: TemplateSlotItem[]; totalDuration: number; newIndex: number } {
  const insertAt = slots.length > 0 ? Math.max(0, Math.min(insertAfterIdx + 1, slots.length)) : 0
  const cloned: TemplateSlotItem = {
    ...sourceSlot,
    slot_id: `slot_${Date.now()}_${slots.length + 1}`,
    label: `${sourceSlot.label || 'Sahne'} Kopya`,
  }
  const merged = [...slots.slice(0, insertAt), cloned, ...slots.slice(insertAt)]
  return { ...retimeSlotsSequential(merged), newIndex: insertAt }
}

export function insertBlankSlotAfter(
  slots: TemplateSlotItem[],
  insertAfterIdx: number,
  durSec = 2.5,
): { slots: TemplateSlotItem[]; totalDuration: number; newIndex: number } {
  const insertAt = slots.length > 0 ? Math.max(0, Math.min(insertAfterIdx + 1, slots.length)) : 0
  const span = Math.max(0.5, Number(durSec.toFixed(1)))
  const fresh: TemplateSlotItem = {
    slot_id: `slot_${Date.now()}_${slots.length + 1}`,
    label: `#${insertAt + 1} Sahne`,
    media_type: 'image',
    media_path: '',
    start_sec: 0,
    end_sec: span,
    layout: 'fullscreen',
    transition: 'crossfade',
    motionEffect: 'zoom_in',
    keepTemplateAudio: true,
    fitMode: 'cover',
    sfx: 'none',
    sfxVolume: 0.8,
    subtitle: '',
  }
  const merged = [...slots.slice(0, insertAt), fresh, ...slots.slice(insertAt)]
  return { ...retimeSlotsSequential(merged), newIndex: insertAt }
}

export function cleanSlotBadge(
  slot: Pick<TemplateSlotItem, 'label' | 'media_path' | 'media_type'>,
  idx: number,
): { title: string; mediaBadge: 'VİDEO' | 'GÖRSEL' | null } {
  const raw = (slot.label || '').trim()
  const looksLikeFile =
    /^(broll_(image|video)_|pool_|media_|slot_\d)/i.test(raw) ||
    /\.(png|jpe?g|webp|gif|mp4|mov|webm|mkv)$/i.test(raw)
  const title = !raw || looksLikeFile ? `#${idx + 1} Sahne` : raw.startsWith('#') ? raw : `#${idx + 1} ${raw}`
  const mediaBadge = slot.media_path ? (slot.media_type === 'video' ? 'VİDEO' : 'GÖRSEL') : null
  return { title, mediaBadge }
}
