import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'

vi.mock('@tauri-apps/api/core', () => ({ invoke: vi.fn(), convertFileSrc: vi.fn((p: string) => p) }))

import { ShortsProductionStudio } from '../components/channels/ShortsProductionStudio'
import type { ChannelShortsTemplate } from '../components/channels/ChannelsScreen'

const baseTemplate: ChannelShortsTemplate = {
  id: 'tpl_1',
  channelId: 'ch_1',
  title: 'Deneme Şablonu',
  filePath: '',
  format: '9:16',
  addedAt: 1,
}

const noop = () => undefined

const renderStudio = (template: ChannelShortsTemplate) =>
  render(
    <ShortsProductionStudio
      template={template}
      voices={[{ voice_id: 'v1', name: 'Rachel' }]}
      topic=""
      isAnalyzing={false}
      isRendering={false}
      onTopicChange={noop}
      onBack={noop}
      onUpdate={noop}
      onPickSlotMedia={noop}
      onClearSlotMedia={noop}
      onAnalyze={noop}
      onRender={noop}
    />,
  )

describe('Sonuç oynatıcı', () => {
  it('render çıktısı yoksa "Sonucu Oynat" düğmesi görünmez', () => {
    renderStudio(baseTemplate)
    expect(screen.queryByText('Sonucu Oynat')).toBeNull()
  })

  it('düğme oynatıcıyı açar, indirme bağlantısı mp4 adı taşır, Escape kapatır', () => {
    renderStudio({ ...baseTemplate, renderedOutputPath: 'renders/tpl_1_reels.mp4' })
    fireEvent.click(screen.getByText('Sonucu Oynat'))
    const dialog = screen.getByTestId('result-player')
    expect(dialog.querySelector('video')?.getAttribute('src')).toContain('tpl_1_reels.mp4')
    expect(screen.getByText('MP4 İndir').getAttribute('download')).toBe('Deneme Şablonu.mp4')
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(screen.queryByTestId('result-player')).toBeNull()
  })

  it('yeni render tamamlanınca (renderedAt değişince) oynatıcı kendiliğinden açılır', () => {
    const tpl = { ...baseTemplate, renderedOutputPath: 'renders/tpl_1_reels.mp4' }
    const { rerender } = renderStudio(tpl)
    expect(screen.queryByTestId('result-player')).toBeNull()
    rerender(
      <ShortsProductionStudio
        template={{ ...tpl, renderedAt: 123 }}
        voices={[]}
        topic=""
        isAnalyzing={false}
        isRendering={false}
        onTopicChange={noop}
        onBack={noop}
        onUpdate={noop}
        onPickSlotMedia={noop}
        onClearSlotMedia={noop}
        onAnalyze={noop}
        onRender={noop}
      />,
    )
    expect(screen.getByTestId('result-player')).not.toBeNull()
  })
})
