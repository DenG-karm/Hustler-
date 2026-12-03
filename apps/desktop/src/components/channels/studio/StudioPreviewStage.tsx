import { useEffect, useRef, useState, type FC, type RefObject, type SyntheticEvent } from 'react'
import { toSafeAssetUrl } from '../../../lib/securityGuard'
import { AppIcon } from '../../ui/AppIcon'
import type { ChannelShortsTemplate, MediaZone, SubtitleStyleConfig, TemplateSlotItem } from '../ChannelsScreen'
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
const toTrUpper = (s: string): string => s.toLocaleUpperCase('tr-TR')

const LayoutStage: FC<{
  slot: TemplateSlotItem
  cueText: string
  isPlaying: boolean
  initialRelSec: number
  seekVersion: number
  speed: number
  hasOrigAudio: boolean
  mixTemplateVol: number
}> = ({ slot, cueText, isPlaying, initialRelSec, seekVersion, speed, hasOrigAudio, mixTemplateVol }) => {
  const layout = layoutOf(slot)
  const isContain = slot.fitMode === 'contain' && Boolean(slot.media_path)
  const bgUrl = isContain && slot.media_path ? toSafeAssetUrl(slot.media_path) : ''
  const bgVidRef = useRef<HTMLVideoElement>(null)
  useEffect(() => {
    const v = bgVidRef.current
    if (!isContain || slot.media_type !== 'video' || !v) return
    const target = Math.max(0, initialRelSec) * (slot.clipSpeed ?? 1) + (slot.mediaOffsetSec ?? 0)
    if (!isPlaying || Math.abs(v.currentTime - target) > 0.25) {
      try { v.currentTime = Number.isFinite(v.duration) && v.duration > 0 ? target % v.duration : target } catch { /* ignore */ }
    }
    v.playbackRate = Math.max(0.25, Math.min(4, speed * (slot.clipSpeed ?? 1)))
    if (isPlaying) { if (v.paused) void v.play().catch(() => {}) } else { v.pause() }
  }, [isContain, slot.media_type, bgUrl, isPlaying, initialRelSec, seekVersion, speed, slot.clipSpeed, slot.mediaOffsetSec])
  const blurBg = bgUrl ? (
    slot.media_type === 'video' ? (
      <video ref={bgVidRef} data-testid="studio-contain-blur-bg" src={bgUrl} muted loop playsInline preload="metadata" aria-hidden="true" className="absolute inset-0 w-full h-full object-cover blur-xl brightness-50 scale-110 pointer-events-none" />
    ) : (
      <img data-testid="studio-contain-blur-bg" src={bgUrl} alt="" aria-hidden="true" className="absolute inset-0 w-full h-full object-cover blur-xl brightness-50 scale-110 pointer-events-none" />
    )
  ) : null
  const slotMediaProps = {
    isPlaying,
    initialRelSec,
    seekVersion,
    slotStartSec: slot.start_sec,
    mediaOffsetSec: slot.mediaOffsetSec ?? 0,
    speed,
    cropX: slot.cropX ?? 50,
    cropY: slot.cropY ?? 50,
    scale: slot.scale ?? 100,
    clipSpeed: slot.clipSpeed ?? 1,
    clipVolume: !hasOrigAudio || slot.keepTemplateAudio === false ? 0 : Math.round(((slot.clipVolume ?? 100) * mixTemplateVol) / 100),
    referenceFrame: isContain ? undefined : slot.reference_frame,
  }
  const mediaEl = slot.media_path ? (
    <SlotPreview type={slot.media_type} path={slot.media_path} label={slot.label} fitMode={slot.fitMode || 'cover'} {...slotMediaProps} />
  ) : null
  const media = isContain && mediaEl ? (
    <div className="relative w-full h-full overflow-hidden">
      {blurBg}
      <div className="relative z-10 w-full h-full [&>div]:!bg-transparent">{mediaEl}</div>
    </div>
  ) : mediaEl

  if (layout === 'split_vertical') {
    return (
      <div className="st-layer grid grid-rows-2">
        <div className="st-split-a">
          {media}
          <div className={ZONE_BADGE}>ÜST: ESKİ YÖNTEM / ZITLIK A</div>
        </div>
        <div className="st-split-b">
          {slot.media_path_b ? (
            <SlotPreview type={slot.media_type_b ?? 'image'} path={slot.media_path_b} label={slot.label} fitMode={slot.fitMode || 'cover'} {...slotMediaProps} />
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
      <div className="st-layer">
        {media}
        <div className="st-ov-bg">
          <div className="st-ov-card space-y-1">
            <h4 className="text-xs font-bold text-white">{slot.label}</h4>
            <p className="text-[10px] text-slate-200 leading-snug">{cueText}</p>
          </div>
        </div>
      </div>
    )
  }
  return media ? <div className="st-layer">{media}</div> : null
}

interface StudioPreviewStageProps {
  template: ChannelShortsTemplate
  duration: number
  baseVideoPath?: string
  previewSlot?: TemplateSlotItem
  prevSlot?: TemplateSlotItem
  previewIdx: number
  fxReplayNonce?: number
  activeCue?: StudioSharedCue
  activeSubtitle: string
  subStyle: SubtitleStyleConfig
  time: number
  seekVersion?: number
  isPlaying?: boolean
  mixSpeed?: number
  hasOrigAudio?: boolean
  mixTemplateVol?: number
  videoLoadError: boolean
  canvasRef: RefObject<HTMLDivElement | null>
  videoRef?: RefObject<HTMLVideoElement | null>
  voiceRef: RefObject<HTMLAudioElement | null>
  bgmRef: RefObject<HTMLAudioElement | null>
  isDraggingSubRef: { current: boolean }
  onTogglePlay: () => void
  onVideoLoadedData?: (e: SyntheticEvent<HTMLVideoElement>) => void
  onTimeUpdate?: (t: number) => void
  onVideoError?: () => void
  onUpdateSubtitleDrag: (clientY: number) => void
  hideSubtitles?: boolean
  onOpenMediaPopover?: (slotIdx: number, zone: MediaZone, x: number, y: number) => void
  onOpenSubtitlePopover?: (x: number, y: number) => void
  onOpenCutPopover?: (slotIdx: number, x: number, y: number) => void
  onTestFx?: (slotIdx: number) => void
  onCommitSubtitleEdit?: (slotIdx: number, text: string) => void
}

export const StudioPreviewStage: FC<StudioPreviewStageProps> = ({
  template,
  duration,
  previewSlot,
  prevSlot,
  previewIdx,
  fxReplayNonce = 0,
  activeCue,
  activeSubtitle,
  subStyle,
  time,
  seekVersion = 0,
  isPlaying = false,
  mixSpeed = 1,
  hasOrigAudio = true,
  mixTemplateVol = 80,
  videoLoadError,
  canvasRef,
  voiceRef,
  bgmRef,
  isDraggingSubRef,
  onTogglePlay,
  onUpdateSubtitleDrag,
  hideSubtitles = false,
  onOpenMediaPopover,
  onOpenSubtitlePopover,
  onOpenCutPopover,
  onTestFx,
  onCommitSubtitleEdit,
}) => {
  const [isEditingSub, setIsEditingSub] = useState(false)
  const [draftSub, setDraftSub] = useState('')
  const [isReplayingFx, setIsReplayingFx] = useState(false)
  const subCanceledRef = useRef(false)
  useEffect(() => { setIsEditingSub(false) }, [template.id, previewIdx])
  useEffect(() => {
    if (!fxReplayNonce) return
    setIsReplayingFx(true)
    const tid = window.setTimeout(() => setIsReplayingFx(false), 1100)
    return () => window.clearTimeout(tid)
  }, [fxReplayNonce])

  const isTransitionMoment = Boolean(
    previewSlot && ((time - previewSlot.start_sec >= 0 && time - previewSlot.start_sec < 0.38) || isReplayingFx),
  )
  const transitionBurstClass = isTransitionMoment ? TRANS_FX_CLS[previewSlot?.transition || 'crossfade'] || '' : ''
  const motionClass = (previewSlot?.motionEffect && MOT_CLS[previewSlot.motionEffect]) || ''
  const subFontClass = SUB_FONT_CLS[subStyle.font] || SUB_FONT_CLS.impact
  const subSizeClass = SUB_SIZE_CLS[subStyle.size] || SUB_SIZE_CLS.lg
  const cueGroup = groupCueWordsForPreview(activeSubtitle, time, activeCue, subStyle.wordsPerCue ?? 1)
  const bgOpacity = Math.max(0, Math.min(1, (subStyle.bgAlpha ?? 80) / 100))
  const outlinePx = Math.max(0, subStyle.outlinePx ?? 6)
  const stroke = Math.max(1, Math.round(outlinePx / 3))
  const outlineShadow =
    subStyle.bgMode === 'outline' && outlinePx > 0
      ? `${stroke}px 0 0 #000, -${stroke}px 0 0 #000, 0 ${stroke}px 0 #000, 0 -${stroke}px 0 #000, 0 2px ${outlinePx}px rgba(0,0,0,0.9)`
      : undefined
  const uppercase = subStyle.uppercase ?? true
  const prevBgImg = prevSlot?.reference_frame || (prevSlot?.media_type === 'image' ? prevSlot.media_path : '')
  const slotDur = previewSlot ? Math.max(0.1, Number((previewSlot.end_sec - previewSlot.start_sec).toFixed(1))) : 0
  const isExtractedSource = Boolean(template.audioPath && template.templateDna?.extracted_audio_path && template.audioPath === template.templateDna.extracted_audio_path)

  return (
    <section className="st-stage group">
      {previewSlot && (
        <div
          data-testid="studio-preview-hud"
          className="st-hud absolute top-2.5 left-1/2 -translate-x-1/2 z-30 !bg-black/55 !backdrop-blur-md !text-white/95 !border-white/15 opacity-0 hover:opacity-100 group-hover:opacity-100 focus-within:opacity-100 transition-opacity duration-150"
        >
          <button
            type="button"
            data-testid="studio-hud-fx-btn"
            onClick={(e) => {
              const r = e.currentTarget.getBoundingClientRect()
              onOpenCutPopover?.(previewIdx, r.left, r.bottom + 6)
            }}
            title="Geçiş ve kamera efektini düzenle"
            className="font-semibold text-white/95 hover:text-white cursor-pointer whitespace-nowrap"
          >
            Sahne #{previewIdx + 1} ({slotDur}s)
          </button>
          <button
            type="button"
            data-testid="studio-hud-test-fx"
            aria-label="Efekti Test Et"
            title="Efekti Test Et"
            onClick={() => onTestFx?.(previewIdx)}
            className="st-hud-fx !text-white/95"
          >
            ▶ Efekt
          </button>
        </div>
      )}

      <div className="flex-1 min-h-0 w-full h-full flex items-center justify-center max-w-full">
        <div
          ref={canvasRef}
          data-testid="studio-preview-canvas"
          onContextMenu={(e) => {
            e.preventDefault()
            if (!previewSlot) return
            const r = e.currentTarget.getBoundingClientRect()
            const zone: MediaZone =
              layoutOf(previewSlot) === 'split_vertical' && e.clientY - r.top >= r.height / 2 ? 'b' : 'a'
            onOpenMediaPopover?.(previewIdx, zone, e.clientX, e.clientY)
          }}
          className="st-phone"
        >
          {template.audioPath && <audio key={template.audioPath} ref={voiceRef} src={toSafeAssetUrl(template.audioPath)} preload="auto" />}
          {template.bgmPath && <audio key={template.bgmPath} ref={bgmRef} src={toSafeAssetUrl(template.bgmPath)} loop preload="auto" />}

          {isTransitionMoment && prevSlot && prevSlot.slot_id !== previewSlot?.slot_id && prevBgImg && (
            <div data-testid="studio-prev-slot-layer" className="absolute inset-0 z-[5] pointer-events-none opacity-80">
              <img src={toSafeAssetUrl(prevBgImg)} alt="" aria-hidden="true" className="w-full h-full object-cover" />
            </div>
          )}

          <div
            key={fxReplayNonce}
            data-testid="studio-fx-stage"
            className={`relative z-10 w-full h-full overflow-hidden ${transitionBurstClass}`}
          >
            <div data-testid="studio-mot-stage" onClick={onTogglePlay} className={`relative w-full h-full ${motionClass}`}>
              {videoLoadError && (
                previewSlot?.reference_frame ? (
                  <div className="absolute inset-0 bg-[#07090E] z-0">
                    <img src={toSafeAssetUrl(previewSlot.reference_frame)} alt={previewSlot.label} className="w-full h-full object-cover opacity-80" />
                    <span className="st-ref-tag">
                      Referans Kare • Medya Bekleniyor
                    </span>
                  </div>
                ) : (
                  <div className="st-empty-stage">
                    <AppIcon name="film" className="w-8 h-8 text-slate-200 mb-2" />
                    <span className="text-xs font-bold text-white truncate max-w-[180px]">{previewSlot?.label || template.title}</span>
                    <span className="text-[10px] font-mono text-slate-400">{`${duration}s Temiz İskelet • Medya Bekleniyor`}</span>
                  </div>
                )
              )}

              {previewSlot && (
                <LayoutStage
                  slot={previewSlot}
                  cueText={previewSlot.subtitle ?? activeCue?.text ?? ''}
                  isPlaying={isPlaying}
                  initialRelSec={Math.max(0, time - previewSlot.start_sec)}
                  seekVersion={seekVersion}
                  speed={mixSpeed}
                  hasOrigAudio={hasOrigAudio}
                  mixTemplateVol={isExtractedSource ? 0 : mixTemplateVol}
                />
              )}
            </div>
          </div>

          {subStyle.maskSourceCaption && subStyle.maskMode !== 'none' && (() => {
            const isBoxMask = subStyle.maskMode === 'box'
            const maskCls = isBoxMask ? 'bg-black/90' : subStyle.maskMode === 'blur' ? 'backdrop-blur-xl bg-black/45 rounded-lg' : 'backdrop-blur-2xl bg-[#07090E]/75 rounded-lg'
            return (
              <div
                data-testid="studio-source-caption-mask"
                style={{
                  left: `${subStyle.maskXPct ?? (isBoxMask ? 0 : 10)}%`,
                  width: `${subStyle.maskWPct ?? (isBoxMask ? 100 : 80)}%`,
                  top: `${subStyle.maskYPct ?? subStyle.yPct}%`,
                  height: `${subStyle.maskHeightPct ?? 14}%`,
                  transform: 'translateY(-50%)',
                }}
                className={`absolute pointer-events-none z-15 ${maskCls}`}
              />
            )
          })()}

          {!hideSubtitles && (activeSubtitle || isEditingSub) && (
            <div
              data-testid="studio-subtitle-overlay"
              onClick={(e) => e.stopPropagation()}
              onContextMenu={(e) => {
                e.preventDefault()
                e.stopPropagation()
                onOpenSubtitlePopover?.(e.clientX, e.clientY)
              }}
              onDoubleClick={(e) => {
                e.stopPropagation()
                subCanceledRef.current = false
                setDraftSub(previewSlot?.subtitle ?? activeCue?.text ?? activeSubtitle)
                setIsEditingSub(true)
              }}
              onPointerDown={(e) => {
                if (e.button !== 0 || isEditingSub) return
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
                backgroundColor: subStyle.bgMode === 'box' ? `rgba(0,0,0,${bgOpacity})` : 'transparent',
                textShadow: outlineShadow,
              }}
              title="Sürükle, sağ tıkla veya düzenlemek için çift tıkla"
              className={`group absolute left-1/2 w-[90%] text-center cursor-ns-resize select-none z-20 ${
                subStyle.bgMode === 'box'
                  ? 'px-3 py-1.5 rounded-xl backdrop-blur-xs'
                  : 'bg-transparent'
              }`}
            >
              <button
                type="button"
                aria-label="Altyazı Ayarları"
                title="Altyazı Ayarları"
                onPointerDown={(e) => e.stopPropagation()}
                onClick={(e) => {
                  e.stopPropagation()
                  const r = e.currentTarget.getBoundingClientRect()
                  onOpenSubtitlePopover?.(r.right, r.bottom)
                }}
                className="st-sub-cog"
              >
                ✎
              </button>
              {isEditingSub ? (
                <input
                  data-testid="studio-subtitle-inline-input"
                  autoFocus
                  value={draftSub}
                  onChange={(e) => setDraftSub(e.target.value)}
                  onPointerDown={(e) => e.stopPropagation()}
                  onClick={(e) => e.stopPropagation()}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault()
                      subCanceledRef.current = true
                      onCommitSubtitleEdit?.(previewIdx, draftSub)
                      setIsEditingSub(false)
                    } else if (e.key === 'Escape') {
                      e.preventDefault()
                      e.stopPropagation()
                      subCanceledRef.current = true
                      setIsEditingSub(false)
                    }
                  }}
                  onBlur={() => {
                    if (!subCanceledRef.current) onCommitSubtitleEdit?.(previewIdx, draftSub)
                    setIsEditingSub(false)
                  }}
                  className="st-sub-inp"
                />
              ) : (
                <p className={`leading-snug line-clamp-2 ${subFontClass} ${subSizeClass} normal-case`}>
                  {cueGroup.words.length > 0
                    ? cueGroup.words.map((w, idx) => {
                        const isAct = idx === cueGroup.activeWordIdx
                        const hiCol =
                          subStyle.activeColor && subStyle.activeColor.toUpperCase() !== subStyle.color.toUpperCase()
                            ? subStyle.activeColor
                            : subStyle.color.toUpperCase() === '#FFFFFF'
                              ? '#FFE600'
                              : '#FFFFFF'
                        return (
                          <span key={`${idx}_${w}`}>
                            {idx > 0 ? ' ' : ''}
                            <span
                              data-active-word={isAct ? 'true' : undefined}
                              style={{ color: isAct ? hiCol : subStyle.color }}
                              className={isAct ? 'inline-block scale-105 transition-transform duration-75' : undefined}
                            >
                              {uppercase ? toTrUpper(w) : w}
                            </span>
                          </span>
                        )
                      })
                    : uppercase
                      ? toTrUpper(activeSubtitle)
                      : activeSubtitle}
                </p>
              )}
            </div>
          )}
        </div>
      </div>
    </section>
  )
}
