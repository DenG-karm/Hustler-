/**
 * Hustler Desktop — İzole Tauri IPC İstemcisi (K-702 & K-805)
 *
 * MİMARİ KURAL: ZERO-NETWORK POLICY (Sıfır Ağ Çağrısı)
 * Bu dosyada ve tüm frontend kodunda `fetch`, `axios` veya doğrudan HTTP çağrısı
 * yapılması KESİNLİKLE YASAKTIR.
 *
 * Tüm veri akışı işletim sistemi güvenliği sağlayan Tauri IPC (`secureInvoke`)
 * köprüsü üzerinden Rust katmanına yönlendirilir.
 */

import { getCurrentWindow } from '@tauri-apps/api/window'
import { secureInvoke, validateProxyRoute } from './securityGuard'
import type {
  DiscoveryFilterOpts,
  DiscoveryItem,
  ScriptScene,
  ScriptClaim,
  AssetSlot,
  RenderData,
  ActiveSessionPayload,
  ChannelItem,
  ChannelCreatePayload,
  ChannelDeleteResponse,
} from '../store/flowTypes'
import type { OriginalPrototypePayload, OriginalPrototypeResult } from '../components/channels/channelTypes'

export type { ChannelItem, ChannelCreatePayload, ChannelDeleteResponse }

export interface ProxyResponse<T = unknown> {
  status: number
  body: T
}

export interface DiscoveryResponseData {
  results: DiscoveryItem[]
  degraded?: boolean
  warning?: string | null
  fetched?: number
  discarded?: number
  inserted?: number
  max_score?: number
}

export interface ScriptGenerateResponseData {
  script_id: string
  title: string
  hook: string
  full_text: string
  scenes: ScriptScene[]
  claims: ScriptClaim[]
  is_approved?: boolean
}

export interface ScriptSaveResponseData {
  status: string
  script_id: string
  is_idempotent?: boolean
  content_hash?: string
  updated_at?: number
}

export interface AudioGenerateResponseData {
  script_id: string
  voice_id: string
  audio_path: string
  duration_seconds: number
  is_generated?: boolean
}

export interface AssetsPrepareResponseData {
  script_id: string
  slots: AssetSlot[]
  all_slots_filled: boolean
}

export interface PreviewGenerateResponseData {
  script_id: string
  preview_url: string
  fps: number
  resolution: string
  is_verified?: boolean
}

export interface RenderTriggerResponseData {
  job_id: string
  status: RenderData['status']
  progress: number
  output_path: string | null
  profile?: string
}

export interface JobStatusResponseData {
  job_id: string
  status: RenderData['status']
  progress?: number
  progress_pct?: number
  output_path?: string | null
  error_message?: string | null
  current_step?: string | null
  created_at?: number
  updated_at?: number
  message?: string
}

export interface SessionResponseData {
  session?: ActiveSessionPayload | null
  status?: string
}

export interface DiagnosticsResponseData {
  status: string
  filename: string
  bundle_path: string
  size_bytes: number
}

export type AssistantDetailLevel = 'concise' | 'detailed'
export type AssistantModelMode = 'auto' | 'fast' | 'deep' | 'groq' | 'local'

export interface AssistantChatPayload {
  message: string
  history: { role: 'ai' | 'user'; text: string }[]
  active_view: string
  channel_id?: string | null
  current_topic?: string | null
  current_step?: string | null
  detail_level: AssistantDetailLevel
  model_mode?: AssistantModelMode
}

export interface AssistantChatResponseData {
  reply?: string
  provider?: string
  routed_mode?: string
  followups?: string[]
}

export interface ChannelStyleDnaPayload {
  subtitle_style: {
    font: 'impact' | 'sans' | 'serif' | 'mono' | 'pop'
    size: 'sm' | 'md' | 'lg' | 'xl'
    color: string
    yPct: number
    bgMode: 'box' | 'outline'
    words_per_cue: number
    active_color: string
    uppercase: boolean
    outline_px: number
    bg_alpha: number
    mask_source_caption: boolean
    mask_mode?: string
    mask_x_pct?: number | null
    mask_w_pct?: number | null
    mask_y_pct?: number | null
    mask_height_pct?: number | null
  }
  dominant_transition?: string
  transition_sequence?: string[]
  avg_cut_sec?: number
  sfx_pattern?: string[]
  pacing_label?: string
}

