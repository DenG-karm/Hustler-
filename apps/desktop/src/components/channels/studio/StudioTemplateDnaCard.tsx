import { useState, type FC } from 'react'
import { saveChannelStyleDna } from '../../../lib/ipc'
import { toSubStylePayload } from '../channelTypes'
import type { SubtitleStyleConfig, TemplateDna, TemplateSlotItem } from '../channelTypes'
import { BTN_PRI, BTN_SEC, CARD, DEFAULT_SUB_STYLE, LBL, TR_SHORT } from './studioShared'

interface StudioTemplateDnaCardProps {
  channelId?: string
  dna?: TemplateDna
  slots?: TemplateSlotItem[]
  currentSubStyle?: SubtitleStyleConfig
  onApplyDnaStyle: (nextStyle: SubtitleStyleConfig) => void
  onApplyDnaRhythm?: (transitions: string[], sfxSeq: string[]) => void
  onApplyAllDna?: (nextStyle: SubtitleStyleConfig, transitions: string[], sfxSeq: string[]) => void
}

const BEAT_TR: Record<string, string> = {
  hook: 'Kanca', context: 'Bağlam', tension: 'Gerilim', proof: 'Kanıt', twist: 'Kırılma', payoff_loop: 'Döngü',
}

export function buildStyleFromTemplateDna(dna: TemplateDna, base?: SubtitleStyleConfig): SubtitleStyleConfig {
  const fallback = base ?? DEFAULT_SUB_STYLE
  const cap = dna.recipe?.caption_dna
  const rawWpc = dna.words_per_cue ?? cap?.words_per_cue
  const wordsPerCue: 0 | 1 | 2 | 3 = rawWpc === 0 || rawWpc === 1 || rawWpc === 2 || rawWpc === 3 ? rawWpc : (fallback.wordsPerCue ?? 1)
  return {
    font: dna.caption_font ?? (cap?.font as SubtitleStyleConfig['font']) ?? fallback.font,
    size: wordsPerCue === 1 ? 'xl' : (wordsPerCue >= 2 ? 'lg' : fallback.size),
    color: dna.caption_color ?? cap?.color ?? fallback.color,
    yPct: dna.detected_caption_y_pct ?? cap?.yPct ?? fallback.yPct,
    bgMode: dna.caption_box_mode ?? (cap?.bgMode === 'outline' ? 'outline' : cap?.bgMode === 'box' ? 'box' : fallback.bgMode),
    wordsPerCue,
    activeColor: dna.caption_active_color ?? cap?.active_color ?? dna.caption_color ?? cap?.color ?? fallback.activeColor,
    uppercase: dna.caption_uppercase ?? cap?.uppercase ?? fallback.uppercase,
    outlinePx: dna.caption_outline_px ?? cap?.outline_px ?? fallback.outlinePx,
    bgAlpha: dna.caption_bg_alpha ?? cap?.bg_alpha ?? fallback.bgAlpha,
    maskSourceCaption: dna.has_burned_captions ?? fallback.maskSourceCaption,
    maskYPct: dna.mask_y_pct ?? dna.detected_caption_y_pct ?? fallback.maskYPct,
    maskHeightPct: dna.mask_height_pct ?? fallback.maskHeightPct,
  }
}

