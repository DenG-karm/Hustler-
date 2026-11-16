import { useEffect, useRef, useState } from 'react'
import {
  getEventBridge,
  type JobCancelledEvent,
  type JobCompletedEvent,
  type JobFailedEvent,
  type JobProgressEvent,
} from '../../lib/events'
import { getIpcClient, pickMediaFile } from '../../lib/ipc'
import { parseProblemDetails } from '../../lib/problemDetails'
import type { ChannelItem, ChannelLiveStats, FlowState } from '../../store/flowTypes'
import { resolveTemplateMode } from './ShortsProductionStudio'
import {
  DEFAULT_VOICES,
  buildRenderJobBody,
  buildTemplatePatchBody,
  defaultSlots,
  mapTpl,
  toSubStylePayload,
  tplApi,
  type ChannelShortsTemplate,
  type MediaZone,
  type NlePresetBlueprint,
  type SfxPackItem,
} from './channelTypes'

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
  const [isSynthesizingVoice, setIsSynthesizingVoice] = useState(false)
  const [isRenderingTpl, setIsRenderingTpl] = useState(false)
  const [renderProfile, setRenderProfile] = useState<'DRAFT' | 'FINAL'>('FINAL')
  const [activeRenderJobId, setActiveRenderJobId] = useState<string | null>(null)
  const [renderProgress, setRenderProgress] = useState<number | null>(null)
  const [renderStep, setRenderStep] = useState<string>('')
  const [voices, setVoices] = useState(DEFAULT_VOICES)
  const [nlePresets, setNlePresets] = useState<NlePresetBlueprint[]>([])
  const [sfxPack, setSfxPack] = useState<SfxPackItem[]>([])
  const [tplAiMode, setTplAiMode] = useState<'llm' | 'fallback' | 'llm_failed' | undefined>(undefined)
  const [tplAiNotice, setTplAiNotice] = useState<string | undefined>(undefined)
  const [pendingProto, setPendingProto] = useState<{ title: string; hook: string } | null>(null)
  const [cloneShortUrl, setCloneShortUrl] = useState('')
  const [isCloningUrl, setIsCloningUrl] = useState(false)

  const pendingSlotRef = useRef<{ idx: number; zone: MediaZone }>({ idx: 0, zone: 'a' })
  const saveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const pendingSaveRef = useRef<{ channelId: string; tpl: ChannelShortsTemplate } | null>(null)
  const selectedShortsTemplateRef = useRef<ChannelShortsTemplate | null>(selectedShortsTemplate)
  selectedShortsTemplateRef.current = selectedShortsTemplate

  const persistTemplatePatch = (channelId: string, tpl: ChannelShortsTemplate) => {
    void tplApi('PATCH', channelId, `/${tpl.id}`, buildTemplatePatchBody(tpl, resolveTemplateMode(tpl)))
  }

  const flushPendingTemplateSave = () => {
    if (saveTimerRef.current) {
      clearTimeout(saveTimerRef.current)
      saveTimerRef.current = null
    }
    if (pendingSaveRef.current) {
      const { channelId, tpl } = pendingSaveRef.current
      pendingSaveRef.current = null
      persistTemplatePatch(channelId, tpl)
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
      persistTemplatePatch(activeChannel.id, nextTpl)
    }, 400)
  }

  useEffect(() => () => { if (saveTimerRef.current) clearTimeout(saveTimerRef.current) }, [])

  const updateActiveTemplateRef = useRef(updateActiveTemplate)
  updateActiveTemplateRef.current = updateActiveTemplate
  const addToastRef = useRef(addToast)
  addToastRef.current = addToast
  const activeRenderJobIdRef = useRef<string | null>(null)
  activeRenderJobIdRef.current = activeRenderJobId
  const isRenderingTplRef = useRef<boolean>(false)
  isRenderingTplRef.current = isRenderingTpl
  const selectedTemplateIdRef = useRef<string | null>(null)
  selectedTemplateIdRef.current = selectedShortsTemplate?.id ?? null

  useEffect(() => {
    let active = true
    let unlisten: (() => void) | undefined
    const resetRenderState = () => {
      activeRenderJobIdRef.current = null
      isRenderingTplRef.current = false
      setIsRenderingTpl(false)
      setActiveRenderJobId(null)
      setRenderProgress(null)
      setRenderStep('')
    }
    const matchesActiveJob = (jobId: string, evt: unknown): boolean => {
      if (activeRenderJobIdRef.current) return jobId === activeRenderJobIdRef.current
      if (!isRenderingTplRef.current || !selectedTemplateIdRef.current) return false
      const tplId = (evt as { template_id?: string }).template_id
      if (tplId && tplId === selectedTemplateIdRef.current) {
        if (jobId) {
          activeRenderJobIdRef.current = jobId
          setActiveRenderJobId(jobId)
        }
        return true
      }
      return false
    }

    void getEventBridge()
      .onEvent((event) => {
        if (!active) return
        if (event.type === 'job_progress') {
          const evt = event as JobProgressEvent
          if (matchesActiveJob(evt.job_id, evt)) {
            setRenderProgress(evt.progress)
            if (evt.step) setRenderStep(evt.step)
          }
        } else if (event.type === 'job_completed') {
          const evt = event as JobCompletedEvent
          if (!matchesActiveJob(evt.job_id, evt)) return
          if (evt.output_path) updateActiveTemplateRef.current({ renderedOutputPath: evt.output_path, renderedAt: Date.now() })
          resetRenderState()
        } else if (event.type === 'job_failed') {
          const evt = event as JobFailedEvent
          if (!matchesActiveJob(evt.job_id, evt)) return
          const msg = typeof evt.error === 'string' ? evt.error : evt.error?.detail || 'FFmpeg render işlemi başarısız oldu.'
          addToastRef.current({ title: 'Render Başarısız', message: msg, code: 'ERR_RENDER' })
          resetRenderState()
        } else if (event.type === 'job_cancelled') {
          const evt = event as JobCancelledEvent
          if (!matchesActiveJob(evt.job_id, evt)) return
          addToastRef.current({ title: 'Render İptal Edildi', message: 'Dışa aktarma işlemi durduruldu.', code: 'JOB_CANCELLED' })
          resetRenderState()
        }
      })
      .then((fn) => {
        if (active) unlisten = fn
        else fn()
      })

    return () => {
      active = false
      unlisten?.()
    }
  }, [])

  useEffect(() => {
    if (!activeChannel) return
    void getIpcClient().proxyRequest('GET', '/api/v1/channels/sfx-pack')
      .then((r) => {
        const list = (r?.body as { sfx?: SfxPackItem[] } | undefined)?.sfx
        if (Array.isArray(list)) setSfxPack(list)
      })
      .catch(() => {})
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
      if (!res || res.status >= 400) {
        const err = parseProblemDetails(res)
        addToast({ title: 'Medya Yüklenemedi', message: err.message, code: err.code, status: res?.status })
        return null
      }
      const b = (res.body ?? {}) as { stored_path?: string; duration_sec?: number; has_original_audio?: boolean }
      if (!b.stored_path) {
        addToast({ title: 'Medya Yüklenemedi', message: 'Sunucu geçerli bir medya yolu döndürmedi.', code: 'ERR_MEDIA_UPLOAD', status: 500 })
        return null
      }
      return { storedPath: b.stored_path, durationSec: b.duration_sec, hasOriginalAudio: b.has_original_audio }
    } catch (err) {
      const parsed = parseProblemDetails(err)
      addToast({ title: 'Medya Yüklenemedi', message: parsed.message, code: parsed.code })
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

  const createTemplateFromStored = async (sourceName: string, storedPath: string) => {
    if (!activeChannel) return
    const title = (sourceName.split(/[\\/]/).pop() || 'Shorts_Sablonu').replace(/\.[^/.]+$/, '').replace(/[_-]/g, ' ')
    let tpl = mapTpl({ title, base_video_path: storedPath, duration_sec: 15 }, activeChannel.id)
    try {
      const res = await tplApi('POST', activeChannel.id, '', { title, base_video_path: storedPath, duration_sec: 15 })
      const b = (res?.body ?? {}) as { template?: Record<string, unknown>; voices?: typeof DEFAULT_VOICES }
      if (b.voices?.length) setVoices(b.voices)
      if (b.template) tpl = { ...mapTpl(b.template, activeChannel.id), filePath: storedPath }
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
      if (up) await createTemplateFromStored(selected, up.storedPath)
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
      const res = await tplApi('POST', activeChannel.id, `/${selectedShortsTemplate.id}/analyze`, { topic, tone: 'energetic', slot_count: slotCount && slotCount > 0 ? slotCount : null })
      const b = (res?.body ?? {}) as { template?: Record<string, unknown>; narration_script?: string; subtitle_cues?: ChannelShortsTemplate['subtitleCues']; target_audience?: string; viral_formula?: string; pacing_cadence?: string; ai_mode?: 'llm' | 'fallback' | 'llm_failed'; ai_notice?: string }
      if (b.ai_mode) setTplAiMode(b.ai_mode)
      if (b.ai_notice) setTplAiNotice(b.ai_notice)
      if (b.template) {
        const mapped = mapTpl(b.template, activeChannel.id, selectedShortsTemplate.durationSec)
        updateActiveTemplate({ ...mapped, filePath: selectedShortsTemplate.filePath || mapped.filePath, targetAudience: b.target_audience || mapped.targetAudience, viralFormula: b.viral_formula || mapped.viralFormula, pacingCadence: b.pacing_cadence || mapped.pacingCadence })
      } else {
        updateActiveTemplate({ narrationScript: b.narration_script || `${topic} analizi ve kurgu akışı.`, subtitleCues: b.subtitle_cues, targetAudience: b.target_audience, viralFormula: b.viral_formula, pacingCadence: b.pacing_cadence })
      }
    } catch { /* fallback */ } finally {
      setIsAnalyzingTpl(false)
    }
  }

  const handleRegenerateSlot = async (slotIdx: number, instruction?: string) => {
    if (!activeChannel || !selectedShortsTemplate || isRegeneratingSlot) return
    setIsRegeneratingSlot(true)
    try {
      const res = await tplApi('POST', activeChannel.id, `/${selectedShortsTemplate.id}/regenerate-slot`, { slot_index: slotIdx, topic: tplTopic || selectedShortsTemplate.title, instruction: instruction || '' })
      const b = (res?.body ?? {}) as { template?: Record<string, unknown>; ai_mode?: 'llm' | 'fallback' | 'llm_failed'; ai_notice?: string }
      if (b.ai_mode) setTplAiMode(b.ai_mode)
      if (b.ai_notice) setTplAiNotice(b.ai_notice)
      if (b.template) {
        const mapped = mapTpl(b.template, activeChannel.id, selectedShortsTemplate.durationSec)
        updateActiveTemplate({ slots: mapped.slots, narrationScript: mapped.narrationScript, subtitleCues: mapped.subtitleCues })
      }
    } catch { /* fallback */ } finally {
      setIsRegeneratingSlot(false)
    }
  }

  const handleSynthesizeVoice = async () => {
    const cur = selectedShortsTemplateRef.current
    if (!activeChannel || !cur || isSynthesizingVoice) return
    setIsSynthesizingVoice(true)
    try {
      const res = await tplApi('POST', activeChannel.id, `/${cur.id}/tts`, {
        narration_script: cur.narrationScript || cur.title,
        voice_id: cur.voiceId || DEFAULT_VOICES[0].voice_id,
        subtitle_style: toSubStylePayload(cur.subtitleStyle),
      })
      const b = (res?.body ?? {}) as { audio_path?: string }
      if (b.audio_path) updateActiveTemplate({ audioPath: b.audio_path })
    } catch { /* fallback */ } finally {
      setIsSynthesizingVoice(false)
    }
  }

  const handleRenderTemplate = async () => {
    const cur = selectedShortsTemplateRef.current
    if (!activeChannel || !cur || isRenderingTpl) return
    isRenderingTplRef.current = true
    setIsRenderingTpl(true)
    try {
      const res = await tplApi('POST', activeChannel.id, `/${cur.id}/render-job`, buildRenderJobBody(cur, resolveTemplateMode(cur), renderProfile))
      if (!res || res.status >= 400) {
        const err = parseProblemDetails(res)
        addToast({ title: 'Render Başarısız', message: err.message, code: err.code })
        isRenderingTplRef.current = false
        setIsRenderingTpl(false)
        return
      }
      const b = (res.body ?? {}) as { job_id?: string; progress?: number; audio_path?: string; rendered_output_path?: string }
      if (b.audio_path) updateActiveTemplate({ audioPath: b.audio_path })
      if (b.job_id && isRenderingTplRef.current) {
        activeRenderJobIdRef.current = b.job_id
        setActiveRenderJobId(b.job_id)
        setRenderProgress((prev) => (prev !== null ? prev : (b.progress ?? 5)))
        setRenderStep((prev) => prev || 'Render başlatıldı')
      } else if (b.rendered_output_path) {
        updateActiveTemplate({ renderedOutputPath: b.rendered_output_path, renderedAt: Date.now() })
        isRenderingTplRef.current = false
        setIsRenderingTpl(false)
      } else {
        isRenderingTplRef.current = false
        setIsRenderingTpl(false)
      }
    } catch (err: unknown) {
      const parsed = parseProblemDetails(err)
      addToast({ title: 'Render Başarısız', message: parsed.message, code: parsed.code })
      activeRenderJobIdRef.current = null
      isRenderingTplRef.current = false
      setIsRenderingTpl(false)
      setActiveRenderJobId(null)
    }
  }

  const handleCancelTemplateRender = async () => {
    const jobId = activeRenderJobIdRef.current || activeRenderJobId
    if (!jobId) return
    try { await getIpcClient().proxyRequest('POST', `/api/v1/jobs/${jobId}/cancel`) } catch { /* ignore */ }
    activeRenderJobIdRef.current = null
    isRenderingTplRef.current = false
    setIsRenderingTpl(false)
    setActiveRenderJobId(null)
    setRenderProgress(null)
    setRenderStep('')
  }

  const handleCloneTemplateFromUrl = async (urlInput: string, onSuccessSwitchTab: () => void, customTitle?: string) => {
    const cleanUrl = urlInput.trim()
    if (!activeChannel || !cleanUrl || isCloningUrl) return
    setIsCloningUrl(true)
    try {
      const res = await tplApi('POST', activeChannel.id, '/from-url', { url: cleanUrl, title: customTitle || '', duration_sec: 18 })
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
    }
  }

  return {
    channelShortsTemplates,
    setChannelShortsTemplates,
    selectedShortsTemplate,
    setSelectedShortsTemplate,
    tplTopic,
    setTplTopic,
    isPickingFile,
    isAnalyzingTpl,
    isRegeneratingSlot,
    isSynthesizingVoice,
    isRenderingTpl,
    renderProfile,
    setRenderProfile,
    renderProgress,
    renderStep,
    voices,
    nlePresets,
    sfxPack,
    tplAiMode,
    tplAiNotice,
    pendingProto,
    setPendingProto,
    cloneShortUrl,
    setCloneShortUrl,
    isCloningUrl,
    pendingSlotRef,
    flushPendingTemplateSave,
    updateActiveTemplate,
    uploadChannelMedia,
    setSlotMedia,
    createTemplateFromStored,
    handlePickShortsTemplate,
    handlePickSlotMedia,
    handlePickBgmFile,
    handleAnalyzeTemplate,
    handleRegenerateSlot,
    handleSynthesizeVoice,
    handleRenderTemplate,
    handleCancelTemplateRender,
    handleCloneTemplateFromUrl,
  }
}