export function saveChannelStyleDna(
  channelId: string,
  dnaPayload: ChannelStyleDnaPayload,
): Promise<ProxyResponse<unknown>> {
  return getIpcClient().proxyRequest(
    'POST',
    `/api/v1/channels/${encodeURIComponent(channelId)}/style-dna`,
    dnaPayload,
  )
}

export function createOriginalFromPrototype(
  channelId: string,
  payload: OriginalPrototypePayload,
): Promise<ProxyResponse<OriginalPrototypeResult>> {
  return getIpcClient().proxyRequest(
    'POST',
    `/api/v1/channels/${encodeURIComponent(channelId)}/prototypes/create-original`,
    payload,
  ) as Promise<ProxyResponse<OriginalPrototypeResult>>
}

export interface FlowIpcClient {
  runDiscovery(topic: string, channelId?: string | null, opts?: DiscoveryFilterOpts): Promise<ProxyResponse<DiscoveryResponseData>>
  generateScript(
    ideaId: string,
    topic: string,
    title: string,
    channelId?: string | null
  ): Promise<ProxyResponse<ScriptGenerateResponseData>>
  saveScript(
    scriptId: string,
    title: string,
    fullText: string,
    scenes?: ScriptScene[],
    claims?: ScriptClaim[],
    isApproved?: boolean
  ): Promise<ProxyResponse<ScriptSaveResponseData>>
  generateAudio(scriptId: string, voiceId: string, text: string): Promise<ProxyResponse<AudioGenerateResponseData>>
  prepareAssets(scriptId: string, slots?: AssetSlot[]): Promise<ProxyResponse<AssetsPrepareResponseData>>
  generatePreview(scriptId: string): Promise<ProxyResponse<PreviewGenerateResponseData>>
  triggerRender(profile: 'DRAFT' | 'FINAL', scriptId: string): Promise<ProxyResponse<RenderTriggerResponseData>>
  getJobStatus(jobId: string): Promise<ProxyResponse<JobStatusResponseData>>
  cancelJob(jobId: string): Promise<ProxyResponse<JobStatusResponseData>>
  getActiveSession(): Promise<ProxyResponse<SessionResponseData>>
  saveActiveSession(payload: ActiveSessionPayload): Promise<ProxyResponse<SessionResponseData>>
  exportDiagnostics?(format?: 'zip' | 'json'): Promise<ProxyResponse<DiagnosticsResponseData>>
  listChannels?(): Promise<ProxyResponse<ChannelItem[]>>
  createChannel?(payload: ChannelCreatePayload): Promise<ProxyResponse<ChannelItem>>
  getChannelDetail?(channelId: string): Promise<ProxyResponse<ChannelItem>>
  deleteChannel?(channelId: string): Promise<ProxyResponse<ChannelDeleteResponse>>
  proxyRequest(method: string, route: string, body?: unknown): Promise<ProxyResponse<unknown>>
}

export interface ChannelIpcClient {
  listChannels(): Promise<ProxyResponse<ChannelItem[]>>
  createChannel(payload: ChannelCreatePayload): Promise<ProxyResponse<ChannelItem>>
  getChannelDetail(channelId: string): Promise<ProxyResponse<ChannelItem>>
  deleteChannel(channelId: string): Promise<ProxyResponse<ChannelDeleteResponse>>
}

/**
 * Üretim / Yerel Çalışma Tauri IPC İstemcisi.
 * Doğrudan Tauri IPC güvenlik kalkanı (secureInvoke) üzerinden Sidecar proxy çağrısı yapar.
 * Sıfır Mock Kuralı: Tarayıcı mock işleyicileri kaldırılmış olup tüm çağrılar Tauri invoke köprüsünden geçer.
 */
