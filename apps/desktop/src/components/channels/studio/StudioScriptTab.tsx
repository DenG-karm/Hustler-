import { useState, type FC } from 'react'
import type { ElevenLabsVoiceSettings, TtsMode } from '../channelTypes'
import type { ChannelShortsTemplate } from '../ChannelsScreen'
import type { CompatibleViralIdea } from './studioShared'
import { BOX, BTN_PRI, BTN_SEC, CARD, INP, LBL, useTtsPreview } from './studioShared'
import { DEFAULT_VOICE_SETTINGS } from './studioVoices'

const EL_MODELS = ['eleven_multilingual_v2', 'eleven_flash_v2_5', 'eleven_turbo_v2_5'] as const
const EL_SLIDERS: readonly [keyof Pick<ElevenLabsVoiceSettings, 'stability' | 'similarity_boost' | 'style' | 'speed'>, string, number, number, number][] = [
  ['stability', 'Kararlılık', 0, 1, 0.05],
  ['similarity_boost', 'Benzerlik', 0, 1, 0.05],
  ['style', 'Stil', 0, 1, 0.05],
  ['speed', 'Hız', 0.7, 1.2, 0.05],
]

interface StudioScriptTabProps {
  template: ChannelShortsTemplate
  channelName?: string
  voices?: { voice_id: string; name: string }[]
  topic: string
  compatibleIdeas?: CompatibleViralIdea[]
  isScanningIdeas?: boolean
  isAnalyzing: boolean
  isSynthesizingVoice?: boolean
  slotCountChoice: number
  setSlotCountChoice: (n: number) => void
  onTopicChange: (v: string) => void
  onScanIdeas?: (q: string) => void
  onAnalyze: (cnt?: number) => void
  onSynthesizeVoice?: () => void
  onRefreshElevenLabsVoices?: () => Promise<void>
  onVoiceChange?: (voiceId: string) => void
  onVoiceSettingsChange?: (settings: ElevenLabsVoiceSettings) => void
  onNarrationScriptChange: (txt: string) => void
  onDistributeScript?: () => void
  ttsMode?: TtsMode
  ttsNotice?: string
}

const cleanIdeaHook = (raw: string): string => {
  const stripped = raw.replace(/\((?:Video\s+16:9|Shorts\s+9:16)\)/gi, '').trim()
  return /\s*•\s*\d+:\d+\s*$/.test(stripped) ? '' : stripped
}

