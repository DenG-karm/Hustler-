import { useEffect, useState, type FC } from 'react'
import { copyTextNative } from '../../../lib/clipboard'
import { saveOutputFile } from '../../../lib/ipc'
import { toSafeAssetUrl } from '../../../lib/securityGuard'
import { useFlowStore } from '../../../store/flowStore'
import { tplApi, type TemplatePublishPack } from '../channelTypes'
import { BTN_PRI, BTN_SEC, INP, LBL } from './studioShared'

interface StudioPublishPackPanelProps {
  channelId: string
  templateId: string
  title: string
  initialPack?: TemplatePublishPack
  onPackReady?: (pack: TemplatePublishPack) => void
}

const CARD_SEC = 'rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-2.5 space-y-1.5'

export const StudioPublishPackPanel: FC<StudioPublishPackPanelProps> = ({
  channelId, templateId, title, initialPack, onPackReady,
}) => {
  const [pack, setPack] = useState<TemplatePublishPack | null>(initialPack ?? null)
  const [loading, setLoading] = useState(!initialPack)
  const [err, setErr] = useState('')
  const [savingCover, setSavingCover] = useState(false)
  const addToast = useFlowStore((s) => s.addToast)

  const loadPack = async (forceRefresh: boolean) => {
    setLoading(true); setErr('')
    try {
      const res = await tplApi('POST', channelId, `/${templateId}/publish-pack`, { force_refresh: forceRefresh })
      const body = (res?.body ?? {}) as { publish_pack?: TemplatePublishPack; detail?: string }
      if (!res || res.status >= 400 || !body.publish_pack) {
        setErr(body.detail || 'Yayın paketi hazırlanamadı.')
        return
      }
      setPack(body.publish_pack)
      onPackReady?.(body.publish_pack)
    } catch { setErr('Yayın paketi servisine bağlanılamadı.') } finally { setLoading(false) }
  }

  useEffect(() => {
    if (initialPack) { setPack(initialPack); setLoading(false); return }
    void loadPack(false)
  }, [channelId, templateId])

  const copyItem = async (text: string, label: string) => {
    if (!text.trim()) return
    try {
      await copyTextNative(text)
      addToast({ mode: 'toast', code: 'COPY_OK', title: 'Kopyalandı', message: `${label} panoya kopyalandı.` })
    } catch { addToast({ mode: 'toast', code: 'COPY_ERR', title: 'Kopyalanamadı', message: 'Pano erişimi başarısız.' }) }
  }

  const copyAll = async () => {
    if (!pack) return
    const combined = [
      'BAŞLIK ÖNERİLERİ:', ...(pack.titles || []).map((t, i) => `${i + 1}. ${t}`), '',
      'AÇIKLAMA:', pack.description || '', '', 'ETİKETLER:', (pack.tags || []).join(', '), '',
      'SABİT YORUM:', pack.pinned_comment || '',
    ].join('\n')
    await copyItem(combined, 'Tüm yayın paketi')
  }

  const handleSaveCover = async () => {
    if (!pack?.cover_path || savingCover) return
    setSavingCover(true)
    try {
      const saved = await saveOutputFile(pack.cover_path, `${title || 'shorts'}_kapak.jpg`)
      if (saved) addToast({ title: 'Kapak Kaydedildi', message: saved, code: 'COVER_SAVED', status: 200 })
    } catch (e) {
      addToast({ title: 'Kapak Kaydedilemedi', message: e instanceof Error ? e.message : 'Dosya kaydedilemedi.', code: 'ERR_COVER_SAVE', status: 500 })
    } finally { setSavingCover(false) }
  }

  const tagsLine = (pack?.tags || []).join(', ')
  const coverUrl = pack?.cover_path ? toSafeAssetUrl(pack.cover_path) : ''

  return (
    <div data-testid="studio-publish-pack" className="flex-1 min-w-0 flex flex-col gap-2.5 bg-white text-[#07090E]">
      <div className="st-row gap-2 border-b border-[#E2E8F0] pb-2">
        <div className="min-w-0">
          <span className="text-xs font-bold text-[#0A192F] block">YouTube Shorts Yayın Paketi</span>
          <span className="text-[10px] text-[#64748B]">SEO başlık, açıklama, etiket, yorum ve kapak</span>
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          <button type="button" data-testid="publish-pack-refresh-btn" disabled={loading} onClick={() => void loadPack(true)} className={`${BTN_SEC} px-2.5 py-1 text-[11px]`}>
            {loading ? 'Hazırlanıyor...' : 'Yenile'}
          </button>
          <button type="button" data-testid="publish-pack-copy-all-btn" disabled={!pack} onClick={() => void copyAll()} className={`${BTN_PRI} px-2.5 py-1 text-[11px]`}>
            Tümünü Kopyala
          </button>
        </div>
      </div>

      {err && <p className="text-[11px] text-rose-600">{err}</p>}
      {loading && !pack && <div className={`${CARD_SEC} py-8 text-center text-xs text-[#64748B]`}>Başlıklar, açıklama ve kapak karesi hazırlanıyor...</div>}

      {pack && (
        <div className="grid grid-cols-1 gap-2 overflow-y-auto pr-0.5">
          <div className={CARD_SEC}>
            <span className={LBL}>3 Viral Başlık</span>
            <div className="space-y-1">
              {(pack.titles || []).slice(0, 3).map((t, i) => (
                <div key={`${i}_${t}`} data-testid={`publish-pack-title-${i}`} className="flex items-center justify-between gap-2 rounded-lg border border-[#E2E8F0] bg-white px-2.5 py-1.5">
                  <span className="text-[11px] font-semibold text-[#07090E] leading-snug">{t}</span>
                  <button type="button" onClick={() => void copyItem(t, `Başlık ${i + 1}`)} className={`${BTN_SEC} shrink-0 px-2 py-0.5 text-[10px]`}>Kopyala</button>
                </div>
              ))}
            </div>
          </div>

          <div className={CARD_SEC}>
            <div className="st-row">
              <span className={LBL}>Açıklama &amp; Hashtag</span>
              <button type="button" onClick={() => void copyItem(pack.description, 'Açıklama')} className={`${BTN_SEC} px-2 py-0.5 text-[10px]`}>Kopyala</button>
            </div>
            <textarea readOnly rows={3} data-testid="publish-pack-desc" value={pack.description} className={`${INP} resize-none bg-white text-[11px] p-2`} />
          </div>

          <div className={CARD_SEC}>
            <div className="st-row">
              <span className={LBL}>Etiketler</span>
              <button type="button" onClick={() => void copyItem(tagsLine, 'Etiketler')} className={`${BTN_SEC} px-2 py-0.5 text-[10px]`}>Kopyala</button>
            </div>
            <div data-testid="publish-pack-tags" className="flex flex-wrap gap-1">
              {(pack.tags || []).map((tag) => (
                <span key={tag} className="rounded-md border border-[#E2E8F0] bg-white px-2 py-0.5 text-[10px] font-medium text-[#0A192F]">{tag}</span>
              ))}
            </div>
          </div>

          <div className={CARD_SEC}>
            <div className="st-row">
              <span className={LBL}>Sabit Yorum Önerisi</span>
              <button type="button" onClick={() => void copyItem(pack.pinned_comment, 'Sabit yorum')} className={`${BTN_SEC} px-2 py-0.5 text-[10px]`}>Kopyala</button>
            </div>
            <p data-testid="publish-pack-comment" className="rounded-lg border border-[#E2E8F0] bg-white px-2.5 py-1.5 text-[11px] text-[#07090E]">{pack.pinned_comment}</p>
          </div>

          {coverUrl && (
            <div className={`${CARD_SEC} flex items-center justify-between gap-3`}>
              <div className="flex items-center gap-2.5 min-w-0">
                <img src={coverUrl} alt={`${title} kapak karesi`} className="h-20 w-12 rounded-lg border border-[#E2E8F0] object-cover shrink-0 bg-black" />
                <div className="min-w-0">
                  <span className={LBL}>Kapak Karesi (9:16)</span>
                  <span className="text-[10px] text-[#64748B] block truncate">Yüksek kontrastlı YouTube kapak çerçevesi</span>
                </div>
              </div>
              <button type="button" data-testid="publish-pack-save-cover-btn" disabled={savingCover} onClick={() => void handleSaveCover()} className={`${BTN_PRI} shrink-0 px-2.5 py-1 text-[11px]`}>
                {savingCover ? 'Kaydediliyor...' : 'Kapağı Kaydet'}
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
