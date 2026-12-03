import { describe, expect, it, vi } from 'vitest'

vi.mock('@tauri-apps/api/core', () => ({ invoke: vi.fn(), convertFileSrc: vi.fn((p: string) => p) }))

import { isSlotFilled, resolveTemplateMode } from '../components/channels/ShortsProductionStudio'
import {
  addSlotAfter,
  alignCuesToSlots,
  alignSlotsToDuration,
  cleanSlotBadge,
  deleteSlotAt,
  distributeScriptToSlots,
  groupCueWordsForPreview,
  insertMediaSlotAt,
  moveSlot,
  reorderSlot,
  resizeSlotDuration,
  splitSlotAtMidpoint,
  trimSlotLeft,
} from '../components/channels/studio/studioShared'
import type { TemplateSlotItem } from '../components/channels/ChannelsScreen'

const slot = (patch: Partial<TemplateSlotItem>): TemplateSlotItem => ({
  slot_id: 's1',
  label: 'Sahne',
  media_type: 'image',
  media_path: '',
  start_sec: 0,
  end_sec: 5,
  layout: 'fullscreen',
  ...patch,
})

describe('resolveTemplateMode', () => {
  it('blueprint emekliliği sonrası her şablon için daima broll döner', () => {
    expect(resolveTemplateMode({ filePath: 'assets/ref.mp4' })).toBe('broll')
    expect(resolveTemplateMode({ filePath: '' })).toBe('broll')
  })

  it('broll seçiminde de broll döner', () => {
    expect(resolveTemplateMode({ filePath: 'assets/ref.mp4', mode: 'broll' })).toBe('broll')
  })
})

describe('isSlotFilled', () => {
  it('tam ekran sahne yalnızca ana medya ile dolu sayılır', () => {
    expect(isSlotFilled(slot({ media_path: 'a.png' }))).toBe(true)
    expect(isSlotFilled(slot({}))).toBe(false)
  })

  it('split_vertical sahne her iki medya olmadan dolu sayılmaz', () => {
    expect(isSlotFilled(slot({ layout: 'split_vertical', media_path: 'a.png' }))).toBe(false)
    expect(isSlotFilled(slot({ layout: 'split_vertical', media_path: 'a.png', media_path_b: 'b.png' }))).toBe(true)
  })
})

