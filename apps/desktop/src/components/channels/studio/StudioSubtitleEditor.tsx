import type { FC } from 'react'
import type { SubtitleStyleConfig, TemplateSlotItem } from '../channelTypes'
import {
  ACT_CYAN, BTN_SEC, INP, LBL, SUB_BTN, SUB_COLORS, SUB_FONTS, SUB_FONT_CLS, SUB_SIZES, WORD_CUE_MODES,
  type StudioSharedCue,
} from './studioShared'

interface StudioSubtitleEditorProps {
  subStyle: SubtitleStyleConfig
  onUpdateSubStyle: (patch: Partial<SubtitleStyleConfig>) => void
  compact?: boolean
  slots?: TemplateSlotItem[]
  cues?: StudioSharedCue[]
  safeSelectedIdx?: number
  sourceFilePath?: string
  isDeconstructing?: boolean
  onDeconstructVideo?: () => void
  onSelectScene?: (idx: number) => void
  onCommitSubtitleEdit?: (idx: number, text: string) => void
}

const CLEANUP_MODES: readonly [NonNullable<SubtitleStyleConfig['maskMode']>, string][] = [
  ['none', 'Kapalı'],
  ['delogo', 'Akıllı Sil (Delogo)'],
  ['blur', 'Bulanıklaştır'],
  ['box', 'Koyu Şerit'],
]

