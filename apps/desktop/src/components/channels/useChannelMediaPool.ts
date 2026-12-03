import { useEffect, useState } from 'react'
import { getIpcClient, pickMediaFile } from '../../lib/ipc'
import { parseProblemDetails } from '../../lib/problemDetails'
import type { ChannelItem, FlowState } from '../../store/flowTypes'
import type { ChannelMediaAsset } from './channelTypes'

export function useChannelMediaPool(
  activeChannel: ChannelItem | null,
  addToast: FlowState['addToast'],
) {
  const [channelAssets, setChannelAssets] = useState<ChannelMediaAsset[]>([])
  const [isPoolBusy, setIsPoolBusy] = useState(false)

  useEffect(() => {
    if (!activeChannel) {
      setChannelAssets([])
      return
    }
    void getIpcClient().proxyRequest('GET', `/api/v1/channels/${activeChannel.id}/assets`)
      .then((res) => {
        const list = (res?.body as { assets?: ChannelMediaAsset[] } | undefined)?.assets
        if (Array.isArray(list)) setChannelAssets(list)
      })
      .catch(() => {})
  }, [activeChannel?.id])

  const handleAddPoolAsset = async (kind: 'broll_video' | 'broll_image' | 'bgm') => {
    if (!activeChannel || isPoolBusy) return
    setIsPoolBusy(true)
    try {
      const exts = kind === 'bgm' ? ['mp3', 'wav', 'm4a'] : kind === 'broll_video' ? ['mp4', 'mov', 'webm', 'mkv'] : ['png', 'jpg', 'jpeg', 'webp']
      const selected = await pickMediaFile(exts)
      if (!selected) return
      const res = await getIpcClient().proxyRequest('POST', `/api/v1/channels/${activeChannel.id}/assets`, {
        asset_kind: kind,
        file_path: selected,
      })
      if (!res || res.status >= 400) {
        const err = parseProblemDetails(res)
        addToast({ title: 'Havuza Eklenemedi', message: err.message, code: err.code, status: res?.status })
        return
      }
      const asset = (res.body as { asset?: ChannelMediaAsset } | undefined)?.asset
      if (asset) setChannelAssets((prev) => [asset, ...prev])
    } catch (err) {
      const parsed = parseProblemDetails(err)
      addToast({ title: 'Havuza Eklenemedi', message: parsed.message, code: parsed.code })
    } finally {
      setIsPoolBusy(false)
    }
  }

  const handleDeletePoolAsset = async (assetId: string) => {
    if (!activeChannel) return
    try {
      const res = await getIpcClient().proxyRequest('DELETE', `/api/v1/channels/${activeChannel.id}/assets/${assetId}`)
      if (!res || res.status >= 400) return
      setChannelAssets((prev) => prev.filter((a) => a.id !== assetId))
    } catch { /* ignore */ }
  }

  const prependPoolAsset = (asset: ChannelMediaAsset) => {
    setChannelAssets((prev) => [asset, ...prev.filter((a) => a.id !== asset.id)])
  }

  return {
    channelAssets,
    isPoolBusy,
    handleAddPoolAsset,
    handleDeletePoolAsset,
    prependPoolAsset,
  }
}
