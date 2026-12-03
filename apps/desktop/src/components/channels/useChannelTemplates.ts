import { useEffect, useRef, useState } from 'react'
import { getIpcClient, pickMediaFile } from '../../lib/ipc'
import { parseProblemDetails } from '../../lib/problemDetails'
import type { ChannelItem, ChannelLiveStats, FlowState } from '../../store/flowTypes'
import {
  DEFAULT_VOICES,
  buildTemplatePatchBody,
  defaultSlots,
  mapTpl,
  toSubStylePayload,
  tplApi,
  type ChannelShortsTemplate,
  type ChannelMediaAsset,
  type MediaZone,
  type NlePresetBlueprint,
  type TtsMode,
} from './channelTypes'
import { resolveTemplateMode } from './ShortsProductionStudio'
import { useChannelMediaPool } from './useChannelMediaPool'
import { useTemplateRenderBridge } from './useTemplateRenderBridge'

export function useChannelTemplates(
  activeChannel: ChannelItem | null,
  liveStats: ChannelLiveStats | null | undefined,
  addToast: FlowState['addToast'],
) {
  const [channelShortsTemplates, setChannelShortsTemplates] = useState<Record<string, ChannelShortsTemplate[]>>({})
  const [selectedShortsTemplate, setSelectedShortsTemplate] = useState<ChannelShortsTemplate | null>(null)
  const [tplTopic, setTplTopic] = useState('')
  const [isPickingFile, setIsPickingFile] = useState(false)
  const [isAnalyzingTpl, setIsAnalyzingTpl] = useState(false)
  const [isRegeneratingSlot, setIsRegeneratingSlot] = useState(false)
  const [isGeneratingSlotImage, setIsGeneratingSlotImage] = useState(false)
  const [isSynthesizingVoice, setIsSynthesizingVoice] = useState(false)
  const [voices, setVoices] = useState(DEFAULT_VOICES)
  const [nlePresets, setNlePresets] = useState<NlePresetBlueprint[]>([])
  const [tplAiMode, setTplAiMode] = useState<'llm' | 'fallback' | 'llm_failed' | undefined>(undefined)
  const [tplAiNotice, setTplAiNotice] = useState<string | undefined>(undefined)
  const [tplTtsMode, setTplTtsMode] = useState<TtsMode | undefined>(undefined)
  const [tplTtsNotice, setTplTtsNotice] = useState<string | undefined>(undefined)
  const [pendingProto, setPendingProto] = useState<{ title: string; hook: string } | null>(null)
  const [cloneShortUrl, setCloneShortUrl] = useState('')
  const [isCloningUrl, setIsCloningUrl] = useState(false)
  const [cloningUrl, setCloningUrl] = useState<string | null>(null)
  const [extractMode, setExtractMode] = useState<'broll' | 'blueprint'>('broll')
  const [extractSensitivity, setExtractSensitivity] = useState<'low' | 'normal' | 'high'>('normal')
  const [extractAudioStt, setExtractAudioStt] = useState(true)

  const pendingSlotRef = useRef<{ idx: number; zone: MediaZone }>({ idx: 0, zone: 'a' })
  const saveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const pendingSaveRef = useRef<{ channelId: string; tpl: ChannelShortsTemplate } | null>(null)
  const selectedShortsTemplateRef = useRef<ChannelShortsTemplate | null>(selectedShortsTemplate)
  selectedShortsTemplateRef.current = selectedShortsTemplate

  const failToast = (title: string, err: unknown, status?: number) => {
    const p = parseProblemDetails(err)
    addToast({ title, message: p.message, code: p.code, ...(status !== undefined ? { status } : {}) })
  }

  const persistTemplatePatch = (channelId: string, tpl: ChannelShortsTemplate): Promise<unknown> =>
    tplApi('PATCH', channelId, `/${tpl.id}`, buildTemplatePatchBody(tpl, resolveTemplateMode(tpl))).catch(() => null)

  const flushPendingTemplateSave = async (): Promise<void> => {
    if (saveTimerRef.current) {
      clearTimeout(saveTimerRef.current)
      saveTimerRef.current = null
    }
    if (pendingSaveRef.current) {
      const { channelId, tpl } = pendingSaveRef.current
      pendingSaveRef.current = null
      await persistTemplatePatch(channelId, tpl)
    }
  }

  const updateActiveTemplate = (patch: Partial<ChannelShortsTemplate>) => {
    const cur = selectedShortsTemplateRef.current
    if (!activeChannel || !cur) return
    const nextTpl: ChannelShortsTemplate = { ...cur, ...patch }
    selectedShortsTemplateRef.current = nextTpl
    setSelectedShortsTemplate(nextTpl)
    setChannelShortsTemplates((prev) => ({
      ...prev,
      [activeChannel.id]: (prev[activeChannel.id] || []).map((t) => (t.id === nextTpl.id ? nextTpl : t)),
    }))
    if (saveTimerRef.current) clearTimeout(saveTimerRef.current)
    pendingSaveRef.current = { channelId: activeChannel.id, tpl: nextTpl }
    saveTimerRef.current = setTimeout(() => {
      saveTimerRef.current = null
      pendingSaveRef.current = null
      void persistTemplatePatch(activeChannel.id, nextTpl)
    }, 400)
  }

  useEffect(() => () => { if (saveTimerRef.current) clearTimeout(saveTimerRef.current) }, [])

  const renderBridge = useTemplateRenderBridge(activeChannel, selectedShortsTemplateRef, updateActiveTemplate, addToast, flushPendingTemplateSave)
  const mediaPool = useChannelMediaPool(activeChannel, addToast)

  useEffect(() => {
    if (!activeChannel) return
    void tplApi('GET', activeChannel.id)
      .then((res) => {
        const b = (res?.body ?? {}) as { templates?: Record<string, unknown>[]; presets?: NlePresetBlueprint[]; voices?: typeof DEFAULT_VOICES }
        if (b.voices?.length) setVoices(b.voices)
        if (Array.isArray(b.presets) && b.presets.length) setNlePresets(b.presets)
        if (Array.isArray(b.templates) && b.templates.length) {
          const mapped = b.templates.map((t) => mapTpl(t, activeChannel.id))
          setChannelShortsTemplates((prev) => {
            const existing = prev[activeChannel.id] || []
            const byId = new Map(existing.map((item) => [item.id, item]))
            const merged = mapped.map((srv) => {
              const loc = byId.get(srv.id)
              return loc
                ? {
                    ...loc,
                    ...srv,
                    audioMix: srv.audioMix ?? loc.audioMix,
                    mode: srv.mode ?? loc.mode,
                    subtitleStyle: srv.subtitleStyle ?? loc.subtitleStyle,
                    hasOriginalAudio: srv.hasOriginalAudio ?? loc.hasOriginalAudio,
                    autoDucking: srv.autoDucking ?? loc.autoDucking,
                    renderedAt: srv.renderedAt ?? loc.renderedAt,
                  }
                : srv
            })
            const mappedIds = new Set(mapped.map((m) => m.id))
            return { ...prev, [activeChannel.id]: [...merged, ...existing.filter((item) => !mappedIds.has(item.id))] }
          })
        }
      })
      .catch(() => {})
  }, [activeChannel?.id, liveStats])

  const uploadChannelMedia = async (source: string | File): Promise<{ storedPath: string; durationSec?: number; hasOriginalAudio?: boolean } | null> => {
    const filePath = typeof source === 'string' ? source : (source as File & { path?: string }).path || ''
    const filename = typeof source === 'string' ? source.split(/[\\/]/).pop() || 'media.mp4' : source.name
    if (!activeChannel || !filePath) {
      addToast({ title: 'Medya Seçilemedi', message: 'Lütfen geçerli bir yerel dosya seçin.', code: 'ERR_MEDIA_PATH', status: 422 })
      return null
    }
    try {
      const res = await getIpcClient().proxyRequest('POST', `/api/v1/channels/${activeChannel.id}/media-upload`, { filename, source_path: filePath })
      if (!res || res.status >= 400) { failToast('Medya Yüklenemedi', res, res?.status); return null }
      const b = (res.body ?? {}) as { stored_path?: string; duration_sec?: number; has_original_audio?: boolean }
      if (!b.stored_path) { addToast({ title: 'Medya Yüklenemedi', message: 'Sunucu geçerli bir medya yolu döndürmedi.', code: 'ERR_MEDIA_UPLOAD', status: 500 }); return null }
      return { storedPath: b.stored_path, durationSec: b.duration_sec, hasOriginalAudio: b.has_original_audio }
    } catch (err) {
      failToast('Medya Yüklenemedi', err)
      return null
    }
  }

  const setSlotMedia = (slotIdx: number, media_path = '', isVid = false, zone: MediaZone = 'a') => {
    const cur = selectedShortsTemplateRef.current
    if (!activeChannel || !cur) return
    const slots = [...(cur.slots?.length ? cur.slots : defaultSlots())]
    const type = isVid ? 'video' : 'image'
    slots[slotIdx] = { ...slots[slotIdx], ...(zone === 'b' ? { media_type_b: type, media_path_b: media_path } : { media_type: type, media_path }) }
    updateActiveTemplate({ slots })
  }

  const createTemplateFromStored = async (
    sourceName: string,
    storedPath: string,
    durationSec?: number,
    hasOriginalAudio?: boolean,
  ) => {
    if (!activeChannel) return
    const dur = durationSec && durationSec > 0 ? durationSec : 15
    const title = (sourceName.split(/[\\/]/).pop() || 'Shorts_Sablonu').replace(/\.[^/.]+$/, '').replace(/[_-]/g, ' ')
    let tpl = mapTpl({ title, base_video_path: storedPath, duration_sec: dur, mode: 'broll', has_original_audio: hasOriginalAudio ?? true }, activeChannel.id, dur)
    try {
      const res = await tplApi('POST', activeChannel.id, '', {
        title,
        base_video_path: storedPath,
        duration_sec: dur,
        mode: 'broll',
        has_original_audio: hasOriginalAudio ?? true,
      })
      const b = (res?.body ?? {}) as { template?: Record<string, unknown>; voices?: typeof DEFAULT_VOICES }
      if (b.voices?.length) setVoices(b.voices)
      if (b.template) tpl = { ...mapTpl(b.template, activeChannel.id, dur), filePath: storedPath }
    } catch { /* fallback */ }
    setChannelShortsTemplates((prev) => ({ ...prev, [activeChannel.id]: [tpl, ...(prev[activeChannel.id] || [])] }))
  }

  const handlePickShortsTemplate = async () => {
    if (!activeChannel || isPickingFile) return
    setIsPickingFile(true)
    try {
      const selected = await pickMediaFile(['mp4', 'mov', 'webm', 'mkv'])
      if (!selected) return
      const up = await uploadChannelMedia(selected)
      if (up) await createTemplateFromStored(selected, up.storedPath, up.durationSec, up.hasOriginalAudio)
    } catch (err) {
      const parsed = parseProblemDetails(err)
      addToast({ title: 'Dosya Seçilemedi', message: parsed.message, code: parsed.code })
    } finally {
      setIsPickingFile(false)
    }
  }

  const handlePickSlotMedia = async (slotIdx: number, zone: MediaZone = 'a') => {
    if (!activeChannel || !selectedShortsTemplate) return
    pendingSlotRef.current = { idx: slotIdx, zone }
    try {
      const selected = await pickMediaFile(['png', 'jpg', 'jpeg', 'webp', 'mp4', 'mov', 'webm'])
      if (!selected) return
      const up = await uploadChannelMedia(selected)
      if (up) setSlotMedia(slotIdx, up.storedPath, /\.(mp4|mov|webm|mkv)$/i.test(selected), zone)
    } catch (err) {
      const parsed = parseProblemDetails(err)
      addToast({ title: 'Medya Seçilemedi', message: parsed.message, code: parsed.code })
    }
  }

  const handlePickBgmFile = async () => {
    if (!activeChannel || !selectedShortsTemplateRef.current) return
    try {
      const selected = await pickMediaFile(['mp3', 'wav', 'm4a'])
      if (!selected) return
      const up = await uploadChannelMedia(selected)
      if (up) updateActiveTemplate({ bgmPath: up.storedPath })
    } catch (err) {
      const parsed = parseProblemDetails(err)
      addToast({ title: 'Müzik Seçilemedi', message: parsed.message, code: parsed.code })
    }
  }

  const handleAnalyzeTemplate = async (slotCount?: number) => {
    if (!activeChannel || !selectedShortsTemplate || isAnalyzingTpl) return
    setIsAnalyzingTpl(true)
    const topic = tplTopic || selectedShortsTemplate.title
    try {
      await flushPendingTemplateSave()
      const res = await tplApi('POST', activeChannel.id, `/${selectedShortsTemplate.id}/analyze`, { topic, tone: 'energetic', slot_count: slotCount && slotCount > 0 ? slotCount : null })
      if (!res || res.status >= 400) {
        const err = parseProblemDetails(res)
        addToast({ title: 'Kurgu Çıkarılamadı', message: err.message, code: err.code, status: res?.status })
        return
      }
      const b = (res.body ?? {}) as { template?: Record<string, unknown>; narration_script?: string; subtitle_cues?: ChannelShortsTemplate['subtitleCues']; target_audience?: string; viral_formula?: string; pacing_cadence?: string; ai_mode?: 'llm' | 'fallback' | 'llm_failed'; ai_notice?: string }
      if (b.ai_mode) setTplAiMode(b.ai_mode)
      if (b.ai_notice) setTplAiNotice(b.ai_notice)
      if (b.template) {
        const mapped = mapTpl(b.template, activeChannel.id, selectedShortsTemplate.durationSec)
        updateActiveTemplate({ ...mapped, filePath: selectedShortsTemplate.filePath || mapped.filePath, targetAudience: b.target_audience || mapped.targetAudience, viralFormula: b.viral_formula || mapped.viralFormula, pacingCadence: b.pacing_cadence || mapped.pacingCadence })
      } else {
        updateActiveTemplate({ narrationScript: b.narration_script || `${topic} analizi ve kurgu akışı.`, subtitleCues: b.subtitle_cues, targetAudience: b.target_audience, viralFormula: b.viral_formula, pacingCadence: b.pacing_cadence })
      }
    } catch (err) {
      failToast('Kurgu Çıkarılamadı', err)
    } finally {
      setIsAnalyzingTpl(false)
    }
  }

  const handleRegenerateSlot = async (slotIdx: number, instruction?: string) => {
    if (!activeChannel || !selectedShortsTemplate || isRegeneratingSlot) return
    setIsRegeneratingSlot(true)
    try {
      await flushPendingTemplateSave()
      const res = await tplApi('POST', activeChannel.id, `/${selectedShortsTemplate.id}/regenerate-slot`, { slot_index: slotIdx, topic: tplTopic || selectedShortsTemplate.title, instruction: instruction || '' })
      if (!res || res.status >= 400) { failToast('Sahne Yenilenemedi', res, res?.status); return }
      const b = (res.body ?? {}) as { template?: Record<string, unknown>; ai_mode?: 'llm' | 'fallback' | 'llm_failed'; ai_notice?: string }
      if (b.ai_mode) setTplAiMode(b.ai_mode)
      if (b.ai_notice) setTplAiNotice(b.ai_notice)
      if (b.template) {
        const mapped = mapTpl(b.template, activeChannel.id, selectedShortsTemplate.durationSec)
        updateActiveTemplate({ slots: mapped.slots, narrationScript: mapped.narrationScript, subtitleCues: mapped.subtitleCues })
      }
    } catch (err) {
      failToast('Sahne Yenilenemedi', err)
    } finally {
      setIsRegeneratingSlot(false)
    }
  }

  const handleSynthesizeVoice = async () => {
    const cur = selectedShortsTemplateRef.current
    if (!activeChannel || !cur || isSynthesizingVoice) return
    setIsSynthesizingVoice(true)
    try {
      await flushPendingTemplateSave()
      const latest = selectedShortsTemplateRef.current || cur
      const res = await tplApi('POST', activeChannel.id, `/${latest.id}/tts`, {
        narration_script: latest.narrationScript || latest.title,
        voice_id: latest.voiceId || DEFAULT_VOICES[0].voice_id,
        subtitle_style: toSubStylePayload(latest.subtitleStyle),
        voice_settings: latest.voiceSettings ?? null,
      })
      if (!res || res.status >= 400) { failToast('Seslendirme Başarısız', res, res?.status); return }
      const b = (res.body ?? {}) as {
        audio_path?: string; duration_seconds?: number; subtitle_cues?: ChannelShortsTemplate['subtitleCues']
        template?: Record<string, unknown>; tts_mode?: TtsMode; tts_notice?: string
      }
      if (b.tts_mode) setTplTtsMode(b.tts_mode)
      if (b.tts_notice !== undefined) setTplTtsNotice(b.tts_notice)
      if (b.tts_mode === 'fallback') addToast({ title: 'Geçici Ses Üretildi', message: b.tts_notice || 'ElevenLabs anahtarı bağlı olmadığı için sessiz geçici WAV üretildi.', code: 'TTS_FALLBACK' })
      const patch: Partial<ChannelShortsTemplate> = {}
      if (b.audio_path) patch.audioPath = b.audio_path
      if (typeof b.duration_seconds === 'number' && b.duration_seconds > 0) patch.durationSec = b.duration_seconds
      if (Array.isArray(b.subtitle_cues)) patch.subtitleCues = b.subtitle_cues
      if (b.template) {
        const mapped = mapTpl(b.template, activeChannel.id, b.duration_seconds || latest.durationSec)
        if (mapped.slots?.length) patch.slots = mapped.slots
        if (mapped.subtitleCues?.length) patch.subtitleCues = mapped.subtitleCues
        if (mapped.durationSec) patch.durationSec = mapped.durationSec
        if (mapped.templateDna) patch.templateDna = mapped.templateDna
      }
      if (Object.keys(patch).length > 0) updateActiveTemplate(patch)
    } catch (err) {
      failToast('Seslendirme Başarısız', err)
    } finally {
      setIsSynthesizingVoice(false)
    }
  }

  const handleImportTemplateJson = async (raw: Record<string, unknown>) => {
    if (!activeChannel) return
    const rawSlots = Array.isArray(raw.slots) ? (raw.slots as Record<string, unknown>[]) : []
    const cleanedPaths = rawSlots.some((s) => Boolean(s.media_path || s.media_path_b))
    const safeSlots = rawSlots.map((s) => ({ ...s, media_path: '', media_path_b: '', reference_frame: '' }))
    try {
      const res = await tplApi('POST', activeChannel.id, '', {
        title: String(raw.title || 'İçe Aktarılan Şablon'),
        base_video_path: '',
        duration_sec: Number(raw.duration_sec ?? raw.durationSec ?? 15) || 15,
        slots: safeSlots,
        narration_script: String(raw.narration_script ?? raw.narrationScript ?? ''),
        mode: 'broll',
        subtitle_style: raw.subtitle_style ?? toSubStylePayload(raw.subtitleStyle as ChannelShortsTemplate['subtitleStyle']),
        template_dna: (raw.template_dna ?? raw.templateDna) || undefined,
      })
      const b = (res?.body ?? {}) as { template?: Record<string, unknown> }
      if (b.template) {
        const mapped = mapTpl(b.template, activeChannel.id)
        setChannelShortsTemplates((prev) => ({ ...prev, [activeChannel.id]: [mapped, ...(prev[activeChannel.id] || [])] }))
        if (cleanedPaths) {
          addToast({ title: 'Medya Yolları Temizlendi', message: 'Dış makine medya yolları güvenlik için temizlendi; yeni sahne medyası seçebilirsiniz.', code: 'IMPORT_CLEANED' })
        }
      }
    } catch (err) {
      const parsed = parseProblemDetails(err)
      addToast({ title: 'İçe Aktarılamadı', message: parsed.message, code: parsed.code })
    }
  }

  const handleCloneTemplateFromUrl = async (urlInput: string, onSuccessSwitchTab: () => void, customTitle?: string) => {
    const cleanUrl = urlInput.trim()
    if (!activeChannel || !cleanUrl || isCloningUrl) return
    setIsCloningUrl(true)
    setCloningUrl(cleanUrl)
    try {
      const res = await tplApi('POST', activeChannel.id, '/from-url', {
        url: cleanUrl,
        title: customTitle || '',
        duration_sec: 18,
        mode: extractMode,
        sensitivity: extractSensitivity,
        extract_audio_stt: extractAudioStt,
      })
      const b = (res?.body ?? {}) as { template?: Record<string, unknown> }
      if (!res || res.status >= 400 || !b.template) {
        const err = parseProblemDetails(res)
        addToast({ title: 'Şablon Klonlanamadı', message: err.message, code: err.code, status: res?.status })
        return
      }
      const tpl = mapTpl(b.template, activeChannel.id, 18)
      setChannelShortsTemplates((prev) => ({
        ...prev,
        [activeChannel.id]: [tpl, ...(prev[activeChannel.id] || []).filter((t) => t.id !== tpl.id)],
      }))
      setCloneShortUrl('')
      onSuccessSwitchTab()
      setTplTopic(pendingProto ? `${pendingProto.title} — ${pendingProto.hook}` : tpl.title)
      setSelectedShortsTemplate(pendingProto ? { ...tpl, narrationScript: pendingProto.hook || tpl.narrationScript } : tpl)
      if (pendingProto) setPendingProto(null)
    } catch (err) {
      const parsed = parseProblemDetails(err)
      addToast({ title: 'Şablon Klonlanamadı', message: parsed.message, code: parsed.code })
    } finally {
      setIsCloningUrl(false)
      setCloningUrl(null)
    }
  }

  const handleGenerateSlotImage = async (slotIdx: number, prompt?: string, zone: MediaZone = 'a') => {
    const cur = selectedShortsTemplateRef.current
    if (!activeChannel || !cur || isGeneratingSlotImage) return
    setIsGeneratingSlotImage(true)
    try {
      await flushPendingTemplateSave()
      const latest = selectedShortsTemplateRef.current || cur
      const res = await tplApi('POST', activeChannel.id, `/${latest.id}/generate-slot-image`, {
        slot_index: slotIdx,
        prompt: prompt ?? latest.slots?.[slotIdx]?.prompt ?? '',
        zone,
        save_to_pool: true,
      })
      if (!res || res.status >= 400) { failToast('Görsel Üretilemedi', res, res?.status); return }
      const b = (res.body ?? {}) as { template?: Record<string, unknown>; image_path?: string; asset?: ChannelMediaAsset | null }
      if (b.template) {
        const mapped = mapTpl(b.template, activeChannel.id, latest.durationSec)
        if (mapped.slots?.length) updateActiveTemplate({ slots: mapped.slots })
      } else if (b.image_path) {
        setSlotMedia(slotIdx, b.image_path, false, zone)
      }
      if (b.asset) mediaPool.prependPoolAsset(b.asset)
    } catch (err) {
      failToast('Görsel Üretilemedi', err)
    } finally {
      setIsGeneratingSlotImage(false)
    }
  }

  const refreshElevenLabsVoices = async () => {
    try {
      const res = await getIpcClient().proxyRequest('GET', '/api/v1/channels/elevenlabs/voices?refresh=true')
      const b = (res?.body ?? {}) as { voices?: typeof DEFAULT_VOICES }
      if (res && res.status < 400 && Array.isArray(b.voices) && b.voices.length) {
        const nonEl = voices.filter((v) => v.voice_id.startsWith('gemini:') || v.voice_id.startsWith('edge:'))
        setVoices([...(nonEl.length ? nonEl : DEFAULT_VOICES.filter((v) => v.voice_id.startsWith('gemini:') || v.voice_id.startsWith('edge:'))), ...b.voices])
      }
    } catch { /* ignore */ }
  }

  return {
    channelShortsTemplates, setChannelShortsTemplates, selectedShortsTemplate, setSelectedShortsTemplate,
    tplTopic, setTplTopic, isPickingFile, isAnalyzingTpl, isRegeneratingSlot, isGeneratingSlotImage,
    isSynthesizingVoice, ...renderBridge, ...mediaPool, voices, refreshElevenLabsVoices, nlePresets,
    tplAiMode, tplAiNotice, tplTtsMode, tplTtsNotice, pendingProto, setPendingProto,
    cloneShortUrl, setCloneShortUrl, isCloningUrl, cloningUrl, extractMode, setExtractMode,
    extractSensitivity, setExtractSensitivity, extractAudioStt, setExtractAudioStt,
    handleImportTemplateJson, pendingSlotRef, flushPendingTemplateSave, persistTemplatePatch,
    updateActiveTemplate, uploadChannelMedia, setSlotMedia, createTemplateFromStored,
    handlePickShortsTemplate, handlePickSlotMedia, handlePickBgmFile, handleAnalyzeTemplate,
    handleRegenerateSlot, handleGenerateSlotImage, handleSynthesizeVoice, handleCloneTemplateFromUrl,
  }
}
