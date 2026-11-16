import type { FC } from 'react'
import type { ChannelShortsTemplate, SubtitleStyleConfig, TemplateMode, TemplateSlotItem } from '../ChannelsScreen'
import { StudioStatsTab } from './StudioStatsTab'
import {
  ACT_CYAN,
  BTN_SEC,
  CARD,
  INP,
  LBL,
  SUB_BTN,
  SUB_COLORS,
  SUB_FONTS,
  SUB_FONT_CLS,
  SUB_SIZES,
  WORD_CUE_MODES,
  baseName,
  type AudioMix,
  type StudioSharedCue,
} from './studioShared'

interface StudioStyleStatsTabsProps {
  activeTab: 'style' | 'stats'
  template: ChannelShortsTemplate
  channelName?: string
  voices: { voice_id: string; name: string }[]
  availableTemplates?: ChannelShortsTemplate[]
  duration: number
  slots: TemplateSlotItem[]
  cues: StudioSharedCue[]
  subStyle: SubtitleStyleConfig
  mix: AudioMix
  mode: TemplateMode
  hasOrigAudio: boolean
  autoDuck: boolean
  isSynthesizingVoice?: boolean
  wordCount: number
  speechRate: number
  isSpeechFast: boolean
  speechRateLabel: string
  mediaReadyPercent: number
  filledSlotsCount: number
  isAudioReady: boolean
  onUpdate: (patch: Partial<ChannelShortsTemplate>) => void
  onUpdateSubStyle: (patch: Partial<SubtitleStyleConfig>) => void
  onSetMix: (patch: Partial<AudioMix>) => void
  onSynthesizeVoice?: () => void
  onPickBgm?: () => void
  onAssignSfxAll?: () => void
  onBindTemplate?: (tplId: string) => void
}

const SLIDER_CLS = 'w-full h-1 cursor-pointer accent-[#0A192F]'

