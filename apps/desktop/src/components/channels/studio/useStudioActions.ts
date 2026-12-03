import { useEffect, useState, type Dispatch, type SetStateAction } from 'react'
import { getEventBridge } from '../../../lib/events'
import { getIpcClient } from '../../../lib/ipc'
import { useFlowStore } from '../../../store/flowStore'
import type { ChannelItem, FlowState } from '../../../store/flowTypes'
import { defaultSlots, mapTpl, tplApi, type ChannelShortsTemplate, type TemplateCriticData } from '../channelTypes'

export interface DirectorIdea {
  title: string
  hook: string
  prompt: string
  reason: string
}

export interface InitialChatPrompt {
  id: string
  text: string
  mode: 'balanced' | 'fast' | 'deep'
  durationSec: number
  templateId?: string
}

export interface ChatEditResult {
  template: ChannelShortsTemplate
  changes: string[]
  touchedSlots: number[]
  critic?: TemplateCriticData
}

export interface StudioChatResult {
  intent: 'chat' | 'brainstorm' | 'produce' | 'edit' | 'fill_media' | 'clone_reference'
  reply: string
  refinedPrompt?: string
  referenceUrl?: string
  ideas?: DirectorIdea[]
  degraded?: boolean
  editResult?: ChatEditResult
}

interface StudioActionsBridge {
  setSelectedShortsTemplate: Dispatch<SetStateAction<ChannelShortsTemplate | null>>
  setChannelShortsTemplates: Dispatch<SetStateAction<Record<string, ChannelShortsTemplate[]>>>
}

type ToastFn = FlowState['addToast']