export const StudioScriptTab: FC<StudioScriptTabProps> = ({
  template,
  channelName,
  voices,
  topic,
  compatibleIdeas,
  isScanningIdeas,
  isAnalyzing,
  isSynthesizingVoice,
  slotCountChoice,
  setSlotCountChoice,
  onTopicChange,
  onScanIdeas,
  onAnalyze,
  onSynthesizeVoice,
  onRefreshElevenLabsVoices,
  onVoiceChange,
  onVoiceSettingsChange,
  onNarrationScriptChange,
  onDistributeScript,
  ttsMode,
  ttsNotice,
}) => {
  const [ideasOpen, setIdeasOpen] = useState(false)
  const [elOpen, setElOpen] = useState(false)
  const [isRefreshingVoices, setIsRefreshingVoices] = useState(false)
  const activeVoiceId = template.voiceId || voices?.[0]?.voice_id || 'edge:tr-TR-EmelNeural'
  const activeVoice = voices?.find((v) => v.voice_id === template.voiceId) ?? voices?.[0]
  const elCfg = template.voiceSettings ?? DEFAULT_VOICE_SETTINGS
  const isElevenLabs = !activeVoiceId.startsWith('gemini:') && !activeVoiceId.startsWith('edge:')
  const isExtractedAudio = Boolean(template.audioPath && template.templateDna?.extracted_audio_path && template.audioPath === template.templateDna.extracted_audio_path)
  const { previewBusy, previewPlaying, previewWarn, togglePreview } = useTtsPreview(activeVoiceId, template.voiceSettings)
  const hasIdeas = Boolean(compatibleIdeas && compatibleIdeas.length > 0)
  const badgeText = isExtractedAudio
    ? 'Kaynak Ses Söküldü'
    : ttsMode === 'fallback'
      ? 'Geçici Sessiz Ses'
      : ttsMode === 'elevenlabs'
        ? 'ElevenLabs Hazır'
        : ttsMode === 'gemini_tts'
          ? 'Stüdyo TTS Hazır'
          : ttsMode === 'edge_tts'
            ? 'Neural TTS Hazır'
            : 'Ses Hazır'
  const patchEl = (patch: Partial<ElevenLabsVoiceSettings>) => onVoiceSettingsChange?.({ ...elCfg, ...patch })

  return (
    <div className="space-y-2.5 flex-1 flex flex-col min-h-0">
      <div className={`${CARD} st-sec`}>
        <div className="st-row gap-1">
          <span className={`${LBL} whitespace-nowrap`}>Konu &amp; Kurgu</span>
          <div className="flex items-center gap-0.5 font-mono text-[9px] shrink-0">
            {([[0, 'Şablon'], [8, '8S'], [10, '10S'], [12, '12S']] as const).map(([cnt, lbl]) => (
              <button
                key={cnt}
                type="button"
                onClick={() => setSlotCountChoice(cnt)}
                className={`px-1.5 py-0.5 rounded cursor-pointer ${slotCountChoice === cnt ? 'bg-[#0A192F] text-white font-bold' : 'text-[#64748B] hover:text-[#0A192F]'}`}
              >
                {lbl}
              </button>
            ))}
          </div>
        </div>
        <input
          type="text"
          value={topic}
          onChange={(e) => onTopicChange(e.target.value)}
          placeholder="Konu veya fikre tıklayın..."
          className={INP}
        />
        <div className="space-y-1.5">
          <button
            type="button"
            disabled={isAnalyzing}
            onClick={() => onAnalyze(slotCountChoice > 0 ? slotCountChoice : undefined)}
            className={`w-full ${BTN_PRI} py-1.5 text-xs font-bold whitespace-nowrap`}
          >
            {isAnalyzing ? 'Kurgu Çıkarılıyor...' : 'AI Kurgu Üret'}
          </button>
          {(onScanIdeas || hasIdeas) && (
            <div className="st-row-sm">
              {onScanIdeas && (
                <button
                  type="button"
                  disabled={isScanningIdeas}
                  onClick={() => { setIdeasOpen(true); onScanIdeas(topic || channelName || '') }}
                  className={`flex-1 ${BTN_SEC} st-btn-sm`}
                >
                  {isScanningIdeas ? 'Taranıyor...' : 'Viral Tara'}
                </button>
              )}
              {hasIdeas && (
                <button
                  type="button"
                  onClick={() => setIdeasOpen((o) => !o)}
                  className={`${BTN_SEC} st-btn-sm`}
                  title="Fikir Listesi"
                >
                  {ideasOpen ? '▴ Gizle' : `▾ ${compatibleIdeas?.length} Fikir`}
                </button>
              )}
            </div>
          )}
        </div>
        {ideasOpen && compatibleIdeas && compatibleIdeas.length > 0 && (
          <div className="max-h-24 overflow-y-auto space-y-1 pt-0.5">
            {compatibleIdeas.map((idea) => {
              const hookText = cleanIdeaHook(idea.hook)
              const topicVal =
                hookText && hookText.toLowerCase() !== idea.title.trim().toLowerCase()
                  ? `${idea.title.trim()} — ${hookText}`
                  : idea.title.trim()
              return (
                <div
                  key={idea.id}
                  onClick={() => onTopicChange(topicVal)}
                  className={`${BOX} !p-1.5 cursor-pointer hover:border-[#0A192F] space-y-0.5`}
                >
                  <div className="st-row text-[10px] font-medium text-[#07090E]">
                    <span className="truncate pr-1">{idea.title}</span>
                    <span className="text-[9px] font-mono text-amber-700 font-bold whitespace-nowrap">{idea.viralScore}</span>
                  </div>
                  {hookText && <div className="text-[9px] text-[#64748B] truncate">{hookText}</div>}
                </div>
              )
            })}
          </div>
        )}
      </div>

      <div className={`${CARD} space-y-2 flex-1 flex flex-col min-h-[210px]`}>
        <div className="st-row gap-1.5">
          <span className={LBL}>Seslendirme Metni</span>
          {template.audioPath && (
            <span className={`st-pill-xs ${ttsMode === 'fallback' ? 'st-warn' : 'st-ok'}`}>
              {badgeText}
            </span>
          )}
        </div>
        {((ttsNotice && (ttsMode === 'fallback' || ttsNotice.includes('ElevenLabs'))) || previewWarn) && (
          <p className="st-warn">
            {previewWarn || ttsNotice}
          </p>
        )}
        <textarea
          rows={5}
          value={template.narrationScript || ''}
          onChange={(e) => onNarrationScriptChange(e.target.value)}
          placeholder="Senaryo metni..."
          className={`${INP} flex-1 min-h-24 p-2.5`}
        />
        <div className="space-y-1.5 pt-0.5">
          <div className="flex items-center gap-1">
            {voices && voices.length > 0 && onVoiceChange ? (
              <select
                aria-label="Aktif Ses"
                value={activeVoiceId}
                onChange={(e) => onVoiceChange(e.target.value)}
                className={`${INP} flex-1 min-w-0 !py-1 !px-2 text-[10px] truncate cursor-pointer`}
              >
                {voices.map((v) => (
                  <option key={v.voice_id} value={v.voice_id}>{v.name.split('—')[0].trim()}</option>
                ))}
              </select>
            ) : activeVoice ? (
              <span className="st-box !py-1 !px-2 text-[10px] font-mono flex-1 truncate">{activeVoice.name.split('—')[0].trim()}</span>
            ) : null}
            {onRefreshElevenLabsVoices && (
              <button
                type="button"
                data-testid="refresh-elevenlabs-voices-btn"
                disabled={isRefreshingVoices}
                onClick={() => {
                  setIsRefreshingVoices(true)
                  void onRefreshElevenLabsVoices().finally(() => setIsRefreshingVoices(false))
                }}
                aria-label="ElevenLabs Seslerini Yenile"
                title="ElevenLabs Seslerini Yenile"
                className={`${BTN_SEC} st-btn-sm`}
              >
                {isRefreshingVoices ? '...' : '↻'}
              </button>
            )}
            <button
              type="button"
              disabled={previewBusy}
              onClick={() => void togglePreview()}
              aria-label="Sesi Önizle"
              title={previewPlaying ? 'Durdur' : 'Sesi Önizle'}
              className={`${BTN_SEC} st-btn-sm`}
            >
              {previewBusy ? '...' : previewPlaying ? '■' : '▶'}
            </button>
          </div>
          {isElevenLabs && onVoiceSettingsChange && (
            <div data-testid="elevenlabs-settings-panel" className="st-el-box">
              <div className="st-row">
                <button type="button" onClick={() => setElOpen((o) => !o)} className="font-semibold text-[#0A192F] cursor-pointer">
                  ElevenLabs Ayarları {elOpen ? '▴' : '▾'}
                </button>
                <span className="text-[9px] font-mono text-[#64748B]">{elCfg.model_id.replace('eleven_', '')}</span>
              </div>
              {elOpen && (
                <div className="space-y-1.5 pt-0.5">
                  <select aria-label="ElevenLabs Model" value={elCfg.model_id} onChange={(e) => patchEl({ model_id: e.target.value })} className={`${INP} !py-0.5 !px-1.5 text-[10px]`}>
                    {EL_MODELS.map((m) => <option key={m} value={m}>{m}</option>)}
                  </select>
                  <div className="st-el-grid">
                    {EL_SLIDERS.map(([key, lbl, min, max, step]) => (
                      <label key={key} className="space-y-0.5">
                        <div className="st-el-row"><span>{lbl}</span><span>{Number(elCfg[key]).toFixed(2)}</span></div>
                        <input aria-label={lbl} type="range" min={min} max={max} step={step} value={Number(elCfg[key])} onChange={(e) => patchEl({ [key]: Number(e.target.value) })} className="st-rng" />
                      </label>
                    ))}
                  </div>
                  <label className="st-pop-chk"><input type="checkbox" checked={elCfg.use_speaker_boost} onChange={(e) => patchEl({ use_speaker_boost: e.target.checked })} />Speaker Boost</label>
                </div>
              )}
            </div>
          )}
          {(onSynthesizeVoice || onDistributeScript) && (
            <div className="flex items-center gap-1">
              {onSynthesizeVoice && (
                <button
                  type="button"
                  disabled={isSynthesizingVoice}
                  onClick={onSynthesizeVoice}
                  className={`flex-1 ${BTN_PRI} st-btn-sm font-bold`}
                >
                  {isSynthesizingVoice ? '...' : 'Seslendir (TTS)'}
                </button>
              )}
              {onDistributeScript && (
                <button
                  type="button"
                  title="Metni Sahnelere Dağıt"
                  onClick={onDistributeScript}
                  className={`${BTN_SEC} st-btn-sm`}
                >
                  Dağıt
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