export const StudioStyleStatsTabs: FC<StudioStyleStatsTabsProps> = ({
  activeTab,
  template,
  channelName,
  voices,
  availableTemplates,
  duration,
  slots,
  cues,
  subStyle,
  mix,
  mode,
  hasOrigAudio,
  autoDuck,
  isSynthesizingVoice,
  wordCount,
  speechRate,
  isSpeechFast,
  speechRateLabel,
  mediaReadyPercent,
  filledSlotsCount,
  isAudioReady,
  onUpdate,
  onUpdateSubStyle,
  onSetMix,
  onSynthesizeVoice,
  onPickBgm,
  onAssignSfxAll,
  onBindTemplate,
}) => {
  if (activeTab === 'style') {
    const maskOn = subStyle.maskSourceCaption ?? false
    return (
      <div className="space-y-2.5 text-xs">
        <div className={`${CARD} space-y-2`}>
          <div className="flex items-center justify-between">
            <span className={LBL}>Pro Altyazı Stüdyosu</span>
            <span className="text-[10px] font-mono text-slate-500">%{subStyle.yPct} Y</span>
          </div>
          <div className="grid grid-cols-3 gap-1">
            {WORD_CUE_MODES.map(([modeVal, modeLbl]) => (
              <button
                key={modeVal}
                type="button"
                onClick={() => onUpdateSubStyle({ wordsPerCue: modeVal })}
                className={`py-1 px-1.5 rounded-lg border text-[11px] cursor-pointer ${SUB_BTN((subStyle.wordsPerCue ?? 1) === modeVal)}`}
              >
                {modeLbl}
              </button>
            ))}
          </div>

          <div className="grid grid-cols-2 gap-1.5">
            {SUB_FONTS.map(([fId, fLabel]) => (
              <button
                key={fId}
                type="button"
                onClick={() => onUpdateSubStyle({ font: fId })}
                className={`px-2 py-1.5 rounded-lg border flex items-center justify-between gap-1 text-[10px] cursor-pointer ${
                  subStyle.font === fId ? ACT_CYAN : 'border-[#E2E8F0] text-slate-600'
                }`}
              >
                <span className="font-semibold truncate">{fLabel}</span>
                <span className={`${SUB_FONT_CLS[fId]} text-[9px] shrink-0`}>Aa</span>
              </button>
            ))}
          </div>

          <div className="grid grid-cols-4 gap-1">
            {SUB_SIZES.map(([sId, sLabel]) => (
              <button
                key={sId}
                type="button"
                onClick={() => onUpdateSubStyle({ size: sId })}
                className={`py-1 rounded-lg border text-[11px] cursor-pointer ${SUB_BTN(subStyle.size === sId)}`}
              >
                {sLabel}
              </button>
            ))}
          </div>

          <div className="flex items-center justify-between gap-2 pt-0.5">
            <label className="flex items-center gap-1.5 cursor-pointer text-[11px] font-semibold text-[#07090E] shrink-0">
              <input
                type="checkbox"
                checked={subStyle.uppercase ?? true}
                onChange={(e) => onUpdateSubStyle({ uppercase: e.target.checked })}
                className="rounded"
              />
              <span>BÜYÜK HARF</span>
            </label>
            <div className="flex items-center gap-1.5">
              {SUB_COLORS.map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => onUpdateSubStyle({ color: c })}
                  style={{ backgroundColor: c }}
                  className={`w-4 h-4 rounded-full border cursor-pointer ${subStyle.color === c ? 'scale-125 ring-2 ring-[#0A192F]' : 'opacity-75'}`}
                />
              ))}
              <input
                type="color"
                aria-label="Ana Renk"
                value={subStyle.color}
                onChange={(e) => onUpdateSubStyle({ color: e.target.value })}
                className="w-5 h-5 p-0 rounded-full border-0 cursor-pointer bg-transparent"
              />
              <input
                type="color"
                aria-label="Aktif Kelime Rengi"
                title="Aktif Kelime Rengi"
                value={subStyle.activeColor || subStyle.color}
                onChange={(e) => onUpdateSubStyle({ activeColor: e.target.value })}
                className="w-5 h-5 p-0 rounded-full border-0 cursor-pointer bg-transparent"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-1.5">
            {([
              ['box', 'Yarı Saydam Kutu'],
              ['outline', 'Kalın Kontur / Şeffaf'],
            ] as const).map(([bMode, bLabel]) => (
              <button
                key={bMode}
                type="button"
                onClick={() => onUpdateSubStyle({ bgMode: bMode })}
                className={`py-1 px-2 rounded-lg border text-[11px] cursor-pointer ${SUB_BTN(subStyle.bgMode === bMode)}`}
              >
                {bLabel}
              </button>
            ))}
          </div>

          <div className="grid grid-cols-[1fr_auto] items-center gap-2">
            <input type="range" min={15} max={88} step={1} value={subStyle.yPct} onChange={(e) => onUpdateSubStyle({ yPct: Number(e.target.value) })} className={SLIDER_CLS} />
            <div className="flex items-center gap-1 text-[10px]">
              {([['Üst', 22], ['Merkez', 50], ['Alt', 80]] as const).map(([lbl, p]) => (
                <button key={lbl} type="button" onClick={() => onUpdateSubStyle({ yPct: p })} className="px-1.5 py-0.5 rounded bg-[#F7F9FC] border border-[#E2E8F0] font-semibold text-[#0A192F] cursor-pointer">{lbl}</button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2">
            <label className="grid grid-cols-[auto_1fr_auto] items-center gap-1.5 text-[10px] text-slate-600">
              <span>Kontur</span>
              <input type="range" min={0} max={14} step={1} value={subStyle.outlinePx ?? 6} onChange={(e) => onUpdateSubStyle({ outlinePx: Number(e.target.value) })} className={SLIDER_CLS} />
              <span className="font-mono font-bold text-[#07090E]">{subStyle.outlinePx ?? 6}px</span>
            </label>
            <label className="grid grid-cols-[auto_1fr_auto] items-center gap-1.5 text-[10px] text-slate-600">
              <span>Opaklık</span>
              <input type="range" min={0} max={100} step={5} value={subStyle.bgAlpha ?? 80} onChange={(e) => onUpdateSubStyle({ bgAlpha: Number(e.target.value) })} className={SLIDER_CLS} />
              <span className="font-mono font-bold text-[#07090E]">%{subStyle.bgAlpha ?? 80}</span>
            </label>
          </div>

          <label className="flex items-center justify-between cursor-pointer pt-1 border-t border-[#E2E8F0]">
            <span className="text-[11px] font-medium text-[#07090E]">Eski Altyazıyı Kapat (Maske Bandı)</span>
            <span className="relative inline-flex items-center">
              <input type="checkbox" checked={maskOn} onChange={(e) => onUpdateSubStyle({ maskSourceCaption: e.target.checked })} className="sr-only" />
              <span className={`w-8 h-4 rounded-full transition-colors flex items-center px-0.5 ${maskOn ? 'bg-[#0A192F]' : 'bg-slate-300'}`}>
                <span className={`w-3 h-3 rounded-full bg-white transition-transform ${maskOn ? 'translate-x-4' : 'translate-x-0'}`} />
              </span>
            </span>
          </label>
        </div>

        <div className={`${CARD} space-y-2`}>
          <div className="flex items-center justify-between">
            <span className={LBL}>3-Kanal Gerçek Zamanlı Ses &amp; SFX Mikseri</span>
            {template.audioPath && <span className="px-1.5 py-0.5 rounded-full bg-emerald-500/10 text-emerald-700 text-[10px] font-mono font-bold border border-emerald-500/20">Ses Hazır</span>}
          </div>
          <div className="grid grid-cols-[1fr_auto] gap-1.5 items-center">
            <select aria-label="Seslendirme Sesi" value={template.voiceId || voices[0]?.voice_id} onChange={(e) => onUpdate({ voiceId: e.target.value })} className={INP}>
              {voices.map((v) => <option key={v.voice_id} value={v.voice_id}>{v.name}</option>)}
            </select>
            {onSynthesizeVoice && (
              <button type="button" disabled={isSynthesizingVoice} onClick={onSynthesizeVoice} className="px-2.5 py-1.5 rounded-xl text-xs font-semibold bg-[#0A192F] hover:bg-[#0F2544] text-white cursor-pointer disabled:opacity-50">
                {isSynthesizingVoice ? '...' : 'Seslendir'}
              </button>
            )}
          </div>
          <div className="p-2 rounded-xl border border-[#E2E8F0] bg-[#F7F9FC] flex items-center justify-between gap-2">
            <span className="text-[10px] font-semibold text-[#07090E] truncate">
              BGM: {template.bgmPath ? baseName(template.bgmPath) : 'Seçilmedi'}
            </span>
            <div className="flex items-center gap-1 shrink-0">
              {onPickBgm && <button type="button" onClick={onPickBgm} className={`${BTN_SEC} px-2 py-0.5 text-[10px]`}>Müzik Seç</button>}
              {template.bgmPath && <button type="button" onClick={() => onUpdate({ bgmPath: '' })} className="px-1.5 py-0.5 rounded border border-[#CBD5E1] text-[10px] text-red-600 cursor-pointer">Kaldır</button>}
            </div>
          </div>

          <div className="space-y-1.5">
            {([
              ['BGM Seviyesi', `%${mix.bgm ?? 35}`, 0, 100, 1, mix.bgm ?? 35, (v: number) => onSetMix({ bgm: v })],
              ['Auto-Duck Hedef', `Auto-Duck %${Math.round((mix.duck_level ?? 0.2) * 100)}`, 10, 80, 5, Math.round((mix.duck_level ?? 0.2) * 100), (v: number) => onSetMix({ duck_level: v / 100 })],
              ['Geçiş SFX Seviyesi', `%${mix.sfx ?? 80}`, 0, 100, 1, mix.sfx ?? 80, (v: number) => onSetMix({ sfx: v })],
              ['Şablon Müzik', `%${mix.template}`, 0, 100, 1, mix.template, (v: number) => onSetMix({ template: v })],
              ['TTS Konuşma', `%${mix.voice}`, 0, 100, 1, mix.voice, (v: number) => onSetMix({ voice: v })],
              ['Oynatma Hızı', `${mix.speed.toFixed(2)}x`, 0.5, 2, 0.05, mix.speed, (v: number) => onSetMix({ speed: v })],
            ] as const).map(([label, badge, min, max, step, val, fn]) => (
              <label key={label} className="grid grid-cols-[96px_1fr_auto] items-center gap-2 text-[10px]">
                <span className="text-slate-600 truncate">{label}</span>
                <input type="range" min={min} max={max} step={step} value={val} onChange={(e) => fn(Number(e.target.value))} className={SLIDER_CLS} />
                <span className="px-1.5 py-0.5 rounded bg-[#EEF2F6] font-mono font-bold text-[#0A192F] min-w-[44px] text-center">{badge}</span>
              </label>
            ))}
          </div>

          <div className="flex items-center justify-between gap-2 pt-1 border-t border-[#E2E8F0]">
            <label className="flex items-center gap-1.5 cursor-pointer text-[10px] font-medium text-[#07090E]">
              <input type="checkbox" checked={hasOrigAudio} onChange={(e) => onUpdate({ hasOriginalAudio: e.target.checked })} className="rounded" />
              <span>Şablon Sesi</span>
            </label>
            <label className="flex items-center gap-1.5 cursor-pointer text-[10px] font-medium text-[#07090E]">
              <input type="checkbox" checked={mix.suppress_vocals ?? false} onChange={(e) => onSetMix({ suppress_vocals: e.target.checked })} className="rounded" />
              <span>Vokal Bastırıcı (Karşı Faz)</span>
            </label>
            {onAssignSfxAll && (
              <button type="button" onClick={onAssignSfxAll} className={`${BTN_SEC} px-2 py-0.5 text-[10px] shrink-0`}>
                Tüm Geçişlere Ata
              </button>
            )}
          </div>
          <label className="flex items-center justify-between cursor-pointer text-[10px] font-medium text-[#07090E]">
            <span>Auto-Ducking (Akıllı Müzik Kısma)</span>
            <input type="checkbox" checked={autoDuck} onChange={(e) => onUpdate({ autoDucking: e.target.checked })} className="rounded" />
          </label>
        </div>
      </div>
    )
  }

  return (
    <StudioStatsTab
      template={template}
      channelName={channelName}
      availableTemplates={availableTemplates}
      duration={duration}
      slots={slots}
      cues={cues}
      subStyle={subStyle}
      mode={mode}
      wordCount={wordCount}
      speechRate={speechRate}
      isSpeechFast={isSpeechFast}
      speechRateLabel={speechRateLabel}
      mediaReadyPercent={mediaReadyPercent}
      filledSlotsCount={filledSlotsCount}
      isAudioReady={isAudioReady}
      onUpdate={onUpdate}
      onBindTemplate={onBindTemplate}
    />
  )
}
