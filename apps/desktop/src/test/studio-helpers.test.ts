import { describe, expect, it, vi } from 'vitest'

vi.mock('@tauri-apps/api/core', () => ({ invoke: vi.fn(), convertFileSrc: vi.fn((p: string) => p) }))

import { isSlotFilled, resolveTemplateMode } from '../components/channels/ShortsProductionStudio'
import {
  alignSlotsToDuration,
  groupCueWordsForPreview,
  resizeSlotDuration,
  splitSlotAtMidpoint,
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
  it('referans video varsa blueprint, yoksa broll türetir', () => {
    expect(resolveTemplateMode({ filePath: 'assets/ref.mp4' })).toBe('blueprint')
    expect(resolveTemplateMode({ filePath: '' })).toBe('broll')
  })

  it('açık seçim türetilen değeri ezer', () => {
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
  it('splitSlotAtMidpoint sahneyi tam ortadan ikiye böler ve sfx atar', () => {
    const out = splitSlotAtMidpoint([slot({ start_sec: 0, end_sec: 4, media_path: 'a.mp4' })], 0)
    expect(out).toHaveLength(2)
    expect(out[0].end_sec).toBe(2)
    expect(out[1].start_sec).toBe(2)
    expect(out[1].end_sec).toBe(4)
    expect(out[1].sfx).toBe('pop')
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
})
