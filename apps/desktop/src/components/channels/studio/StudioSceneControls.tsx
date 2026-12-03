import { useEffect, useState, type FC } from 'react'
import { mapTpl, tplApi, type ChannelShortsTemplate, type TemplateSlotItem } from '../channelTypes'
import { BTN_PRI, INP, LBL, SUB_BTN } from './studioShared'

interface StudioSceneControlsProps {
  slot: TemplateSlotItem
  slotIdx: number
  channelId?: string
  templateId?: string
  durationSec?: number
  sourceFilePath?: string
  isDeconstructing?: boolean
  onDeconstructVideo?: () => void
  onUpdateSlot: (idx: number, patch: Partial<TemplateSlotItem>) => void
  onReplaceTemplate?: (patch: Partial<ChannelShortsTemplate>) => void
  onCommitSubtitleEdit?: (idx: number, text: string) => void
}

export const StudioSceneControls: FC<StudioSceneControlsProps> = ({
  slot,
  slotIdx,
  channelId,
  templateId,
  durationSec = 15,
  sourceFilePath,
  isDeconstructing,
  onDeconstructVideo,
  onUpdateSlot,
  onReplaceTemplate,
  onCommitSubtitleEdit,
}) => {
  const scale = slot.scale ?? 100
  const cropX = slot.cropX ?? 50
  const cropY = slot.cropY ?? 50
  const fitMode = slot.fitMode === 'contain' ? 'contain' : 'cover'
  const clipSpeed = slot.clipSpeed ?? 1
  const clipVol = slot.clipVolume ?? (slot.keepTemplateAudio === false ? 0 : 100)
  const inSec = slot.mediaOffsetSec ?? 0
  const hasSource = Boolean(sourceFilePath?.trim())
  const isSourceActive = hasSource && slot.media_path === sourceFilePath
  const [mediaQuery, setMediaQuery] = useState(slot.prompt ?? '')
  const [isReplacing, setIsReplacing] = useState(false)
  const [replaceErr, setReplaceErr] = useState('')

  useEffect(() => {
    setMediaQuery(slot.prompt ?? '')
    setReplaceErr('')
  }, [slot.slot_id, slot.prompt])

  const handleReplaceMedia = async () => {
    if (!channelId || !templateId || !onReplaceTemplate || isReplacing) return
    setIsReplacing(true)
    setReplaceErr('')
    try {
      const res = await tplApi('POST', channelId, `/${templateId}/slots/${slotIdx}/replace-media`, {
        query: mediaQuery.trim(),
      })
      const body = (res?.body ?? {}) as { template?: Record<string, unknown>; detail?: string }
      if (!res || res.status >= 400 || !body.template) {
        setReplaceErr(body.detail || 'Bu sahne için yeni video bulunamadı.')
        return
      }
      const mapped = mapTpl(body.template, channelId, durationSec)
      onReplaceTemplate({ slots: mapped.slots, templateDna: mapped.templateDna })
    } catch {
      setReplaceErr('Video yenileme sırasında bağlantı hatası oluştu.')
    } finally {
      setIsReplacing(false)
    }
  }

  return (
    <div data-testid="studio-scene-controls" className="st-sc-sec">
      {hasSource && (
        <div className="flex items-center gap-1.5 flex-wrap">
          {onDeconstructVideo && (
            <button
              type="button"
              data-testid="scene-deconstruct-btn"
              disabled={Boolean(isDeconstructing)}
              onClick={onDeconstructVideo}
              className="st-pop-btn"
            >
              {isDeconstructing ? 'Sökülüyor...' : 'Videoyu Yeniden Sök'}
            </button>
          )}
          {!isSourceActive && (
            <button
              type="button"
              data-testid="scene-restore-source-btn"
              onClick={() =>
                onUpdateSlot(slotIdx, {
                  media_path: sourceFilePath,
                  media_type: 'video',
                  mediaOffsetSec: slot.source_start_sec ?? slot.start_sec,
                })
              }
              className="st-pop-btn"
            >
              Kaynak Klibe Dön
            </button>
          )}
        </div>
      )}

      <div className="st-g2 gap-1.5 items-center text-[10px]">
        <label className="space-y-0.5">
          <span className={LBL}>Klip Başlangıcı (In sn)</span>
          <input
            aria-label="Klip Başlangıcı (In sn)"
            type="number"
            min={0}
            step={0.1}
            value={inSec}
            onChange={(e) => onUpdateSlot(slotIdx, { mediaOffsetSec: Math.max(0, Number(e.target.value) || 0) })}
            className={`${INP} py-1 px-2 text-[11px] font-mono`}
          />
        </label>
        <label className="space-y-0.5">
          <div className="st-row"><span className={LBL}>Hız</span><span className="font-mono font-bold">{clipSpeed.toFixed(2)}x</span></div>
          <input
            aria-label="Sahne Hızı"
            type="range"
            min={0.5}
            max={2}
            step={0.05}
            value={clipSpeed}
            onChange={(e) => onUpdateSlot(slotIdx, { clipSpeed: Number(e.target.value) })}
            className="st-rng"
          />
        </label>
      </div>

      <div className="space-y-1">
        <span className={LBL}>Kadraj Modu</span>
        <div className="grid grid-cols-2 gap-1.5">
          <button
            type="button"
            data-testid="scene-fit-cover-btn"
            aria-pressed={fitMode === 'cover'}
            onClick={() => onUpdateSlot(slotIdx, { fitMode: 'cover' })}
            className={`${SUB_BTN(fitMode === 'cover')} py-1 text-[10px] font-semibold`}
          >
            Doldur (9:16)
          </button>
          <button
            type="button"
            data-testid="scene-fit-contain-btn"
            aria-pressed={fitMode === 'contain'}
            onClick={() => onUpdateSlot(slotIdx, { fitMode: 'contain' })}
            className={`${SUB_BTN(fitMode === 'contain')} py-1 text-[10px] font-semibold`}
          >
            Sinematik (16:9)
          </button>
        </div>
      </div>

      {channelId && templateId && onReplaceTemplate && (
        <div className="space-y-1 border-t border-[#E2E8F0] pt-2">
          <span className={LBL}>Bu Sahnenin Videosunu Değiştir</span>
          <div className="st-row-sm">
            <input
              type="text"
              aria-label="Sahne B-Roll Arama Sorgusu"
              value={mediaQuery}
              onChange={(e) => setMediaQuery(e.target.value)}
              placeholder="Örn: Garen ulti sinematik sahne..."
              className={`${INP} flex-1 py-1 px-2 text-[11px]`}
            />
            <button
              type="button"
              data-testid="scene-replace-media-btn"
              disabled={isReplacing}
              onClick={() => void handleReplaceMedia()}
              className={`${BTN_PRI} shrink-0 px-2.5 py-1 text-[10px] font-bold`}
            >
              {isReplacing ? 'Aranıyor...' : 'Videoyu Yenile'}
            </button>
          </div>
          {replaceErr && <p className="text-[10px] text-rose-600">{replaceErr}</p>}
        </div>
      )}

      <div className="st-sc-sec">
        <div className="st-row">
          <span className={LBL}>Kadraj &amp; Zoom</span>
          <button
            type="button"
            data-testid="scene-reset-frame-btn"
            onClick={() => onUpdateSlot(slotIdx, { scale: 100, cropX: 50, cropY: 50 })}
            className="st-pop-btn"
          >
            Kadrajı Sıfırla
          </button>
        </div>
        {(
          [
            ['Zoom', 'Sahne Zoom', scale, 100, 220, 5, (v: number) => onUpdateSlot(slotIdx, { scale: v }), `%${scale}`],
            ['Yatay X', 'Yatay X', cropX, 0, 100, 1, (v: number) => onUpdateSlot(slotIdx, { cropX: v }), `%${cropX}`],
            ['Dikey Y', 'Dikey Y', cropY, 0, 100, 1, (v: number) => onUpdateSlot(slotIdx, { cropY: v }), `%${cropY}`],
            ['Sahne Sesi', 'Sahne Sesi', clipVol, 0, 150, 5, (v: number) => onUpdateSlot(slotIdx, { clipVolume: v, keepTemplateAudio: v > 0 }), `%${clipVol}`],
          ] as const
        ).map(([lbl, aria, val, min, max, st, fn, badge]) => (
          <label key={lbl} className="st-sc-row">
            <span>{lbl}</span>
            <input aria-label={aria} type="range" min={min} max={max} step={st} value={val} onChange={(e) => fn(Number(e.target.value))} className="st-rng" />
            <span className="font-mono text-right">{badge}</span>
          </label>
        ))}
      </div>

      <label className="space-y-0.5 text-[10px]">
        <span className={LBL}>Sahne Altyazısı</span>
        <textarea
          aria-label="Sahne Altyazısı"
          rows={2}
          value={slot.subtitle ?? ''}
          onChange={(e) => (onCommitSubtitleEdit ? onCommitSubtitleEdit(slotIdx, e.target.value) : onUpdateSlot(slotIdx, { subtitle: e.target.value }))}
          placeholder="Bu sahneye ait altyazı metni..."
          className={`${INP} resize-y text-[11px] p-1.5`}
        />
      </label>
    </div>
  )
}
