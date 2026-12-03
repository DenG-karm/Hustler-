import { afterEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { HustlerAiWidget } from '../components/assistant/HustlerAiWidget'
import { ChannelPrototypesTab } from '../components/channels/ChannelPrototypesTab'
import { resetIpcClient, setIpcClient, type FlowIpcClient, type ProxyResponse } from '../lib/ipc'
import type { ChannelItem } from '../store/flowTypes'

const sampleChannel: ChannelItem = {
  id: 'ch_18_5',
  name: 'Astro Bilim',
  channel_url: 'https://youtube.com/@astrobilim',
  description: 'Uzay ve bilim kanalı',
  created_at: 1,
  metrics: { total_scripts: 10, total_research: 5, avg_viral_score: 80 },
}

describe('Aşama 18.5: AI Chat dar-mod ve Dış Shorts tarama', () => {
  afterEach(() => {
    resetIpcClient()
  })

  it('AI Chat 340px altına inmez, model menüsü .ai-hdr içinde açılır ve dar modda geçmiş overlay olur', () => {
    const proxyMock = vi.fn(async (): Promise<ProxyResponse> => ({ status: 200, body: { chat_json: '' } }))
    setIpcClient({ proxyRequest: proxyMock } as unknown as FlowIpcClient)
    Object.defineProperty(window, 'innerWidth', { value: 1280, configurable: true })

    render(<HustlerAiWidget isOpen />)

    const dock = screen.getByTestId('hustler-ai-widget')
    const resizer = screen.getByTestId('ai-left-resizer')
    fireEvent.mouseDown(resizer, { clientX: 900 })
    fireEvent.mouseMove(window, { clientX: 1100 })
    fireEvent.mouseUp(window)
    expect(dock.style.width).toBe('340px')

    fireEvent.click(screen.getByTestId('ai-model-picker'))
    const menu = screen.getByRole('menu')
    expect(menu).toHaveClass('ai-menu')
    expect(menu.parentElement).toHaveClass('ai-hdr')

    fireEvent.click(screen.getByTitle('Sohbet Geçmişi'))
    const sidebar = screen.getByText(/Geçmiş \(/).closest('div.ai-side')
    expect(sidebar).not.toBeNull()
    expect(sidebar).toHaveClass('ai-side-ov')
  })

  it('ChannelPrototypesTab Shorts sekmesinde 0 sonuçta Dış Shorts Tara butonunu gösterir ve shorts_only: true tetikler', async () => {
    const onResearch = vi.fn(async () => {})
    const noop = () => {}

    render(
      <ChannelPrototypesTab
        activeChannel={sampleChannel}
        prototypesCount={5}
        shortsPrototypesCount={0}
        filteredCount={0}
        paginatedPrototypes={[]}
        safePrototypePage={1}
        totalPrototypePages={1}
        prototypeFormatFilter="short"
        setPrototypeFormatFilter={noop}
        protoThreshold="10k"
        setProtoThreshold={noop}
        setPrototypePage={noop}
        query=""
        setQuery={noop}
        hasChannelIdeas={false}
        isLiveStatsLoading={false}
        isChannelResearching={false}
        onResearch={onResearch}
        onOpenStudioWithProto={noop}
      />,
    )

    const btn = screen.getByTestId('scan-external-shorts-btn')
    expect(btn).toHaveTextContent('Dış Shorts Tara')
    fireEvent.click(btn)

    expect(onResearch).toHaveBeenCalledWith('Astro Bilim #shorts', {
      min_views: 10_000,
      min_likes: 250,
      shorts_only: true,
    })
  })
})
