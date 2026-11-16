import { useEffect, useRef, useState, type FC, type PointerEvent as ReactPointerEvent, type MouseEvent as ReactMouseEvent, type SyntheticEvent } from 'react'
import { clipboardWrite } from '../../lib/clipboard'
import { toSafeAssetUrl } from '../../lib/securityGuard'
import type { SubtitleStyleConfig, TemplateSlotItem } from './ChannelsScreen'
import { StudioHeader } from './studio/StudioHeader'
import { StudioPreviewStage } from './studio/StudioPreviewStage'
import { StudioSceneInspector } from './studio/StudioSceneInspector'
import { StudioTimeline } from './studio/StudioTimeline'
import {
  DEFAULT_MIX,
  DEFAULT_SUB_STYLE,
  ResultPlayer,
  alignSlotsToDuration,
  isSlotFilled,
  resizeSlotDuration,
  resolveTemplateMode,
  splitSlotAtMidpoint,
  type AudioMix,
  type CompatibleViralIdea,
  type ShortsProductionStudioProps,
} from './studio/studioShared'

export { isSlotFilled, resolveTemplateMode, type CompatibleViralIdea }

export const ShortsProductionStudio: FC<ShortsProductionStudioProps> = ({
  template,
  channelName,
  voices,
  topic,
  compatibleIdeas,
  availableTemplates,
  onBindTemplate,
  isScanningIdeas,
  onScanIdeas,
  isAnalyzing,
  isSynthesizingVoice,
  isRendering,
  onTopicChange,
  onBack,
  onUpdate,
  onPickSlotMedia,
  onClearSlotMedia,
  onAnalyze,
  onRegenerateSlot,
  isRegeneratingSlot,
  aiMode,
  aiNotice,
  onSynthesizeVoice,
  onPickBgm,
  sfxPack,
  onRender,
  renderProfile = 'FINAL',
  onRenderProfileChange,
  renderProgress,
  renderStep,
  onCancelRender,
}) => {
  const videoRef = useRef<HTMLVideoElement>(null)
  const voiceRef = useRef<HTMLAudioElement>(null)
  const bgmRef = useRef<HTMLAudioElement>(null)
  const sfxRef = useRef<HTMLAudioElement>(null)
  const lastSfxSlotRef = useRef(-1)
  const timelineRef = useRef<HTMLDivElement>(null)
  const canvasRef = useRef<HTMLDivElement>(null)
  const isDraggingSubRef = useRef(false)
  const isResizingRef = useRef(false)

  const [time, setTime] = useState(0)
  const [isPlaying, setIsPlaying] = useState(false)
  const [isLeftPanelOpen, setIsLeftPanelOpen] = useState(true)
  const [panelWidth, setPanelWidth] = useState(440)
  const [activeLeftTab, setActiveLeftTab] = useState<'script' | 'scenes' | 'style' | 'stats'>('script')
  const [selectedSceneIdx, setSelectedSceneIdx] = useState(0)
  const [slotCountChoice, setSlotCountChoice] = useState<number>(0)
  const [copiedSlotId, setCopiedSlotId] = useState<string | null>(null)
  const [isResultOpen, setIsResultOpen] = useState(false)
  const [slotInstruction, setSlotInstruction] = useState('')

  const mode = resolveTemplateMode(template)
  const baseVideoPath = mode === 'blueprint' ? template.filePath : ''
  const lastRenderedAtRef = useRef(template.renderedAt)
  const [videoLoadError, setVideoLoadError] = useState(!baseVideoPath)

  useEffect(() => {
    if (template.renderedAt && template.renderedAt !== lastRenderedAtRef.current) setIsResultOpen(true)
    lastRenderedAtRef.current = template.renderedAt
  }, [template.renderedAt])

  useEffect(() => {
    setVideoLoadError(!baseVideoPath)
  }, [baseVideoPath])

  const subStyle = template.subtitleStyle ?? DEFAULT_SUB_STYLE
  const updateSubStyle = (patch: Partial<SubtitleStyleConfig>) => onUpdate({ subtitleStyle: { ...subStyle, ...patch } })
  const updateSubtitleDrag = (clientY: number) => {
    if (!canvasRef.current) return
    const r = canvasRef.current.getBoundingClientRect()
    const yPct = Math.round(((clientY - r.top) / Math.max(1, r.height)) * 100)
    updateSubStyle({ yPct: Math.max(10, Math.min(90, yPct)) })
  }

  const duration = template.durationSec ?? 15
  const slots = template.slots ?? []
  const mix: AudioMix = { ...DEFAULT_MIX, ...template.audioMix }
  const activeIdx = slots.findIndex((s) => time >= s.start_sec && time < s.end_sec)
  const activeSlot = activeIdx >= 0 ? slots[activeIdx] : undefined
  const safeSelectedIdx = Math.max(0, Math.min(selectedSceneIdx, Math.max(0, slots.length - 1)))
  const curSlot = slots[safeSelectedIdx] || slots[0]
  const previewIdx = isPlaying ? (activeIdx >= 0 ? activeIdx : safeSelectedIdx) : safeSelectedIdx
  const previewSlot = slots[previewIdx] ?? activeSlot ?? slots[0]

  useEffect(() => {
    if (isPlaying && activeIdx >= 0) setSelectedSceneIdx(activeIdx)
  }, [isPlaying, activeIdx])

  const cues =
    template.subtitleCues && template.subtitleCues.length > 0
      ? template.subtitleCues
      : [
          { index: 1, start_sec: 0, end_sec: Math.min(4, duration), text: template.narrationScript?.slice(0, 50) || 'Kanca' },
          { index: 2, start_sec: Math.min(4, duration), end_sec: Math.min(11, duration), text: template.narrationScript?.slice(50, 120) || 'Gelişme' },
          { index: 3, start_sec: Math.min(11, duration), end_sec: duration, text: template.narrationScript?.slice(120) || 'Sonuç & CTA' },
        ]
  const activeCue = cues.find((c) => time >= c.start_sec && time < c.end_sec)
  const activeSubtitle = activeCue?.text || ''

  const words = (template.narrationScript || '').trim().split(/\s+/).filter(Boolean)
  const wordCount = words.length
  const speechRate = duration > 0 ? Number((wordCount / duration).toFixed(2)) : 0
  const isSpeechFast = speechRate > 2.5
  const speechRateLabel = wordCount === 0 ? 'Metin Yok' : isSpeechFast ? 'Hızlı' : 'İdeal'
  const filledSlotsCount = slots.filter(isSlotFilled).length
  const mediaReadyPercent = slots.length > 0 ? Math.round((filledSlotsCount / slots.length) * 100) : 0
  const isAudioReady = Boolean(template.audioPath)
  const hasOrigAudio = template.hasOriginalAudio ?? true
  const autoDuck = template.autoDucking ?? true

  useEffect(() => {
    if (!isPlaying) return
    const v = videoRef.current
    if (v && !v.paused && !videoLoadError) return
    const timer = setInterval(() => {
      setTime((prev) => {
        const next = prev + 0.1 * mix.speed
        if (next >= duration) {
          if (voiceRef.current) voiceRef.current.currentTime = 0
          if (bgmRef.current && template.bgmPath) bgmRef.current.currentTime = mix.bgm_offset_sec ?? 0
          return 0
        }
        return next
      })
    }, 100)
    return () => clearInterval(timer)
  }, [isPlaying, videoLoadError, duration, mix.speed, mix.bgm_offset_sec, template.bgmPath])

  useEffect(() => {
    for (const el of [videoRef.current, voiceRef.current, bgmRef.current]) {
      if (el) el.playbackRate = mix.speed
    }
    const hasVoice = Boolean(template.audioPath && isPlaying)
    const duckingFactor = autoDuck && hasVoice ? (mix.duck_level ?? 0.2) : 1
    if (videoRef.current) {
      const slotKeepsAudio = activeSlot?.keepTemplateAudio ?? true
      videoRef.current.volume = hasOrigAudio && slotKeepsAudio ? (mix.template / 100) * duckingFactor : 0
    }
    if (voiceRef.current) voiceRef.current.volume = mix.voice / 100
    if (bgmRef.current) bgmRef.current.volume = ((mix.bgm ?? 35) / 100) * duckingFactor
    if (sfxRef.current) sfxRef.current.volume = (mix.sfx ?? 80) / 100
  }, [mix.template, mix.voice, mix.bgm, mix.sfx, mix.duck_level, mix.speed, template.audioPath, autoDuck, hasOrigAudio, activeSlot?.keepTemplateAudio, isPlaying])

  useEffect(() => {
    if (!isPlaying) {
      lastSfxSlotRef.current = -1
      return
    }
    if (activeIdx <= 0 || activeIdx === lastSfxSlotRef.current) return
    lastSfxSlotRef.current = activeIdx
    const sfxName = slots[activeIdx]?.sfx
    if (!sfxName || sfxName === 'none') return
    const hit = sfxPack?.find((item) => item.id === sfxName)
    if (!hit || !sfxRef.current) return
    sfxRef.current.src = toSafeAssetUrl(hit.path)
    sfxRef.current.currentTime = 0
    void sfxRef.current.play().catch(() => {})
  }, [isPlaying, activeIdx, slots, sfxPack])

  const seek = (t: number) => {
    const next = Math.min(Math.max(0, t), duration)
    if (videoRef.current && !videoLoadError) videoRef.current.currentTime = next
    if (voiceRef.current) voiceRef.current.currentTime = next
    if (bgmRef.current && template.bgmPath) bgmRef.current.currentTime = next + (mix.bgm_offset_sec ?? 0)
    setTime(next)
  }

  const selectScene = (idx: number) => {
    if (slots.length === 0) return
    const clamped = Math.max(0, Math.min(idx, slots.length - 1))
    setSelectedSceneIdx(clamped)
    seek(slots[clamped].start_sec)
  }

  const togglePlay = () => {
    const v = videoRef.current
    if (!v || videoLoadError) {
      const next = !isPlaying
      setIsPlaying(next)
      if (next) {
        void voiceRef.current?.play().catch(() => {})
        if (bgmRef.current && template.bgmPath) void bgmRef.current.play().catch(() => {})
      } else {
        voiceRef.current?.pause()
        bgmRef.current?.pause()
      }
      return
    }
    if (v.paused) {
      void v.play().then(() => setIsPlaying(true)).catch(() => setIsPlaying(true))
      void voiceRef.current?.play().catch(() => {})
      if (bgmRef.current && template.bgmPath) void bgmRef.current.play().catch(() => {})
    } else {
      v.pause()
      voiceRef.current?.pause()
      bgmRef.current?.pause()
      setIsPlaying(false)
    }
  }

  const onPointerSeek = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (!timelineRef.current) return
    if (e.type === 'pointermove' && e.buttons !== 1) return
    const r = timelineRef.current.getBoundingClientRect()
    const trackWidth = Math.max(1, r.width - 80)
    const relX = Math.max(0, Math.min(e.clientX - (r.left + 80), trackWidth))
    const nextTime = (relX / trackWidth) * duration
    seek(nextTime)
    const seekIdx = slots.findIndex((s) => nextTime >= s.start_sec && nextTime < s.end_sec)
    if (seekIdx >= 0) setSelectedSceneIdx(seekIdx)
    else if (slots.length > 0 && nextTime >= duration) setSelectedSceneIdx(slots.length - 1)
  }

  const handleResizeStart = (e: ReactMouseEvent) => {
    e.preventDefault()
    isResizingRef.current = true
    const startX = e.clientX
    const startW = panelWidth
    const onMouseMove = (ev: MouseEvent) => {
      if (isResizingRef.current) setPanelWidth(Math.max(320, Math.min(680, startW + (ev.clientX - startX))))
    }
    const onMouseUp = () => {
      isResizingRef.current = false
      window.removeEventListener('mousemove', onMouseMove)
      window.removeEventListener('mouseup', onMouseUp)
    }
    window.addEventListener('mousemove', onMouseMove)
    window.addEventListener('mouseup', onMouseUp)
  }

  const updateSlot = (idx: number, patch: Partial<TemplateSlotItem>) => {
    const nextSlots = [...slots]
    nextSlots[idx] = { ...nextSlots[idx], ...patch }
    onUpdate({ slots: nextSlots })
  }

  const handleVideoLoadedData = (e: SyntheticEvent<HTMLVideoElement>) => {
    setVideoLoadError(false)
    const v = e.currentTarget
    if (v.currentTime === 0) v.currentTime = 0.05
    if (Number.isFinite(v.duration) && v.duration > 1 && (template.durationSec === undefined || template.durationSec === 15)) {
      onUpdate({ durationSec: Math.round(v.duration) })
    }
  }

  return (
    <div className="fixed inset-0 z-40 flex flex-col bg-[#F7F9FC] text-[#07090E] select-none font-sans antialiased" data-testid="shorts-production-studio">
      <StudioHeader
        channelName={channelName} title={template.title} duration={duration} renderedOutputPath={template.renderedOutputPath}
        filledSlotsCount={filledSlotsCount} slotsLength={slots.length} isLeftPanelOpen={isLeftPanelOpen}
        isRendering={isRendering} renderProfile={renderProfile} renderProgress={renderProgress} renderStep={renderStep}
        onBack={onBack} onOpenLeftPanel={() => setIsLeftPanelOpen(true)} onOpenResult={() => setIsResultOpen(true)}
        onRenderProfileChange={onRenderProfileChange} onCancelRender={onCancelRender} onRender={onRender}
      />

      <div className="flex-1 min-h-0 flex relative overflow-hidden">
        {isLeftPanelOpen && (
          <StudioSceneInspector
            panelWidth={panelWidth}
            activeLeftTab={activeLeftTab}
            setActiveLeftTab={setActiveLeftTab}
            onCloseLeftPanel={() => setIsLeftPanelOpen(false)}
            onResizeStart={handleResizeStart}
            template={template}
            channelName={channelName}
            voices={voices}
            availableTemplates={availableTemplates}
            topic={topic}
            compatibleIdeas={compatibleIdeas}
            isScanningIdeas={isScanningIdeas}
            isAnalyzing={isAnalyzing}
            isSynthesizingVoice={isSynthesizingVoice}
            isRegeneratingSlot={isRegeneratingSlot}
            aiMode={aiMode}
            aiNotice={aiNotice}
            duration={duration}
            slots={slots}
            cues={cues}
            curSlot={curSlot}
            safeSelectedIdx={safeSelectedIdx}
            activeIdx={activeIdx}
            slotCountChoice={slotCountChoice}
            setSlotCountChoice={setSlotCountChoice}
            slotInstruction={slotInstruction}
            setSlotInstruction={setSlotInstruction}
            copiedSlotId={copiedSlotId}
            subStyle={subStyle}
            mix={mix}
            mode={mode}
            hasOrigAudio={hasOrigAudio}
            autoDuck={autoDuck}
            wordCount={wordCount}
            speechRate={speechRate}
            isSpeechFast={isSpeechFast}
            speechRateLabel={speechRateLabel}
            mediaReadyPercent={mediaReadyPercent}
            filledSlotsCount={filledSlotsCount}
            isAudioReady={isAudioReady}
            onTopicChange={onTopicChange}
            onScanIdeas={onScanIdeas}
            onAnalyze={onAnalyze}
            onSynthesizeVoice={onSynthesizeVoice}
            onRegenerateSlot={onRegenerateSlot}
            onPickSlotMedia={onPickSlotMedia}
            onClearSlotMedia={onClearSlotMedia}
            onUpdate={onUpdate}
            onUpdateSubStyle={updateSubStyle}
            onSetMix={(patch) => onUpdate({ audioMix: { ...mix, ...patch } })}
            onPickBgm={onPickBgm}
            onAssignSfxAll={() => {
              const chosen = curSlot?.sfx && curSlot.sfx !== 'none' ? curSlot.sfx : 'whoosh'
              onUpdate({ slots: slots.map((s) => (s.start_sec > 0 ? { ...s, sfx: chosen } : s)) })
            }}
            onBindTemplate={onBindTemplate}
            onSelectScene={selectScene}
            onUpdateSlot={updateSlot}
            onSlotSubtitleChange={(slotIdx, newSub) => {
              const nextSlots = slots.map((s, i) => (i === slotIdx ? { ...s, subtitle: newSub } : s))
              const nextCues = nextSlots.map((s, i) => ({ index: i + 1, start_sec: s.start_sec, end_sec: s.end_sec, text: s.subtitle ?? cues[i]?.text ?? '' }))
              onUpdate({
                slots: nextSlots,
                subtitleCues: nextCues,
                narrationScript: nextSlots.map((s, i) => (s.subtitle ?? cues[i]?.text ?? '').trim()).filter(Boolean).join(' '),
              })
            }}
            onNarrationScriptChange={(newNarration) => {
              const sents = newNarration.split(/(?<=[.?!])\s+/).map((s) => s.trim()).filter(Boolean)
              const nextSlots = slots.map((s, i) => ({ ...s, subtitle: sents[i] ?? (i === 0 ? newNarration : '') }))
              const nextCues = nextSlots.map((s, i) => ({ index: i + 1, start_sec: s.start_sec, end_sec: s.end_sec, text: sents[i] ?? (i === 0 ? newNarration : '') }))
              onUpdate({ narrationScript: newNarration, slots: nextSlots, subtitleCues: nextCues })
            }}
            onCopyPrompt={(slotId, promptText) => {
              void clipboardWrite(promptText).catch(() => {})
              setCopiedSlotId(slotId)
              setTimeout(() => setCopiedSlotId(null), 1600)
            }}
            onApplyTransitionAndEffectToAll={() => {
              onUpdate({
                slots: slots.map((s) => ({
                  ...s,
                  transition: curSlot?.transition,
                  motionEffect: curSlot?.motionEffect,
                  keepTemplateAudio: curSlot?.keepTemplateAudio,
                })),
              })
            }}
          />
        )}

        <main className="flex-1 min-w-0 flex flex-col bg-[#F7F9FC] overflow-hidden">
          <StudioPreviewStage
            template={template}
            duration={duration}
            baseVideoPath={baseVideoPath}
            previewSlot={previewSlot}
            previewIdx={previewIdx}
            activeCue={activeCue}
            activeSubtitle={activeSubtitle}
            subStyle={subStyle}
            time={time}
            videoLoadError={videoLoadError}
            canvasRef={canvasRef}
            videoRef={videoRef}
            voiceRef={voiceRef}
            bgmRef={bgmRef}
            sfxRef={sfxRef}
            isDraggingSubRef={isDraggingSubRef}
            onTogglePlay={togglePlay}
            onVideoLoadedData={handleVideoLoadedData}
            onTimeUpdate={(t) => {
              if (t >= duration) seek(0)
              else setTime(t)
            }}
            onVideoError={() => setVideoLoadError(true)}
            onTogglePreviewFit={(idx, nextFit) => updateSlot(idx, { fitMode: nextFit })}
            onUpdateSubtitleDrag={updateSubtitleDrag}
          />

          <StudioTimeline
            timelineRef={timelineRef}
            duration={duration}
            time={time}
            isPlaying={isPlaying}
            slots={slots}
            cues={cues}
            activeCue={activeCue}
            previewIdx={previewIdx}
            safeSelectedIdx={safeSelectedIdx}
            mediaReadyPercent={mediaReadyPercent}
            isAudioReady={isAudioReady}
            hasOrigAudio={hasOrigAudio}
            autoDuck={autoDuck}
            audioPath={template.audioPath}
            bgmPath={template.bgmPath}
            mix={mix}
            onSeek={seek}
            onTogglePlay={togglePlay}
            onSelectScene={selectScene}
            onOpenFxTab={(idx) => {
              setActiveLeftTab('scenes')
              selectScene(idx)
            }}
            onPointerSeek={onPointerSeek}
            onSplitScene={() => onUpdate({ slots: splitSlotAtMidpoint(slots, safeSelectedIdx) })}
            onResizeScene={(d) => {
              const res = resizeSlotDuration(slots, safeSelectedIdx, d)
              onUpdate({ slots: res.slots, durationSec: res.totalDuration })
            }}
            onAlignToAudio={() => onUpdate({ slots: alignSlotsToDuration(slots, duration) })}
          />
        </main>
      </div>

      {isResultOpen && template.renderedOutputPath && (
        <ResultPlayer path={template.renderedOutputPath} title={template.title} onClose={() => setIsResultOpen(false)} />
      )}
    </div>
  )
}
