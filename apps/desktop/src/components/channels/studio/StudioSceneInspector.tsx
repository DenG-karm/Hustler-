import { memo, type FC, type MouseEvent as ReactMouseEvent, type PointerEvent as ReactPointerEvent } from 'react'
import { AppIcon } from '../../ui/AppIcon'
import type { ChannelMediaAsset, ElevenLabsVoiceSettings, TtsMode } from '../channelTypes'
import type { ChannelShortsTemplate, MediaZone, SubtitleStyleConfig, TemplateMode, TemplateSlotItem } from '../ChannelsScreen'
import { StudioMediaPoolSelect } from './StudioMediaPoolSelect'
import { StudioSceneControls } from './StudioSceneControls'
import { StudioScriptTab } from './StudioScriptTab'
import { StudioStatsTab } from './StudioStatsTab'
import { StudioSubtitleEditor } from './StudioSubtitleEditor'
import {
  BTN_PRI, BTN_SEC, CARD, CopyBtn, INP, LBL, TXT_MAIN, baseName, layoutOf,
  type CompatibleViralIdea, type StudioSharedCue,
} from './studioShared'

export type StudioRailTab = 'script' | 'scene' | 'captions' | 'pool' | 'stats'

const RAIL_ITEMS: readonly [StudioRailTab, string, 'edit' | 'film' | 'spark' | 'plus' | 'chart'][] = [
  ['script', 'Senaryo', 'edit'],
  ['scene', 'Sahne', 'film'],
  ['captions', 'Altyazı', 'spark'],
  ['pool', 'Havuz', 'plus'],
  ['stats', 'Paket', 'chart'],
]

interface StudioSceneInspectorProps {
  panelWidth: number
  activeLeftTab: StudioRailTab | null
  setActiveLeftTab: (tab: StudioRailTab | null) => void
  onCloseLeftPanel: () => void
  onResizeStart: (e: ReactMouseEvent) => void
  onResetLeftWidth?: () => void
  template: ChannelShortsTemplate
  channelName?: string
  voices: { voice_id: string; name: string }[]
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
  slotCountChoice: number
  setSlotCountChoice: (n: number) => void
  slotInstruction: string
  setSlotInstruction: (v: string) => void
  copiedSlotId: string | null
  subStyle: SubtitleStyleConfig
  mode: TemplateMode
  hasOrigAudio: boolean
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
  onRefreshElevenLabsVoices?: () => Promise<void>
  onRegenerateSlot?: (idx: number, instruction?: string) => Promise<void>
  onGenerateSlotImage?: (idx: number, prompt?: string, zone?: 'a' | 'b') => Promise<void>
  isGeneratingSlotImage?: boolean
  onUpdate: (patch: Partial<ChannelShortsTemplate>) => void
  onSelectScene?: (idx: number) => void
  onUpdateSlot: (idx: number, patch: Partial<TemplateSlotItem>) => void
  onNarrationScriptChange: (txt: string) => void
  onCopyPrompt: (slotId: string, prompt: string) => void
  channelAssets?: ChannelMediaAsset[]
  onAddPoolAsset?: (kind: 'broll_video' | 'broll_image' | 'bgm') => void
  onPickSlotMedia?: (slotIdx: number, zone: MediaZone) => void
  onFillEmptyScenes?: () => void
  ttsMode?: TtsMode
  ttsNotice?: string
  onDistributeScript?: () => void
  onAddScene?: () => void
  onDeleteScene?: () => void
  onMoveScene?: (dir: -1 | 1) => void
  onStartPoolDrag?: (e: ReactPointerEvent, asset: ChannelMediaAsset) => void
  consumeJustDragged?: () => boolean
  isDeconstructing?: boolean
  onDeconstructVideo?: () => void
  onCommitSubtitleEdit?: (idx: number, text: string) => void
  onUpdateSubStyle?: (patch: Partial<SubtitleStyleConfig>) => void
}

