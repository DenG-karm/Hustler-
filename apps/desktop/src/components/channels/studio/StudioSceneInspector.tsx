import type { FC, MouseEvent as ReactMouseEvent } from 'react'
import { AppIcon } from '../../ui/AppIcon'
import type { ChannelShortsTemplate, MediaZone, SubtitleStyleConfig, TemplateMode, TemplateSlotItem } from '../ChannelsScreen'
import { StudioScriptTab } from './StudioScriptTab'
import { StudioStyleStatsTabs } from './StudioStyleStatsTabs'
import {
  ACT_CYAN,
  BORDER,
  BOX,
  BTN_SEC,
  CARD,
  CopyBtn,
  INP,
  LAYOUTS,
  LBL,
  MOTIONS,
  SFX_OPTIONS,
  SlotMediaPicker,
  TRANSITIONS,
  TR_SHORT,
  TXT_MAIN,
  isSlotFilled,
  layoutOf,
  type AudioMix,
  type CompatibleViralIdea,
  type StudioSharedCue,
} from './studioShared'

interface StudioSceneInspectorProps {
  panelWidth: number
  activeLeftTab: 'script' | 'scenes' | 'style' | 'stats'
  setActiveLeftTab: (tab: 'script' | 'scenes' | 'style' | 'stats') => void
  onCloseLeftPanel: () => void
  onResizeStart: (e: ReactMouseEvent) => void
  template: ChannelShortsTemplate
  channelName?: string
  voices: { voice_id: string; name: string }[]
  availableTemplates?: ChannelShortsTemplate[]
  topic: string
  compatibleIdeas?: CompatibleViralIdea[]
  isScanningIdeas?: boolean
  isAnalyzing: boolean
  isSynthesizingVoice?: boolean
  isRegeneratingSlot?: boolean
  aiMode?: 'llm' | 'fallback' | 'llm_failed'
  aiNotice?: string
  duration: number
  slots: TemplateSlotItem[]
  cues: StudioSharedCue[]
  curSlot?: TemplateSlotItem
  safeSelectedIdx: number
  activeIdx: number
  slotCountChoice: number
  setSlotCountChoice: (n: number) => void
  slotInstruction: string
  setSlotInstruction: (v: string) => void
  copiedSlotId: string | null
  subStyle: SubtitleStyleConfig
  mix: AudioMix
  mode: TemplateMode
  hasOrigAudio: boolean
  autoDuck: boolean
  wordCount: number
  speechRate: number
  isSpeechFast: boolean
  speechRateLabel: string
  mediaReadyPercent: number
  filledSlotsCount: number
  isAudioReady: boolean
  onTopicChange: (v: string) => void
  onScanIdeas?: (q: string) => void
  onAnalyze: (cnt?: number) => void
  onSynthesizeVoice?: () => void
  onRegenerateSlot?: (idx: number, instruction?: string) => Promise<void>
  onPickSlotMedia: (idx: number, zone: MediaZone) => void
  onClearSlotMedia: (idx: number, zone: MediaZone) => void
  onUpdate: (patch: Partial<ChannelShortsTemplate>) => void
  onUpdateSubStyle: (patch: Partial<SubtitleStyleConfig>) => void
  onSetMix: (patch: Partial<AudioMix>) => void
  onPickBgm?: () => void
  onAssignSfxAll?: () => void
  onBindTemplate?: (tplId: string) => void
  onSelectScene: (idx: number) => void
  onUpdateSlot: (idx: number, patch: Partial<TemplateSlotItem>) => void
  onSlotSubtitleChange: (idx: number, sub: string) => void
  onNarrationScriptChange: (txt: string) => void
  onCopyPrompt: (slotId: string, prompt: string) => void
  onApplyTransitionAndEffectToAll: () => void
}

