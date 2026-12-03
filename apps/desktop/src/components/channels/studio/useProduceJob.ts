import { useEffect, useRef, useState } from 'react'
import { getEventBridge } from '../../../lib/events'
import { getIpcClient } from '../../../lib/ipc'
import { mapTpl, type ChannelShortsTemplate } from '../channelTypes'

export interface ProduceJobState {
  jobId: string | null
  status: string
  progressPct: number
  currentStep: string
  error: string | null
  isActive: boolean
}

const EMPTY_PRODUCE_STATE: ProduceJobState = {
  jobId: null, status: '', progressPct: 0, currentStep: '', error: null, isActive: false,
}

interface ProduceJobPayload {
  job?: { job_id?: string; status?: string; progress_pct?: number; current_step?: string; error_message?: string }
  template?: Record<string, unknown> | null
}

const isTerminal = (st: string) => st === 'COMPLETED' || st === 'FAILED' || st === 'CANCELLED'

export function useProduceJob(
  channelId: string | undefined,
  jobId: string | null,
  onTemplateSync: (tpl: ChannelShortsTemplate) => void,
  onTerminal?: (status: string) => void,
): ProduceJobState {
  const [state, setState] = useState<ProduceJobState>(EMPTY_PRODUCE_STATE)
  const syncRef = useRef(onTemplateSync)
  const termRef = useRef(onTerminal)
  syncRef.current = onTemplateSync
  termRef.current = onTerminal

  useEffect(() => {
    if (!channelId || !jobId) {
      setState(EMPTY_PRODUCE_STATE)
      return
    }
    let alive = true
    let timer: ReturnType<typeof setTimeout> | null = null
    setState({ jobId, status: 'GENERATING', progressPct: 5, currentStep: '1/5 • Brief & Reçete', error: null, isActive: true })

    const fetchStatus = async () => {
      try {
        const res = await getIpcClient().proxyRequest('GET', `/api/v1/channels/${channelId}/produce/${jobId}`)
        if (!alive) return
        const body = (res?.body ?? {}) as ProduceJobPayload
        if (body.template) syncRef.current(mapTpl(body.template, channelId))
        if (body.job) {
          const st = body.job.status || 'GENERATING'
          const done = isTerminal(st)
          setState({
            jobId, status: st, progressPct: Number(body.job.progress_pct ?? 0),
            currentStep: body.job.current_step || '', error: body.job.error_message || null, isActive: !done,
          })
          if (done) {
            termRef.current?.(st)
            return
          }
        }
      } catch { /* ignore transient error */ }
      if (alive) timer = setTimeout(() => { void fetchStatus() }, 1200)
    }

    void fetchStatus()
    let unlisten: (() => void) | null = null
    void getEventBridge().onEvent((evt) => {
      const evName = (evt as { event?: string; type?: string }).event ?? evt.type
      if (!alive || evName !== 'produce.progress') return
      const p = evt as unknown as { job_id?: string; progress_pct?: number; step?: number; label?: string; status?: string }
      if (p.job_id !== jobId) return
      const st = p.status || 'GENERATING'
      const done = isTerminal(st)
      setState((prev) => ({
        jobId, status: st, progressPct: Number(p.progress_pct ?? prev.progressPct),
        currentStep: p.step && p.label ? `${p.step}/5 • ${p.label}` : prev.currentStep,
        error: null, isActive: !done,
      }))
      void getIpcClient().proxyRequest('GET', `/api/v1/channels/${channelId}/produce/${jobId}`).then((res) => {
        if (!alive) return
        const body = (res?.body ?? {}) as ProduceJobPayload
        if (body.template) syncRef.current(mapTpl(body.template, channelId))
      }).catch(() => {})
      if (done) termRef.current?.(st)
    }).then((fn) => { if (alive) unlisten = fn; else fn() })

    return () => {
      alive = false
      if (timer) clearTimeout(timer)
      unlisten?.()
    }
  }, [channelId, jobId])

  return state
}