export const StudioSubtitleEditor: FC<StudioSubtitleEditorProps> = ({
  subStyle,
  onUpdateSubStyle,
  compact = false,
  slots,
  cues,
  safeSelectedIdx = 0,
  sourceFilePath,
  isDeconstructing = false,
  onDeconstructVideo,
  onSelectScene,
  onCommitSubtitleEdit,
}) => {
  const cleanMode: NonNullable<SubtitleStyleConfig['maskMode']> = subStyle.maskSourceCaption
    ? (subStyle.maskMode && subStyle.maskMode !== 'none' ? subStyle.maskMode : 'delogo')
    : 'none'
  const maskX = subStyle.maskXPct ?? (cleanMode === 'box' ? 0 : 10)
  const maskW = subStyle.maskWPct ?? (cleanMode === 'box' ? 100 : 80)

  return (
    <div className="space-y-2.5" data-testid="studio-subtitle-editor">
      {!compact && sourceFilePath && onDeconstructVideo && (
        <div className="st-box st-row gap-2">
          <button
            type="button"
            data-testid="extract-subtitles-btn"
            disabled={isDeconstructing}
            onClick={onDeconstructVideo}
            className={`${BTN_SEC} px-2 py-1 text-[10px] font-semibold`}
          >
            {isDeconstructing ? 'Sökülüyor...' : 'Videodan Altyazı & Stili Sök'}
          </button>
          <span className="text-[9px] font-mono text-[#475569] truncate">
            {subStyle.font.toUpperCase()} • {subStyle.size.toUpperCase()} • {(subStyle.uppercase ?? true) ? 'BÜYÜK' : 'Normal'} • {subStyle.outlinePx ?? 6}px • %{subStyle.yPct}Y
          </span>
        </div>
      )}

      <div className="st-g3">
        {WORD_CUE_MODES.map(([val, lbl]) => (
          <button key={val} type="button" onClick={() => onUpdateSubStyle({ wordsPerCue: val })} className={SUB_BTN((subStyle.wordsPerCue ?? 1) === val)}>{lbl}</button>
        ))}
      </div>

      <div className="st-g2">
        {SUB_FONTS.map(([id, lbl]) => (
          <button key={id} type="button" onClick={() => onUpdateSubStyle({ font: id })} className={`st-opt px-1.5 py-1 st-row text-[10px] ${subStyle.font === id ? ACT_CYAN : ''}`}>
            <span className="truncate">{lbl}</span><span className={`${SUB_FONT_CLS[id]} text-[9px]`}>Aa</span>
          </button>
        ))}
      </div>

      <div className="st-g4">
        {SUB_SIZES.map(([id, lbl]) => (
          <button key={id} type="button" onClick={() => onUpdateSubStyle({ size: id })} className={SUB_BTN(subStyle.size === id)}>{lbl}</button>
        ))}
      </div>

      <div className="st-row gap-1 flex-wrap">
        <label className="st-pop-chk"><input type="checkbox" checked={subStyle.uppercase ?? true} onChange={(e) => onUpdateSubStyle({ uppercase: e.target.checked })} />Türkçe BÜYÜK HARF</label>
        {SUB_COLORS.map((c) => (
          <button key={c} type="button" onClick={() => onUpdateSubStyle({ color: c })} style={{ backgroundColor: c }} className={`st-pop-sw ${subStyle.color === c ? 'ring-2 ring-[#0A192F]' : 'opacity-80'}`} />
        ))}
        <label className="flex items-center gap-0.5 text-[9px]">Ana Metin<input type="color" aria-label="Ana Metin" value={subStyle.color} onChange={(e) => onUpdateSubStyle({ color: e.target.value })} className="st-pop-clr" /></label>
        <label className="flex items-center gap-0.5 text-[9px]">Aktif Kelime<input type="color" aria-label="Aktif Kelime" value={subStyle.activeColor || subStyle.color} onChange={(e) => onUpdateSubStyle({ activeColor: e.target.value })} className="st-pop-clr" /></label>
      </div>

      <div className="st-g2">
        {([['box', 'Yarı Saydam Kutu'], ['outline', 'Kalın Kontur / Şeffaf']] as const).map(([bm, bl]) => (
          <button key={bm} type="button" onClick={() => onUpdateSubStyle(bm === 'outline' && (subStyle.outlinePx ?? 6) === 0 ? { bgMode: 'outline', outlinePx: 6 } : { bgMode: bm })} className={SUB_BTN(subStyle.bgMode === bm)}>{bl}</button>
        ))}
      </div>

      <label className="st-pop-lbl space-y-0.5">
        <div className="st-row"><span>Dikey Konum</span><span className="font-mono font-bold">%{subStyle.yPct} Y</span></div>
        <input aria-label="Dikey Konum" type="range" min={15} max={88} step={1} value={subStyle.yPct} onChange={(e) => onUpdateSubStyle({ yPct: Number(e.target.value) })} className="st-rng" />
      </label>

      <div className="st-g2 gap-2 text-[10px]">
        <label>Kontur {subStyle.outlinePx ?? 6}px<input aria-label="Kontur (px)" type="range" min={0} max={14} value={subStyle.outlinePx ?? 6} onChange={(e) => onUpdateSubStyle({ outlinePx: Number(e.target.value) })} className="st-rng" /></label>
        <label>Opaklık %{subStyle.bgAlpha ?? 80}<input aria-label="Kutu Opaklık" type="range" min={0} max={100} step={5} value={subStyle.bgAlpha ?? 80} onChange={(e) => onUpdateSubStyle({ bgAlpha: Number(e.target.value) })} className="st-rng" /></label>
      </div>

      <div className="space-y-1.5 pt-1 border-t border-[#E2E8F0]">
        <label className="st-row gap-2 text-[10px]">
          <span className="font-semibold text-[#07090E]">Kaynak Yanık Altyazı Silici</span>
          <select
            aria-label="Kaynak Yanık Altyazı Silici"
            data-testid="caption-cleanup-mode"
            value={cleanMode}
            onChange={(e) => {
              const v = e.target.value as NonNullable<SubtitleStyleConfig['maskMode']>
              onUpdateSubStyle({ maskMode: v, maskSourceCaption: v !== 'none' })
            }}
            className={`${INP} !w-auto !py-0.5 !px-1.5 text-[10px]`}
          >
            {CLEANUP_MODES.map(([val, lbl]) => <option key={val} value={val}>{lbl}</option>)}
          </select>
        </label>
        {cleanMode !== 'none' && (
          <div className="space-y-1.5">
            <div className="st-g2 gap-2 text-[10px]">
              <label>Yatay X %{maskX}<input aria-label="Maske X%" type="range" min={0} max={45} value={maskX} onChange={(e) => onUpdateSubStyle({ maskXPct: Number(e.target.value) })} className="st-rng" /></label>
              <label>Genişlik %{maskW}<input aria-label="Maske Genişlik%" type="range" min={20} max={100} value={maskW} onChange={(e) => onUpdateSubStyle({ maskWPct: Number(e.target.value) })} className="st-rng" /></label>
              <label>Dikey Y %{subStyle.maskYPct ?? subStyle.yPct}<input aria-label="Maske Y%" type="range" min={10} max={95} value={subStyle.maskYPct ?? subStyle.yPct} onChange={(e) => onUpdateSubStyle({ maskYPct: Number(e.target.value) })} className="st-rng" /></label>
              <label>Yükseklik %{subStyle.maskHeightPct ?? 14}<input aria-label="Maske Yükseklik%" type="range" min={5} max={35} value={subStyle.maskHeightPct ?? 14} onChange={(e) => onUpdateSubStyle({ maskHeightPct: Number(e.target.value) })} className="st-rng" /></label>
            </div>
            <button type="button" data-testid="align-mask-to-caption-btn" onClick={() => onUpdateSubStyle({ maskYPct: subStyle.yPct })} className={`${BTN_SEC} st-btn-sm w-full`}>
              Maskeyi Altyazıya Hizala (%{subStyle.yPct}Y)
            </button>
          </div>
        )}
      </div>

      {!compact && slots && slots.length > 0 && (
        <div className="space-y-1 pt-1 border-t border-[#E2E8F0]">
          <span className={LBL}>Zamanlı Altyazı Satırları</span>
          <div className="space-y-1 max-h-52 overflow-y-auto pr-0.5">
            {slots.map((s, idx) => (
              <div key={s.slot_id} onClick={() => onSelectScene?.(idx)} className={`st-box flex items-center gap-1.5 cursor-pointer ${idx === safeSelectedIdx ? 'border-[#0A192F]' : ''}`}>
                <span className="text-[9px] font-mono text-[#64748B] shrink-0">#{idx + 1} {s.start_sec.toFixed(1)}-{s.end_sec.toFixed(1)}s</span>
                <input
                  type="text"
                  aria-label={`Sahne #${idx + 1} Altyazısı`}
                  value={s.subtitle ?? cues?.[idx]?.text ?? ''}
                  onChange={(e) => onCommitSubtitleEdit?.(idx, e.target.value)}
                  className={`${INP} !py-0.5 !px-1.5 text-[11px] flex-1`}
                />
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
