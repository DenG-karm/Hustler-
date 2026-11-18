import { useState, type FC } from 'react'
import { AppIcon } from '../ui/AppIcon'
import {
  BADGE_BASE,
  BADGE_BLUE,
  BADGE_CYAN,
  BTN_OUT,
  B_BOX,
  B_SEP,
  CARD_CLS,
  TXT_MAIN,
  type ChannelMediaAsset,
} from './channelTypes'

interface ChannelMediaPoolCardProps {
  assets: ChannelMediaAsset[]
  isBusy?: boolean
  onAddAsset: (kind: 'broll_video' | 'broll_image' | 'bgm') => void
  onDeleteAsset: (assetId: string) => void
}

const KIND_LABELS: Record<ChannelMediaAsset['asset_kind'], string> = {
  broll_video: 'B-ROLL VİDEO',
  broll_image: 'B-ROLL GÖRSEL',
  bgm: 'BGM MÜZİK',
}

export const ChannelMediaPoolCard: FC<ChannelMediaPoolCardProps> = ({
  assets,
  isBusy,
  onAddAsset,
  onDeleteAsset,
}) => {
  const [filterKind, setFilterKind] = useState<'all' | ChannelMediaAsset['asset_kind']>('all')
  const visible = filterKind === 'all' ? assets : assets.filter((a) => a.asset_kind === filterKind)

  return (
    <div className={`${CARD_CLS} space-y-3`} data-testid="channel-media-pool">
      <div className={`flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-2.5 border-b ${B_SEP}`}>
        <div>
          <h4 className={`text-xs font-bold ${TXT_MAIN}`}>Kanal Medya &amp; BGM Havuzu</h4>
          <p className="text-[11px] text-zinc-500">Otopilot ve B-Roll kurgularında otomatik eşleştirilecek hazır video, görsel ve arka plan müzikleri.</p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5 shrink-0">
          <button type="button" disabled={isBusy} onClick={() => onAddAsset('broll_video')} className={`${BTN_OUT} text-[11px] font-semibold`}>
            + B-Roll Video
          </button>
          <button type="button" disabled={isBusy} onClick={() => onAddAsset('broll_image')} className={`${BTN_OUT} text-[11px] font-semibold`}>
            + B-Roll Görsel
          </button>
          <button type="button" disabled={isBusy} onClick={() => onAddAsset('bgm')} className={`${BTN_OUT} text-[11px] font-semibold text-emerald-700`}>
            + BGM Müzik
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-1.5">
        {([
          ['all', `Tümü (${assets.length})`],
          ['broll_video', 'Videolar'],
          ['broll_image', 'Görseller'],
          ['bgm', 'BGM'],
        ] as const).map(([id, lbl]) => (
          <button
            key={id}
            type="button"
            onClick={() => setFilterKind(id)}
            className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold border cursor-pointer ${
              filterKind === id ? 'bg-[#0A192F] text-white border-[#0A192F]' : `${B_BOX} bg-[#F7F9FC] text-slate-600`
            }`}
          >
            {lbl}
          </button>
        ))}
      </div>

      {visible.length === 0 ? (
        <div className={`p-4 rounded-xl border border-dashed ${B_BOX} text-center text-[11px] text-zinc-500`}>
          Bu kategoride henüz medya yok; yukarıdan yerel B-Roll veya BGM dosyası ekleyin.
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
          {visible.map((asset) => (
            <div key={asset.id} className={`p-2.5 rounded-xl border ${B_BOX} bg-[#F7F9FC] flex items-center justify-between gap-2`}>
              <div className="min-w-0 space-y-0.5">
                <div className="flex items-center gap-1.5">
                  <span className={`${BADGE_BASE} font-mono ${asset.asset_kind === 'bgm' ? BADGE_CYAN : BADGE_BLUE}`}>
                    {KIND_LABELS[asset.asset_kind]}
                  </span>
                  {asset.duration_sec > 0 && (
                    <span className="text-[10px] font-mono text-zinc-500">{asset.duration_sec.toFixed(1)}s</span>
                  )}
                </div>
                <p className={`text-xs font-semibold ${TXT_MAIN} truncate`} title={asset.file_path}>{asset.label}</p>
              </div>
              <button
                type="button"
                aria-label="Varlığı Kaldır"
                onClick={() => onDeleteAsset(asset.id)}
                className="w-7 h-7 rounded-lg border border-[#E2E8F0] bg-white text-slate-400 hover:text-rose-600 flex items-center justify-center cursor-pointer shrink-0"
              >
                <AppIcon name="close" className="w-3.5 h-3.5" />
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
