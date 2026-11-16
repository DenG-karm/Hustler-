import type { FC } from 'react'
import type { ChannelShortsTemplate, TemplateSlotItem } from '../ChannelsScreen'
import type { CompatibleViralIdea } from './studioShared'
import { BORDER, BOX, BTN_PRI, CARD, INP, LBL } from './studioShared'

interface StudioScriptTabProps {
  template: ChannelShortsTemplate
  channelName?: string
  topic: string
  compatibleIdeas?: CompatibleViralIdea[]
  isScanningIdeas?: boolean
  isAnalyzing: boolean
  isSynthesizingVoice?: boolean
  duration: number
  slots: TemplateSlotItem[]
  hasOrigAudio: boolean
  slotCountChoice: number
  setSlotCountChoice: (n: number) => void
  onTopicChange: (v: string) => void
  onScanIdeas?: (q: string) => void
  onAnalyze: (cnt?: number) => void
  onSynthesizeVoice?: () => void
  onNarrationScriptChange: (txt: string) => void
}

export const StudioScriptTab: FC<StudioScriptTabProps> = ({
  template,
  channelName,
  topic,
  compatibleIdeas,
  isScanningIdeas,
  isAnalyzing,
  isSynthesizingVoice,
  duration,
  slots,
  hasOrigAudio,
  slotCountChoice,
  setSlotCountChoice,
  onTopicChange,
  onScanIdeas,
  onAnalyze,
  onSynthesizeVoice,
  onNarrationScriptChange,
}) => (
  <div className="space-y-3">
    <div className={`p-2.5 rounded-xl ${BORDER} bg-white flex items-center justify-between text-[11px] font-mono`}>
      <div className="flex items-center gap-2">
        <span className="font-bold text-[#0A192F]">{duration}s</span>
        <span className="text-slate-400">•</span>
        <span>{slots.length} Kesim</span>
        <span className="text-slate-400">•</span>
        <span>{slots.length} Geçiş</span>
      </div>
      <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${hasOrigAudio ? 'bg-emerald-500/15 text-emerald-700' : 'bg-[#EEF2F6] text-slate-600'}`}>
        {hasOrigAudio ? 'Orijinal Ses Aktif' : 'Sessiz Şablon'}
      </span>
    </div>

    <div className={`${CARD} space-y-2.5`}>
      <div className="flex items-center justify-between">
        <span className={LBL}>Viral Konu & Fikir</span>
        <div className="flex items-center gap-1 font-mono text-[10px]">
          {([
            [0, 'Şablon Ritmi'],
            [8, '8S'],
            [10, '10S'],
            [12, '12S'],
          ] as const).map(([cnt, lbl]) => (
            <button
              key={cnt}
              type="button"
              onClick={() => setSlotCountChoice(cnt)}
              className={`px-2 py-0.5 rounded cursor-pointer ${
                slotCountChoice === cnt ? 'bg-[#0A192F] text-white font-bold' : 'text-slate-500 hover:text-[#07090E]'
              }`}
            >
              {lbl}
            </button>
          ))}
        </div>
      </div>

      <div className="space-y-1">
        <div className="flex items-center justify-between">
          <span className="text-[10px] font-mono text-slate-500">Şablona Uygun Fikirler</span>
          {onScanIdeas && (
            <button
              type="button"
              disabled={isScanningIdeas}
              onClick={() => onScanIdeas(topic || channelName || '')}
              className="text-[10px] font-mono font-semibold text-[#0A192F] hover:underline cursor-pointer disabled:opacity-50"
            >
              {isScanningIdeas ? '...' : 'Viral Tara'}
            </button>
          )}
        </div>
        {compatibleIdeas && compatibleIdeas.length > 0 && (
          <div className="max-h-32 overflow-y-auto space-y-1 pr-1">
            {compatibleIdeas.map((idea) => (
              <div
                key={idea.id}
                onClick={() => onTopicChange(`${idea.title} — ${idea.hook}`)}
                className={`${BOX} !p-1.5 cursor-pointer hover:border-[#0A192F] space-y-0.5`}
              >
                <div className="flex items-center justify-between text-[11px] font-medium text-[#07090E]">
                  <span className="truncate pr-1">{idea.title}</span>
                  <span className="text-[9px] font-mono text-amber-600 font-bold whitespace-nowrap">SKOR: {idea.viralScore}</span>
                </div>
                <div className="text-[10px] text-slate-500 truncate">{idea.hook}</div>
              </div>
            ))}
          </div>
        )}
      </div>

      <input
        type="text"
        value={topic}
        onChange={(e) => onTopicChange(e.target.value)}
        placeholder="Konu veya fikre tıklayın..."
        className={`${INP} py-2 px-3 text-xs`}
      />
      <button
        type="button"
        disabled={isAnalyzing}
        onClick={() => onAnalyze(slotCountChoice > 0 ? slotCountChoice : undefined)}
        className={`w-full ${BTN_PRI} py-2.5 text-xs font-semibold`}
      >
        {isAnalyzing ? 'Kurgu Çıkarılıyor...' : 'AI Kurgu, Prompt & Altyazı Oluştur'}
      </button>
    </div>

    <div className={`${CARD} space-y-2.5`}>
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className={LBL}>Seslendirme Metni</span>
          {template.audioPath && <span className="px-1.5 py-0.5 rounded bg-emerald-500/10 text-emerald-700 text-[10px] font-mono font-bold border border-emerald-500/20">Ses Hazır</span>}
        </div>
        {onSynthesizeVoice && (
          <button
            type="button"
            disabled={isSynthesizingVoice}
            onClick={onSynthesizeVoice}
            className="px-2.5 py-1 rounded-xl text-xs font-semibold bg-[#0A192F] hover:bg-[#0F2544] text-white cursor-pointer inline-flex items-center gap-1 disabled:opacity-50"
          >
            {isSynthesizingVoice ? '...' : 'Seslendir (TTS)'}
          </button>
        )}
      </div>
      <textarea
        rows={5}
        value={template.narrationScript || ''}
        onChange={(e) => onNarrationScriptChange(e.target.value)}
        placeholder="Senaryo metni..."
        className={`${INP} resize-y text-xs leading-relaxed p-2.5`}
      />
    </div>
  </div>
)
