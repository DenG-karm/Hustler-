import { useEffect, useMemo, useRef, useState, type FC } from 'react'
import { clipboardWrite } from '../../lib/clipboard'
import { listenNativeFileDrop } from '../../lib/ipc'
import { useFlowStore } from '../../store/flowStore'
import { mapTpl, tplApi, type ChannelMediaAsset, type SubtitleStyleConfig, type TemplateSlotItem } from './channelTypes'
import { StudioContextPopover, type StudioPopoverState } from './studio/StudioContextPopover'
import { StudioHeader } from './studio/StudioHeader'
import { StudioPreviewStage } from './studio/StudioPreviewStage'
import { StudioSceneInspector, type StudioRailTab } from './studio/StudioSceneInspector'
import { StudioStitchCanvas } from './studio/StudioStitchCanvas'
import { StudioTimeline } from './studio/StudioTimeline'
import {
  DEFAULT_MIX, DEFAULT_SUB_STYLE, ResultPlayer, addSlotAfter, alignCuesToSlots, alignSlotsToDuration,
  deleteSlotAt, distributeScriptToSlots, duplicateSlotAfter, insertBlankSlotAfter, insertMediaSlotAt,
  isSlotFilled, layoutOf, moveSlot, reorderSlot, resizeSlotDuration, resolveTemplateMode, trimSlotLeft,
  type AudioMix, type CompatibleViralIdea, type ShortsProductionStudioProps,
} from './studio/studioShared'
import { splitSlotAtTime } from './studio/studioSceneHelpers'
import { useStudioPlayback } from './studio/useStudioPlayback'
import { useStudioShortcuts } from './studio/useStudioShortcuts'
import { useStudioUndo } from './studio/useStudioUndo'
import { useTimelineDrag } from './studio/useTimelineDrag'

export { isSlotFilled, resolveTemplateMode, type CompatibleViralIdea }