describe('studio v2 timeline & karaoke helpers', () => {
  it('splitSlotAtMidpoint sahneyi tam ortadan ikiye böler, sfx atar ve altyazı kelimelerini böler', () => {
    const out = splitSlotAtMidpoint([slot({ start_sec: 0, end_sec: 4, media_path: 'a.mp4', subtitle: 'Bir iki uc dort' })], 0)
    expect(out).toHaveLength(2)
    expect(out[0].end_sec).toBe(2)
    expect(out[0].subtitle).toBe('Bir iki')
    expect(out[1].start_sec).toBe(2)
    expect(out[1].end_sec).toBe(4)
    expect(out[1].subtitle).toBe('uc dort')
    expect(out[1].sfx).toBe('none')

    const odd = splitSlotAtMidpoint([slot({ start_sec: 0, end_sec: 4, subtitle: 'Bir iki uc' })], 0)
    expect(odd[0].subtitle).toBe('Bir iki')
    expect(odd[1].subtitle).toBe('uc')

    const single = splitSlotAtMidpoint([slot({ start_sec: 0, end_sec: 4, subtitle: 'Tek' })], 0)
    expect(single[0].subtitle).toBe('Tek')
    expect(single[1].subtitle).toBe('')

    const tooShort = splitSlotAtMidpoint([slot({ start_sec: 0, end_sec: 1 })], 0)
    expect(tooShort).toHaveLength(1)
  })

  it('resizeSlotDuration sonraki sahneleri kaydırır ve 0.5sn altına düşmez', () => {
    const res = resizeSlotDuration(
      [slot({ slot_id: 'a', start_sec: 0, end_sec: 3 }), slot({ slot_id: 'b', start_sec: 3, end_sec: 6 })],
      0,
      1.5,
    )
    expect(res.slots[0].end_sec).toBe(4.5)
    expect(res.slots[1].start_sec).toBe(4.5)
    expect(res.totalDuration).toBe(7.5)
  })

  it('alignSlotsToDuration sahneleri ses süresine orantılar', () => {
    const aligned = alignSlotsToDuration(
      [slot({ start_sec: 0, end_sec: 5 }), slot({ start_sec: 5, end_sec: 10 })],
      16,
    )
    expect(aligned[0].start_sec).toBe(0)
    expect(aligned[0].end_sec).toBe(8)
    expect(aligned[1].end_sec).toBe(16)
  })

  it('groupCueWordsForPreview kelime grubunu ve aktif indeksi hesaplar', () => {
    const cue = { index: 1, start_sec: 0, end_sec: 4, text: 'ilk iki uc dort' }
    expect(groupCueWordsForPreview(cue.text, 2.5, cue, 1)).toEqual({ words: ['uc'], activeWordIdx: 0 })
    expect(groupCueWordsForPreview(cue.text, 2.5, cue, 2)).toEqual({ words: ['uc', 'dort'], activeWordIdx: 0 })
    expect(groupCueWordsForPreview(cue.text, 2.5, cue, 0)).toEqual({ words: ['ilk', 'iki', 'uc', 'dort'], activeWordIdx: 2 })
  })

  it('addSlotAfter, deleteSlotAt (min 1) ve moveSlot sahnelerle subtitleCues zamanlarını senkron tutar', () => {
    const init = [
      slot({ slot_id: 's1', label: '#1 A', start_sec: 0, end_sec: 3, subtitle: 'Birinci' }),
      slot({ slot_id: 's2', label: '#2 B', start_sec: 3, end_sec: 7, subtitle: 'İkinci' }),
    ]
    const added = addSlotAfter(init, 0)
    expect(added.slots).toHaveLength(3)
    expect(added.slots[1].start_sec).toBe(3)
    expect(added.slots[1].end_sec).toBe(5)
    expect(added.slots[2].start_sec).toBe(5)
    expect(added.totalDuration).toBe(9)
    expect(alignCuesToSlots(added.slots)[2].start_sec).toBe(5)

    const moved = moveSlot(added.slots, 0, 1)
    expect(moved.slots[1].slot_id).toBe('s1')
    expect(moved.slots[0].start_sec).toBe(0)

    const del1 = deleteSlotAt(moved.slots, 1)
    expect(del1.slots).toHaveLength(2)
    const delLast = deleteSlotAt([init[0]], 0)
    expect(delLast.slots).toHaveLength(1)

    const dist = distributeScriptToSlots(init, 'İlk cümle burada. İkinci cümle burada!')
    expect(dist.slots[0].subtitle).toBe('İlk cümle burada.')
    expect(dist.cues[1].text).toBe('İkinci cümle burada!')

    const three = [
      slot({ slot_id: 's1', start_sec: 0, end_sec: 2 }),
      slot({ slot_id: 's2', start_sec: 2, end_sec: 5 }),
      slot({ slot_id: 's3', start_sec: 5, end_sec: 9 }),
    ]
    const roFwd = reorderSlot(three, 0, 2)
    expect(roFwd.slots.map((s) => s.slot_id)).toEqual(['s2', 's3', 's1'])
    expect(roFwd.slots.map((s) => [s.start_sec, s.end_sec])).toEqual([[0, 3], [3, 7], [7, 9]])
    expect(roFwd.totalDuration).toBe(9)
    expect(roFwd.nextIndex).toBe(2)

    const roBack = reorderSlot(roFwd.slots, 2, 0)
    expect(roBack.slots.map((s) => s.slot_id)).toEqual(['s1', 's2', 's3'])
    expect(reorderSlot(three, -1, 1).slots.map((s) => s.slot_id)).toEqual(['s1', 's2', 's3'])
  })

  it('Aşama 10: trimSlotLeft, insertMediaSlotAt ve cleanSlotBadge beklenen zaman/etiket sonuçlarını verir', () => {
    const base = [
      slot({ slot_id: 'v1', label: 'Kanca', media_type: 'video', media_path: 'a.mp4', mediaOffsetSec: 1, start_sec: 0, end_sec: 4 }),
      slot({ slot_id: 'i2', label: 'broll_image_Ekran_g_r_nt_s_2026.png', media_type: 'image', media_path: 'pool/broll_image_Ekran_g_r_nt_s_2026.png', start_sec: 4, end_sec: 8 }),
    ]
    const trimmed = trimSlotLeft(base, 0, 1.5)
    expect(trimmed.slots[0]).toMatchObject({ start_sec: 0, end_sec: 2.5, mediaOffsetSec: 2.5 })
    expect(trimmed.slots[1]).toMatchObject({ start_sec: 2.5, end_sec: 6.5 })
    expect(trimmed.totalDuration).toBe(6.5)

    const minClamped = trimSlotLeft(base, 0, 10)
    expect(minClamped.slots[0].end_sec).toBe(0.5)

    const inserted = insertMediaSlotAt(trimmed.slots, 1, 'pool/clip.mp4', 'video', 'Ara Plan')
    expect(inserted.slots).toHaveLength(3)
    expect(inserted.newIndex).toBe(1)
    expect(inserted.slots[1]).toMatchObject({ start_sec: 2.5, end_sec: 5, media_path: 'pool/clip.mp4', media_type: 'video', label: 'Ara Plan' })
    expect(inserted.slots[2]).toMatchObject({ start_sec: 5, end_sec: 9 })
    expect(inserted.totalDuration).toBe(9)

    expect(cleanSlotBadge(base[0], 0)).toEqual({ title: '#1 Kanca', mediaBadge: 'VİDEO' })
    expect(cleanSlotBadge(base[1], 1)).toEqual({ title: '#2 Sahne', mediaBadge: 'GÖRSEL' })
    expect(cleanSlotBadge(slot({ label: '', media_path: '' }), 2)).toEqual({ title: '#3 Sahne', mediaBadge: null })

    const vidSplit = splitSlotAtMidpoint(
      [slot({ start_sec: 2, end_sec: 6, media_type: 'video', media_path: 'source/ref.mp4', mediaOffsetSec: 2, clipSpeed: 1.5, source_start_sec: 2, source_end_sec: 6, subtitle: 'Bir iki uc dort' })],
      0,
    )
    expect(vidSplit).toHaveLength(2)
    expect(vidSplit[1]).toMatchObject({
      media_type: 'video',
      media_path: 'source/ref.mp4',
      mediaOffsetSec: 5,
      source_start_sec: 4,
      source_end_sec: 6,
    })
  })
})
