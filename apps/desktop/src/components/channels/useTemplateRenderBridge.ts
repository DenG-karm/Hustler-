import { useEffect, useRef, useState } from 'react'
import {
  getEventBridge,
  type JobCancelledEvent,
  type JobCompletedEvent,
  type JobFailedEvent,
  type JobProgressEvent,
} from '../../lib/events'
import { getIpcClient } from '../../lib/ipc'
import { parseProblemDetails } from '../../lib/problemDetails'
import type { ChannelItem, FlowState } from '../../store/flowTypes'
import { resolveTemplateMode } from './ShortsProductionStudio'
import { buildRenderJobBody, tplApi, type ChannelShortsTemplate } from './channelTypes'

export function useTemplateRenderBridge(
  activeChannel: ChannelItem | null,
  selectedShortsTemplateRef: { current: ChannelShortsTemplate | null },
  updateActiveTemplate: (patch: Partial<ChannelShortsTemplate>) => void,
  addToast: FlowState['addToast'],
  flushPendingSave?: () => Promise<void>,
) {
  const [isRenderingTpl, setIsRenderingTpl] = useState(false)
  const [renderProfile, setRenderProfile] = useState<'DRAFT' | 'FINAL'>('FINAL')
  const [activeRenderJobId, setActiveRenderJobId] = useState<string | null>(null)
  const [renderProgress, setRenderProgress] = useState<number | null>(null)
  const [renderStep, setRenderStep] = useState<string>('')

  const updateRef = useRef(updateActiveTemplate)
  updateRef.current = updateActiveTemplate
  const addToastRef = useRef(addToast)
  addToastRef.current = addToast
  const activeJobIdRef = useRef<string | null>(null)
  activeJobIdRef.current = activeRenderJobId
  const isRenderingRef = useRef<boolean>(false)
  isRenderingRef.current = isRenderingTpl

  useEffect(() => {
    let active = true
    let unlisten: (() => void) | undefined
    const resetRenderState = () => {
      activeJobIdRef.current = null
      isRenderingRef.current = false
      setIsRenderingTpl(false)
      setActiveRenderJobId(null)
      setRenderProgress(null)
      setRenderStep('')
    }
    const matchesActiveJob = (jobId: string, evt: unknown): boolean => {
      if (activeJobIdRef.current) return jobId === activeJobIdRef.current
      const selId = selectedShortsTemplateRef.current?.id
      if (!isRenderingRef.current || !selId) return false
      const tplId = (evt as { template_id?: string }).template_id
      if (tplId && tplId === selId) {
        if (jobId) {
          activeJobIdRef.current = jobId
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
          if (evt.output_path) updateRef.current({ renderedOutputPath: evt.output_path, renderedAt: Date.now() })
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

  const handleRenderTemplate = async () => {
    const initial = selectedShortsTemplateRef.current
    if (!activeChannel || !initial || isRenderingTpl) return
    isRenderingRef.current = true
    setIsRenderingTpl(true)
    try {
      if (flushPendingSave) await flushPendingSave()
      const cur = selectedShortsTemplateRef.current || initial
      const mode = resolveTemplateMode(cur)
      const emptySlots = (cur.slots || []).filter((s) => !s.media_path).length
      if (mode === 'broll' && emptySlots > 0) {
        addToast({ title: 'Boş Sahne Uyarısı', message: `${emptySlots} sahnede henüz medya seçilmedi; bu alanlar siyah kare veya 422 kontrolüne takılabilir.`, code: 'EMPTY_SLOTS_NOTICE' })
      }
      const res = await tplApi('POST', activeChannel.id, `/${cur.id}/render-job`, buildRenderJobBody(cur, mode, renderProfile))
      if (!res || res.status >= 400) {
        const err = parseProblemDetails(res)
        addToast({ title: 'Render Başarısız', message: err.message, code: err.code })
        isRenderingRef.current = false
        setIsRenderingTpl(false)
        return
      }
      const b = (res.body ?? {}) as { job_id?: string; progress?: number; audio_path?: string; rendered_output_path?: string }
      if (b.audio_path) updateActiveTemplate({ audioPath: b.audio_path })
      if (b.job_id && isRenderingRef.current) {
        activeJobIdRef.current = b.job_id
        setActiveRenderJobId(b.job_id)
        setRenderProgress((prev) => (prev !== null ? prev : (b.progress ?? 5)))
        setRenderStep((prev) => prev || 'Render başlatıldı')
      } else if (b.rendered_output_path) {
        updateActiveTemplate({ renderedOutputPath: b.rendered_output_path, renderedAt: Date.now() })
        isRenderingRef.current = false
        setIsRenderingTpl(false)
      } else {
        isRenderingRef.current = false
        setIsRenderingTpl(false)
      }
    } catch (err: unknown) {
      const parsed = parseProblemDetails(err)
      addToast({ title: 'Render Başarısız', message: parsed.message, code: parsed.code })
      activeJobIdRef.current = null
      isRenderingRef.current = false
      setIsRenderingTpl(false)
      setActiveRenderJobId(null)
    }
  }

  const handleCancelTemplateRender = async () => {
    const jobId = activeJobIdRef.current || activeRenderJobId
    if (!jobId) return
    try { await getIpcClient().proxyRequest('POST', `/api/v1/jobs/${jobId}/cancel`) } catch { /* ignore */ }
    activeJobIdRef.current = null
    isRenderingRef.current = false
    setIsRenderingTpl(false)
    setActiveRenderJobId(null)
    setRenderProgress(null)
    setRenderStep('')
  }

  return {
    isRenderingTpl,
    renderProfile,
    setRenderProfile,
    renderProgress,
    renderStep,
    handleRenderTemplate,
    handleCancelTemplateRender,
  }
}