export const tauriIpcClient: FlowIpcClient & ChannelIpcClient = {
  runDiscovery(topic, channelId, opts) {
    return tauriIpcClient.proxyRequest('POST', '/api/v1/discovery/run', {
      topic,
      max_results: 20,
      score_threshold: 30.0,
      ...(channelId ? { channel_id: channelId } : {}),
      ...(opts?.min_views !== undefined ? { min_views: opts.min_views } : {}),
      ...(opts?.min_likes !== undefined ? { min_likes: opts.min_likes } : {}),
      ...(opts?.shorts_only !== undefined ? { shorts_only: opts.shorts_only } : {}),
    }) as Promise<ProxyResponse<DiscoveryResponseData>>
  },
  generateScript(idea_id, topic, title, channelId) {
    return tauriIpcClient.proxyRequest('POST', '/api/v1/pipeline/script', { idea_id, topic, title, ...(channelId ? { channel_id: channelId } : {}) }) as Promise<ProxyResponse<ScriptGenerateResponseData>>
  },
  saveScript(script_id, title, full_text, scenes = [], claims = [], is_approved = false) {
    return tauriIpcClient.proxyRequest('POST', '/api/v1/pipeline/script/save', { script_id, title, full_text, scenes, claims, is_approved }) as Promise<ProxyResponse<ScriptSaveResponseData>>
  },
  generateAudio(script_id, voice_id, text) {
    return tauriIpcClient.proxyRequest('POST', '/api/v1/pipeline/audio', { script_id, voice_id, text }) as Promise<ProxyResponse<AudioGenerateResponseData>>
  },
  prepareAssets(script_id, slots = []) {
    return tauriIpcClient.proxyRequest('POST', '/api/v1/pipeline/assets', { script_id, slots }) as Promise<ProxyResponse<AssetsPrepareResponseData>>
  },
  generatePreview(script_id) {
    return tauriIpcClient.proxyRequest('POST', '/api/v1/pipeline/preview', { script_id }) as Promise<ProxyResponse<PreviewGenerateResponseData>>
  },
  triggerRender(profile, script_id) {
    return tauriIpcClient.proxyRequest('POST', '/api/v1/pipeline/render', { profile, script_id }) as Promise<ProxyResponse<RenderTriggerResponseData>>
  },
  getJobStatus(jobId) {
    return tauriIpcClient.proxyRequest('GET', `/api/v1/jobs/${encodeURIComponent(jobId)}`) as Promise<ProxyResponse<JobStatusResponseData>>
  },
  cancelJob(jobId) {
    return tauriIpcClient.proxyRequest('POST', `/api/v1/jobs/${encodeURIComponent(jobId)}/cancel`) as Promise<ProxyResponse<JobStatusResponseData>>
  },
  getActiveSession() {
    return tauriIpcClient.proxyRequest('GET', '/api/v1/pipeline/session/active') as Promise<ProxyResponse<SessionResponseData>>
  },
  saveActiveSession(payload) {
    return tauriIpcClient.proxyRequest('POST', '/api/v1/pipeline/session/save', payload) as Promise<ProxyResponse<SessionResponseData>>
  },
  exportDiagnostics(format = 'json') {
    return tauriIpcClient.proxyRequest('POST', `/api/v1/diagnostics/export?format=${encodeURIComponent(format)}`) as Promise<ProxyResponse<DiagnosticsResponseData>>
  },
  listChannels() {
    return tauriIpcClient.proxyRequest('GET', '/api/v1/channels') as Promise<ProxyResponse<ChannelItem[]>>
  },
  createChannel(payload) {
    return tauriIpcClient.proxyRequest('POST', '/api/v1/channels', payload) as Promise<ProxyResponse<ChannelItem>>
  },
  getChannelDetail(channelId) {
    return tauriIpcClient.proxyRequest('GET', `/api/v1/channels/${encodeURIComponent(channelId)}`) as Promise<ProxyResponse<ChannelItem>>
  },
  deleteChannel(channelId) {
    return tauriIpcClient.proxyRequest('DELETE', `/api/v1/channels/${encodeURIComponent(channelId)}`) as Promise<ProxyResponse<ChannelDeleteResponse>>
  },
  proxyRequest(method, route, body) {
    return secureInvoke<ProxyResponse<unknown>>('proxy_request', {
      req: { method, route: validateProxyRoute(route), body: body ?? null },
    })
  },
}

