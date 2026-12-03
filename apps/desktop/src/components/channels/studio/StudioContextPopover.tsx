import { useEffect, useRef, type FC } from 'react'
import type { ChannelMediaAsset, ChannelShortsTemplate, MediaZone, SubtitleStyleConfig, TemplateMode, TemplateSlotItem, TtsMode } from '../channelTypes'
import { StudioMediaPoolSelect } from './StudioMediaPoolSelect'
import { StudioSubtitleEditor } from './StudioSubtitleEditor'
import {
  ACT_CYAN, INP, LAYOUTS, LBL, MOTIONS, SUB_BTN,
  TRANSITIONS, baseName, layoutOf, useTtsPreview, type AudioMix,
} from './studioShared'

export type StudioPopoverState =
  | { kind: 'media'; x: number; y: number; slotIdx: number; zone: MediaZone }
  | { kind: 'subtitle'; x: number; y: number }
  | { kind: 'cut'; x: number; y: number; slotIdx: number }
  | { kind: 'clip'; x: number; y: number; slotIdx: number }
  | { kind: 'audio'; x: number; y: number }
  | { kind: 'timeline'; x: number; y: number }
  | { kind: 'shortcuts'; x: number; y: number }

export function clampPopoverPos(x: number, y: number, w = 290, h = 380): { left: number; top: number } {
  const vw = typeof window !== 'undefined' ? window.innerWidth || 1280 : 1280
  const vh = typeof window !== 'undefined' ? window.innerHeight || 800 : 800
  return { left: Math.max(8, Math.min(x, vw - w - 8)), top: Math.max(8, Math.min(y, vh - h - 8)) }
}

interface StudioContextPopoverProps {
  popover: StudioPopoverState | null
  template: ChannelShortsTemplate
  slots: TemplateSlotItem[]
  voices: { voice_id: string; name: string }[]
  subStyle: SubtitleStyleConfig
  mix: AudioMix
  mode: TemplateMode
  hasOrigAudio: boolean
  autoDuck: boolean
  ttsMode?: TtsMode
  ttsNotice?: string
  isSynthesizingVoice?: boolean
  isGeneratingSlotImage?: boolean
  channelAssets?: ChannelMediaAsset[]
  onClose: () => void
  onUpdate: (patch: Partial<ChannelShortsTemplate>) => void
  onUpdateSubStyle: (patch: Partial<SubtitleStyleConfig>) => void
  onSetMix: (patch: Partial<AudioMix>) => void
  onUpdateSlot: (idx: number, patch: Partial<TemplateSlotItem>) => void
  onPickSlotMedia: (idx: number, zone: MediaZone) => void
  onClearSlotMedia: (idx: number, zone: MediaZone) => void
  onGenerateSlotImage?: (idx: number, prompt?: string, zone?: MediaZone) => Promise<void>
  onAddPoolAsset?: (kind: 'broll_video' | 'broll_image' | 'bgm') => void
  onApplyAllTransitions: (idx: number) => void
  onSplitSceneAt: (idx: number) => void
  onAddSceneAfter: (idx: number) => void
  onCopySceneAt?: (idx: number) => void
  onPasteSceneAfter?: (idx: number) => void
  onDuplicateSceneAt?: (idx: number) => void
  hasCopiedSlot?: boolean
  onResizeSceneAt: (idx: number, deltaSec: number) => void
  onDeleteSceneAt: (idx: number) => void
  onSynthesizeVoice?: () => void
  onPickBgm?: () => void
  onAlignToAudio?: () => void
  onSwitchPopover?: (next: StudioPopoverState) => void
  onTestFx?: (idx: number) => void
  timelineZoom?: number
  onSetTimelineZoom?: (z: number) => void
  onResetTimelineHeight?: () => void
  currentTime?: number
}

const SHORTCUT_LIST: readonly [string, string][] = [
  ['Space', 'Oynat / Duraklat'],
  ['Ctrl+Z / Ctrl+Y', 'Geri Al / Yinele'],
  ['Ctrl+C / Ctrl+V', 'Sahneyi Kopyala / Yapıştır'],
  ['Ctrl+D', 'Seçili Sahneyi Çoğalt'],
  ['← / →', 'Önceki / Sonraki Sahne'],
  ['Shift + ← / →', '-1sn / +1sn Sar'],
  ['S', 'Seçili Sahneyi Böl'],
  ['Del / Backspace', 'Seçili Sahneyi Sil'],
  ['[ / ]', '-0.5sn / +0.5sn'],
  ['Home', 'Başa Sar (0:00)'],
  ['Esc', 'Açık Menüyü Kapat'],
]

