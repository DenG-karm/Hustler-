import type { FC } from 'react'
import type { ChannelMediaAsset } from '../channelTypes'
import { baseName, INP } from './studioShared'

interface StudioMediaPoolSelectProps {
  assets?: ChannelMediaAsset[]
  kinds: readonly ChannelMediaAsset['asset_kind'][]
  placeholder: string
  onSelectAsset: (asset: ChannelMediaAsset) => void
  onAddPoolAsset?: (kind: 'broll_video' | 'broll_image' | 'bgm') => void
}

export const StudioMediaPoolSelect: FC<StudioMediaPoolSelectProps> = ({
  assets,
  kinds,
  placeholder,
  onSelectAsset,
  onAddPoolAsset,
}) => {
  const filtered = (assets || []).filter((a) => kinds.includes(a.asset_kind))
  const isMultiBroll = kinds.includes('broll_video') && kinds.includes('broll_image')

  if (filtered.length === 0) {
    return (
      <div className="st-box st-row border-dashed gap-2 text-[10px] text-[#64748B]">
        <span className="truncate">Havuzda uygun medya yok</span>
        {onAddPoolAsset && (
          <div className="flex items-center gap-1 shrink-0">
            {isMultiBroll ? (
              <>
                <button type="button" onClick={() => onAddPoolAsset('broll_video')} className="st-pop-btn">+ Video</button>
                <button type="button" onClick={() => onAddPoolAsset('broll_image')} className="st-pop-btn">+ Görsel</button>
              </>
            ) : (
              <button type="button" onClick={() => onAddPoolAsset(kinds[0] ?? 'bgm')} className="st-pop-btn">+ Havuza Ekle</button>
            )}
          </div>
        )}
      </div>
    )
  }

  return (
    <div className="flex items-center gap-1.5">
      <select
        aria-label={placeholder}
        value=""
        onChange={(e) => {
          const picked = filtered.find((a) => a.id === e.target.value)
          if (picked) onSelectAsset(picked)
        }}
        className={`${INP} flex-1 py-1 px-2 text-[11px]`}
      >
        <option value="">{placeholder} ({filtered.length})</option>
        {filtered.map((a) => (
          <option key={a.id} value={a.id}>
            {a.label || baseName(a.file_path)}
          </option>
        ))}
      </select>
      {onAddPoolAsset && (
        isMultiBroll ? (
          <>
            <button type="button" onClick={() => onAddPoolAsset('broll_video')} className="st-pop-btn shrink-0">+ Video</button>
            <button type="button" onClick={() => onAddPoolAsset('broll_image')} className="st-pop-btn shrink-0">+ Görsel</button>
          </>
        ) : (
          <button type="button" aria-label="Havuza Ekle" title="Havuza Ekle" onClick={() => onAddPoolAsset(kinds[0] ?? 'bgm')} className="st-pop-btn shrink-0">+</button>
        )
      )}
    </div>
  )
}