/**
 * Yerel Windows dosya seçici penceresini açar ve seçilen medya dosyasının mutlak yolunu döndürür.
 */
export async function pickMediaFile(extensions: string[]): Promise<string | null> {
  return secureInvoke<string | null>('pick_media_file', { extensions })
}

/**
 * Render veya dışa aktarım çıktısını kullanıcının seçtiği hedef konuma kopyalar.
 */
export async function saveOutputFile(sourcePath: string, suggestedName: string): Promise<string | null> {
  return secureInvoke<string | null>('save_output_file', { sourcePath, suggestedName })
}

/**
 * Kısa @handle veya şemasız YouTube kanal bağlantısını güvenli https:// URL'sine normalize eder.
 */
export function normalizeYouTubeExternalUrl(raw: string): string {
  const trimmed = raw.trim()
  if (!trimmed) return ''
  if (trimmed.startsWith('https://')) return trimmed
  if (trimmed.startsWith('http://')) return `https://${trimmed.slice(7)}`
  if (trimmed.startsWith('@')) return `https://www.youtube.com/${trimmed}`
  if (/^(www\.|m\.)?youtube\.com\//i.test(trimmed) || /^youtu\.be\//i.test(trimmed)) {
    return `https://${trimmed}`
  }
  return trimmed
}

/**
 * Harici YouTube bağlantısını Tauri üzerinde Win32 ShellExecuteW, tarayıcıda window.open ile açar.
 */
export async function openExternalUrl(url: string): Promise<void> {
  const clean = normalizeYouTubeExternalUrl(url)
  if (!clean) return
  if (!/^https:\/\//i.test(clean)) {
    throw new Error('Yalnızca https:// bağlantıları açılabilir.')
  }
  if (typeof window !== 'undefined' && '__TAURI_INTERNALS__' in window) {
    await secureInvoke<void>('open_external_url', { url: clean })
    return
  }
  window.open(clean, '_blank', 'noopener,noreferrer')
}

export interface NativeFileDropEvent {
  type: 'enter' | 'over' | 'drop' | 'leave'
  paths: string[]
  x: number
  y: number
}

/**
 * İşletim sisteminden gelen yerel dosya sürükle-bırak olaylarını Tauri penceresi üzerinden dinler.
 */
export async function listenNativeFileDrop(handler: (ev: NativeFileDropEvent) => void): Promise<() => void> {
  if (typeof window === 'undefined' || !('__TAURI_INTERNALS__' in window)) return () => {}
  try {
    return await getCurrentWindow().onDragDropEvent((event) => {
      const p = event.payload
      const scale = window.devicePixelRatio || 1
      if (p.type === 'leave') {
        handler({ type: 'leave', paths: [], x: 0, y: 0 })
        return
      }
      handler({
        type: p.type,
        paths: 'paths' in p ? p.paths : [],
        x: p.position.x / scale,
        y: p.position.y / scale,
      })
    })
  } catch {
    return () => {}
  }
}

let activeIpcClient: FlowIpcClient = tauriIpcClient

/**
 * Test ve mocklama için aktif IPC istemcisini değiştirir.
 */
export function setIpcClient(client: FlowIpcClient): void {
  activeIpcClient = client
}

/**
 * Aktif IPC istemcisini döndürür.
 */
export function getIpcClient(): FlowIpcClient {
  return activeIpcClient
}

/**
 * Varsayılan IPC istemcisine geri döner.
 */
export function resetIpcClient(): void {
  activeIpcClient = tauriIpcClient
}