export function useStudioActions(
  activeChannel: ChannelItem | null,
  selectedTemplate: ChannelShortsTemplate | null,
  studio: StudioActionsBridge,
  addToast: ToastFn,
) {
  const [isAutoFillingMedia, setIsAutoFillingMedia] = useState(false)
  const [isChatEditing, setIsChatEditing] = useState(false)

  useEffect(() => {
    let alive = true
    let unlisten: (() => void) | null = null
    void getEventBridge().onEvent((evt) => {
      const evName = (evt as { event?: string; type?: string }).event ?? evt.type
      if (!alive) return
      if (evName === 'channel.live_stats_updated') {
        const up = evt as unknown as { channel_id?: string }
        if (up.channel_id) void useFlowStore.getState().fetchChannelLiveStats(up.channel_id, false, true)
        return
      }
      if (evName !== 'automation.draft_ready') return
      const p = evt as unknown as { channel_id?: string; channel_name?: string; title?: string }
      addToast({ title: 'Otomatik Taslak Hazır', message: `${p.channel_name || 'Kanal'}: ${p.title || 'Yeni taslak oluşturuldu'}`, code: 'AUTOMATION_DRAFT_READY' })
      if (p.channel_id) {
        void tplApi('GET', p.channel_id, '').then((res) => {
          const list = (res?.body as { templates?: Record<string, unknown>[] } | undefined)?.templates
          if (alive && res && res.status < 400 && Array.isArray(list)) {
            studio.setChannelShortsTemplates((prev) => ({ ...prev, [p.channel_id as string]: list.map((t) => mapTpl(t, p.channel_id as string)) }))
          }
        }).catch(() => {})
      }
    }).then((fn) => { if (alive) unlisten = fn; else fn() })
    return () => { alive = false; unlisten?.() }
  }, [])

  const upsertTemplate = (tpl: ChannelShortsTemplate, selectIt = false) => {
    if (!activeChannel) return
    if (selectIt) studio.setSelectedShortsTemplate(tpl)
    studio.setChannelShortsTemplates((prev) => {
      const list = prev[activeChannel.id] || []
      return { ...prev, [activeChannel.id]: list.some((t) => t.id === tpl.id) ? list.map((t) => (t.id === tpl.id ? tpl : t)) : [tpl, ...list] }
    })
  }

  const handleAutoFillMedia = async () => {
    if (!activeChannel || !selectedTemplate || isAutoFillingMedia) return
    setIsAutoFillingMedia(true)
    try {
      let targetId = selectedTemplate.id
      if (selectedTemplate.id.startsWith('free_')) {
        const createRes = await tplApi('POST', activeChannel.id, '', {
          title: selectedTemplate.title || `${activeChannel.name} Yeni Kurgu`,
          duration_sec: selectedTemplate.durationSec || 30,
          slots: selectedTemplate.slots?.length ? selectedTemplate.slots : defaultSlots(selectedTemplate.durationSec || 30),
          narration_script: selectedTemplate.narrationScript || '',
          mode: 'broll',
        })
        const createdRaw = (createRes?.body as { template?: Record<string, unknown> } | undefined)?.template
        if (!createRes || createRes.status >= 400 || !createdRaw) {
          addToast({ title: 'Görseller Doldurulamadı', message: 'Taslak kaydedilemedi.', code: 'ERR_AUTO_FILL' })
          return
        }
        const created = mapTpl(createdRaw, activeChannel.id)
        targetId = created.id
        upsertTemplate(created, true)
      }
      const res = await tplApi('POST', activeChannel.id, `/${targetId}/auto-fill-media`, { mode: 'balanced', allow_ai_images: true })
      const rawTpl = (res?.body as { template?: Record<string, unknown> } | undefined)?.template
      if (res && res.status < 400 && rawTpl) {
        upsertTemplate(mapTpl(rawTpl, activeChannel.id), true)
        addToast({ title: 'Görseller Dolduruldu', message: 'Sahneler evrensel görsel katmanıyla güncellendi.', code: 'AUTO_FILL_OK' })
      } else {
        addToast({ title: 'Görseller Doldurulamadı', message: 'Görseller doldurulurken bir hata oluştu.', code: 'ERR_AUTO_FILL' })
      }
    } catch {
      addToast({ title: 'Görseller Doldurulamadı', message: 'Görseller doldurulurken bir hata oluştu.', code: 'ERR_AUTO_FILL' })
    } finally {
      setIsAutoFillingMedia(false)
    }
  }

  const toEditResult = (b: { template?: Record<string, unknown>; changes?: unknown; touched_slots?: unknown; critic?: TemplateCriticData }, cid: string): ChatEditResult => {
    const mapped = mapTpl(b.template as Record<string, unknown>, cid)
    return {
      template: mapped,
      changes: Array.isArray(b.changes) ? b.changes.map(String) : [],
      touchedSlots: Array.isArray(b.touched_slots) ? b.touched_slots.map(Number) : [],
      critic: b.critic ?? mapped.templateDna?.critic,
    }
  }
  const runLocked = async <T,>(errTitle: string, errCode: string, fn: () => Promise<T | null>): Promise<T | null> => {
    if (!activeChannel || !selectedTemplate || isChatEditing) return null
    setIsChatEditing(true)
    try { return await fn() } catch {
      addToast({ title: errTitle, message: 'Sohbet isteği işlenemedi.', code: errCode })
      return null
    } finally { setIsChatEditing(false) }
  }
  const handleChatEdit = (instruction: string, mode: 'balanced' | 'fast' | 'deep') => runLocked('Düzenleme Uygulanamadı', 'ERR_CHAT_EDIT', async () => {
    const res = await tplApi('POST', activeChannel!.id, `/${selectedTemplate!.id}/chat-edit`, { instruction, mode })
    const body = (res?.body ?? {}) as { template?: Record<string, unknown>; changes?: unknown; touched_slots?: unknown; critic?: TemplateCriticData }
    if (res && res.status < 400 && body.template) return toEditResult(body, activeChannel!.id)
    addToast({ title: 'Düzenleme Uygulanamadı', message: 'Sohbet komutu işlenemedi.', code: 'ERR_CHAT_EDIT' })
    return null
  })
  const handleStudioChat = (message: string, history: { role: 'user' | 'director'; text: string }[], mode: 'balanced' | 'fast' | 'deep') =>
    runLocked('Yönetmen Yanıtı Alınamadı', 'ERR_STUDIO_CHAT', async () => {
      const res = await getIpcClient().proxyRequest('POST', `/api/v1/channels/${activeChannel!.id}/studio-chat`, {
        message, surface: 'canvas', template_id: selectedTemplate!.id.startsWith('free_') ? null : selectedTemplate!.id, mode, history: history.slice(-8),
      })
      const b = (res?.body ?? {}) as { intent?: StudioChatResult['intent']; reply?: string; refined_prompt?: string; reference_url?: string; ideas?: DirectorIdea[]; degraded?: boolean; template?: Record<string, unknown>; visual_summary?: Record<string, number>; changes?: unknown; touched_slots?: unknown; critic?: TemplateCriticData }
      if (!res || res.status >= 400 || !b.intent) return null
      const mapped = b.template ? mapTpl(b.template, activeChannel!.id) : undefined
      const hasApplied = Boolean(mapped && (b.intent === 'edit' || b.intent === 'fill_media' || Boolean(b.visual_summary)))
      if (mapped) upsertTemplate(mapped, hasApplied)
      return {
        intent: b.intent, reply: b.reply || '', refinedPrompt: b.refined_prompt, referenceUrl: b.reference_url,
        ideas: b.ideas, degraded: b.degraded, editResult: hasApplied ? toEditResult(b, activeChannel!.id) : undefined,
      }
    })

  return { isAutoFillingMedia, isChatEditing, handleAutoFillMedia, handleChatEdit, handleStudioChat }
}
