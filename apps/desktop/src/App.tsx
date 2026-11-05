import { useState, useEffect } from 'react'
import { FlowContainer } from './components/flow/FlowContainer'
import { ErrorModal } from './components/ui/ErrorModal'
import { ToastContainer } from './components/ui/ToastContainer'
import { StatusBar } from './components/ui/StatusBar/StatusBar'
import { ColdStartSplash } from './components/ui/ColdStartSplash'
import { HustlerAiWidget } from './components/assistant/HustlerAiWidget'
import { ChannelsScreen } from './components/channels/ChannelsScreen'
import { TemplateManager } from './components/templates/TemplateManager'
import { AppIcon } from './components/ui/AppIcon'
import { getIpcClient } from './lib/ipc'
import { useFlowStore } from './store/flowStore'
import { useSupervisorStore } from './store/supervisorStore'

interface SystemConfigStatus {
  gemini_configured: boolean
  gemini_masked: string
  groq_configured: boolean
  groq_masked: string
  elevenlabs_configured: boolean
  elevenlabs_masked: string
  ffmpeg_ready: boolean
  ffprobe_ready: boolean
  ytdlp_ready: boolean
}

export function App() {
  const [isAiOpen, setIsAiOpen] = useState(true)
  const [sysConfig, setSysConfig] = useState<SystemConfigStatus | null>(null)
  const [geminiKey, setGeminiKey] = useState('')
  const [groqKey, setGroqKey] = useState('')
  const [elevenKey, setElevenKey] = useState('')
  const [isSavingConfig, setIsSavingConfig] = useState(false)
  const [configSavedMsg, setConfigSavedMsg] = useState('')

  const connectionState = useFlowStore((s) => s.connectionState)
  const reconnectAttempt = useFlowStore((s) => s.reconnectAttempt)
  const subscribeEvents = useFlowStore((s) => s.subscribeEvents)
  const initSupervisorLifecycle = useSupervisorStore((s) => s.initSupervisorLifecycle)
  const activeTab = useFlowStore((s) => s.activeView)
  const setActiveView = useFlowStore((s) => s.setActiveView)
  const selectChannel = useFlowStore((s) => s.selectChannel)
  const loadChannels = useFlowStore((s) => s.loadChannels)

  useEffect(() => { void loadChannels() }, [loadChannels])

  useEffect(() => {
    const handleToggleAi = () => setIsAiOpen((prev) => !prev)
    window.addEventListener('hustler:toggle-ai', handleToggleAi)
    return () => window.removeEventListener('hustler:toggle-ai', handleToggleAi)
  }, [])

  useEffect(() => {
    let unlisten: (() => void) | undefined
    subscribeEvents().then((fn) => { unlisten = fn })
    return () => { unlisten?.() }
  }, [subscribeEvents])

  useEffect(() => {
    let unlisten: (() => void) | undefined
    initSupervisorLifecycle().then((fn) => { unlisten = fn })
    return () => { unlisten?.() }
  }, [initSupervisorLifecycle])

  const goHome = () => {
    setActiveView('channels')
    selectChannel(null)
  }

  useEffect(() => {
    if (activeTab !== 'settings') return
    setConfigSavedMsg('')
    void getIpcClient()
      .proxyRequest('GET', '/api/v1/channels/system-config')
      .then((res) => {
        if (res?.body) setSysConfig(res.body as unknown as SystemConfigStatus)
      })
      .catch(() => {})
  }, [activeTab])

  const handleSaveSystemConfig = async () => {
    if (isSavingConfig) return
    setIsSavingConfig(true)
    setConfigSavedMsg('')
    try {
      const res = await getIpcClient().proxyRequest('POST', '/api/v1/channels/system-config', {
        gemini_api_key: geminiKey.trim() || undefined,
        groq_api_key: groqKey.trim() || undefined,
        elevenlabs_api_key: elevenKey.trim() || undefined,
      })
      if (res?.body) setSysConfig(res.body as unknown as SystemConfigStatus)
      setGeminiKey('')
      setGroqKey('')
      setElevenKey('')
      setConfigSavedMsg('Ayarlar kaydedildi ve motor örnekleri güncellendi.')
    } catch {
      setConfigSavedMsg('Ayarlar kaydedilirken bağlantı hatası oluştu.')
    } finally {
      setIsSavingConfig(false)
    }
  }

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-[#F8F9FA] dark:bg-zinc-950 text-text-primary" data-testid="app-root">
      <main className="flex-1 flex flex-col h-full overflow-hidden">
        <header className="h-16 flex items-center justify-between px-6 border-b border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 shrink-0 relative select-none">
          <div className="flex items-center gap-3 text-xs">
            <button type="button" onClick={goHome} className="flex items-center gap-1.5 text-xs cursor-pointer bg-transparent border-0 p-0">
              <span className="text-zinc-400">Workspace</span>
              <span className="text-zinc-300 dark:text-zinc-600">/</span>
              <span className="font-semibold text-zinc-900 dark:text-zinc-200">Main</span>
            </button>
          </div>

          <div className="absolute left-1/2 -translate-x-1/2 flex items-center justify-center">
            <button type="button" onClick={goHome} className="text-[22px] font-semibold tracking-tight text-zinc-900 dark:text-zinc-100 cursor-pointer bg-transparent border-0 p-0">
              Hustler
            </button>
          </div>

          <div className="flex items-center gap-3 shrink-0">
            <div
              className={`flex items-center gap-1.5 px-2.5 py-1 rounded-md text-[11px] font-mono border ${
                connectionState === 'connected'
                  ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/20'
                  : connectionState === 'reconnecting'
                  ? 'bg-warning/15 text-warning border-warning/30 animate-pulse'
                  : 'bg-zinc-200/60 dark:bg-zinc-800/60 text-zinc-500 border-zinc-300 dark:border-zinc-700'
              }`}
              data-testid="connection-status-indicator"
            >
              <span className={`w-1.5 h-1.5 rounded-full ${connectionState === 'connected' ? 'bg-emerald-400' : connectionState === 'reconnecting' ? 'bg-warning' : 'bg-zinc-500'}`} />
              <span>
                {connectionState === 'connected' ? 'Event Stream Bağlı' : connectionState === 'reconnecting' ? `Yeniden Bağlanılıyor (${reconnectAttempt})` : 'Bağlantı Bekleniyor'}
              </span>
            </div>

            <button
              type="button"
              onClick={goHome}
              className="p-1.5 rounded-lg border border-zinc-200 dark:border-zinc-800 text-zinc-600 dark:text-zinc-300 hover:bg-zinc-100 dark:hover:bg-zinc-800 cursor-pointer flex items-center gap-1.5 bg-white dark:bg-zinc-900"
              title="Ana Sayfaya Dön"
              aria-label="Ana Sayfaya Dön"
              data-testid="home-nav-btn"
            >
              <AppIcon name="home" className="w-3.5 h-3.5" />
              <span className="hidden md:inline text-[11px] font-semibold">Ana Sayfa</span>
            </button>

            <button
              type="button"
              onClick={() => setIsAiOpen(!isAiOpen)}
              className={`p-1.5 rounded-lg border text-xs font-medium flex items-center gap-1.5 cursor-pointer ${
                isAiOpen ? 'bg-zinc-100 dark:bg-zinc-800 text-zinc-900 dark:text-zinc-100 border-zinc-300 dark:border-zinc-700' : 'text-zinc-500 border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900'
              }`}
              title="Hustler AI Asistanı"
              aria-label="Hustler AI Asistanı"
            >
              <AppIcon name="spark" className="w-3.5 h-3.5 text-zinc-900 dark:text-zinc-100" />
              <span className="hidden md:inline text-[11px] font-semibold">AI</span>
            </button>

            <button
              type="button"
              onClick={() => setActiveView('settings')}
              className="p-1.5 text-zinc-400 hover:text-zinc-600 rounded-lg hover:bg-zinc-100 dark:hover:bg-zinc-800 cursor-pointer text-sm leading-none flex items-center justify-center"
              title="Ayarlar"
              aria-label="Ayarlar"
            >
              <AppIcon name="settings" className="w-3.5 h-3.5" />
            </button>
          </div>
        </header>

        <div className="flex-1 flex overflow-hidden relative">
          <div className="flex-1 overflow-hidden flex flex-col">
            {activeTab === 'pipeline' ? (
              <div className="flex-1 overflow-hidden"><FlowContainer /></div>
            ) : activeTab === 'templates' ? (
              <div className="flex-1 overflow-y-auto"><TemplateManager /></div>
            ) : activeTab === 'channels' ? (
              <div className="flex-1 overflow-hidden"><ChannelsScreen /></div>
            ) : (
              <div className="flex-1 overflow-y-auto p-6">
                <div className="max-w-4xl mx-auto space-y-6">
                  <div className="p-5 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 flex items-center justify-between">
                    <div>
                      <h2 className="text-sm font-bold text-zinc-900 dark:text-zinc-100">Ayarlar ve Sistem Sağlık Merkezi</h2>
                      <p className="text-[11px] text-zinc-500 font-mono mt-1">ZERO-NETWORK • JobObject • SHA-256 Önbellek • AI & Medya Motorları</p>
                    </div>
                    <button type="button" onClick={goHome} className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-900 cursor-pointer">
                      Kanallara Dön
                    </button>
                  </div>

                  <div className="p-5 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 space-y-4">
                    <h3 className="text-xs font-bold uppercase tracking-wider text-zinc-500 font-mono">1. Sistem ve Motor Sağlık Durumu</h3>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      {[
                        [
                          'AI Senaryo & Kurgu Motoru',
                          Boolean(sysConfig?.gemini_configured || sysConfig?.groq_configured),
                          sysConfig?.gemini_configured || sysConfig?.groq_configured ? 'AKTİF' : 'MATEMATİKSEL FALLBACK',
                        ],
                        [
                          'ElevenLabs Ses Sentezi',
                          Boolean(sysConfig?.elevenlabs_configured),
                          sysConfig?.elevenlabs_configured ? 'AKTİF' : 'SENTETİK WAV FALLBACK',
                        ],
                        [
                          'FFmpeg Render Motoru',
                          Boolean(sysConfig?.ffmpeg_ready),
                          sysConfig?.ffmpeg_ready ? 'HAZIR' : 'BULUNAMADI',
                        ],
                        [
                          'YouTube Veri & Şablon Sökücü (yt-dlp)',
                          Boolean(sysConfig?.ytdlp_ready),
                          sysConfig?.ytdlp_ready ? 'HAZIR' : 'BULUNAMADI',
                        ],
                      ].map(([label, ok, badge]) => (
                        <div key={String(label)} className="p-3.5 rounded-xl border border-zinc-200 dark:border-zinc-800 flex items-center justify-between bg-zinc-50/60 dark:bg-zinc-950/60">
                          <span className="text-xs font-semibold text-zinc-800 dark:text-zinc-200">{String(label)}</span>
                          <span className={`px-2 py-0.5 rounded text-[10px] font-mono font-bold border ${ok ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/20' : 'bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/20'}`}>
                            {String(badge)}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="p-5 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 space-y-4">
                    <h3 className="text-xs font-bold uppercase tracking-wider text-zinc-500 font-mono">2. API Anahtarları Yapılandırması</h3>
                    <div className="space-y-3">
                      {[
                        [
                          'GEMINI_API_KEY',
                          'Google Gemini 2.0 Flash — Ücretsiz / Hızlı AI Senaryo & Görsel Prompt Beyni',
                          sysConfig?.gemini_masked || 'Tanımlı Değil',
                          geminiKey,
                          setGeminiKey,
                        ],
                        [
                          'GROQ_API_KEY',
                          'Groq Llama-3.3-70B — Alternatif Ultra Hızlı AI Kurgu Beyni',
                          sysConfig?.groq_masked || 'Tanımlı Değil',
                          groqKey,
                          setGroqKey,
                        ],
                        [
                          'ELEVENLABS_API_KEY',
                          'ElevenLabs — Gerçekçi Türkçe/Global Seslendirme Motoru',
                          sysConfig?.elevenlabs_masked || 'Tanımlı Değil',
                          elevenKey,
                          setElevenKey,
                        ],
                      ].map(([envKey, desc, masked, val, setter]) => (
                        <div key={String(envKey)} className="p-3.5 rounded-xl border border-zinc-200 dark:border-zinc-800 space-y-2 bg-zinc-50/40 dark:bg-zinc-950/40">
                          <div className="flex items-center justify-between">
                            <div>
                              <span className="text-xs font-mono font-bold text-zinc-900 dark:text-zinc-100">{String(envKey)}</span>
                              <p className="text-[11px] text-zinc-500">{String(desc)}</p>
                            </div>
                            <span className="px-2 py-0.5 rounded bg-zinc-200/70 dark:bg-zinc-800 text-[10px] font-mono text-zinc-600 dark:text-zinc-300">
                              {String(masked || 'Tanımlı Değil')}
                            </span>
                          </div>
                          <input
                            type="password"
                            value={String(val)}
                            onChange={(e) => (setter as (v: string) => void)(e.target.value)}
                            placeholder={`${String(envKey)} değerini girin...`}
                            className="w-full rounded-lg border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-900 px-3 py-2 text-xs font-mono text-zinc-900 dark:text-zinc-100 outline-none focus:border-cyan-500"
                          />
                        </div>
                      ))}
                    </div>
                    <div className="flex items-center justify-between pt-2">
                      <span className="text-xs font-mono text-emerald-600 dark:text-emerald-400">{configSavedMsg}</span>
                      <button
                        type="button"
                        disabled={isSavingConfig}
                        onClick={() => void handleSaveSystemConfig()}
                        className="px-4 py-2 rounded-lg text-xs font-semibold bg-cyan-600 hover:bg-cyan-500 text-white cursor-pointer disabled:opacity-50"
                      >
                        {isSavingConfig ? 'Kaydediliyor...' : 'Ayarları Kaydet ve Motorları Güncelle'}
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>
          <div className="z-50 flex shrink-0">
            <HustlerAiWidget isOpen={isAiOpen} onClose={() => setIsAiOpen(false)} />
          </div>
        </div>

        <StatusBar />
      </main>
      <ColdStartSplash />
      <ErrorModal />
      <ToastContainer />
    </div>
  )
}

export default App