export const StudioSceneInspector: FC<StudioSceneInspectorProps> = memo((props) => {
  const {
    panelWidth, activeLeftTab, setActiveLeftTab, onCloseLeftPanel, onResizeStart,
    template, duration, slots, cues, curSlot, safeSelectedIdx,
    aiMode, aiNotice, onUpdateSlot,
  } = props
  const poolMedia = (props.channelAssets || []).filter((a) => a.asset_kind === 'broll_video' || a.asset_kind === 'broll_image')
  const hasBrollPool = poolMedia.length > 0
  const hasEmptySlots = slots.some((s) => !s.media_path || (layoutOf(s) === 'split_vertical' && !s.media_path_b))
  const drawerLabel = RAIL_ITEMS.find(([id]) => id === activeLeftTab)?.[1] || ''

  return (
    <div className="flex shrink-0 min-h-0 select-none">
      <nav data-testid="studio-icon-rail" aria-label="Stüdyo Araç Çubuğu" className="st-rail">
        {RAIL_ITEMS.map(([id, label, icon]) => (
          <button
            key={id}
            type="button"
            aria-pressed={activeLeftTab === id}
            onClick={() => setActiveLeftTab(activeLeftTab === id ? null : id)}
            className={`st-rail-btn ${activeLeftTab === id ? 'st-rail-on' : ''}`}
          >
            <AppIcon name={icon} className="w-4 h-4" />
            <span>{label}</span>
          </button>
        ))}
      </nav>

      {activeLeftTab && (
        <aside
          data-testid="studio-focus-drawer"
          style={{ width: `${panelWidth}px`, maxWidth: '64vw' }}
          className="st-drawer scrollbar-thin"
        >
          <div
            data-testid="studio-left-resizer"
            onMouseDown={onResizeStart}
            onDoubleClick={props.onResetLeftWidth}
            title="Genişlet / Daralt (Çift tıkla: Sıfırla)"
            className="st-rcol"
          />

          <div className="st-dhdr">
            <span className="text-xs font-bold text-[#07090E]">{drawerLabel}</span>
            <button type="button" onClick={onCloseLeftPanel} className="st-ico-btn" title="Gizle" aria-label="Gizle">
              <AppIcon name="left" className="w-3 h-3" />
            </button>
          </div>

          {aiMode && (
            <div className={`st-ai-bar st-row ${aiMode === 'llm' ? 'st-ok' : aiMode === 'llm_failed' ? 'st-err' : 'st-warn'}`}>
              <div className="st-row-sm min-w-0">
                <AppIcon name={aiMode === 'llm' ? 'check' : 'bolt'} className="w-3.5 h-3.5 shrink-0" />
                <span className="truncate">{aiNotice || (aiMode === 'llm' ? 'AI motoru ile üretildi' : 'Yapay zeka bağlı değil, taslak üretildi')}</span>
              </div>
              <span className="st-ai-tag">{aiMode === 'llm' ? 'AI' : aiMode === 'llm_failed' ? 'HATA' : 'TASLAK'}</span>
            </div>
          )}

          {activeLeftTab === 'script' && (
            <StudioScriptTab
              template={template} channelName={props.channelName} voices={props.voices} topic={props.topic}
              compatibleIdeas={props.compatibleIdeas} isScanningIdeas={props.isScanningIdeas} isAnalyzing={props.isAnalyzing}
              isSynthesizingVoice={props.isSynthesizingVoice} slotCountChoice={props.slotCountChoice} setSlotCountChoice={props.setSlotCountChoice}
              onTopicChange={props.onTopicChange} onScanIdeas={props.onScanIdeas} onAnalyze={props.onAnalyze}
              onSynthesizeVoice={props.onSynthesizeVoice} onRefreshElevenLabsVoices={props.onRefreshElevenLabsVoices}
              onVoiceChange={(voiceId) => props.onUpdate({ voiceId })}
              onVoiceSettingsChange={(voiceSettings: ElevenLabsVoiceSettings) => props.onUpdate({ voiceSettings })}
              onNarrationScriptChange={props.onNarrationScriptChange} onDistributeScript={props.onDistributeScript}
              ttsMode={props.ttsMode} ttsNotice={props.ttsNotice}
            />
          )}

          {activeLeftTab === 'scene' && curSlot && (
            <div className={`${CARD} space-y-2.5 flex flex-col`}>
              <div className="st-row gap-1 border-b pb-1.5 border-[#E2E8F0]">
                <div className="st-row-sm min-w-0">
                  {!curSlot.label.startsWith('#') && <span className="st-dna-pill shrink-0">#{safeSelectedIdx + 1}</span>}
                  <h3 className={`text-xs font-bold truncate ${TXT_MAIN}`}>{curSlot.label}</h3>
                </div>
                <div className="flex items-center gap-1 shrink-0">
                  {props.onAddScene && (
                    <button type="button" onClick={props.onAddScene} className="st-pop-btn px-1.5" title="Sonrasına Sahne Ekle" aria-label="Sahne Ekle">+</button>
                  )}
                  {props.onMoveScene && (
                    <>
                      <button type="button" disabled={safeSelectedIdx <= 0} onClick={() => props.onMoveScene?.(-1)} className="st-pop-btn px-1.5" title="Yukarı Taşı" aria-label="Yukarı Taşı">↑</button>
                      <button type="button" disabled={safeSelectedIdx >= slots.length - 1} onClick={() => props.onMoveScene?.(1)} className="st-pop-btn px-1.5" title="Aşağı Taşı" aria-label="Aşağı Taşı">↓</button>
                    </>
                  )}
                  {props.onDeleteScene && (
                    <button type="button" disabled={slots.length <= 1} onClick={props.onDeleteScene} className={`${BTN_SEC} px-1.5 py-0.5 text-[10px] text-rose-600`} title="Sahneyi Sil">Sil</button>
                  )}
                </div>
              </div>
              {props.onRegenerateSlot && (
                <div className="st-row-sm">
                  <input type="text" value={props.slotInstruction} onChange={(e) => props.setSlotInstruction(e.target.value)} placeholder="Sahne revize notu..." className={`${INP} flex-1 py-1 px-2 text-[11px]`} />
                  <button type="button" disabled={Boolean(props.isRegeneratingSlot)} onClick={() => void props.onRegenerateSlot?.(safeSelectedIdx, props.slotInstruction.trim())} className={`${BTN_SEC} shrink-0 px-2 py-1 text-[10px]`}>
                    <AppIcon name="spark" className="w-3 h-3 text-[#0A192F]" />
                    <span>{props.isRegeneratingSlot ? '...' : 'AI ile Yeniden Üret'}</span>
                  </button>
                </div>
              )}
              <div className="space-y-1.5">
                <div className="st-row gap-1.5">
                  <span className={LBL}>AI Görsel Prompt</span>
                  <div className="st-row-sm">
                    {props.onGenerateSlotImage && (
                      <button type="button" disabled={Boolean(props.isGeneratingSlotImage)} onClick={() => void props.onGenerateSlotImage?.(safeSelectedIdx, curSlot.prompt || '', 'a')} className={`${BTN_SEC} px-2 py-0.5 text-[10px] font-semibold`}>
                        <span aria-hidden="true">✦</span><span>{props.isGeneratingSlotImage ? 'Üretiliyor...' : 'AI Görsel Üret'}</span>
                      </button>
                    )}
                    <CopyBtn id={curSlot.slot_id} text={curSlot.prompt || ''} copied={props.copiedSlotId === curSlot.slot_id} onCopy={props.onCopyPrompt} />
                  </div>
                </div>
                <textarea rows={4} value={curSlot.prompt || ''} onChange={(e) => onUpdateSlot(safeSelectedIdx, { prompt: e.target.value })} placeholder="AI görsel prompt..." className={`${INP} resize-y text-[11px] font-mono p-2`} />
              </div>
              <StudioSceneControls
                slot={curSlot}
                slotIdx={safeSelectedIdx}
                channelId={template.channelId}
                templateId={template.id}
                durationSec={duration}
                sourceFilePath={template.filePath}
                isDeconstructing={props.isDeconstructing}
                onDeconstructVideo={props.onDeconstructVideo}
                onUpdateSlot={onUpdateSlot}
                onReplaceTemplate={props.onUpdate}
                onCommitSubtitleEdit={props.onCommitSubtitleEdit}
              />
            </div>
          )}

          {activeLeftTab === 'captions' && (
            <div className={`${CARD} space-y-2.5 flex flex-col`}>
              <StudioSubtitleEditor
                subStyle={props.subStyle}
                onUpdateSubStyle={props.onUpdateSubStyle ?? ((patch) => props.onUpdate({ subtitleStyle: { ...props.subStyle, ...patch } }))}
                slots={slots}
                cues={cues}
                safeSelectedIdx={safeSelectedIdx}
                sourceFilePath={template.filePath}
                isDeconstructing={props.isDeconstructing}
                onDeconstructVideo={props.onDeconstructVideo}
                onSelectScene={props.onSelectScene}
                onCommitSubtitleEdit={props.onCommitSubtitleEdit}
              />
            </div>
          )}

          {activeLeftTab === 'pool' && (
            <div className={`${CARD} space-y-2.5 flex flex-col`}>
              <div className="st-row gap-1.5">
                <span className={LBL}>Kanal Medya Havuzu</span>
                <span className="text-[10px] font-mono font-semibold text-[#0A192F] truncate">{curSlot?.label || `Sahne #${safeSelectedIdx + 1}`}</span>
              </div>
              <StudioMediaPoolSelect
                assets={props.channelAssets} kinds={['broll_video', 'broll_image']} placeholder="Aktif Sahneye Ata"
                onAddPoolAsset={props.onAddPoolAsset}
                onSelectAsset={(a) => onUpdateSlot(safeSelectedIdx, { media_path: a.file_path, media_type: a.asset_kind === 'broll_video' ? 'video' : 'image' })}
              />
              <div className="st-row-sm">
                {props.onFillEmptyScenes && (
                  <button type="button" disabled={!hasBrollPool || !hasEmptySlots} onClick={props.onFillEmptyScenes} className={`flex-1 ${BTN_PRI} py-1.5 text-[11px] font-bold`}>
                    Boş Sahneleri Doldur
                  </button>
                )}
                {props.onPickSlotMedia && (
                  <button type="button" onClick={() => props.onPickSlotMedia?.(safeSelectedIdx, 'a')} className={`${BTN_SEC} py-1.5 text-[11px]`}>
                    Dosyadan Seç
                  </button>
                )}
              </div>
              {poolMedia.length > 0 && (
                <div className="space-y-1 max-h-60 overflow-y-auto pt-1">
                  {poolMedia.map((a) => (
                    <button
                      key={a.id}
                      type="button"
                      data-testid={`pool-assign-${a.id}`}
                      onPointerDown={(e) => props.onStartPoolDrag?.(e, a)}
                      onClick={() => {
                        if (props.consumeJustDragged?.()) return
                        onUpdateSlot(safeSelectedIdx, { media_path: a.file_path, media_type: a.asset_kind === 'broll_video' ? 'video' : 'image' })
                      }}
                      className="st-box st-pool-row st-row"
                    >
                      <span className="text-[11px] truncate text-[#07090E]">{a.label || baseName(a.file_path)}</span>
                      <span className="text-[9px] font-mono text-[#0A192F] shrink-0">{a.asset_kind === 'broll_video' ? 'VİDEO' : 'GÖRSEL'} → Ata</span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}

          {activeLeftTab === 'stats' && (
            <StudioStatsTab
              template={template} channelName={props.channelName} duration={duration} slots={slots} cues={cues}
              subStyle={props.subStyle} mode={props.mode} wordCount={props.wordCount} speechRate={props.speechRate}
              isSpeechFast={props.isSpeechFast} speechRateLabel={props.speechRateLabel}
              mediaReadyPercent={props.mediaReadyPercent} filledSlotsCount={props.filledSlotsCount}
              isAudioReady={props.isAudioReady} onUpdate={props.onUpdate}
            />
          )}
        </aside>
      )}
    </div>
  )
})
