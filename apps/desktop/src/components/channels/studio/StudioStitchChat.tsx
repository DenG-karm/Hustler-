import { memo, useEffect, useRef, useState, type FC } from 'react'
import { copyTextNative } from '../../../lib/clipboard'
import { useFlowStore } from '../../../store/flowStore'
import { AppIcon } from '../../ui/AppIcon'
import { openExternalWithToast, type ChannelShortsTemplate, type TemplateSlotItem } from '../channelTypes'
import type { ProduceJobState } from './useProduceJob'
import type { ChatEditResult, DirectorIdea, InitialChatPrompt, StudioChatResult } from './useStudioActions'

const isYoutubeUrl = (raw: string): boolean => {
  try {
    const h = new URL(raw).hostname.toLowerCase()
    return h === 'youtu.be' || h === 'youtube.com' || h.endsWith('.youtube.com')
  } catch {
    return false
  }
}

interface ChatEntry {
  id: string
  role: 'user' | 'director'
  text: string
  changes?: string[]
  ideas?: DirectorIdea[]
}

interface StudioStitchChatProps {
  template: ChannelShortsTemplate
  channelName?: string
  channelNiche?: string
  topic: string
  slots: TemplateSlotItem[]
  duration: number
  isAudioReady: boolean
  isAnalyzing: boolean
  isChatEditing?: boolean
  produceJob?: ProduceJobState
  selectedVideoTitle: string
  onClearSelectedVideo: () => void
  onTopicChange: (v: string) => void
  onAnalyze: (slotCount?: number) => void
  onChatEdit?: (instruction: string, mode: 'balanced' | 'fast' | 'deep') => Promise<ChatEditResult | null>
  onStudioChat?: (message: string, history: { role: 'user' | 'director'; text: string }[], mode: 'balanced' | 'fast' | 'deep') => Promise<StudioChatResult | null>
  onProduceFromChat?: (prompt: string, mode: 'balanced' | 'fast' | 'deep', opts?: { durationSec?: number; templateId?: string }) => void
  onFillMediaFromChat?: () => void
  onCloneReferenceUrl?: (url: string) => void
  initialChatPrompt?: InitialChatPrompt | null
}

const PRODUCE_STEPS = ['1. Brief & Reçete', '2. Web Araştırma', '3. Senarist', '4. Yönetmen', '5. Ses & Hizalama'] as const
const QUICK_CHIPS = ['Kancayı güçlendir', 'Daha tempolu yap', 'Altyazıyı büyüt'] as const
const CRITIC_AXIS_LABELS: readonly (readonly [string, string])[] = [
  ['hook', 'Kanca'], ['pacing', 'Tempo'], ['visual_relevance', 'Görsel'],
  ['recipe_fidelity', 'Reçete'], ['accuracy', 'Doğruluk'], ['loop', 'Döngü'],
]