export const StudioContextPopover: FC<StudioContextPopoverProps> = (props) => {
  const { popover, template, slots, voices, subStyle, mix, onClose } = props
  const popRef = useRef<HTMLDivElement>(null)
  const previewVoiceId = template.voiceId || voices[0]?.voice_id || 'edge:tr-TR-EmelNeural'
  const { previewBusy, previewPlaying, previewWarn, togglePreview } = useTtsPreview(previewVoiceId, template.voiceSettings)

  useEffect(() => {
    if (!popover) return
    const onDown = (e: MouseEvent) => {
      if (popRef.current && e.target instanceof Node && !popRef.current.contains(e.target)) onClose()
    }
    window.addEventListener('mousedown', onDown)
    return () => window.removeEventListener('mousedown', onDown)
  }, [popover, onClose])

  if (!popover) return null
  const pos = clampPopoverPos(popover.x, popover.y, 290, 440)

  const slotIdx = 'slotIdx' in popover ? popover.slotIdx : 0
  const slot = slots[slotIdx]
  const upSlot = (p: Partial<TemplateSlotItem>) => props.onUpdateSlot(slotIdx, p)
  const actClose = (fn?: () => void) => () => { fn?.(); onClose() }
  const canSplitAtCursor = Boolean(
    slot &&
    props.currentTime !== undefined &&
    props.currentTime >= slot.start_sec + 0.5 &&
    props.currentTime <= slot.end_sec - 0.5,
  )
  const titles: Record<StudioPopoverState['kind'], string> = {
    media: slot && layoutOf(slot) === 'split_vertical' ? `Sahne Medyası (${popover.kind === 'media' && popover.zone === 'b' ? 'Alt B' : 'Üst A'})` : 'Sahne Medyası',
    subtitle: 'Altyazı Ayarları',
    cut: `Kesim #${slotIdx + 1} • Geçiş & Kamera`,
    clip: `Sahne #${slotIdx + 1}: ${slot?.label || 'Klip'}`,
    audio: 'Ses Mikseri & TTS',
    timeline: 'Zaman Çizelgesi İşlemleri',
    shortcuts: 'Klavye Kısayolları',
  }

  return (
    <div ref={popRef} data-testid="studio-context-popover" data-popover-kind={popover.kind} style={pos} onMouseDown={(e) => e.stopPropagation()} className="st-pop space-y-2.5">
      <div className="st-pop-hdr">
        <span className={LBL}>{titles[popover.kind]}</span>
        <button type="button" onClick={onClose} aria-label="Menüyü Kapat" className="st-pop-x">×</button>
      </div>

      {popover.kind === 'media' && slot && (() => {
        const z = popover.zone
        const hasPath = Boolean(z === 'b' ? slot.media_path_b : slot.media_path)
        return (
          <div className="st-pop-sp">
            <div className="st-g2 gap-1.5">
              <button type="button" onClick={() => props.onPickSlotMedia(slotIdx, z)} className="st-pop-btn">Medya Değiştir</button>
              {props.onGenerateSlotImage && (
                <button type="button" disabled={Boolean(props.isGeneratingSlotImage)} onClick={() => void props.onGenerateSlotImage?.(slotIdx, slot.prompt || '', z)} className="st-pop-btn">
                  <span aria-hidden="true">✦</span><span>{props.isGeneratingSlotImage ? 'Üretiliyor...' : 'AI Görsel Üret'}</span>
                </button>
              )}
            </div>
            <StudioMediaPoolSelect
              assets={props.channelAssets} kinds={['broll_video', 'broll_image']} placeholder="Havuzdan Seç"
              onAddPoolAsset={props.onAddPoolAsset}
              onSelectAsset={(a) => upSlot(z === 'b'
                ? { media_path_b: a.file_path, media_type_b: a.asset_kind === 'broll_video' ? 'video' : 'image' }
                : { media_path: a.file_path, media_type: a.asset_kind === 'broll_video' ? 'video' : 'image' })}
            />
            <div className="st-g3">
              {LAYOUTS.map(([val]) => (
                <button key={val} type="button" onClick={() => upSlot({ layout: val })} className={`st-opt py-1 px-1 text-[10px] ${layoutOf(slot) === val ? ACT_CYAN : ''}`}>
                  {val === 'fullscreen' ? 'Tam 9:16' : val === 'split_vertical' ? '50/50 Split' : 'Cam Kart'}
                </button>
              ))}
            </div>
            <div className="st-g2">
              {([['cover', 'Dolgu'], ['contain', 'Sığdır']] as const).map(([f, lbl]) => (
                <button key={f} type="button" onClick={() => upSlot({ fitMode: f })} className={`st-chip text-[10px] ${(slot.fitMode || 'cover') === f ? 'st-chip-on' : ''}`}>{lbl}</button>
              ))}
            </div>
            <div className="st-g3">
              {([['Sol (%15)', 15], ['Orta (%50)', 50], ['Sağ (%85)', 85]] as const).map(([lbl, cx]) => (
                <button key={cx} type="button" onClick={() => upSlot({ cropX: cx })} className={`st-opt py-1 text-[10px] ${(slot.cropX ?? 50) === cx ? ACT_CYAN : ''}`}>{lbl}</button>
              ))}
            </div>
            {props.onSwitchPopover && (
              <div className="st-g2 gap-1.5">
                <button type="button" onClick={() => props.onSwitchPopover?.({ kind: 'subtitle', x: popover.x, y: popover.y })} className="st-pop-btn">Altyazı Ayarları ▸</button>
                <button type="button" onClick={() => props.onSwitchPopover?.({ kind: 'cut', x: popover.x, y: popover.y, slotIdx })} className="st-pop-btn">Geçiş &amp; Efekt ▸</button>
              </div>
            )}
            {hasPath && <button type="button" onClick={() => props.onClearSlotMedia(slotIdx, z)} className="st-pop-btn w-full text-rose-600">Medyayı Kaldır</button>}
          </div>
        )
      })()}

      {popover.kind === 'subtitle' && (
        <StudioSubtitleEditor subStyle={subStyle} onUpdateSubStyle={props.onUpdateSubStyle} compact />
      )}

      {popover.kind === 'cut' && slot && (
        <div className="st-pop-sp">
          <label className="st-pop-lbl space-y-0.5">Geçiş Tipi
            <select aria-label="Geçiş Efekti" value={slot.transition || 'crossfade'} onChange={(e) => { upSlot({ transition: e.target.value as TemplateSlotItem['transition'] }); props.onTestFx?.(slotIdx) }} className={INP}>
              {TRANSITIONS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </label>
          <label className="st-pop-lbl space-y-0.5">Kamera Hareketi (Motion)
            <select aria-label="Kamera Hareketi" value={slot.motionEffect || 'zoom_in'} onChange={(e) => { upSlot({ motionEffect: e.target.value as TemplateSlotItem['motionEffect'] }); props.onTestFx?.(slotIdx) }} className={INP}>
              {MOTIONS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </label>
          <button type="button" onClick={() => props.onTestFx?.(slotIdx)} className="st-btn-pri w-full st-pop-tts">▶ Önizlemede Test Et</button>
          <button type="button" onClick={() => props.onApplyAllTransitions(slotIdx)} className="st-pop-btn w-full">Tüm Sahnelere Uygula</button>
        </div>
      )}

      {(popover.kind === 'clip' || popover.kind === 'timeline') && (
        <div className="st-pop-sp">
          {slot && (
            <div className="st-pop-sec">
              <span className={LBL}>Sahne</span>
              <div className="st-g2 gap-1.5">
                <button type="button" data-testid="popover-split-btn" onClick={actClose(() => props.onSplitSceneAt(slotIdx))} className="st-pop-btn">
                  {canSplitAtCursor ? '✂ İmleçten Böl' : '✂ Ortadan Böl'}
                </button>
                {props.onDuplicateSceneAt && (
                  <button type="button" data-testid="timeline-dup-btn" onClick={actClose(() => props.onDuplicateSceneAt?.(slotIdx))} className="st-pop-btn">⧉ Çoğalt</button>
                )}
                <button type="button" data-testid="timeline-add-btn" onClick={actClose(() => props.onAddSceneAfter(slotIdx))} className="st-pop-btn">+ Sahne</button>
                {props.onCopySceneAt && <button type="button" onClick={actClose(() => props.onCopySceneAt?.(slotIdx))} className="st-pop-btn">Kopyala</button>}
                {props.onPasteSceneAfter && <button type="button" disabled={!props.hasCopiedSlot} onClick={actClose(() => props.onPasteSceneAfter?.(slotIdx))} className="st-pop-btn">Yapıştır</button>}
                <button type="button" onClick={() => props.onPickSlotMedia(slotIdx, 'a')} className="st-pop-btn">Medya Değiştir</button>
                {props.onGenerateSlotImage && (
                  <button type="button" disabled={Boolean(props.isGeneratingSlotImage)} onClick={() => void props.onGenerateSlotImage?.(slotIdx, slot.prompt || '', 'a')} className="st-pop-btn">
                    <span aria-hidden="true">✦</span><span>AI Görsel Üret</span>
                  </button>
                )}
              </div>
              <div className="st-g3">
                <button type="button" onClick={() => props.onResizeSceneAt(slotIdx, -0.5)} className="st-pop-btn">-0.5s</button>
                <button type="button" onClick={() => props.onResizeSceneAt(slotIdx, 0.5)} className="st-pop-btn">+0.5s</button>
                <button type="button" disabled={slots.length <= 1} onClick={actClose(() => props.onDeleteSceneAt(slotIdx))} className="st-pop-btn text-rose-600">Sahneyi Sil</button>
              </div>
            </div>
          )}

          <div className={`st-pop-sec ${slot ? 'st-pop-sep' : ''}`}>
            <span className={LBL}>Zaman Çizelgesi</span>
            {props.onAlignToAudio && (
              <button type="button" onClick={actClose(props.onAlignToAudio)} className="st-pop-btn w-full">Sese Hizala</button>
            )}
            <div className="st-g2 gap-1.5">
              {([[1, 'Ekrana Sığdır (1x)'], [1.5, '1.5x Detay'], [2, '2x Detay'], [3, '3x Makro']] as const).map(([z, lbl]) => (
                <button key={z} type="button" onClick={actClose(() => props.onSetTimelineZoom?.(z))} className={SUB_BTN(Math.abs((props.timelineZoom ?? 1) - z) < 0.05)}>{lbl}</button>
              ))}
            </div>
            {props.onResetTimelineHeight && (
              <button type="button" onClick={actClose(props.onResetTimelineHeight)} className="st-pop-btn w-full">Panel Yüksekliğini Sıfırla</button>
            )}
          </div>
        </div>
      )}

      {popover.kind === 'audio' && (
        <div className="st-pop-sp">
          <div className="st-pop-aud3">
            <select aria-label="Seslendirme Sesi" value={template.voiceId || voices[0]?.voice_id} onChange={(e) => props.onUpdate({ voiceId: e.target.value })} className={INP}>
              {voices.map((v) => <option key={v.voice_id} value={v.voice_id}>{v.name}</option>)}
            </select>
            <button type="button" disabled={previewBusy} onClick={() => void togglePreview()} className="st-pop-btn">{previewBusy ? '...' : previewPlaying ? 'Durdur' : 'Dinle'}</button>
            {props.onSynthesizeVoice && <button type="button" disabled={props.isSynthesizingVoice} onClick={props.onSynthesizeVoice} className="st-btn-pri st-pop-tts">{props.isSynthesizingVoice ? '...' : 'Seslendir'}</button>}
          </div>
          {(previewWarn || (props.ttsMode === 'fallback' && props.ttsNotice)) && (
            <p data-testid="tts-preview-warning" className="st-warn">{previewWarn || props.ttsNotice}</p>
          )}
          <div className="st-box st-row gap-1 text-[10px]">
            <span className="truncate">{template.bgmPath ? baseName(template.bgmPath) : 'BGM: Seçilmedi'}</span>
            <div className="flex gap-1 shrink-0">
              {props.onPickBgm && <button type="button" onClick={props.onPickBgm} className="st-pop-btn">BGM Seç</button>}
              {props.onAlignToAudio && <button type="button" onClick={props.onAlignToAudio} className="st-pop-btn">Sese Hizala</button>}
            </div>
          </div>
          <StudioMediaPoolSelect assets={props.channelAssets} kinds={['bgm']} placeholder="Havuzdan BGM" onSelectAsset={(a) => props.onUpdate({ bgmPath: a.file_path })} onAddPoolAsset={props.onAddPoolAsset} />
          {([
            ['Konuşma', mix.voice, 0, 100, 1, (v: number) => props.onSetMix({ voice: v }), `%${mix.voice}`],
            ['Müzik', mix.bgm ?? 35, 0, 100, 1, (v: number) => props.onSetMix({ bgm: v }), `%${mix.bgm ?? 35}`],
            ['Hız', mix.speed, 0.5, 2, 0.05, (v: number) => props.onSetMix({ speed: v }), `${mix.speed.toFixed(2)}x`],
          ] as const).map(([lbl, val, min, max, st, fn, badge]) => (
            <label key={lbl} className="st-pop-aud">
              <span>{lbl}</span><input type="range" min={min} max={max} step={st} value={val} onChange={(e) => fn(Number(e.target.value))} className="st-rng" />
              <span className="font-mono text-right">{badge}</span>
            </label>
          ))}
          <div className="space-y-1 st-pop-sep">
            <label className="st-row cursor-pointer"><span>Auto-Ducking (Akıllı Müzik Kısma)</span><input type="checkbox" checked={props.autoDuck} onChange={(e) => props.onUpdate({ autoDucking: e.target.checked })} /></label>
            <label className="st-row cursor-pointer"><span>Vokal Bastırıcı (Karşı Faz)</span><input type="checkbox" checked={mix.suppress_vocals ?? false} onChange={(e) => props.onSetMix({ suppress_vocals: e.target.checked })} /></label>
          </div>
        </div>
      )}

      {popover.kind === 'shortcuts' && (
        <div className="space-y-1 text-[10px]">
          {SHORTCUT_LIST.map(([key, desc]) => (
            <div key={key} className="st-row py-0.5 border-b border-[#E2E8F0]">
              <kbd className="st-kbd">{key}</kbd>
              <span className="text-[#334155]">{desc}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
