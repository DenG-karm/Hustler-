import { useEffect, useState, type FC } from 'react'
import { saveOutputFile } from '../../../lib/ipc'
import { toSafeAssetUrl } from '../../../lib/securityGuard'
import { useFlowStore } from '../../../store/flowStore'
import { BTN_PRI, BTN_SEC, CARD } from './studioShared'

export const ResultPlayer: FC<{ path: string; title: string; onClose: () => void }> = ({ path, title, onClose }) => {
  const [failed, setFailed] = useState(false)
  const [isSaving, setIsSaving] = useState(false)
  const addToast = useFlowStore((s) => s.addToast)
  const url = toSafeAssetUrl(path)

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

  return (
    <div role="dialog" aria-modal="true" aria-label="Render sonucu" data-testid="result-player" className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4">
      <div className={`${CARD} flex max-h-full flex-col items-center gap-3`}>
        <div className="flex w-full items-center justify-between gap-6">
          <h2 className="truncate text-xs font-semibold">{title}</h2>
          <button type="button" onClick={onClose} className={BTN_SEC}>Kapat</button>
        </div>
        {failed ? (
          <p className="max-w-xs py-10 text-center text-xs text-zinc-500">Video yüklenemedi. Dosya taşınmış veya silinmiş olabilir; yeniden dışa aktarın.</p>
        ) : (
          <video src={url || undefined} controls autoPlay playsInline onError={() => setFailed(true)} className="aspect-[9/16] max-h-[75vh] rounded-2xl bg-black" />
        )}
        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={isSaving}
            onClick={() => void handleSaveAs()}
            data-testid="save-output-file-btn"
            className={`${BTN_PRI} inline-flex items-center justify-center px-4`}
          >
            {isSaving ? 'Kaydediliyor...' : 'Bilgisayara Farklı Kaydet'}
          </button>
          <a href={url} download={`${title || 'shorts'}.mp4`} className={`${BTN_SEC} inline-flex items-center justify-center px-4 py-1.5`}>MP4 İndir</a>
        </div>
      </div>
    </div>
  )
}
