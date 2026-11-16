import type { FC, RefObject, SyntheticEvent } from 'react'
import { toSafeAssetUrl } from '../../../lib/securityGuard'
import { AppIcon } from '../../ui/AppIcon'
import type { ChannelShortsTemplate, SubtitleStyleConfig, TemplateSlotItem } from '../ChannelsScreen'
import {
  MOT_CLS,
  SUB_FONT_CLS,
  SUB_SIZE_CLS,
  SlotPreview,
  TRANS_FX_CLS,
  groupCueWordsForPreview,
  layoutOf,
  type StudioSharedCue,
} from './studioShared'

const ZONE_BADGE = 'absolute top-1 left-1 z-20 px-2 py-0.5 rounded bg-black/80 text-[9px] font-mono font-bold text-white border border-white/20'

const LayoutStage: FC<{ slot: TemplateSlotItem; cueText: string }> = ({ slot, cueText }) => {
  const layout = layoutOf(slot)
  const media = slot.media_path ? (
    <SlotPreview type={slot.media_type} path={slot.media_path} label={slot.label} fitMode={slot.fitMode || 'cover'} />
  ) : null

  if (layout === 'split_vertical') {
    return (
      <div className="absolute inset-0 overflow-hidden pointer-events-none z-10 grid grid-rows-2">
        <div className="relative overflow-hidden bg-[#07090E] border-b-2 border-[#1E293B]">
          {media}
          <div className={ZONE_BADGE}>ÜST: ESKİ YÖNTEM / ZITLIK A</div>
        </div>
        <div className="relative overflow-hidden bg-[#07090E] flex items-center justify-center">
          {slot.media_path_b ? (
            <SlotPreview type={slot.media_type_b ?? 'image'} path={slot.media_path_b} label={slot.label} fitMode={slot.fitMode || 'cover'} />
          ) : (
            <span className="text-[10px] font-mono text-slate-400">ZITLIK B ALANI</span>
          )}
          <div className={ZONE_BADGE}>ALT: YENİ ÇÖZÜM / ZITLIK B</div>
        </div>
      </div>
    )
  }
  if (layout === 'center_overlay') {
    return (
      <div className="absolute inset-0 overflow-hidden pointer-events-none z-10">
        {media}
        <div className="absolute inset-0 backdrop-blur-sm bg-black/60 flex items-center justify-center">
          <div className="rounded-2xl border border-[#1E293B] bg-[#07090E]/90 shadow-2xl backdrop-blur-md p-4 w-[85%] mx-auto space-y-1">
            <h4 className="text-xs font-bold text-white">{slot.label}</h4>
            <p className="text-[10px] text-slate-200 leading-snug">{cueText}</p>
          </div>
        </div>
      </div>
    )
  }
  return media ? <div className="absolute inset-0 overflow-hidden pointer-events-none z-10">{media}</div> : null
}

interface StudioPreviewStageProps {
  template: ChannelShortsTemplate
  duration: number
  baseVideoPath: string
  previewSlot?: TemplateSlotItem
  previewIdx: number
  activeCue?: StudioSharedCue
  activeSubtitle: string
  subStyle: SubtitleStyleConfig
  time: number
  videoLoadError: boolean
  canvasRef: RefObject<HTMLDivElement | null>
  videoRef: RefObject<HTMLVideoElement | null>
  voiceRef: RefObject<HTMLAudioElement | null>
  bgmRef: RefObject<HTMLAudioElement | null>
  sfxRef: RefObject<HTMLAudioElement | null>
  isDraggingSubRef: { current: boolean }
  onTogglePlay: () => void
  onVideoLoadedData: (e: SyntheticEvent<HTMLVideoElement>) => void
  onTimeUpdate: (t: number) => void
  onVideoError: () => void
  onTogglePreviewFit: (idx: number, nextFit: 'cover' | 'contain') => void
  onUpdateSubtitleDrag: (clientY: number) => void
}