export const ShortsProductionStudio: FC<ShortsProductionStudioProps> = ({
  template, channelName, channelNiche, initialViewMode = 'nle', voices, topic, compatibleIdeas, availableTemplates, onBindTemplate,
  isScanningIdeas, onScanIdeas, isAnalyzing, isSynthesizingVoice, isRendering, onTopicChange,
  onBack, onUpdate, onPickSlotMedia, onClearSlotMedia, onAnalyze, onRegenerateSlot,
  isRegeneratingSlot, onGenerateSlotImage, isGeneratingSlotImage, aiMode, aiNotice,
  onSynthesizeVoice, onRefreshElevenLabsVoices, onPickBgm, onRender, renderProfile = 'FINAL',
  onRenderProfileChange, renderProgress, renderStep, onCancelRender, channelAssets,
  onAddPoolAsset, onUploadChannelMedia, ttsMode, ttsNotice, produceJob, onAutoFillMedia, isAutoFillingMedia,
  onChatEdit, onStudioChat, onProduceFromChat, onCloneReferenceUrl, initialChatPrompt, isChatEditing,
}) => {
  const [activeLeftTab, setActiveLeftTab] = useState<StudioRailTab | null>(initialViewMode === 'stitch' ? null : 'script')
  const [slotCountChoice, setSlotCountChoice] = useState<number>(0)
  const [copiedSlotId, setCopiedSlotId] = useState<string | null>(null)
  const [slotInstruction, setSlotInstruction] = useState('')
  const [popover, setPopover] = useState<StudioPopoverState | null>(null)
  const [hideSubtitles, setHideSubtitles] = useState(false)
  const [fxReplayNonce, setFxReplayNonce] = useState(0)
  const [timelineZoom, setTimelineZoom] = useState(1)
  const [fileDropSlot, setFileDropSlot] = useState<number | null>(null)
  const [isDeconstructing, setIsDeconstructing] = useState(false)
  const [hasCopiedSlot, setHasCopiedSlot] = useState(false)
  const copiedSlotRef = useRef<TemplateSlotItem | null>(null)

  useEffect(() => { setPopover(null) }, [template.id])

  const mode = resolveTemplateMode(template)
  const subStyle = template.subtitleStyle ?? DEFAULT_SUB_STYLE
  const slots = useMemo(() => template.slots ?? [], [template.slots])
  const duration = Math.max(template.durationSec ?? 15, slots.length > 0 ? Number(slots[slots.length - 1].end_sec || 0) : 0)
  const mix: AudioMix = useMemo(() => ({ ...DEFAULT_MIX, ...template.audioMix }), [template.audioMix])
  const hasOrigAudio = template.hasOriginalAudio ?? true
  const autoDuck = template.autoDucking ?? true

  const { updateWithUndo, undo, redo, canUndo, canRedo } = useStudioUndo(template, onUpdate)
  const pb = useStudioPlayback(
    template, slots, duration, mix, '', hasOrigAudio, autoDuck,
    (nextDur) => onUpdate({ durationSec: nextDur }),
  )

  const curSlot = slots[pb.safeSelectedIdx] || slots[0]
  const previewSlot = slots[pb.previewIdx] ?? (pb.activeIdx >= 0 ? slots[pb.activeIdx] : undefined) ?? slots[0]
  const cues = useMemo(() => (
    template.subtitleCues && template.subtitleCues.length > 0 ? template.subtitleCues : [
      { index: 1, start_sec: 0, end_sec: Math.min(4, duration), text: template.narrationScript?.slice(0, 50) || 'Kanca' },
      { index: 2, start_sec: Math.min(4, duration), end_sec: Math.min(11, duration), text: template.narrationScript?.slice(50, 120) || 'Gelişme' },
      { index: 3, start_sec: Math.min(11, duration), end_sec: duration, text: template.narrationScript?.slice(120) || 'Sonuç & CTA' },
    ]
  ), [template.subtitleCues, template.narrationScript, duration])
  const activeCue =
    cues.find((c) => pb.time >= c.start_sec && pb.time <= c.end_sec + 0.08) ??
    (!pb.isPlaying && cues[0] && pb.time < cues[0].start_sec ? cues[0] : undefined)
  const activeSubtitle = activeCue?.text || ''

  const words = (template.narrationScript || '').trim().split(/\s+/).filter(Boolean)
  const wordCount = words.length
  const speechRate = duration > 0 ? Number((wordCount / duration).toFixed(2)) : 0
  const isSpeechFast = speechRate > 2.5
  const speechRateLabel = wordCount === 0 ? 'Metin Yok' : isSpeechFast ? 'Hızlı' : 'İdeal'
  const filledSlotsCount = slots.filter(isSlotFilled).length
  const mediaReadyPercent = slots.length > 0 ? Math.round((filledSlotsCount / slots.length) * 100) : 0
  const isAudioReady = Boolean(template.audioPath)

  const updateSubStyle = (patch: Partial<SubtitleStyleConfig>) => updateWithUndo({ subtitleStyle: { ...subStyle, ...patch } })
  const updateSubtitleDrag = (clientY: number) => {
    if (!pb.canvasRef.current) return
    const r = pb.canvasRef.current.getBoundingClientRect()
    updateSubStyle({ yPct: Math.max(10, Math.min(90, Math.round(((clientY - r.top) / Math.max(1, r.height)) * 100))) })
  }
  const updateSlot = (idx: number, patch: Partial<TemplateSlotItem>) => {
    const nextSlots = [...slots]
    if (!nextSlots[idx]) return
    nextSlots[idx] = { ...nextSlots[idx], ...patch }
    updateWithUndo({ slots: nextSlots })
  }
  const selectScene = (idx: number) => {
    if (!slots.length) return
    const clamped = Math.max(0, Math.min(idx, slots.length - 1))
    pb.setSelectedSceneIdx(clamped)
    pb.seek(slots[clamped].start_sec)
  }
  const triggerFxPreview = (idx: number) => {
    if (!slots.length) return
    const clamped = Math.max(0, Math.min(idx, slots.length - 1))
    selectScene(clamped)
    setFxReplayNonce((n) => n + 1)
  }
  const prevSlot = pb.previewIdx > 0 ? slots[pb.previewIdx - 1] : undefined
  const splitAt = (idx: number) => {
    const split = splitSlotAtTime(slots, idx, pb.time)
    updateWithUndo({ slots: split, subtitleCues: alignCuesToSlots(split, cues) })
  }
  const resizeAt = (idx: number, deltaSec: number) => {
    const res = resizeSlotDuration(slots, idx, deltaSec)
    updateWithUndo({ slots: res.slots, durationSec: res.totalDuration, subtitleCues: alignCuesToSlots(res.slots, cues) })
  }
  const addAfter = (idx: number) => {
    const added = addSlotAfter(slots, idx)
    updateWithUndo({ slots: added.slots, durationSec: added.totalDuration, subtitleCues: alignCuesToSlots(added.slots, cues) })
    pb.setSelectedSceneIdx(added.newIndex)
  }
  const copySceneAt = (idx: number) => {
    const src = slots[idx]
    if (!src) return
    copiedSlotRef.current = { ...src }
    setHasCopiedSlot(true)
    useFlowStore.getState().addToast({ mode: 'toast', code: 'SCENE_COPIED', title: 'Sahne Kopyalandı', message: `Sahne #${idx + 1} kopyalandı` })
  }
  const dupInto = (idx: number, src: TemplateSlotItem | null | undefined) => {
    if (!src) return
    const dup = duplicateSlotAfter(slots, idx, src)
    updateWithUndo({ slots: dup.slots, durationSec: dup.totalDuration, subtitleCues: alignCuesToSlots(dup.slots, cues) })
    pb.setSelectedSceneIdx(dup.newIndex)
  }
  const pasteSceneAfter = (idx: number) => dupInto(idx, copiedSlotRef.current)
  const duplicateAt = (idx: number) => dupInto(idx, slots[idx])
  const addBlankAfter = (idx: number) => {
    const added = insertBlankSlotAfter(slots, idx, 2.5)
    updateWithUndo({ slots: added.slots, durationSec: added.totalDuration, subtitleCues: alignCuesToSlots(added.slots, cues) })
    pb.setSelectedSceneIdx(added.newIndex)
  }
  const deleteAt = (idx: number) => {
    const del = deleteSlotAt(slots, idx)
    updateWithUndo({ slots: del.slots, durationSec: del.totalDuration, subtitleCues: alignCuesToSlots(del.slots, cues) })
    pb.setSelectedSceneIdx(del.nextIndex)
  }
  const reorderScenes = (fromIdx: number, toIdx: number) => {
    const ro = reorderSlot(slots, fromIdx, toIdx)
    updateWithUndo({ slots: ro.slots, durationSec: ro.totalDuration, subtitleCues: alignCuesToSlots(ro.slots, cues) })
    pb.setSelectedSceneIdx(ro.nextIndex)
  }
  const trimLeftAt = (idx: number, deltaSec: number) => {
    const res = trimSlotLeft(slots, idx, deltaSec)
    updateWithUndo({ slots: res.slots, durationSec: res.totalDuration, subtitleCues: alignCuesToSlots(res.slots, cues) })
  }
  const assignPoolMediaAt = (slotIdx: number, asset: ChannelMediaAsset) => {
    updateSlot(slotIdx, { media_path: asset.file_path, media_type: asset.asset_kind === 'broll_video' ? 'video' : 'image' })
    pb.setSelectedSceneIdx(slotIdx)
  }
  const insertPoolMediaAt = (insertIdx: number, asset: ChannelMediaAsset) => {
    const ins = insertMediaSlotAt(slots, insertIdx, asset.file_path, asset.asset_kind === 'broll_video' ? 'video' : 'image', asset.label)
    updateWithUndo({ slots: ins.slots, durationSec: ins.totalDuration, subtitleCues: alignCuesToSlots(ins.slots, cues) })
    pb.setSelectedSceneIdx(ins.newIndex)
  }
  const resizeCueEnd = (cueIdx: number, nextEndSec: number) => {
    const nextCues = cues.map((c, i) => (i === cueIdx ? { ...c, end_sec: Math.max(c.start_sec + 0.5, Math.min(duration, Number(nextEndSec.toFixed(1)))) } : c))
    updateWithUndo({ subtitleCues: nextCues })
  }
  const setBgmOffset = (offsetSec: number) => {
    updateWithUndo({ audioMix: { ...mix, bgm_offset_sec: Math.max(0, Math.min(60, Number(offsetSec.toFixed(1)))) } })
  }
  const tlDrag = useTimelineDrag({
    timelineRef: pb.timelineRef, scrollRef: pb.timelineScrollRef, slots, duration,
    onSelectScene: selectScene, onReorderScene: reorderScenes, onAssignPoolMedia: assignPoolMediaAt, onInsertPoolMedia: insertPoolMediaAt,
  })
  const dropCtxRef = useRef({ slots, safeSelectedIdx: pb.safeSelectedIdx, onUploadChannelMedia, updateWithUndo })
  dropCtxRef.current = { slots, safeSelectedIdx: pb.safeSelectedIdx, onUploadChannelMedia, updateWithUndo }
  useEffect(() => {
    let active = true
    let unlisten: (() => void) | null = null
    void listenNativeFileDrop((ev) => {
      const slotAt = (x: number, y: number): number | null => {
        const el = typeof document.elementFromPoint === 'function' ? document.elementFromPoint(x, y)?.closest<HTMLElement>('[data-slot-idx]') : null
        const n = el ? Number(el.dataset.slotIdx) : NaN
        return Number.isInteger(n) && n >= 0 ? n : null
      }
      if (ev.type === 'enter' || ev.type === 'over') { setFileDropSlot(slotAt(ev.x, ev.y)); return }
      if (ev.type === 'leave') { setFileDropSlot(null); return }
      setFileDropSlot(null)
      const { slots: curSlots, safeSelectedIdx: curIdx, onUploadChannelMedia: uploadFn, updateWithUndo: commit } = dropCtxRef.current
      if (!uploadFn || !ev.paths.length) return
      const audioFile = ev.paths.find((p) => /\.(mp3|wav|m4a)$/i.test(p))
      if (audioFile) {
        void uploadFn(audioFile).then((up) => { if (up) commit({ bgmPath: up.storedPath }) })
        return
      }
      const mediaFile = ev.paths.find((p) => /\.(png|jpe?g|webp|mp4|mov|webm)$/i.test(p))
      if (!mediaFile || !curSlots.length) return
      const targetIdx = Math.min(slotAt(ev.x, ev.y) ?? curIdx, curSlots.length - 1)
      const isVid = /\.(mp4|mov|webm)$/i.test(mediaFile)
      void uploadFn(mediaFile).then((up) => {
        if (!up) return
        const next = dropCtxRef.current.slots.map((s, i) => (i === targetIdx ? { ...s, media_path: up.storedPath, media_type: (isVid ? 'video' : 'image') as 'video' | 'image' } : s))
        commit({ slots: next })
      })
    }).then((fn) => { if (active) unlisten = fn; else fn() })
    return () => { active = false; unlisten?.() }
  }, [])
  const commitSlotSubtitle = (slotIdx: number, newSub: string) => {
    const nextSlots = slots.map((s, i) => (i === slotIdx ? { ...s, subtitle: newSub } : s))
    updateWithUndo({
      slots: nextSlots,
      subtitleCues: alignCuesToSlots(nextSlots, cues),
      narrationScript: nextSlots.map((s, i) => (s.subtitle ?? cues[i]?.text ?? '').trim()).filter(Boolean).join(' '),
    })
  }
  const brollPool = (channelAssets ?? []).filter((a) => a.asset_kind === 'broll_video' || a.asset_kind === 'broll_image')
  const fillEmptyScenes = () => {
    if (!brollPool.length) return
    let p = 0
    const nextA = () => brollPool[p++ % brollPool.length]
    const nextSlots = slots.map((s) => {
      let u = s
      if (!u.media_path) { const a = nextA(); u = { ...u, media_path: a.file_path, media_type: a.asset_kind === 'broll_video' ? 'video' : 'image' } }
      if (layoutOf(u) === 'split_vertical' && !u.media_path_b) { const b = nextA(); u = { ...u, media_path_b: b.file_path, media_type_b: b.asset_kind === 'broll_video' ? 'video' : 'image' } }
      return u
    })
    updateWithUndo({ slots: nextSlots })
  }
  const alignToAudio = () => {
    const realDur = pb.getActualVoiceDuration()
    const aligned = alignSlotsToDuration(slots, realDur)
    updateWithUndo({ slots: aligned, durationSec: realDur, subtitleCues: alignCuesToSlots(aligned, cues) })
  }
  const handleDeconstructVideo = async () => {
    if (isDeconstructing || !template.filePath) return
    setIsDeconstructing(true)
    try {
      const res = await tplApi('POST', template.channelId, `/${template.id}/deconstruct`)
      const rawTpl = (res?.body as { template?: Record<string, unknown> } | undefined)?.template
      if (res && res.status < 400 && rawTpl) {
        const m = mapTpl(rawTpl, template.channelId, duration)
        updateWithUndo({
          durationSec: m.durationSec, slots: m.slots, narrationScript: m.narrationScript,
          subtitleCues: m.subtitleCues, hasOriginalAudio: m.hasOriginalAudio,
          templateDna: m.templateDna, subtitleStyle: m.subtitleStyle,
        })
      }
    } finally { setIsDeconstructing(false) }
  }

  useStudioShortcuts({
    hasPopover: Boolean(popover),
    onClosePopover: () => setPopover(null),
    onTogglePlay: pb.togglePlay,
    onUndo: undo,
    onRedo: redo,
    onCopyScene: () => copySceneAt(pb.safeSelectedIdx),
    onPasteScene: () => pasteSceneAfter(pb.safeSelectedIdx),
    onDuplicateScene: () => duplicateAt(pb.safeSelectedIdx),
    onPrevScene: () => selectScene(pb.safeSelectedIdx - 1),
    onNextScene: () => selectScene(pb.safeSelectedIdx + 1),
    onSeekBy: (d) => pb.seek(pb.time + d),
    onSplitScene: () => splitAt(pb.safeSelectedIdx),
    onDeleteScene: () => deleteAt(pb.safeSelectedIdx),
    onResizeScene: (d) => resizeAt(pb.safeSelectedIdx, d),
    onSeekHome: () => pb.seek(0),
    onToggleShortcuts: () => setPopover((p) => (p?.kind === 'shortcuts' ? null : { kind: 'shortcuts', x: (typeof window !== 'undefined' ? window.innerWidth : 1280) - 310, y: 56 })),
  })

  const actMap = {
    onCloseLeft: () => setActiveLeftTab(null),
    onOpenResult: () => pb.setIsResultOpen(true),
    onFillEmpty: fillEmptyScenes,
    onSelect: selectScene,
    onUpdateSlot: updateSlot,
    onScriptChange: (narrationScript: string) => updateWithUndo({ narrationScript }),
    onDistribute: () => { const d = distributeScriptToSlots(slots, template.narrationScript || ''); updateWithUndo({ slots: d.slots, subtitleCues: d.cues }) },
    onAdd: () => addAfter(pb.safeSelectedIdx),
    onDelete: () => deleteAt(pb.safeSelectedIdx),
    onMove: (dir: -1 | 1) => { const mv = moveSlot(slots, pb.safeSelectedIdx, dir); updateWithUndo({ slots: mv.slots, durationSec: mv.totalDuration, subtitleCues: alignCuesToSlots(mv.slots, cues) }); pb.setSelectedSceneIdx(mv.nextIndex) },
    onCopyPrompt: (slotId: string, promptText: string) => { void clipboardWrite(promptText).catch(() => {}); setCopiedSlotId(slotId); setTimeout(() => setCopiedSlotId(null), 1600) },
    onDeconstruct: () => void handleDeconstructVideo(),
    onCommitSub: commitSlotSubtitle,
    onUpdateSubStyle: updateSubStyle,
    onRefreshVoices: () => onRefreshElevenLabsVoices?.() ?? Promise.resolve(),
  }
  const actRef = useRef(actMap)
  actRef.current = actMap
  const stableActs = useMemo(() => ({
    onCloseLeft: () => actRef.current.onCloseLeft(),
    onOpenResult: () => actRef.current.onOpenResult(),
    onFillEmpty: () => actRef.current.onFillEmpty(),
    onSelect: (idx: number) => actRef.current.onSelect(idx),
    onUpdateSlot: (idx: number, p: Partial<TemplateSlotItem>) => actRef.current.onUpdateSlot(idx, p),
    onScriptChange: (txt: string) => actRef.current.onScriptChange(txt),
    onDistribute: () => actRef.current.onDistribute(),
    onAdd: () => actRef.current.onAdd(),
    onDelete: () => actRef.current.onDelete(),
    onMove: (dir: -1 | 1) => actRef.current.onMove(dir),
    onCopyPrompt: (sid: string, txt: string) => actRef.current.onCopyPrompt(sid, txt),
    onDeconstruct: () => actRef.current.onDeconstruct(),
    onCommitSub: (idx: number, s: string) => actRef.current.onCommitSub(idx, s),
    onUpdateSubStyle: (p: Partial<SubtitleStyleConfig>) => actRef.current.onUpdateSubStyle(p),
    onRefreshVoices: () => actRef.current.onRefreshVoices(),
  }), [])

  const applyEditTpl = (t?: typeof template) => {
    if (t) updateWithUndo({ slots: t.slots, subtitleStyle: t.subtitleStyle, subtitleCues: t.subtitleCues, narrationScript: t.narrationScript, templateDna: t.templateDna, audioPath: t.audioPath, durationSec: t.durationSec })
  }
  const handleChatEdit = onChatEdit ? async (instruction: string, chatMode: 'balanced' | 'fast' | 'deep') => {
    const res = await onChatEdit(instruction, chatMode)
    applyEditTpl(res?.template)
    return res
  } : undefined
  const handleStudioChat = onStudioChat ? async (msg: string, hist: { role: 'user' | 'director'; text: string }[], m: 'balanced' | 'fast' | 'deep') => {
    const res = await onStudioChat(msg, hist, m)
    if (res?.editResult?.template) applyEditTpl(res.editResult.template)
    return res
  } : undefined

  const inspectorNode = (
    <StudioSceneInspector
      panelWidth={pb.panelWidth} activeLeftTab={activeLeftTab} setActiveLeftTab={setActiveLeftTab}
      onCloseLeftPanel={stableActs.onCloseLeft} onResizeStart={pb.handleResizeStart} onResetLeftWidth={pb.resetLeftWidth}
      template={template} channelName={channelName} voices={voices} channelAssets={channelAssets}
      onAddPoolAsset={onAddPoolAsset} onPickSlotMedia={onPickSlotMedia}
      onFillEmptyScenes={stableActs.onFillEmpty} topic={topic} compatibleIdeas={compatibleIdeas}
      isScanningIdeas={isScanningIdeas} isAnalyzing={isAnalyzing} isSynthesizingVoice={isSynthesizingVoice}
      isRegeneratingSlot={isRegeneratingSlot} onGenerateSlotImage={onGenerateSlotImage} isGeneratingSlotImage={isGeneratingSlotImage}
      aiMode={aiMode} aiNotice={aiNotice} ttsMode={ttsMode} ttsNotice={ttsNotice} duration={duration} slots={slots} cues={cues}
      curSlot={curSlot} safeSelectedIdx={pb.safeSelectedIdx}
      slotCountChoice={slotCountChoice} setSlotCountChoice={setSlotCountChoice}
      slotInstruction={slotInstruction} setSlotInstruction={setSlotInstruction} copiedSlotId={copiedSlotId}
      subStyle={subStyle} mode={mode} hasOrigAudio={hasOrigAudio}
      wordCount={wordCount} speechRate={speechRate} isSpeechFast={isSpeechFast} speechRateLabel={speechRateLabel}
      mediaReadyPercent={mediaReadyPercent} filledSlotsCount={filledSlotsCount} isAudioReady={isAudioReady}
      onTopicChange={onTopicChange} onScanIdeas={onScanIdeas} onAnalyze={onAnalyze}
      onSynthesizeVoice={onSynthesizeVoice} onRefreshElevenLabsVoices={onRefreshElevenLabsVoices ? stableActs.onRefreshVoices : undefined} onRegenerateSlot={onRegenerateSlot} onUpdate={updateWithUndo}
      onSelectScene={stableActs.onSelect} onUpdateSlot={stableActs.onUpdateSlot} onNarrationScriptChange={stableActs.onScriptChange}
      onDistributeScript={stableActs.onDistribute} onAddScene={stableActs.onAdd} onDeleteScene={stableActs.onDelete}
      onMoveScene={stableActs.onMove} onCopyPrompt={stableActs.onCopyPrompt}
      onStartPoolDrag={tlDrag.startPoolDrag} consumeJustDragged={tlDrag.consumeJustDragged} isDeconstructing={isDeconstructing}
      onDeconstructVideo={stableActs.onDeconstruct} onCommitSubtitleEdit={stableActs.onCommitSub} onUpdateSubStyle={stableActs.onUpdateSubStyle}
    />
  )
  const previewNode = (
    <StudioPreviewStage
      template={template} duration={duration} previewSlot={previewSlot} prevSlot={prevSlot}
      previewIdx={pb.previewIdx} fxReplayNonce={fxReplayNonce} activeCue={activeCue} activeSubtitle={activeSubtitle} subStyle={subStyle}
      time={pb.time} seekVersion={pb.seekVersion} isPlaying={pb.isPlaying} mixSpeed={mix.speed} hasOrigAudio={hasOrigAudio} mixTemplateVol={mix.template} videoLoadError={pb.videoLoadError}
      canvasRef={pb.canvasRef} voiceRef={pb.voiceRef} bgmRef={pb.bgmRef}
      isDraggingSubRef={pb.isDraggingSubRef} onTogglePlay={pb.togglePlay}
      onUpdateSubtitleDrag={updateSubtitleDrag} hideSubtitles={hideSubtitles}
      onOpenMediaPopover={(slotIdx, zone, x, y) => setPopover({ kind: 'media', x, y, slotIdx, zone })}
      onOpenSubtitlePopover={(x, y) => setPopover({ kind: 'subtitle', x, y })}
      onOpenCutPopover={(slotIdx, x, y) => setPopover({ kind: 'cut', x, y, slotIdx })}
      onTestFx={(idx) => triggerFxPreview(idx)}
      onCommitSubtitleEdit={commitSlotSubtitle}
    />
  )
  const timelineNode = (
    <StudioTimeline
      timelineRef={pb.timelineRef} scrollRef={pb.timelineScrollRef} timelineHeight={pb.timelineHeight} zoom={timelineZoom} onZoomChange={setTimelineZoom}
      duration={duration} time={pb.time} isPlaying={pb.isPlaying}
      slots={slots} cues={cues} activeCue={activeCue} previewIdx={pb.previewIdx} safeSelectedIdx={pb.safeSelectedIdx}
      mediaReadyPercent={mediaReadyPercent} isAudioReady={isAudioReady} hasOrigAudio={false} autoDuck={autoDuck}
      audioPath={template.audioPath} extractedAudioPath={template.templateDna?.extracted_audio_path} bgmPath={template.bgmPath}
      waveformPeaks={template.templateDna?.waveform_peaks ?? (Array.isArray(template.templateDna?.audio_profile?.waveform_peaks) ? (template.templateDna?.audio_profile?.waveform_peaks as number[]) : undefined)}
      mix={mix} ttsMode={ttsMode} voiceDurationSec={pb.getActualVoiceDuration()}
      hideSubtitles={hideSubtitles} mutedTracks={pb.mutedTracks}
      onSeek={pb.seek} onTogglePlay={pb.togglePlay} onSelectScene={selectScene} onOpenFxTab={selectScene}
      onTriggerFxPreview={(idx) => triggerFxPreview(idx)}
      onPointerSeek={pb.onPointerSeek} onResizeSceneAt={resizeAt}
      onTrimLeftAt={trimLeftAt} onReorderScene={reorderScenes}
      onResizeCueEnd={resizeCueEnd} onSetBgmOffset={setBgmOffset}
      visualTrackRef={tlDrag.visualTrackRef} dragState={tlDrag.dragState}
      isPointerBusyRef={tlDrag.isPointerBusyRef} onStartClipDrag={tlDrag.startClipDrag}
      consumeJustDragged={tlDrag.consumeJustDragged} fileDropHoverSlot={fileDropSlot}
      onToggleHideSubtitles={() => setHideSubtitles((h) => !h)} onToggleMuteTrack={pb.toggleMuteTrack}
      onOpenPopover={setPopover}
    />
  )

  return (
    <div className="st-studio font-sans antialiased" data-testid="shorts-production-studio">
      {initialViewMode === 'stitch' ? (
        <StudioStitchCanvas
          template={template} availableTemplates={availableTemplates} channelName={channelName} channelNiche={channelNiche}
          topic={topic} slots={slots} duration={duration} time={pb.time} subStyle={subStyle} isPlaying={pb.isPlaying}
          isAudioReady={isAudioReady} isAnalyzing={isAnalyzing} isRendering={isRendering} renderProfile={renderProfile}
          renderProgress={renderProgress} renderStep={renderStep} renderedOutputPath={template.renderedOutputPath}
          canUndo={canUndo} canRedo={canRedo} activePanel={activeLeftTab} onSetActivePanel={setActiveLeftTab} onSelectScene={selectScene}
          onTogglePlay={pb.togglePlay} onTopicChange={onTopicChange} onAnalyze={onAnalyze} onBack={onBack}
          onSelectTemplate={onBindTemplate} onUndo={undo} onRedo={redo} onRenderProfileChange={onRenderProfileChange}
          onCancelRender={onCancelRender} onRender={onRender} onOpenResult={stableActs.onOpenResult}
          produceJob={produceJob} onAutoFillMedia={onAutoFillMedia} isAutoFillingMedia={isAutoFillingMedia}
          onChatEdit={handleChatEdit} onStudioChat={handleStudioChat} onProduceFromChat={onProduceFromChat} onCloneReferenceUrl={onCloneReferenceUrl} initialChatPrompt={initialChatPrompt} isChatEditing={isChatEditing}
          previewNode={previewNode} timelineNode={timelineNode} inspectorNode={inspectorNode}
        />
      ) : (
        <>
          <StudioHeader title={template.title} templateId={template.id} availableTemplates={availableTemplates} duration={duration} renderedOutputPath={template.renderedOutputPath} isRendering={isRendering} canUndo={canUndo} canRedo={canRedo} renderProfile={renderProfile} renderProgress={renderProgress} renderStep={renderStep} onBack={onBack} onBindTemplate={onBindTemplate} onOpenResult={stableActs.onOpenResult} onUndo={undo} onRedo={redo} onRenderProfileChange={onRenderProfileChange} onCancelRender={onCancelRender} onRender={onRender} />
          <div className="st-studio-body">{inspectorNode}<main className="st-main">{previewNode}</main></div>
          <div data-testid="studio-timeline-resizer" onMouseDown={pb.handleTimelineResizeStart} onDoubleClick={pb.resetTimelineHeight} title="Zaman çizelgesi yüksekliğini ayarla (Çift tıkla: Sıfırla)" className="st-resizer w-full" />
          {timelineNode}
        </>
      )}

      {tlDrag.dragState && (
        <div data-testid="timeline-drag-ghost" style={{ left: `${tlDrag.dragState.x + 12}px`, top: `${tlDrag.dragState.y + 12}px` }} className="st-drag-ghost">
          {tlDrag.dragState.kind === 'pool' && tlDrag.dragState.mode === 'insert' ? `+ Ekle: ${tlDrag.dragState.label}` : tlDrag.dragState.kind === 'pool' && tlDrag.dragState.mode === 'replace' ? `Değiştir: ${tlDrag.dragState.label}` : tlDrag.dragState.label}
        </div>
      )}

      <StudioContextPopover
        popover={popover} template={template} slots={slots} voices={voices} subStyle={subStyle} mix={mix}
        mode={mode} hasOrigAudio={hasOrigAudio} autoDuck={autoDuck} ttsMode={ttsMode} ttsNotice={ttsNotice}
        isSynthesizingVoice={isSynthesizingVoice} isGeneratingSlotImage={isGeneratingSlotImage} channelAssets={channelAssets}
        onClose={() => setPopover(null)} onUpdate={updateWithUndo} onUpdateSubStyle={updateSubStyle}
        onSetMix={(patch) => updateWithUndo({ audioMix: { ...mix, ...patch } })} onUpdateSlot={updateSlot}
        onPickSlotMedia={onPickSlotMedia} onClearSlotMedia={onClearSlotMedia} onGenerateSlotImage={onGenerateSlotImage}
        onAddPoolAsset={onAddPoolAsset}
        onApplyAllTransitions={(idx) => { const src = slots[idx]; updateWithUndo({ slots: slots.map((s) => ({ ...s, transition: src?.transition, motionEffect: src?.motionEffect, keepTemplateAudio: src?.keepTemplateAudio })) }) }}
        onSplitSceneAt={splitAt} onAddSceneAfter={addBlankAfter}
        onCopySceneAt={copySceneAt} onPasteSceneAfter={pasteSceneAfter} onDuplicateSceneAt={duplicateAt} hasCopiedSlot={hasCopiedSlot}
        onResizeSceneAt={resizeAt} onDeleteSceneAt={deleteAt}
        onSynthesizeVoice={onSynthesizeVoice} onPickBgm={onPickBgm} onAlignToAudio={alignToAudio}
        onSwitchPopover={setPopover} onTestFx={triggerFxPreview}
        timelineZoom={timelineZoom} onSetTimelineZoom={setTimelineZoom} onResetTimelineHeight={pb.resetTimelineHeight} currentTime={pb.time}
      />

      {pb.isResultOpen && template.renderedOutputPath && (
        <ResultPlayer path={template.renderedOutputPath} title={template.title} renderedAt={template.renderedAt} channelId={template.channelId} templateId={template.id} initialPublishPack={template.templateDna?.publish_pack} onClose={() => pb.setIsResultOpen(false)} />
      )}
    </div>
  )
}
