import { useState, useEffect, useRef, type FC, type MouseEvent as ReactMouseEvent } from 'react'
import { clipboardWrite } from '../../lib/clipboard'
import { getIpcClient, type AssistantChatPayload, type AssistantChatResponseData, type AssistantDetailLevel, type AssistantModelMode } from '../../lib/ipc'
import { useFlowStore } from '../../store/flowStore'
import { AppIcon } from '../ui/AppIcon'
import { AiMessageRenderer } from './AiMessageRenderer'

export interface HustlerAiWidgetProps { isOpen?: boolean; onClose?: () => void; onSelectPrompt?: (prompt: string) => void }
interface ChatMessage { sender: 'ai' | 'user'; text: string; followups?: string[] }
interface ChatThread { id: string; title: string; updatedAt: number; messages: ChatMessage[] }
interface AiChatStateBody { channel_id?: string | null; chat_json?: string }

const WELCOME_TEXT = '### Hazır\n- **Hustler AI devrede:** Shorts Üretim Stüdyosu analizi ve kurgu önerileri için sorunuzu yazın.'
const SUGGESTIONS = ['Sistem analizi', 'Kanal durumu', 'Shorts stratejisi']
const MODEL_OPTIONS: readonly [AssistantModelMode, string, string][] = [
  ['auto', 'Auto', 'Otomatik yönlendirme'], ['fast', 'Hızlı Yanıt', 'Düşük gecikme'],
  ['deep', 'Derin Analiz', 'Yüksek muhakeme'], ['groq', 'Ultra Hızlı', 'Hızlı çıkarım'], ['local', 'Yerel Analizör', 'Çevrimdışı SQLite'],
]
const AUTO_TIP_TEXT =
  'Auto Modu: Kısa soruları düşük gecikmeli hızlı motora, senaryo/strateji ve kurgu analizlerini yüksek muhakemeli derin modele yönlendirir; kota veya gecikme anında otomatik yedek motora geçer.'

const createDefaultThread = (): ChatThread => ({
  id: `thr_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`, title: 'Yeni Sohbet', updatedAt: Date.now(), messages: [{ sender: 'ai', text: WELCOME_TEXT }],
})

const parseThreadsJson = (raw?: string | null): ChatThread[] => {
  if (!raw) return [createDefaultThread()]
  try {
    const parsed = JSON.parse(raw) as ChatThread[]
    if (Array.isArray(parsed) && parsed.length > 0) return parsed
  } catch { /* ignore malformed persisted chat JSON */ }
  return [createDefaultThread()]
}

