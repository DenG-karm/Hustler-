import type { FC } from 'react'
import { toSafeAssetUrl } from '../../../lib/securityGuard'
import { AppIcon } from '../../ui/AppIcon'
import { exportTemplateJson, type ChannelShortsTemplate, type SlotSfx, type SlotTransition, type SubtitleStyleConfig, type TemplateMode, type TemplateSlotItem } from '../channelTypes'
import { StudioTemplateDnaCard } from './StudioTemplateDnaCard'
import { BOX, BTN_SEC, CARD, LBL, MiniGrid, TXT_MAIN, dl, fmtSrt, type StudioSharedCue } from './studioShared'

interface StudioStatsTabProps {
  template: ChannelShortsTemplate
  channelName?: string
  duration: number
  slots: TemplateSlotItem[]
  cues: StudioSharedCue[]
  subStyle: SubtitleStyleConfig
  mode?: TemplateMode
  wordCount: number
  speechRate: number
  isSpeechFast: boolean
  speechRateLabel: string
  mediaReadyPercent: number
  filledSlotsCount: number
  isAudioReady: boolean
  onUpdate: (patch: Partial<ChannelShortsTemplate>) => void
}

export const StudioStatsTab: FC<StudioStatsTabProps> = ({
  template,
  channelName,
  duration,
  slots,
  cues,
  subStyle,
  wordCount,
  speechRate,
  isSpeechFast,
  speechRateLabel,
  mediaReadyPercent,
  filledSlotsCount,
  isAudioReady,
  onUpdate,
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

  const withDnaRhythm = (trSeq: string[], sfxSeq: string[]): TemplateSlotItem[] =>
    slots.map((s, i) => ({
      ...s,
      transition: (trSeq.length ? (trSeq[i % trSeq.length] as SlotTransition) : s.transition),
      sfx: (sfxSeq.length ? (sfxSeq[i % sfxSeq.length] as SlotSfx) : s.sfx),
    }))

  return (
    <div className="st-col">
      <StudioTemplateDnaCard
        channelId={template.channelId}
        dna={template.templateDna}
        slots={slots}
        currentSubStyle={subStyle}
        onApplyDnaStyle={(nextStyle) => onUpdate({ subtitleStyle: nextStyle })}
        onApplyDnaRhythm={(trSeq, sfxSeq) => onUpdate({ slots: withDnaRhythm(trSeq, sfxSeq) })}
        onApplyAllDna={(nextStyle, trSeq, sfxSeq) => onUpdate({ subtitleStyle: nextStyle, slots: withDnaRhythm(trSeq, sfxSeq) })}
      />
      <div className={`${CARD} st-sec`}>
        <div className="st-row">
          <span className={LBL}>Format &amp; Kitle</span>
          <span className="st-val-xs">B-Roll Reçete</span>
        </div>
        <MiniGrid cols={3} data={[['SÜRE', `${duration}s`], ['SAHNE', `${slots.length}`], ['TEMPO', `~${(duration / Math.max(1, slots.length)).toFixed(1)}s`]]} />
        <div className="space-y-1 text-[11px]">
          <div className={BOX}>
            <span className="st-tag-up">Hedef Kitle</span>
            <span className="font-medium text-[#07090E]">{template.targetAudience || (channelName ? `${channelName} Takipçileri` : 'Shorts')}</span>
          </div>
          <div className={BOX}>
            <span className="st-tag-up">Viral Model</span>
            <span className="st-muted-xs text-[#334155]">{template.viralFormula || 'Kanca → Problem → Çözüm'}</span>
          </div>
        </div>
      </div>

      <div className={`${CARD} st-sec`}>
        <div className="st-row">
          <div>
            <span className={LBL}>Ritim Analizi</span>
            <h4 className={`text-xs font-bold ${TXT_MAIN}`}>Ses Temposu</h4>
          </div>
          <span className={`st-pill-cnt ${wordCount === 0 ? 'bg-[#F7F9FC] text-[#64748B] border-[#E2E8F0]' : isSpeechFast ? 'st-warn' : 'st-ok'}`}>{speechRateLabel}</span>
        </div>
        <MiniGrid cols={2} data={[['KELİME', String(wordCount)], ['HIZ', `${speechRate} kel/sn`]]} />
        <div className="pt-1 border-t border-[#E2E8F0] space-y-1.5">
          <div className="st-row">
            <span className={LBL}>Medya Durumu</span>
            <span className="st-val-xs">%{mediaReadyPercent}</span>
          </div>
          <div className="st-bar-track">
            <div className="st-bar-fill" style={{ width: `${mediaReadyPercent}%` }} />
          </div>
          <MiniGrid cols={2} data={[['DOLU SAHNE', `${filledSlotsCount}/${slots.length}`], ['SES', isAudioReady ? 'Hazır' : 'Yok']]} />
        </div>
      </div>

      <div className={`${CARD} st-sec`}>
        <div className="st-row">
          <span className={LBL}>Harici Edit Paketi</span>
          <span className="st-muted-xs">CapCut / Premiere</span>
        </div>
        <div className="grid grid-cols-1 gap-1.5">
          <button type="button" onClick={downloadSrt} className={`${BTN_SEC} st-pkg-btn`}>
            <AppIcon name="copy" className="w-3.5 h-3.5 text-[#0A192F]" />
            <span>.SRT Altyazı İndir</span>
          </button>
          <button type="button" onClick={downloadPackage} className={`${BTN_SEC} st-pkg-btn`}>
            <AppIcon name="chart" className="w-3.5 h-3.5 text-[#0A192F]" />
            <span>Kurgu, Geçiş &amp; Prompt Paketi (.TXT) İndir</span>
          </button>
          <button type="button" onClick={() => exportTemplateJson(template)} className={`${BTN_SEC} st-pkg-btn`}>
            <AppIcon name="copy" className="w-3.5 h-3.5 text-[#0A192F]" />
            <span>.JSON Şablon İndir</span>
          </button>
          {template.audioPath && (
            <a href={toSafeAssetUrl(template.audioPath)} download={`${template.title || 'shorts'}_ses.wav`} className={`${BTN_SEC} st-pkg-btn w-full text-emerald-700`}>
              <AppIcon name="play" className="w-3.5 h-3.5" />
              <span>.WAV Ses İndir</span>
            </a>
          )}
        </div>
      </div>
    </div>
  )
}
