import type { FC } from 'react'
import { toSafeAssetUrl } from '../../../lib/securityGuard'
import { AppIcon } from '../../ui/AppIcon'
import type { ChannelShortsTemplate, SubtitleStyleConfig, TemplateMode, TemplateSlotItem } from '../ChannelsScreen'
import { ACT_CYAN, BOX, BTN_SEC, CARD, INP, LBL, MiniGrid, TXT_MAIN, dl, fmtSrt, type StudioSharedCue } from './studioShared'

interface StudioStatsTabProps {
  template: ChannelShortsTemplate
  channelName?: string
  availableTemplates?: ChannelShortsTemplate[]
  duration: number
  slots: TemplateSlotItem[]
  cues: StudioSharedCue[]
  subStyle: SubtitleStyleConfig
  mode: TemplateMode
  wordCount: number
  speechRate: number
  isSpeechFast: boolean
  speechRateLabel: string
  mediaReadyPercent: number
  filledSlotsCount: number
  isAudioReady: boolean
  onUpdate: (patch: Partial<ChannelShortsTemplate>) => void
  onBindTemplate?: (tplId: string) => void
}

export const StudioStatsTab: FC<StudioStatsTabProps> = ({
  template,
  channelName,
  availableTemplates,
  duration,
  slots,
  cues,
  subStyle,
  mode,
  wordCount,
  speechRate,
  isSpeechFast,
  speechRateLabel,
  mediaReadyPercent,
  filledSlotsCount,
  isAudioReady,
  onUpdate,
  onBindTemplate,
}) => {
  const downloadSrt = () => {
    dl(cues.map((c, i) => `${i + 1}\n${fmtSrt(c.start_sec)} --> ${fmtSrt(c.end_sec)}\n${c.text}\n`).join('\n'), `${template.title || 'shorts'}.srt`)
  }

  const downloadPackage = () => {
    const lines = [
      `PROJE: ${template.title} | ${duration}s`,
      `KİTLE: ${template.targetAudience || 'Shorts'}`,
      `ALTYAZI STİLİ: ${subStyle.font.toUpperCase()} (${subStyle.size}, ${subStyle.color}, Konum: %${subStyle.yPct})`,
      '\n[SESLENDİRME]\n' + (template.narrationScript || '-'),
      '\n[SAHNELER, GEÇİŞLER VE PROMPTLAR]',
      ...slots.map((s, i) => `#${i + 1} ${s.label} (${s.start_sec}-${s.end_sec}s) [Geçiş: ${s.transition || 'crossfade'} | Efekt: ${s.motionEffect || 'zoom_in'}] Altyazı: ${s.subtitle ?? cues[i]?.text ?? '-'} | Prompt: ${s.prompt || '-'}`),
    ].join('\n')
    dl(lines, `${template.title || 'shorts'}_paket.txt`)
  }

  return (
    <div className="space-y-3 text-xs">
      <div className={`${CARD} space-y-2`}>
        <div className="flex items-center justify-between">
          <span className={LBL}>Şablon &amp; Kitle</span>
          <span className="text-[10px] font-mono text-[#0A192F] font-bold">{mode === 'blueprint' ? 'Blueprint' : 'B-Roll'}</span>
        </div>
        <div className="grid grid-cols-2 gap-1.5">
          {([
            ['blueprint', 'Blueprint (Referans Ritim)'],
            ['broll', 'B-Roll (Arka Plan)'],
          ] as const).map(([m, lbl]) => (
            <button
              key={m}
              type="button"
              disabled={m === 'blueprint' && !template.filePath}
              title={m === 'blueprint' && !template.filePath ? 'Referans video yok' : undefined}
              onClick={() => onUpdate({ mode: m })}
              className={`py-1.5 px-2 rounded-xl border text-xs cursor-pointer truncate disabled:opacity-40 disabled:cursor-not-allowed ${mode === m ? ACT_CYAN : 'border-[#E2E8F0] text-slate-600'}`}
            >
              {lbl}
            </button>
          ))}
        </div>
        {onBindTemplate && (
          <select
            value={template.id.startsWith('free_') || !template.filePath ? '' : template.id}
            onChange={(e) => onBindTemplate(e.target.value)}
            className={INP}
          >
            <option value="">Serbest Kurgu (Şablonsuz — Harici Edit)</option>
            {(availableTemplates || []).map((t) => (
              <option key={t.id} value={t.id}>{t.title} ({t.durationSec || 15}s)</option>
            ))}
          </select>
        )}
        <MiniGrid cols={3} data={[['SÜRE', `${duration}s`], ['SAHNE', `${slots.length}`], ['TEMPO', `~${(duration / Math.max(1, slots.length)).toFixed(1)}s`]]} />
        <div className="space-y-1 text-[11px]">
          <div className={BOX}>
            <span className="text-slate-500 block text-[8px] font-mono uppercase">Hedef Kitle</span>
            <span className="font-medium text-[#07090E]">{template.targetAudience || (channelName ? `${channelName} Takipçileri` : 'Shorts')}</span>
          </div>
          <div className={BOX}>
            <span className="text-slate-500 block text-[8px] font-mono uppercase">Viral Model</span>
            <span className="font-mono text-[10px] text-[#334155]">{template.viralFormula || 'Kanca → Problem → Çözüm'}</span>
          </div>
        </div>
      </div>

      <div className={`${CARD} space-y-2`}>
        <div className="flex items-center justify-between">
          <div>
            <span className={LBL}>Ritim Analizi</span>
            <h4 className={`text-xs font-bold ${TXT_MAIN}`}>Ses Temposu</h4>
          </div>
          <span className={`px-2 py-0.5 rounded text-[10px] font-mono font-bold border ${wordCount === 0 ? 'bg-[#F7F9FC] text-slate-500 border-[#CBD5E1]' : isSpeechFast ? 'bg-amber-500/10 text-amber-700 border-amber-500/20' : 'bg-emerald-500/10 text-emerald-700 border-emerald-500/20'}`}>{speechRateLabel}</span>
        </div>
        <MiniGrid cols={2} data={[['KELİME', String(wordCount)], ['HIZ', `${speechRate} kel/sn`]]} />
        <div className="pt-1 border-t border-[#E2E8F0] space-y-1.5">
          <div className="flex items-center justify-between">
            <span className={LBL}>Medya Durumu</span>
            <span className="text-[10px] font-mono font-bold text-[#0A192F]">%{mediaReadyPercent}</span>
          </div>
          <div className="w-full h-1.5 rounded-full bg-[#E2E8F0] overflow-hidden">
            <div className="h-full bg-[#0A192F] rounded-full" style={{ width: `${mediaReadyPercent}%` }} />
          </div>
          <MiniGrid cols={2} data={[['DOLU SAHNE', `${filledSlotsCount}/${slots.length}`], ['SES', isAudioReady ? 'Hazır' : 'Yok']]} />
        </div>
      </div>

      <div className={`${CARD} space-y-2`}>
        <div className="flex items-center justify-between">
          <span className={LBL}>Harici Edit Paketi</span>
          <span className="text-[10px] font-mono text-slate-500">CapCut / Premiere</span>
        </div>
        <div className="grid grid-cols-1 gap-1.5">
          <button type="button" onClick={downloadSrt} className={`${BTN_SEC} justify-center py-2 text-xs font-semibold`}>
            <AppIcon name="copy" className="w-3.5 h-3.5 text-[#0A192F]" />
            <span>.SRT Altyazı İndir</span>
          </button>
          <button type="button" onClick={downloadPackage} className={`${BTN_SEC} justify-center py-2 text-xs font-semibold`}>
            <AppIcon name="chart" className="w-3.5 h-3.5 text-[#0A192F]" />
            <span>Kurgu, Geçiş &amp; Prompt Paketi (.TXT) İndir</span>
          </button>
          {template.audioPath && (
            <a href={toSafeAssetUrl(template.audioPath)} download={`${template.title || 'shorts'}_ses.wav`} className={`${BTN_SEC} w-full justify-center py-2 text-xs font-semibold text-emerald-700`}>
              <AppIcon name="play" className="w-3.5 h-3.5" />
              <span>.WAV Ses İndir</span>
            </a>
          )}
        </div>
      </div>
    </div>
  )
}