export const StudioSceneInspector: FC<StudioSceneInspectorProps> = (props) => {
  const {
    panelWidth,
    activeLeftTab,
    setActiveLeftTab,
    onCloseLeftPanel,
    onResizeStart,
    template,
    topic,
    compatibleIdeas,
    isScanningIdeas,
    isAnalyzing,
    isSynthesizingVoice,
    isRegeneratingSlot,
    aiMode,
    aiNotice,
    duration,
    slots,
    cues,
    curSlot,
    safeSelectedIdx,
    activeIdx,
    slotCountChoice,
    setSlotCountChoice,
    slotInstruction,
    setSlotInstruction,
    copiedSlotId,
    hasOrigAudio,
    channelName,
    onTopicChange,
    onScanIdeas,
    onAnalyze,
    onSynthesizeVoice,
    onRegenerateSlot,
    onPickSlotMedia,
    onClearSlotMedia,
    onSelectScene,
    onUpdateSlot,
    onSlotSubtitleChange,
    onNarrationScriptChange,
    onCopyPrompt,
    onApplyTransitionAndEffectToAll,
  } = props

  return (
    <aside style={{ width: `${panelWidth}px` }} className="relative shrink-0 border-r border-[#E2E8F0] p-4 space-y-4 bg-[#F7F9FC] overflow-y-auto select-none scrollbar-thin">
      <div onMouseDown={onResizeStart} className="absolute top-0 right-0 bottom-0 w-2 cursor-col-resize hover:bg-[#0A192F]/20 transition-colors z-20 flex items-center justify-center">
        <span className="w-0.5 h-6 rounded-full bg-[#CBD5E1]" />
      </div>

      <div className="flex items-center gap-1.5">
        <div className={`flex-1 p-1 rounded-xl bg-white ${BORDER} grid grid-cols-4 gap-1`}>
          {([
            ['script', '1. Senaryo'],
            ['scenes', '2. Sahne & FX'],
            ['style', '3. Altyazı & Ses'],
            ['stats', '4. Ritim & İndir'],
          ] as const).map(([t, lbl]) => (
            <button
              key={t}
              type="button"
              onClick={() => setActiveLeftTab(t)}
              className={`py-1.5 px-1 rounded-lg text-[11px] font-medium cursor-pointer text-center truncate ${
                activeLeftTab === t ? 'bg-[#0A192F] text-white shadow-2xs font-semibold' : 'text-slate-600 hover:text-[#07090E]'
              }`}
            >
              {lbl}
            </button>
          ))}
        </div>
        <button type="button" onClick={onCloseLeftPanel} className={`w-7 h-7 rounded-lg ${BORDER} bg-white flex items-center justify-center text-slate-500 hover:text-[#0A192F] cursor-pointer shrink-0`} title="Gizle" aria-label="Gizle">
          <AppIcon name="left" className="w-3 h-3" />
        </button>
      </div>

      {aiMode && (
        <div
          className={`p-2 rounded-xl border text-[11px] flex items-center justify-between ${
            aiMode === 'llm'
              ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-700'
              : aiMode === 'llm_failed'
              ? 'border-red-500/30 bg-red-500/10 text-red-700'
              : 'border-amber-500/30 bg-amber-500/10 text-amber-700'
          }`}
        >
          <div className="flex items-center gap-1.5 min-w-0">
            <AppIcon name={aiMode === 'llm' ? 'check' : 'bolt'} className="w-3.5 h-3.5 shrink-0" />
            <span className="truncate">{aiNotice || (aiMode === 'llm' ? 'AI motoru ile üretildi' : 'Yapay zeka bağlı değil, taslak üretildi')}</span>
          </div>
          <span className="text-[9px] font-mono font-bold uppercase shrink-0 px-1 rounded bg-[#0A192F]/10 text-[#0A192F]">
            {aiMode === 'llm' ? 'AI' : aiMode === 'llm_failed' ? 'HATA' : 'TASLAK'}
          </span>
        </div>
      )}

      {activeLeftTab === 'script' && (
        <StudioScriptTab
          template={template}
          channelName={channelName}
          topic={topic}
          compatibleIdeas={compatibleIdeas}
          isScanningIdeas={isScanningIdeas}
          isAnalyzing={isAnalyzing}
          isSynthesizingVoice={isSynthesizingVoice}
          duration={duration}
          slots={slots}
          hasOrigAudio={hasOrigAudio}
          slotCountChoice={slotCountChoice}
          setSlotCountChoice={setSlotCountChoice}
          onTopicChange={onTopicChange}
          onScanIdeas={onScanIdeas}
          onAnalyze={onAnalyze}
          onSynthesizeVoice={onSynthesizeVoice}
          onNarrationScriptChange={onNarrationScriptChange}
        />
      )}

      {activeLeftTab === 'scenes' && (
        <div className="space-y-3">
          <div className={`${CARD} space-y-2`}>
            <div className="flex items-center justify-between">
              <span className={LBL}>Sahne, Kesim & Geçiş Seçici</span>
              <span className="text-[10px] font-mono text-[#0A192F] font-bold">{slots.length} Sahne</span>
            </div>
            <div className="grid grid-cols-4 gap-1.5">
              {slots.map((s, idx) => {
                const isSel = safeSelectedIdx === idx
                const isCur = activeIdx === idx
                const segDur = Math.max(0.5, Number((s.end_sec - s.start_sec).toFixed(1)))
                const trBadge = TR_SHORT[s.transition || 'crossfade'] || 'FADE'
                return (
                  <button
                    key={s.slot_id || idx}
                    type="button"
                    onClick={() => onSelectScene(idx)}
                    className={`p-1.5 rounded-xl border text-left font-mono cursor-pointer relative flex flex-col justify-between transition-all ${
                      isSel
                        ? ACT_CYAN
                        : isCur
                        ? `${BORDER} bg-[#EEF2F6] text-[#07090E]`
                        : `${BORDER} bg-[#F7F9FC] text-slate-600 hover:border-[#0A192F]`
                    }`}
                  >
                    <div className="flex items-center justify-between w-full text-[11px] font-bold">
                      <span>#{idx + 1}</span>
                      {isSlotFilled(s) ? <span className="w-2 h-2 rounded-full bg-emerald-500" /> : <span className="text-[9px] opacity-70">{segDur}s</span>}
                    </div>
                    <div className="flex items-center justify-between w-full text-[8px] mt-1 opacity-80">
                      <span className="px-1 rounded bg-[#0A192F]/10 text-[#0A192F]">{trBadge}</span>
                      <span>{segDur}s</span>
                    </div>
                  </button>
                )
              })}
            </div>
          </div>

          {curSlot && (
            <div className={`${CARD} space-y-3`}>
              <div className="flex items-center justify-between border-b pb-2 border-[#E2E8F0]">
                <div>
                  <h3 className={`text-sm font-bold ${TXT_MAIN}`}>{curSlot.label}</h3>
                  <span className="text-[10px] font-mono text-slate-500">{curSlot.start_sec}s - {curSlot.end_sec}s ({Math.max(0.5, Number((curSlot.end_sec - curSlot.start_sec).toFixed(1)))}s)</span>
                </div>
                <div className="flex items-center gap-1">
                  <button type="button" disabled={safeSelectedIdx <= 0} onClick={() => onSelectScene(safeSelectedIdx - 1)} className={`${BTN_SEC} px-2 py-1 text-[11px] disabled:opacity-30`}>← Önceki</button>
                  <button type="button" disabled={safeSelectedIdx >= slots.length - 1} onClick={() => onSelectScene(safeSelectedIdx + 1)} className={`${BTN_SEC} px-2 py-1 text-[11px] disabled:opacity-30`}>Sonraki →</button>
                </div>
              </div>

              <div className="space-y-2.5">
                <SlotMediaPicker
                  title={layoutOf(curSlot) === 'split_vertical' ? 'Üst Medya (Zıtlık A)' : 'Sahne Medyası'}
                  type={curSlot.media_type}
                  path={curSlot.media_path}
                  label={curSlot.label}
                  fitMode={curSlot.fitMode}
                  onFit={() => onUpdateSlot(safeSelectedIdx, { fitMode: curSlot.fitMode === 'contain' ? 'cover' : 'contain' })}
                  onPick={() => onPickSlotMedia(safeSelectedIdx, 'a')}
                  onClear={() => onClearSlotMedia(safeSelectedIdx, 'a')}
                />
                {layoutOf(curSlot) === 'split_vertical' && (
                  <SlotMediaPicker
                    title="Alt Medya (Zıtlık B)"
                    type={curSlot.media_type_b ?? 'image'}
                    path={curSlot.media_path_b}
                    label={curSlot.label}
                    onPick={() => onPickSlotMedia(safeSelectedIdx, 'b')}
                    onClear={() => onClearSlotMedia(safeSelectedIdx, 'b')}
                  />
                )}
                <div className="space-y-1">
                  <span className={LBL}>Kadraj Düzeni (Bölünmüş Ekran / Tam)</span>
                  <div className="grid grid-cols-3 gap-1">
                    {LAYOUTS.map(([val, label]) => (
                      <button
                        key={val}
                        type="button"
                        onClick={() => onUpdateSlot(safeSelectedIdx, { layout: val })}
                        className={`py-1.5 px-2 rounded-xl border text-xs cursor-pointer text-left truncate ${
                          layoutOf(curSlot) === val ? ACT_CYAN : 'border-[#E2E8F0] text-slate-600'
                        }`}
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                </div>
              </div>

              <div className="space-y-2 pt-2 border-t border-[#E2E8F0]">
                <div className="space-y-1">
                  <label className={LBL}>Sahne Altyazısı</label>
                  <input
                    type="text"
                    value={curSlot.subtitle ?? cues[safeSelectedIdx]?.text ?? ''}
                    onChange={(e) => onSlotSubtitleChange(safeSelectedIdx, e.target.value)}
                    placeholder="Sahne altyazı metni..."
                    className={`${INP} py-2 px-3 text-xs`}
                  />
                </div>

                {onRegenerateSlot && (
                  <div className="flex items-center gap-1.5">
                    <input
                      type="text"
                      value={slotInstruction}
                      onChange={(e) => setSlotInstruction(e.target.value)}
                      placeholder="Sahne revize notu (opsiyonel)..."
                      className={`${INP} flex-1 py-1.5 px-2.5 text-xs`}
                    />
                    <button
                      type="button"
                      disabled={Boolean(isRegeneratingSlot)}
                      onClick={() => void onRegenerateSlot(safeSelectedIdx, slotInstruction.trim())}
                      className={`${BTN_SEC} shrink-0 px-2.5 py-1.5 text-xs text-[#0A192F] border-[#0A192F]/30 hover:bg-[#0A192F]/5`}
                    >
                      <AppIcon name="spark" className="w-3.5 h-3.5" />
                      <span>{isRegeneratingSlot ? 'Yenileniyor...' : 'AI ile Yeniden Üret'}</span>
                    </button>
                  </div>
                )}

                <div className="space-y-1">
                  <div className="flex items-center justify-between">
                    <span className={LBL}>AI Görsel / Video Promptu</span>
                    <CopyBtn id={curSlot.slot_id} text={curSlot.prompt || ''} copied={copiedSlotId === curSlot.slot_id} onCopy={onCopyPrompt} />
                  </div>
                  <textarea
                    rows={3}
                    value={curSlot.prompt || ''}
                    onChange={(e) => onUpdateSlot(safeSelectedIdx, { prompt: e.target.value })}
                    placeholder="AI görsel prompt..."
                    className={`${INP} resize-y text-xs font-mono p-2`}
                  />
                </div>

                <div className={`${BOX} p-2 text-[11px] leading-relaxed text-[#334155]`}>
                  <span className="font-mono text-[9px] uppercase text-slate-400 block">Reji & Kamera Direktifi</span>
                  {curSlot.directive || '9:16 sinematik dikey kompozisyon.'}
                </div>
              </div>

              <div className={`${BOX} space-y-2`}>
                <div className="flex items-center justify-between">
                  <span className={LBL}>Geçiş, Kamera Efekti & Orijinal Ses</span>
                  <button type="button" onClick={onApplyTransitionAndEffectToAll} className="text-[10px] font-mono font-semibold text-[#0A192F] hover:underline cursor-pointer">
                    Tüm Sahnelere Uygula
                  </button>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <label className="space-y-1">
                    <span className="text-[10px] font-mono text-slate-500 block">Geçiş Efekti</span>
                    <select aria-label="Geçiş Efekti" value={curSlot.transition || 'crossfade'} onChange={(e) => onUpdateSlot(safeSelectedIdx, { transition: e.target.value as TemplateSlotItem['transition'] })} className={INP}>
                      {TRANSITIONS.map(([val, label]) => <option key={val} value={val}>{label}</option>)}
                    </select>
                  </label>
                  <label className="space-y-1">
                    <span className="text-[10px] font-mono text-slate-500 block">Kamera Hareketi</span>
                    <select aria-label="Kamera Hareketi" value={curSlot.motionEffect || 'zoom_in'} onChange={(e) => onUpdateSlot(safeSelectedIdx, { motionEffect: e.target.value as TemplateSlotItem['motionEffect'] })} className={INP}>
                      {MOTIONS.map(([val, label]) => <option key={val} value={val}>{label}</option>)}
                    </select>
                  </label>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <label className="space-y-1">
                    <span className="text-[10px] font-mono text-slate-500 block">Geçiş SFX</span>
                    <select aria-label="Geçiş SFX" value={curSlot.sfx || 'none'} onChange={(e) => onUpdateSlot(safeSelectedIdx, { sfx: e.target.value as TemplateSlotItem['sfx'] })} className={INP}>
                      {SFX_OPTIONS.map(([val, label]) => <option key={val} value={val}>{label}</option>)}
                    </select>
                  </label>
                  {curSlot.media_type === 'video' && curSlot.media_path && (
                    <label className="space-y-1">
                      <span className="text-[10px] font-mono text-slate-500 block">Başlangıç Kırpma (sn)</span>
                      <input type="number" min={0} step={0.5} value={curSlot.mediaOffsetSec ?? 0} onChange={(e) => onUpdateSlot(safeSelectedIdx, { mediaOffsetSec: Math.max(0, Number(e.target.value) || 0) })} className={INP} />
                    </label>
                  )}
                </div>
                <label className="flex items-center gap-2 pt-0.5 cursor-pointer text-xs select-none text-slate-600">
                  <input type="checkbox" checked={curSlot.keepTemplateAudio ?? true} onChange={(e) => onUpdateSlot(safeSelectedIdx, { keepTemplateAudio: e.target.checked })} className="rounded" />
                  <span>Orijinal Sesi Koru (Şablon ses/SFX izi)</span>
                </label>
              </div>
            </div>
          )}
        </div>
      )}

      {(activeLeftTab === 'style' || activeLeftTab === 'stats') && (
        <StudioStyleStatsTabs
          activeTab={activeLeftTab}
          template={template}
          channelName={channelName}
          voices={props.voices}
          availableTemplates={props.availableTemplates}
          duration={duration}
          slots={slots}
          cues={cues}
          subStyle={props.subStyle}
          mix={props.mix}
          mode={props.mode}
          hasOrigAudio={hasOrigAudio}
          autoDuck={props.autoDuck}
          isSynthesizingVoice={isSynthesizingVoice}
          wordCount={props.wordCount}
          speechRate={props.speechRate}
          isSpeechFast={props.isSpeechFast}
          speechRateLabel={props.speechRateLabel}
          mediaReadyPercent={props.mediaReadyPercent}
          filledSlotsCount={props.filledSlotsCount}
          isAudioReady={props.isAudioReady}
          onUpdate={props.onUpdate}
          onUpdateSubStyle={props.onUpdateSubStyle}
          onSetMix={props.onSetMix}
          onSynthesizeVoice={onSynthesizeVoice}
          onPickBgm={props.onPickBgm}
          onAssignSfxAll={props.onAssignSfxAll}
          onBindTemplate={props.onBindTemplate}
        />
      )}
    </aside>
  )
}
