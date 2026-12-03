import { useState, useEffect } from 'react'
import { ErrorModal } from './components/ui/ErrorModal'
import { ToastContainer } from './components/ui/ToastContainer'
import { StatusBar } from './components/ui/StatusBar/StatusBar'
import { HustlerAiWidget } from './components/assistant/HustlerAiWidget'
import { ChannelsScreen } from './components/channels/ChannelsScreen'
import { AppIcon } from './components/ui/AppIcon'
import { getIpcClient } from './lib/ipc'
import { setRuntimeDataDir } from './lib/securityGuard'
import { useFlowStore } from './store/flowStore'
import { useSupervisorStore } from './store/supervisorStore'

interface SystemConfigStatus {
  gemini_configured: boolean
  gemini_masked: string
  groq_configured: boolean
  groq_masked: string
  elevenlabs_configured: boolean
  elevenlabs_masked: string
  pexels_configured?: boolean
  pexels_masked?: string
  ffmpeg_ready: boolean
  ffprobe_ready: boolean
  ytdlp_ready: boolean
  data_dir?: string
}

export function App() {
  const [isAiOpen, setIsAiOpen] = useState(false)
  const [sysConfig, setSysConfig] = useState<SystemConfigStatus | null>(null)
  const [geminiKey, setGeminiKey] = useState('')
  const [groqKey, setGroqKey] = useState('')
  const [elevenKey, setElevenKey] = useState('')
  const [pexelsKey, setPexelsKey] = useState('')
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
    const handleCloseAi = () => setIsAiOpen(false)
    window.addEventListener('hustler:toggle-ai', handleToggleAi)
    window.addEventListener('hustler:close-ai', handleCloseAi)
    return () => {
      window.removeEventListener('hustler:toggle-ai', handleToggleAi)
      window.removeEventListener('hustler:close-ai', handleCloseAi)
    }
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
    if (activeTab === 'pipeline') setActiveView('channels')
  }, [activeTab, setActiveView])

  const applyCfg = (body: unknown) => {
    if (!body) return
    const cfg = body as SystemConfigStatus
    if (cfg.data_dir) setRuntimeDataDir(cfg.data_dir)
    setSysConfig(cfg)
  }

  useEffect(() => {
    if (activeTab === 'settings') setConfigSavedMsg('')
    void getIpcClient().proxyRequest?.('GET', '/api/v1/channels/system-config')?.then((res) => applyCfg(res?.body))?.catch(() => {})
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
        pexels_api_key: pexelsKey.trim() || undefined,
      })
      applyCfg(res?.body)
      setGeminiKey('')
      setGroqKey('')
      setElevenKey('')
      setPexelsKey('')
      setConfigSavedMsg('Ayarlar kaydedildi ve motor örnekleri güncellendi.')
    } catch {
      setConfigSavedMsg('Ayarlar kaydedilirken bağlantı hatası oluştu.')
    } finally {
      setIsSavingConfig(false)
    }
  }

  return (
    <div className="app-root" data-testid="app-root">
      <main className="flex-1 flex flex-col h-full overflow-hidden">
        <header className="app-hdr">
          <div className="flex items-center gap-3 text-xs">
            <button type="button" onClick={goHome} className="app-crumb">
              <span className="text-[#64748B]">Workspace</span>
              <span className="text-[#CBD5E1]">/</span>
              <span className="font-semibold text-[#07090E]">Main</span>
            </button>
          </div>

          <div className="app-brand-w">
            <button type="button" onClick={goHome} className="app-brand">Hustler</button>
          </div>

          <div className="flex items-center gap-3 shrink-0">
            <div
              className={`app-conn ${connectionState === 'connected' ? 'app-c-ok' : connectionState === 'reconnecting' ? 'app-c-wr animate-pulse' : 'app-c-no'}`}
              data-testid="connection-status-indicator"
            >
              <span className={`app-dot ${connectionState === 'connected' ? 'bg-emerald-500' : connectionState === 'reconnecting' ? 'bg-warning' : 'bg-[#64748B]'}`} />
              <span>
                {connectionState === 'connected' ? 'Event Stream Bağlı' : connectionState === 'reconnecting' ? `Yeniden Bağlanılıyor (${reconnectAttempt})` : 'Bağlantı Bekleniyor'}
              </span>
            </div>

            <button
              type="button"
              onClick={goHome}
              className="app-nav-btn"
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
              className={`app-nav-btn ${isAiOpen ? 'app-nav-on' : ''}`}
              title="Hustler AI Asistanı"
              aria-label="Hustler AI Asistanı"
            >
              <AppIcon name="spark" className="w-3.5 h-3.5 text-[#0A192F]" />
              <span className="hidden md:inline text-[11px] font-semibold">AI</span>
            </button>

            <button
              type="button"
              onClick={() => setActiveView('settings')}
              className="ai-ibtn"
              title="Ayarlar"
              aria-label="Ayarlar"
            >
              <AppIcon name="settings" className="w-3.5 h-3.5" />
            </button>
          </div>
        </header>

        <div className="flex-1 flex overflow-hidden relative">
          <div className="flex-1 overflow-hidden flex flex-col">
            {activeTab !== 'settings' ? (
              <div className="flex-1 overflow-hidden"><ChannelsScreen /></div>
            ) : (
              <div className="flex-1 overflow-y-auto p-6">
                <div className="max-w-4xl mx-auto space-y-6">
                  <div className="app-sec flex items-center justify-between">
                    <div>
                      <h2 className="text-sm font-bold text-[#07090E]">Ayarlar ve Sistem Sağlık Merkezi</h2>
                      <p className="text-[11px] text-[#64748B] font-mono mt-1">ZERO-NETWORK • JobObject • SHA-256 Önbellek • AI & Medya Motorları</p>
                    </div>
                    <button type="button" onClick={goHome} className="st-btn-pri">
                      Kanallara Dön
                    </button>
                  </div>

                  <div className="app-sec space-y-4">
                    <h3 className="st-lbl">1. Sistem ve Motor Sağlık Durumu</h3>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      {[
                        [
                          'AI Senaryo & Kurgu Motoru',
                          Boolean(sysConfig?.gemini_configured || sysConfig?.groq_configured),
                          sysConfig?.gemini_configured || sysConfig?.groq_configured ? 'AKTİF' : 'MATEMATİKSEL FALLBACK',
                        ],
                        [
                          'Ses Sentezi Motoru (TTS)',
                          true,
                          sysConfig?.elevenlabs_configured ? 'ELEVENLABS + EDGE/GEMINI' : 'EDGE NEURAL + GEMINI TTS',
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
                        <div key={String(label)} className="app-row-box flex items-center justify-between">
                          <span className="text-xs font-semibold text-[#07090E]">{String(label)}</span>
                          <span className={`app-badge ${ok ? 'st-ok' : 'st-warn'}`}>
                            {String(badge)}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="app-sec space-y-4">
                    <h3 className="st-lbl">2. API Anahtarları Yapılandırması</h3>
                    <div className="space-y-3">
                      {[
                        [
                          'GEMINI_API_KEY',
                          'Google Gemini 2.5 Flash — AI Yönetmen, Senaryo & Web Araştırma Beyni',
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
                        [
                          'PEXELS_API_KEY',
                          'Pexels (Opsiyonel Ücretsiz Stok Video) — Boş Sahnelere 9:16 HD Dikey Video Ekler',
                          sysConfig?.pexels_masked || 'Tanımlı Değil',
                          pexelsKey,
                          setPexelsKey,
                        ],
                      ].map(([envKey, desc, masked, val, setter]) => (
                        <div key={String(envKey)} className="app-row-box space-y-2">
                          <div className="flex items-center justify-between">
                            <div>
                              <span className="text-xs font-mono font-bold text-[#07090E]">{String(envKey)}</span>
                              <p className="text-[11px] text-[#64748B]">{String(desc)}</p>
                            </div>
                            <span className="ch-kw">
                              {String(masked || 'Tanımlı Değil')}
                            </span>
                          </div>
                          <input
                            type="password"
                            value={String(val)}
                            onChange={(e) => (setter as (v: string) => void)(e.target.value)}
                            placeholder={`${String(envKey)} değerini girin...`}
                            className="app-key-inp"
                          />
                        </div>
                      ))}
                    </div>
                    <div className="flex items-center justify-between pt-2">
                      <span className="text-xs font-mono text-emerald-700">{configSavedMsg}</span>
                      <button
                        type="button"
                        disabled={isSavingConfig}
                        onClick={() => void handleSaveSystemConfig()}
                        className="st-btn-pri !py-2 !px-4"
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
      <ErrorModal />
      <ToastContainer />
    </div>
  )
}

export default App
