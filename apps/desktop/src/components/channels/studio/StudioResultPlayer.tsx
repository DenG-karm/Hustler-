import { useEffect, useState, type FC } from 'react'
import { saveOutputFile } from '../../../lib/ipc'
import { toSafeAssetUrl } from '../../../lib/securityGuard'
import { useFlowStore } from '../../../store/flowStore'
import type { TemplatePublishPack } from '../channelTypes'
import { StudioPublishPackPanel } from './StudioPublishPackPanel'
import { BTN_PRI, BTN_SEC, CARD } from './studioShared'

export const ResultPlayer: FC<{
  path: string
  title: string
  renderedAt?: number
  channelId?: string
  templateId?: string
  initialPublishPack?: TemplatePublishPack
  onClose: () => void
}> = ({ path, title, renderedAt, channelId, templateId, initialPublishPack, onClose }) => {
  const [failed, setFailed] = useState(false)
  const [isSaving, setIsSaving] = useState(false)
  const addToast = useFlowStore((s) => s.addToast)
  const baseUrl = toSafeAssetUrl(path)
  const url = baseUrl && renderedAt ? `${baseUrl}${baseUrl.includes('?') ? '&' : '?'}v=${renderedAt}` : baseUrl

  useEffect(() => { setFailed(false) }, [path, renderedAt])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  const handleSaveAs = async () => {
    if (isSaving) return
    setIsSaving(true)
    try {
      const savedPath = await saveOutputFile(path, `${title || 'shorts'}.mp4`)
      if (savedPath) {
        addToast({ title: 'Video Kaydedildi', message: savedPath, code: 'EXPORT_SAVED', status: 200 })
      }
    } catch (err) {
      addToast({
        title: 'Kayıt Başarısız',
        message: err instanceof Error ? err.message : 'Dosya bilgisayara kaydedilemedi.',
        code: 'ERR_EXPORT_SAVE',
        status: 500,
      })
    } finally {
      setIsSaving(false)
    }
  }

  const hasPublishPack = Boolean(channelId && templateId)

  return (
    <div role="dialog" aria-modal="true" aria-label="Render sonucu" data-testid="result-player" className="st-rp-bg">
      <div className={`${CARD} flex max-h-[90vh] flex-col gap-3 overflow-y-auto ${hasPublishPack ? 'w-full max-w-4xl bg-white' : 'items-center'}`}>
        <div className="st-row w-full gap-6">
          <h2 className="truncate text-xs font-semibold text-[#07090E]">{title}</h2>
          <button type="button" onClick={onClose} className={BTN_SEC}>Kapat</button>
        </div>
        <div className={`flex flex-col gap-4 ${hasPublishPack ? 'md:flex-row md:items-start' : 'items-center'}`}>
          <div className="flex flex-col items-center gap-3 shrink-0">
            {failed ? (
              <p className="max-w-xs py-10 text-center text-xs text-zinc-500">Video yüklenemedi. Dosya taşınmış veya silinmiş olabilir; yeniden dışa aktarın.</p>
            ) : (
              <video src={url || undefined} controls autoPlay playsInline onError={() => setFailed(true)} className="st-rp-vid" />
            )}
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={isSaving}
                onClick={() => void handleSaveAs()}
                data-testid="save-output-file-btn"
                className={`${BTN_PRI} st-rp-act`}
              >
                {isSaving ? 'Kaydediliyor...' : 'Bilgisayara Farklı Kaydet'}
              </button>
              <a href={url} download={`${title || 'shorts'}.mp4`} className={`${BTN_SEC} st-rp-act`}>MP4 İndir</a>
            </div>
          </div>
          {channelId && templateId && (
            <StudioPublishPackPanel
              channelId={channelId}
              templateId={templateId}
              title={title}
              initialPack={initialPublishPack}
            />
          )}
        </div>
      </div>
    </div>
  )
}