export const StudioTemplateDnaCard: FC<StudioTemplateDnaCardProps> = ({
  channelId, dna, slots, currentSubStyle, onApplyDnaStyle, onApplyDnaRhythm, onApplyAllDna,
}) => {
  const [saving, setSaving] = useState(false)
  const [savedOk, setSavedOk] = useState(false)
  const recipe = dna?.recipe
  if (!dna || (dna.cuts_count == null && dna.avg_cut_sec == null && dna.wpm == null && !recipe)) return null

  const nextStyle = buildStyleFromTemplateDna(dna, currentSubStyle)
  const trSeq = dna.transition_sequence ?? recipe?.visual_language?.map((v) => v.transition || 'cut') ?? (slots?.map((s) => s.transition || 'cut') ?? [])
  const trCounts = Object.entries(dna.transition_counts ?? {})
  const resText = dna.width && dna.height ? `${dna.width}×${dna.height}${dna.fps ? ` / ${dna.fps} FPS` : ''}` : '1080×1920 / 30 FPS'
  const colorMain = dna.caption_color ?? recipe?.caption_dna?.color ?? '#FFE600'
  const colorKaraoke = dna.caption_active_color ?? recipe?.caption_dna?.active_color ?? colorMain
  const effAvgCut = dna.avg_cut_sec ?? recipe?.rhythm?.avg_cut_sec
  const effWpm = dna.wpm ?? recipe?.pace?.wpm ?? 0
  const effPacing = dna.pacing_label ?? recipe?.pace?.pacing_label ?? 'Shorts'

  const handleSaveChannelDna = async () => {
    if (!channelId || saving) return
    const sub = toSubStylePayload(nextStyle)
    if (!sub) return
    setSaving(true)
    setSavedOk(false)
    try {
      await saveChannelStyleDna(channelId, {
        subtitle_style: sub,
        dominant_transition: dna.dominant_transition || 'cut',
        transition_sequence: trSeq,
        avg_cut_sec: effAvgCut ?? 2.4,
        sfx_pattern: [],
        pacing_label: effPacing,
      })
      setSavedOk(true)
    } finally { setSaving(false) }
  }

  const actSec = `${BTN_SEC} py-1 px-2 text-[10px] justify-center`
  return (
    <div className={`${CARD} space-y-2`} data-testid="studio-template-dna-card">
      <div className="st-row gap-1.5">
        <span className={LBL}>Şablon DNA • {effPacing}</span>
        <span className="text-[9px] font-mono text-[#64748B]">{resText}</span>
      </div>

      <div className="st-box space-y-1">
        <div className="st-row text-[10px] font-mono text-[#0A192F]">
          <span>Kesim (Min/Ort/Maks): <b>{dna.min_cut_sec ?? '-'} / {effAvgCut ?? '-'} / {dna.max_cut_sec ?? '-'}s</b></span>
        </div>
        {trCounts.length > 0 && (
          <div className="flex flex-wrap gap-1">
            {trCounts.map(([k, n]) => <span key={k} className="st-dna-pill">{n} {TR_SHORT[k] || k.toUpperCase()}</span>)}
          </div>
        )}
      </div>

      {recipe && (
        <div data-testid="dna-recipe-summary" className="st-box space-y-1">
          <div className="text-[10px] font-mono text-[#0A192F]">
            Reçete: <b>{recipe.rhythm?.scene_count ?? recipe.beats?.length ?? '-'} sahne</b> • Kanca <b>{recipe.rhythm?.first_cut_sec ?? '-'}s</b> • {recipe.pace?.words_per_scene ?? '-'} kel/sahne
          </div>
          {recipe.beats && recipe.beats.length > 0 && (
            <div className="flex flex-wrap gap-1">
              {recipe.beats.map((b, idx) => <span key={`${b.role}_${idx}`} className="st-dna-pill">{BEAT_TR[b.role || ''] || b.role || 'Sahne'}</span>)}
            </div>
          )}
        </div>
      )}

      <div className="st-g4">
        {([
          ['WPM', String(effWpm)],
          ['CPS', String(dna.cps ?? 0)],
          ['KEL/KARE', String(dna.avg_words_per_cue ?? dna.words_per_cue ?? recipe?.caption_dna?.words_per_cue ?? '-')],
          ['KALMA', dna.avg_cue_duration_sec != null ? `${dna.avg_cue_duration_sec}s` : '-'],
        ] as const).map(([k, v]) => (
          <div key={k} className="st-box text-center font-mono">
            <span className="block text-[8px] text-[#64748B]">{k}</span>
            <span className="text-[11px] font-bold text-[#07090E]">{v}</span>
          </div>
        ))}
      </div>

      <div className="st-box grid grid-cols-2 gap-1 text-[10px] font-mono text-[#334155]">
        <span>Font: <b>{(nextStyle.font || 'impact').toUpperCase()}</b></span>
        <span>Y:%{nextStyle.yPct} • Kutu:%{nextStyle.bgAlpha ?? 80} / {nextStyle.outlinePx ?? 6}px</span>
        <span><span className="st-dna-sw" style={{ backgroundColor: colorMain }} />Ana: {colorMain}</span>
        <span><span className="st-dna-sw" style={{ backgroundColor: colorKaraoke }} />Karaoke: {colorKaraoke}</span>
      </div>

      {dna.has_burned_captions && (
        <div className="st-warn font-medium">
          Yanık Altyazı Maskesi: Y:%{dna.mask_y_pct ?? dna.detected_caption_y_pct ?? 80} (Kalınlık %{dna.mask_height_pct ?? 14}).
        </div>
      )}

      <div className="grid grid-cols-2 gap-1">
        <button type="button" onClick={() => onApplyAllDna ? onApplyAllDna(nextStyle, trSeq, []) : onApplyDnaStyle(nextStyle)} className={`${BTN_PRI} py-1 px-2 text-[10px]`}>Tüm DNA'yı Uygula</button>
        <button type="button" onClick={() => onApplyDnaStyle(nextStyle)} className={actSec}>Altyazı Stilini Uygula</button>
        <button type="button" onClick={() => onApplyDnaRhythm?.(trSeq, [])} className={actSec}>Geçiş Ritmini Uygula</button>
        <button type="button" data-testid="save-channel-dna-btn" disabled={!channelId || saving} onClick={() => void handleSaveChannelDna()} className={`${actSec} font-bold`}>
          {saving ? '...' : savedOk ? '✓ Stil Kaydedildi' : '★ Kanal Stilim Yap'}
        </button>
      </div>
    </div>
  )
}