export const StudioPreviewStage: FC<StudioPreviewStageProps> = ({
  template,
  duration,
  baseVideoPath,
  previewSlot,
  previewIdx,
  activeCue,
  activeSubtitle,
  subStyle,
  time,
  videoLoadError,
  canvasRef,
  videoRef,
  voiceRef,
  bgmRef,
  sfxRef,
  isDraggingSubRef,
  onTogglePlay,
  onVideoLoadedData,
  onTimeUpdate,
  onVideoError,
  onTogglePreviewFit,
  onUpdateSubtitleDrag,
}) => {
  const isTransitionMoment = Boolean(previewSlot && time - previewSlot.start_sec >= 0 && time - previewSlot.start_sec < 0.35)
  const transitionBurstClass = isTransitionMoment ? TRANS_FX_CLS[previewSlot?.transition || 'crossfade'] || '' : ''
  const motionClass = (previewSlot?.motionEffect && MOT_CLS[previewSlot.motionEffect]) || 'scale-100'
  const subFontClass = SUB_FONT_CLS[subStyle.font] || SUB_FONT_CLS.impact
  const subSizeClass = SUB_SIZE_CLS[subStyle.size] || SUB_SIZE_CLS.lg
  const cueGroup = groupCueWordsForPreview(activeSubtitle, time, activeCue, subStyle.wordsPerCue ?? 1)
  const bgOpacity = Math.max(0, Math.min(1, (subStyle.bgAlpha ?? 80) / 100))
  const outlinePx = Math.max(0, subStyle.outlinePx ?? 6)
  const uppercase = subStyle.uppercase ?? true

  return (
    <section className="flex-1 min-h-0 flex flex-col items-center justify-center p-3 gap-2 bg-[#F7F9FC] studio-grid-lines relative overflow-hidden">
      {previewSlot && (
        <div
          data-testid="studio-preview-hud"
          className="h-7 shrink-0 px-3.5 rounded-full bg-white border border-[#E2E8F0] shadow-xs flex items-center gap-2 text-[10px] font-mono text-[#07090E] max-w-full"
        >
          <span className="font-bold text-[#0A192F] shrink-0">
            Sahne #{previewIdx + 1}: {previewSlot.label} ({previewSlot.start_sec}-{previewSlot.end_sec}s)
          </span>
          <span className="text-slate-300">•</span>
          <span className="text-slate-600 truncate">
            {(previewSlot.transition || 'crossfade').toUpperCase()}
            {previewSlot.sfx && previewSlot.sfx !== 'none' ? ` + ${previewSlot.sfx.toUpperCase()}` : ''} • {(previewSlot.motionEffect || 'zoom_in').toUpperCase()} • {layoutOf(previewSlot).toUpperCase()}
          </span>
          {previewSlot.media_path && (
            <button
              type="button"
              onClick={() => onTogglePreviewFit(previewIdx, previewSlot.fitMode === 'contain' ? 'cover' : 'contain')}
              className="ml-1 px-2 py-0.5 rounded-full bg-[#EEF2F6] hover:bg-[#E2E8F0] text-[#0A192F] font-semibold border border-[#CBD5E1] cursor-pointer shrink-0"
            >
              {previewSlot.fitMode === 'contain' ? 'Sığdır' : 'Dolgu'}
            </button>
          )}
        </div>
      )}

      <div className="flex-1 min-h-0 flex items-center justify-center max-w-full">
        <div
          ref={canvasRef}
          data-testid="studio-preview-canvas"
          className="relative h-full max-h-[calc(100vh-14.5rem)] aspect-[9/16] rounded-[2.4rem] ring-[6px] ring-[#0F172A] shadow-2xl border-2 border-[#1E293B] overflow-hidden bg-[#07090E] text-white flex items-center justify-center"
        >
          <div className="absolute top-2 left-1/2 -translate-x-1/2 w-16 h-3.5 rounded-full bg-black border border-white/10 z-30 pointer-events-none" />
          <div className={`relative w-full h-full overflow-hidden ${motionClass} ${transitionBurstClass}`}>
            <video
              ref={videoRef}
              src={toSafeAssetUrl(baseVideoPath) || undefined}
              className="w-full h-full object-cover"
              playsInline
              loop
              onClick={onTogglePlay}
              onLoadedData={onVideoLoadedData}
              onLoadedMetadata={onVideoLoadedData}
              onTimeUpdate={(e) => onTimeUpdate(e.currentTarget.currentTime)}
              onError={onVideoError}
            />
            {template.audioPath && <audio ref={voiceRef} src={toSafeAssetUrl(template.audioPath)} preload="auto" />}
            {template.bgmPath && <audio ref={bgmRef} src={toSafeAssetUrl(template.bgmPath)} loop preload="auto" />}
            <audio ref={sfxRef} preload="auto" />

            {videoLoadError && (
              <div className="absolute inset-0 bg-[#07090E] flex flex-col items-center justify-center p-4 text-center z-0">
                <AppIcon name="film" className="w-8 h-8 text-white mb-2" />
                <span className="text-xs font-bold text-white truncate max-w-[180px]">{template.title}</span>
                <span className="text-[10px] font-mono text-slate-400">{baseVideoPath ? `${duration}s 9:16 Shorts` : `${duration}s Serbest Kurgu`}</span>
              </div>
            )}

            {previewSlot && <LayoutStage slot={previewSlot} cueText={previewSlot.subtitle ?? activeCue?.text ?? ''} />}
          </div>

          {subStyle.maskSourceCaption && (
            <div
              data-testid="studio-source-caption-mask"
              style={{ top: `${subStyle.yPct}%`, transform: 'translateY(-50%)' }}
              className="absolute inset-x-0 h-[14%] bg-black/85 pointer-events-none z-15"
            />
          )}

          {activeSubtitle && (
            <div
              data-testid="studio-subtitle-overlay"
              onClick={(e) => e.stopPropagation()}
              onPointerDown={(e) => {
                e.stopPropagation()
                isDraggingSubRef.current = true
                e.currentTarget.setPointerCapture?.(e.pointerId)
                onUpdateSubtitleDrag(e.clientY)
              }}
              onPointerMove={(e) => {
                if (!isDraggingSubRef.current) return
                e.stopPropagation()
                onUpdateSubtitleDrag(e.clientY)
              }}
              onPointerUp={(e) => {
                if (!isDraggingSubRef.current) return
                e.stopPropagation()
                isDraggingSubRef.current = false
                e.currentTarget.releasePointerCapture?.(e.pointerId)
              }}
              style={{
                top: `${subStyle.yPct}%`,
                transform: 'translate(-50%, -50%)',
                color: subStyle.color,
                backgroundColor: subStyle.bgMode === 'box' && !subStyle.maskSourceCaption ? `rgba(0,0,0,${bgOpacity})` : 'transparent',
                textShadow: subStyle.bgMode === 'outline' || subStyle.maskSourceCaption ? `0 2px ${Math.max(2, outlinePx)}px rgba(0,0,0,0.95), 0 0 2px rgba(0,0,0,1)` : undefined,
              }}
              title="Dikey konumu değiştirmek için sürükleyin"
              className={`absolute left-1/2 w-[90%] text-center cursor-ns-resize select-none z-20 ${
                subStyle.bgMode === 'box' && !subStyle.maskSourceCaption
                  ? 'px-3 py-1.5 rounded-xl backdrop-blur-xs'
                  : 'bg-transparent'
              }`}
            >
              <p className={`leading-snug line-clamp-2 ${subFontClass} ${subSizeClass} ${uppercase ? 'uppercase' : 'normal-case'}`}>
                {cueGroup.words.length > 0
                  ? cueGroup.words.map((w, idx) => (
                      <span
                        key={`${idx}_${w}`}
                        style={{ color: idx === cueGroup.activeWordIdx ? (subStyle.activeColor || subStyle.color) : subStyle.color }}
                      >
                        {idx > 0 ? ' ' : ''}{w}
                      </span>
                    ))
                  : activeSubtitle}
              </p>
            </div>
          )}
        </div>
      </div>
    </section>
  )
}