export const StudioStitchChat: FC<StudioStitchChatProps> = memo(({
  template, channelName, channelNiche, topic, slots, duration, isAudioReady, isAnalyzing, isChatEditing = false,
  produceJob, selectedVideoTitle, onClearSelectedVideo, onTopicChange, onAnalyze, onChatEdit, onStudioChat,
  onProduceFromChat, onFillMediaFromChat, onCloneReferenceUrl, initialChatPrompt,
}) => {
  const [draft, setDraft] = useState('')
  const [mode, setMode] = useState<'balanced' | 'fast' | 'deep'>('balanced')
  const [entries, setEntries] = useState<ChatEntry[]>(() => template.templateDna?.chat_history ?? [])
  const [showCriticAxes, setShowCriticAxes] = useState(false)
  const [showResearchSummary, setShowResearchSummary] = useState(false)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const lastAutoSentIdRef = useRef<string | null>(null)
  const prevTemplateIdRef = useRef(template.id)

  useEffect(() => {
    const prevId = prevTemplateIdRef.current
    if (prevId === template.id) return
    prevTemplateIdRef.current = template.id
    if (prevId.startsWith('free_') && !template.id.startsWith('free_')) return
    setEntries(template.templateDna?.chat_history ?? [])
  }, [template.id])

  const nicheLabel = channelNiche || channelName || 'Kanal Nişi'
  const initialPrompt = topic.trim() || template.narrationScript?.slice(0, 120) || template.title
  const wordCount = (template.narrationScript || '').trim().split(/\s+/).filter(Boolean).length
  const research = template.templateDna?.research
  const warnings = template.templateDna?.production_warnings
  const vis = template.templateDna?.visual_summary
  const visParts = [
    vis?.pool ? `${vis.pool} Havuz` : '',
    vis?.data_card ? `${vis.data_card} Veri Kartı` : '',
    vis?.pexels ? `${vis.pexels} Pexels` : '',
    vis?.ai_image ? `${vis.ai_image} AI` : '',
    vis?.stock ? `${vis.stock} Stok HD` : '',
  ].filter(Boolean)
  const stepNum = Number(produceJob?.currentStep?.match(/^(\d+)/)?.[1] || 0)
  const isBusy = isAnalyzing || isChatEditing || Boolean(produceJob?.isActive)
  const critic = template.templateDna?.critic

  const handleSourceClick = async (url: string) => {
    if (isYoutubeUrl(url)) { await openExternalWithToast(url); return }
    try {
      await copyTextNative(url)
      useFlowStore.getState().addToast({ mode: 'toast', code: 'SOURCE_COPIED', title: 'Kaynak Bağlantısı Kopyalandı', message: url })
    } catch (err) {
      useFlowStore.getState().addToast({ mode: 'toast', code: 'ERR_CLIPBOARD', title: 'Bağlantı Kopyalanamadı', message: err instanceof Error ? err.message : url })
    }
  }

  const pushDirectorEntry = (text: string, changes?: string[], ideas?: DirectorIdea[]) => {
    setEntries((prev) => [...prev, { id: `d_${Date.now() + 1}`, role: 'director', text, changes, ideas }])
  }

  const pushEditResult = (reply: string, rawChanges: string[]) => {
    const realChanges = rawChanges.filter((c) => !/mevcut kurgu korundu/i.test(c))
    pushDirectorEntry(reply || 'Kurgu güncellendi.', realChanges.length > 0 ? realChanges : undefined)
  }

  useEffect(() => {
    if (!initialChatPrompt || lastAutoSentIdRef.current === initialChatPrompt.id) return
    lastAutoSentIdRef.current = initialChatPrompt.id
    setMode(initialChatPrompt.mode)
    setEntries((prev) => [...prev, { id: `u_init_${initialChatPrompt.id}`, role: 'user', text: initialChatPrompt.text }])
    const prodOpts = { durationSec: initialChatPrompt.durationSec, templateId: initialChatPrompt.templateId }
    void (async () => {
      try {
        const sRes = onStudioChat ? await onStudioChat(initialChatPrompt.text, [], initialChatPrompt.mode) : null
        if (sRes !== null) {
          if (sRes.intent === 'produce' && onProduceFromChat) {
            onProduceFromChat(sRes.refinedPrompt || initialChatPrompt.text, initialChatPrompt.mode, prodOpts)
            pushDirectorEntry(sRes.reply || 'Üretim hattı başlatıldı: Araştırma → Senaryo → Sahneler → Görseller → Seslendirme hazırlanıyor...')
          } else if (sRes.intent === 'clone_reference' && sRes.referenceUrl && onCloneReferenceUrl) {
            onCloneReferenceUrl(sRes.referenceUrl)
            pushDirectorEntry(sRes.reply || 'Referans video sökülüp kanalın için kurgulanıyor...')
          } else if (sRes.intent === 'fill_media') {
            if (sRes.editResult) {
              pushEditResult(sRes.reply || 'Sahneler gerçek görsellerle güncellendi.', sRes.editResult.changes)
            } else {
              onFillMediaFromChat?.()
              pushDirectorEntry(sRes.reply || 'Sahneler görsellerle dolduruluyor...')
            }
          } else if (sRes.intent === 'edit' && sRes.editResult) {
            pushEditResult(sRes.reply, sRes.editResult.changes)
          } else {
            pushDirectorEntry(sRes.reply || 'Hazırım, devam edelim.', undefined, sRes.ideas)
          }
          return
        }
      } catch { /* fallback below */ }
      onProduceFromChat?.(initialChatPrompt.text, initialChatPrompt.mode, prodOpts)
    })()
  }, [initialChatPrompt?.id])

  const handleSubmit = async () => {
    const clean = draft.trim()
    if (!clean || isBusy) return
    const history = entries.slice(-8).map((e) => ({
      role: e.role,
      text: e.ideas?.length ? `${e.text} [Öneriler: ${e.ideas.map((id, i) => `${i + 1}) ${id.title}`).join(', ')}]` : e.text,
    }))
    setDraft('')
    setEntries((prev) => [...prev, { id: `u_${Date.now()}`, role: 'user', text: clean }])
    if (onStudioChat) {
      const sRes = await onStudioChat(clean, history, mode)
      if (sRes !== null) {
        if (sRes.intent === 'produce' && onProduceFromChat) {
          onProduceFromChat(sRes.refinedPrompt || clean, mode)
          pushDirectorEntry(sRes.reply || 'Üretim hattı başlatıldı: Araştırma → Senaryo → Sahneler → Görseller → Seslendirme hazırlanıyor...')
        } else if (sRes.intent === 'fill_media') {
          if (sRes.editResult) {
            pushEditResult(sRes.reply || 'Sahneler gerçek görsellerle güncellendi.', sRes.editResult.changes)
          } else {
            onFillMediaFromChat?.()
            pushDirectorEntry(sRes.reply || 'Sahneler görsellerle dolduruluyor...')
          }
        } else if (sRes.intent === 'clone_reference' && sRes.referenceUrl && onCloneReferenceUrl) {
          onCloneReferenceUrl(sRes.referenceUrl)
          pushDirectorEntry(sRes.reply || 'Referans video sökülüp kanalın için kurgulanıyor...')
        } else if (sRes.intent === 'edit' && sRes.editResult) {
          pushEditResult(sRes.reply, sRes.editResult.changes)
        } else {
          pushDirectorEntry(sRes.reply || 'Hazırım, devam edelim.', undefined, sRes.ideas)
        }
        return
      }
    }
    if (onChatEdit) {
      const res = await onChatEdit(clean, mode)
      if (res) pushDirectorEntry('Neler değişti?', res.changes.length > 0 ? res.changes : [`${selectedVideoTitle || template.title} güncellendi`])
      return
    }
    onTopicChange(clean)
    onAnalyze()
    pushDirectorEntry(`${selectedVideoTitle || template.title} güncelleniyor`, [
      `${slots.length} sahne yeniden kurgulanıyor`,
      `Hedef süre: ${duration}s • Mod: ${mode === 'fast' ? 'Hızlı' : mode === 'deep' ? 'Derin' : 'Dengeli'}`,
      `Kanal nişi: ${nicheLabel}`,
    ])
  }

  return (
    <aside data-testid="stitch-ai-chat" className="st-stitch-chat">
      <div className="flex items-center justify-between pb-2 border-b border-[#E2E8F0]">
        <div className="flex items-center gap-2 min-w-0">
          <div className="w-7 h-7 rounded-lg bg-[#EEF2FF] text-[#0A192F] flex items-center justify-center shrink-0">
            <AppIcon name="spark" className="w-3.5 h-3.5" />
          </div>
          <div className="min-w-0">
            <div className="text-xs font-bold text-[#0A192F]">AI Yönetmen</div>
            <div className="text-[10px] text-[#64748B] truncate">{nicheLabel}</div>
          </div>
        </div>
        <span className="ch-badge ch-b-cyan">{isBusy ? 'Üretiyor' : 'Hazır'}</span>
      </div>

      <div className="flex-1 overflow-y-auto space-y-2 pr-0.5 text-xs">
        <div className="px-2.5 py-2 rounded-xl bg-[#F7F9FC] border border-[#E2E8F0] space-y-1 text-[11px] text-[#334155]">
          <div className="flex items-center justify-between gap-2 font-medium">
            <span className="truncate">{slots.length} sahne • {wordCount} kelime ({duration}s)</span>
            <span className="font-mono text-[10px] text-[#1E40AF] shrink-0">Ses: {isAudioReady ? 'Hazır' : 'Bekleniyor'}</span>
          </div>
          {visParts.length > 0 && (
            <div data-testid="stitch-visual-summary" className="text-[10px] font-mono text-[#1E40AF] truncate">
              Görsel: {visParts.join(' • ')}
            </div>
          )}
        </div>

        {produceJob?.isActive && (
          <div data-testid="stitch-produce-progress" className="p-2.5 rounded-xl bg-[#EEF2FF] border border-[#BFDBFE] space-y-1.5">
            <div className="flex items-center justify-between text-[10px] font-mono font-bold text-[#1E40AF]">
              <span>OTONOM ÜRETİM</span>
              <span>%{produceJob.progressPct}</span>
            </div>
            <div className="h-1.5 rounded-full bg-white/80 overflow-hidden">
              <div className="h-full bg-[#2563EB] transition-all" style={{ width: `${produceJob.progressPct}%` }} />
            </div>
            <ul className="space-y-1 text-[10px] text-[#334155]">
              {PRODUCE_STEPS.map((lbl, idx) => {
                const n = idx + 1
                const done = n < stepNum || produceJob.progressPct >= 100
                const cur = n === stepNum && !done
                return <li key={lbl} className={done ? 'text-emerald-700 font-semibold' : cur ? 'text-[#1E40AF] font-bold' : 'text-[#64748B]'}>{done ? '✓' : cur ? '▶' : '○'} {lbl}</li>
              })}
            </ul>
          </div>
        )}

        {critic && (
          <div data-testid="stitch-critic-card" className="py-1.5 px-2.5 rounded-xl bg-white border border-[#CBD5E1] space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <button type="button" data-testid="stitch-critic-toggle" onClick={() => setShowCriticAxes((v) => !v)} className="text-[11px] font-bold text-[#0A192F] flex items-center gap-1 cursor-pointer">
                <span>Eleştirmen Skoru</span>
                <span className="text-[9px] text-[#64748B]">{showCriticAxes ? '▲' : '▼'}</span>
              </button>
              <div className="flex items-center gap-1">
                {(critic.revision_count ?? 0) > 0 && <span className="px-1.5 py-0.5 rounded bg-[#EEF2FF] text-[#1E40AF] text-[9px] font-mono font-bold">2. geçiş</span>}
                <span className={`px-1.5 py-0.5 rounded text-[10px] font-mono font-bold ${critic.passed ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-800'}`}>
                  {critic.overall}/100
                </span>
              </div>
            </div>
            {showCriticAxes && critic.axes && (
              <div className="grid grid-cols-3 gap-1 pt-1 border-t border-[#E2E8F0]">
                {CRITIC_AXIS_LABELS.map(([k, lbl]) => (
                  <div key={k} className="px-1.5 py-1 rounded bg-[#F7F9FC] text-[10px] flex items-center justify-between">
                    <span className="text-[#64748B]">{lbl}</span>
                    <span className="font-mono font-bold text-[#0A192F]">{critic.axes?.[k] ?? '-'}</span>
                  </div>
                ))}
              </div>
            )}
            {showCriticAxes && critic.issues && critic.issues.length > 0 && (
              <ul className="text-[10px] text-amber-800 space-y-0.5">
                {critic.issues.map((iss) => <li key={iss}>• {iss}</li>)}
              </ul>
            )}
          </div>
        )}

        {research && (
          <div data-testid="stitch-research-sources" className="px-2.5 py-2 rounded-xl bg-white border border-[#E2E8F0] space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[10px] font-mono font-bold text-[#64748B]">KAYNAKLAR</span>
              {research.summary && (
                <button type="button" onClick={() => setShowResearchSummary((v) => !v)} className="text-[10px] font-semibold text-[#2563EB] cursor-pointer">
                  {showResearchSummary ? 'Gizle ▴' : 'Özeti göster ▾'}
                </button>
              )}
            </div>
            {showResearchSummary && research.summary && <p className="text-[11px] text-[#334155] leading-snug">{research.summary}</p>}
            {research.sources && research.sources.length > 0 ? (
              <div className="flex flex-wrap gap-1">
                {research.sources.map((src) => (
                  <button key={src.url} type="button" title={src.url} onClick={() => void handleSourceClick(src.url)} className="ch-badge ch-b-cyan cursor-pointer max-w-full truncate">
                    ↗ {src.title || src.url}
                  </button>
                ))}
              </div>
            ) : (
              <span className="ch-badge bg-[#F1F5F9] text-[#64748B]">Yerel Bilgi / Hızlı Mod</span>
            )}
          </div>
        )}

        {warnings && warnings.length > 0 && (
          <div className="p-2 rounded-lg bg-amber-50 border border-amber-200 text-[10px] text-amber-800">{warnings[0]}</div>
        )}

        {entries.length === 0 && initialPrompt && (
          <div className="p-2.5 rounded-xl border bg-[#0A192F] text-white border-[#0A192F] text-xs leading-relaxed">
            {initialPrompt}
          </div>
        )}

        {entries.map((m) => (
          <div
            key={m.id}
            className={`p-2.5 rounded-xl border ${m.role === 'user' ? 'bg-[#0A192F] text-white border-[#0A192F]' : 'bg-white text-[#07090E] border-[#E2E8F0]'}`}
          >
            <div className="text-xs leading-relaxed">{m.text}</div>
            {m.changes && (
              <ul className="mt-1.5 space-y-0.5 text-[10px] text-[#475569]">
                {m.changes.map((c) => <li key={c}>• {c}</li>)}
              </ul>
            )}
            {m.ideas && m.ideas.length > 0 && (
              <div className="mt-2 space-y-1.5">
                {m.ideas.slice(0, 3).map((idea, idx) => (
                  <div
                    key={`${idea.title}_${idx}`}
                    data-testid={`director-idea-${idx}`}
                    className="rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] p-2 space-y-1"
                  >
                    <div className="text-[11px] font-bold text-[#0A192F] leading-snug">{idea.title}</div>
                    {idea.hook && <div className="text-[10px] text-[#334155] leading-snug">{idea.hook}</div>}
                    {idea.reason && <div className="text-[10px] text-[#64748B] leading-snug">{idea.reason}</div>}
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => {
                        if (onProduceFromChat) {
                          const ts = Date.now()
                          setEntries((prev) => [
                            ...prev,
                            { id: `u_pick_${ts}`, role: 'user', text: `Fikri seçtim: ${idea.title}` },
                            { id: `d_pick_${ts}`, role: 'director', text: `"${idea.title}" için 5 adımlı üretim başlatıldı...` },
                          ])
                          onProduceFromChat(idea.prompt, mode, { durationSec: initialChatPrompt?.durationSec ?? 0, templateId: initialChatPrompt?.templateId })
                        } else {
                          setDraft(idea.prompt)
                          inputRef.current?.focus()
                        }
                      }}
                      className="w-full py-1 px-2 rounded-lg bg-[#0A192F] text-white hover:bg-[#1E293B] disabled:opacity-50 text-[10px] font-semibold cursor-pointer"
                    >
                      Bunu Üret
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>

      <div className="pt-2 border-t border-[#E2E8F0] space-y-2">
        {selectedVideoTitle && (
          <div data-testid="stitch-selected-chip" className="inline-flex items-center gap-1.5 max-w-full px-2.5 py-0.5 rounded-full bg-[#EEF2FF] border border-[#BFDBFE] text-[10px] font-semibold text-[#1E40AF]">
            <AppIcon name="film" className="w-3 h-3 shrink-0" />
            <span className="truncate">{selectedVideoTitle}</span>
            <button type="button" aria-label="Video Seçimini Kaldır" onClick={onClearSelectedVideo} className="hover:text-[#0A192F] cursor-pointer">×</button>
          </div>
        )}

        <div className="flex flex-wrap gap-1">
          {QUICK_CHIPS.map((chip, i) => (
            <button
              key={chip} type="button" data-testid={`stitch-quick-chip-${i}`}
              onClick={() => { setDraft(chip); inputRef.current?.focus() }}
              className="px-2 py-0.5 rounded-full border border-[#E2E8F0] bg-white hover:border-[#2563EB] hover:text-[#2563EB] text-[10px] font-medium text-[#475569] cursor-pointer"
            >
              {chip}
            </button>
          ))}
        </div>

        <div className="p-2 rounded-xl border border-[#CBD5E1] bg-[#F7F9FC] space-y-1.5">
          <textarea
            ref={inputRef} rows={2} value={draft} onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void handleSubmit() } }}
            placeholder="Seçili videoda ne değiştirelim?"
            className="w-full resize-none bg-transparent text-xs text-[#07090E] placeholder:text-[#94A3B8] border-0 p-0 focus:outline-none"
          />
          <div className="flex items-center justify-between gap-1">
            <div className="flex items-center gap-1">
              <button type="button" title="Sahne komutu ekle" onClick={() => setDraft((d) => `${d} [Sahne ekle]`.trim())} className="ch-st-pill !px-1.5 !py-0.5">+</button>
              <button type="button" title="Hızlı komut" onClick={() => setDraft((d) => `/kanca ${d}`.trim())} className="ch-st-pill !px-1.5 !py-0.5">/</button>
              <select aria-label="Chat Üretim Modu" value={mode} onChange={(e) => setMode(e.target.value as 'balanced' | 'fast' | 'deep')} className="ch-st-sel !text-[10px] !py-0.5">
                <option value="balanced">Dengeli</option>
                <option value="fast">Hızlı</option>
                <option value="deep">Derin</option>
              </select>
            </div>
            <button type="button" aria-label="Komutu Uygula" disabled={!draft.trim() || isBusy} onClick={() => void handleSubmit()} className="ch-st-go !w-6 !h-6 !text-xs">↑</button>
          </div>
        </div>
      </div>
    </aside>
  )
})
