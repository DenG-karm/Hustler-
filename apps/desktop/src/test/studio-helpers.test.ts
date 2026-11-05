import { describe, expect, it, vi } from 'vitest'

vi.mock('@tauri-apps/api/core', () => ({ invoke: vi.fn(), convertFileSrc: vi.fn((p: string) => p) }))

import { isSlotFilled, resolveTemplateMode } from '../components/channels/ShortsProductionStudio'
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