export const HustlerAiWidget: FC<HustlerAiWidgetProps> = ({
  isOpen = true,
  onClose,
  onSelectPrompt,
}) => {
  const activeChannelId = useFlowStore((s) => s.activeChannelId)
  const [threads, setThreads] = useState<ChatThread[]>(() => [createDefaultThread()])
  const [activeId, setActiveId] = useState<string>('')
  const [inputValue, setInputValue] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [modelMode, setModelMode] = useState<AssistantModelMode>('auto')
  const [menuOpen, setMenuOpen] = useState(false)
  const [showAutoTip, setShowAutoTip] = useState(false)
  const [isExpanded, setIsExpanded] = useState(false)
  const [showHistory, setShowHistory] = useState(false)
  const [panelWidth, setPanelWidth] = useState(360)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [editTitle, setEditTitle] = useState('')
  const [detailLevel, setDetailLevel] = useState<AssistantDetailLevel>('concise')
  const [copiedMsgKey, setCopiedMsgKey] = useState<string | null>(null)
  const [stream, setStream] = useState<{ tid: string; idx: number; full: string } | null>(null)
  const [revealedLen, setRevealedLen] = useState(0)
  const messagesEndRef = useRef<HTMLDivElement | null>(null)
  const tipTimerRef = useRef<number | null>(null)

  useEffect(() => () => {
    if (tipTimerRef.current !== null) window.clearTimeout(tipTimerRef.current)
  }, [])

  const activeThread = threads.find((t) => t.id === activeId) ?? threads[0]
  const messages = activeThread?.messages ?? []

  useEffect(() => {
    if (!stream) return
    if (revealedLen >= stream.full.length) {
      setStream(null)
      return
    }
    const step = Math.max(12, Math.ceil(stream.full.length / 28))
    const timer = window.setTimeout(() => {
      setRevealedLen((cur) => Math.min(stream.full.length, cur + step))
    }, 20)
    return () => window.clearTimeout(timer)
  }, [stream, revealedLen])

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'end' })
  }, [messages.length, revealedLen, isLoading])

  useEffect(() => {
    let mounted = true
    setStream(null)
    const route = activeChannelId
      ? `/api/v1/channels/ai-chat?channel_id=${encodeURIComponent(activeChannelId)}`
      : '/api/v1/channels/ai-chat'
    void getIpcClient()
      .proxyRequest('GET', route)
      .then((res) => {
        if (!mounted || !res || res.status >= 400) return
        const body = (res.body ?? {}) as AiChatStateBody
        const nextThreads = parseThreadsJson(body.chat_json)
        setThreads(nextThreads)
        setActiveId(nextThreads[0]?.id || '')
      })
      .catch(() => {})
    return () => {
      mounted = false
    }
  }, [activeChannelId])

  if (!isOpen) return null

  const persistThreads = (nextThreads: ChatThread[], channelIdOverride?: string | null) => {
    const targetChannelId = channelIdOverride !== undefined ? channelIdOverride : activeChannelId
    void getIpcClient()
      .proxyRequest('PATCH', '/api/v1/channels/ai-chat', {
        channel_id: targetChannelId ?? null,
        chat_json: JSON.stringify(nextThreads),
      })
      .catch(() => {})
  }

  const buildUpdatedThreads = (src: ChatThread[], id: string, next: ChatMessage[], autoTitle?: string): ChatThread[] =>
    src.map((t) => (t.id === id ? { ...t, title: autoTitle && t.title === 'Yeni Sohbet' ? autoTitle : t.title, updatedAt: Date.now(), messages: next } : t))

  const handleNewChat = () => {
    const fresh = createDefaultThread()
    setThreads((prev) => { const next = [fresh, ...prev]; persistThreads(next); return next })
    setActiveId(fresh.id)
    setEditingId(null)
    setStream(null)
  }

  const handleDeleteThread = (id: string, e: ReactMouseEvent) => {
    e.stopPropagation()
    setThreads((prev) => {
      const rem = prev.filter((t) => t.id !== id)
      const next = rem.length ? rem : [createDefaultThread()]
      if (activeId === id || !rem.length) setActiveId(next[0].id)
      persistThreads(next)
      return next
    })
  }

  const startRename = (t: ChatThread, e: ReactMouseEvent) => { e.stopPropagation(); setEditingId(t.id); setEditTitle(t.title) }
  const commitRename = (id: string) => {
    const v = editTitle.trim()
    if (v) setThreads((prev) => { const next = prev.map((t) => (t.id === id ? { ...t, title: v } : t)); persistThreads(next); return next })
    setEditingId(null)
  }

  const handleResizeStart = (e: ReactMouseEvent) => {
    e.preventDefault()
    const startX = e.clientX
    const startW = panelWidth
    const minW = 340
    const onMove = (ev: MouseEvent) => {
      const maxW = Math.min(Math.max(minW, window.innerWidth - 360), 820)
      setPanelWidth(Math.min(maxW, Math.max(minW, startW + startX - ev.clientX)))
    }
    const onUp = () => { window.removeEventListener('mousemove', onMove); window.removeEventListener('mouseup', onUp) }
    window.addEventListener('mousemove', onMove)
    window.addEventListener('mouseup', onUp)
  }

  const sendMessage = async (text: string) => {
    const trimmed = text.trim()
    if (!trimmed || isLoading || !activeThread) return

    const tid = activeThread.id
    const st = useFlowStore.getState()
    const nextHistory: ChatMessage[] = [...messages, { sender: 'user', text: trimmed }]
    const autoTitle = trimmed.slice(0, 26)
    setThreads((prev) => {
      const next = buildUpdatedThreads(prev, tid, nextHistory, autoTitle)
      persistThreads(next, st.activeChannelId)
      return next
    })
    setInputValue('')
    setIsLoading(true)

    try {
      const reqBody: AssistantChatPayload = {
        message: trimmed,
        history: nextHistory.slice(-8).map((m) => ({ role: m.sender, text: m.text })),
        active_view: st.activeView,
        channel_id: st.activeChannelId,
        current_topic: st.topic || null,
        current_step: st.currentStep,
        detail_level: detailLevel,
        model_mode: modelMode,
      }
      const res = await getIpcClient().proxyRequest('POST', '/api/v1/pipeline/chat', reqBody)
      const body = (res?.body ?? {}) as AssistantChatResponseData
      const clean = (body.reply ?? '').trim() || 'Analiz tamamlandı.'
      const followups = Array.isArray(body.followups) ? body.followups.slice(0, 3) : undefined
      const finalHistory: ChatMessage[] = [...nextHistory, { sender: 'ai', text: clean, followups }]
      setThreads((prev) => {
        const next = buildUpdatedThreads(prev, tid, finalHistory)
        persistThreads(next, st.activeChannelId)
        return next
      })
      const stepInit = Math.max(12, Math.ceil(clean.length / 28))
      if (clean.length > stepInit) {
        setRevealedLen(stepInit)
        setStream({ tid, idx: finalHistory.length - 1, full: clean })
      } else {
        setStream(null)
      }
    } catch {
      const errHistory: ChatMessage[] = [...nextHistory, { sender: 'ai', text: 'Sidecar bağlantısı bekleniyor.' }]
      setThreads((prev) => buildUpdatedThreads(prev, tid, errHistory))
      setStream(null)
    } finally {
      setIsLoading(false)
    }
  }

  const isCompact = !isExpanded && panelWidth < 430
  const isOverlayHistory = showHistory && !isExpanded && panelWidth < 540
  const showSidebar = isExpanded || showHistory || panelWidth >= 540
  const startAutoTip = () => {
    if (tipTimerRef.current !== null) window.clearTimeout(tipTimerRef.current)
    tipTimerRef.current = window.setTimeout(() => setShowAutoTip(true), 300)
  }
  const clearAutoTip = () => {
    if (tipTimerRef.current !== null) { window.clearTimeout(tipTimerRef.current); tipTimerRef.current = null }
    setShowAutoTip(false)
  }
  const activeModeLabel = MODEL_OPTIONS.find(([id]) => id === modelMode)?.[1] ?? 'Auto'

  return (
    <aside
      style={isExpanded ? undefined : { width: `${panelWidth}px` }}
      className={`ai-dock ${isExpanded ? 'ai-dock-exp' : 'ai-dock-norm'} ai-shell`}
      data-testid="hustler-ai-widget"
      aria-label="Hustler AI Assistant"
    >
      {!isExpanded && <div data-testid="ai-left-resizer" onMouseDown={handleResizeStart} onDoubleClick={() => setPanelWidth(360)} title="Genişlet / Daralt (Çift tıkla: Sıfırla)" className="ai-rcol" />}

      <div className="ai-hdr">
        <div className="flex items-center gap-1.5 min-w-0">
          {!isExpanded && <button type="button" onClick={() => setShowHistory(!showHistory)} className="ai-ibtn" title="Sohbet Geçmişi"><AppIcon name="menu" className="w-3.5 h-3.5" /></button>}
          <span className={isCompact ? 'sr-only' : 'text-sm font-semibold text-[#07090E] whitespace-nowrap shrink-0'}>Hustler AI</span>
        </div>

        <div className="flex items-center gap-1 shrink-0">
          <button type="button" data-testid="ai-model-picker" onMouseEnter={() => { if (modelMode === 'auto') startAutoTip() }} onMouseLeave={clearAutoTip} onClick={() => { clearAutoTip(); setMenuOpen((o) => !o) }} className="ai-pick" aria-expanded={menuOpen}>
            <span className="truncate">{activeModeLabel}</span><span aria-hidden="true">▾</span>
          </button>
          <div data-testid="ai-detail-toggle" className="ai-dtgl">
            {([['concise', 'Kısa'], ['detailed', 'Detaylı']] as const).map(([lvl, lbl]) => (
              <button key={lvl} type="button" onClick={() => setDetailLevel(lvl)} className={`ai-mode ${detailLevel === lvl ? 'ai-mode-on' : ''}`}>{lbl}</button>
            ))}
          </div>
          <button type="button" onClick={handleNewChat} title="Yeni Sohbet" aria-label="Yeni Sohbet" className="ai-pick !border-0 !bg-[#EEF2F6]">
            {isExpanded || panelWidth >= 460 ? '+ Yeni' : '+'}
          </button>
          <button type="button" onClick={() => setIsExpanded(!isExpanded)} className="ai-ibtn" data-testid="ai-expand-btn"><AppIcon name={isExpanded ? 'left' : 'right'} className="w-3.5 h-3.5" /></button>
          {onClose && <button type="button" onClick={onClose} className="ai-ibtn" title="Kapat"><AppIcon name="close" className="w-3.5 h-3.5" /></button>}
        </div>
        {menuOpen && (
          <div className="ai-menu" role="menu">
            {MODEL_OPTIONS.map(([id, lbl, desc]) => (
              <button key={id} type="button" role="menuitem" onMouseEnter={() => { if (id === 'auto') startAutoTip() }} onMouseLeave={clearAutoTip} onClick={() => { setModelMode(id); setMenuOpen(false); clearAutoTip() }} className={`ai-mitem ${modelMode === id ? 'ai-mitem-on' : ''}`}>
                <span>{lbl}</span><span className="text-[9px] text-[#64748B] font-normal">{desc}</span>
              </button>
            ))}
          </div>
        )}
        {showAutoTip && <div data-testid="ai-auto-tooltip" role="tooltip" className="ai-tip">{AUTO_TIP_TEXT}</div>}
      </div>

      <div className="relative flex-1 flex overflow-hidden">
        {showSidebar && isOverlayHistory && <div className="ai-ov-bg" onClick={() => setShowHistory(false)} />}
        {showSidebar && (
          <div className={isOverlayHistory ? 'ai-side ai-side-ov' : 'ai-side'}>
            <button type="button" onClick={handleNewChat} className="ch-btn-dark mb-2">+ Yeni Sohbet</button>
            <div className="text-[10px] font-mono uppercase text-zinc-400 px-2 py-1">Geçmiş ({threads.length})</div>
            <div className="flex-1 overflow-y-auto space-y-1">
              {threads.map((t) => {
                const isAct = t.id === activeThread?.id
                return (
                  <div
                    key={t.id}
                    onClick={() => { setActiveId(t.id); setStream(null); if (isOverlayHistory) setShowHistory(false) }}
                    className={`group ai-th ${isAct ? 'ai-th-on' : ''}`}
                  >
                    {editingId === t.id ? (
                      <input type="text" autoFocus value={editTitle} onChange={(e) => setEditTitle(e.target.value)} onBlur={() => commitRename(t.id)} onKeyDown={(e) => e.key === 'Enter' && commitRename(t.id)} onClick={(e) => e.stopPropagation()} className="st-inp !py-0.5 !px-1.5" />
                    ) : (
                      <>
                        <span onDoubleClick={(e) => startRename(t, e)} className="truncate flex-1">{t.title}</span>
                        <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 shrink-0">
                          <button type="button" onClick={(e) => startRename(t, e)} className="ai-act-ic hover:text-zinc-900" title="Düzenle"><AppIcon name="edit" className="w-3 h-3" /></button>
                          <button type="button" onClick={(e) => handleDeleteThread(t.id, e)} className="ai-act-ic hover:text-rose-500" title="Sil"><AppIcon name="close" className="w-3 h-3" /></button>
                        </div>
                      </>
                    )}
                  </div>
                )
              })}
            </div>
          </div>
        )}

        <div className="ai-main">
          <div className="ai-list">
            <div className={isExpanded ? 'max-w-3xl mx-auto space-y-3' : 'space-y-3'}>
              {messages.map((m, idx) => {
                const isStreamingThis = Boolean(stream && stream.tid === activeThread?.id && stream.idx === idx)
                const displayText = isStreamingThis ? m.text.slice(0, revealedLen) : m.text
                const msgKey = `${activeThread?.id}_${idx}`
                return (
                  <div key={idx} className={`flex items-start gap-2.5 ${m.sender === 'user' ? 'justify-end' : 'justify-start'}`}>
                    {m.sender === 'ai' && <div className="ai-av">AI</div>}
                    {m.sender === 'user' ? (
                      <div className="ai-bub-u">{m.text}</div>
                    ) : (
                      <div className="space-y-1 max-w-[88%]">
                        <div
                          onClick={() => { if (isStreamingThis) setStream(null) }}
                          title={isStreamingThis ? 'Tamamını göstermek için tıkla' : undefined}
                          className="ai-bub-a !max-w-full"
                        >
                          <AiMessageRenderer text={displayText} />
                          <div className="flex justify-end mt-1.5 pt-1 border-t border-[#E2E8F0]/70">
                            <button
                              type="button"
                              aria-label="Mesajı Kopyala"
                              onClick={(e) => {
                                e.stopPropagation()
                                void clipboardWrite(m.text).catch(() => {})
                                setCopiedMsgKey(msgKey)
                                window.setTimeout(() => setCopiedMsgKey((cur) => (cur === msgKey ? null : cur)), 1500)
                              }}
                              className="ai-cpy"
                            >
                              {copiedMsgKey === msgKey ? '✓ Kopyalandı' : 'Kopyala'}
                            </button>
                          </div>
                        </div>
                        {idx === messages.length - 1 && !isStreamingThis && m.followups && m.followups.length > 0 && (
                          <div data-testid="ai-followups" className="flex flex-wrap gap-1 pt-0.5">
                            {m.followups.map((f) => (
                              <button key={f} type="button" onClick={() => void sendMessage(f)} className="ai-chip">{f}</button>
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                )
              })}
              {isLoading && <div className="text-[11px] font-mono text-zinc-400 pl-8 animate-pulse">Analiz ediliyor...</div>}
              <div ref={messagesEndRef} />
            </div>
          </div>

          <div className={`pt-2 border-t border-[#E2E8F0] space-y-2 ${isExpanded ? 'max-w-3xl w-full mx-auto' : ''}`}>
            <div className="flex flex-wrap gap-1.5">
              {SUGGESTIONS.map((item) => (
                <button
                  key={item}
                  type="button"
                  onClick={() => { onSelectPrompt?.(item); void sendMessage(item) }}
                  className="ai-chip"
                >
                  {item}
                </button>
              ))}
            </div>

            <div className="relative flex items-end">
              <textarea
                rows={2}
                value={inputValue}
                onChange={(e) => setInputValue(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault()
                    void sendMessage(inputValue)
                  }
                }}
                placeholder="Hustler AI ile konuşun..."
                className="ai-ta"
              />
              <button type="button" onClick={() => void sendMessage(inputValue)} disabled={!inputValue.trim() || isLoading} className="ai-send" title="Send">
                <AppIcon name="send" className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        </div>
      </div>
    </aside>
  )
}
