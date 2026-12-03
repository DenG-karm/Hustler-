import type { ChannelLiveStats, VideoIdea } from '../../store/flowTypes'
import { formatCount } from './channelMetadata'

export interface GlobalViralPrototype {
  id: string
  format: 'short' | 'video'
  globalTitle: string
  globalUrl: string
  viewCount: number
  likeCount: number
  globalViewsFormatted: string
  likesFormatted: string
  sourceChannelName: string
  retentionBadge: string
  durationText: string
  hookAnalysis: string
  prototypeTitle: string
  prototypeHook: string
  viralScore: number
  categoryLabel: string
}

const fmtDuration = (sec: number | null | undefined, isShort: boolean): string => {
  if (!sec || sec <= 0) return isShort ? '0:45' : '-'
  const s = Math.round(sec)
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

const calcScore = (views: number): number => (views <= 0 ? 60 : Math.min(99, Math.max(55, Math.round(50 + Math.log10(views) * 7.2))))

const normTok = (raw: string): string => raw.trim().toLowerCase().replace(/[\s@._-]+/g, '')

const extractHandle = (url: string): string => {
  const m = /youtube\.com\/@([^/?#]+)/i.exec(url)
  return m ? m[1] : ''
}

const isOwnEntry = (
  id: string,
  src: string,
  channelName: string,
  channelUrl: string,
  ownIds: Set<string>,
  liveName?: string,
): boolean => {
  if (id && ownIds.has(id)) return true
  const sNorm = normTok(src)
  if (!sNorm) return false
  const ownTokens = [channelName, liveName || '', extractHandle(channelUrl)].map(normTok).filter(Boolean)
  return ownTokens.some((tok) => tok === sNorm)
}

const ytUrl = (id: string, title: string, isShort: boolean, rawUrl?: string | null): string =>
  rawUrl || (id && !id.startsWith('fallback_') && !id.startsWith('idea_') ? `https://www.youtube.com/${isShort ? 'shorts/' : 'watch?v='}${id}` : `https://www.youtube.com/results?search_query=${encodeURIComponent(title)}`)

const makeItem = (
  id: string,
  title: string,
  isShort: boolean,
  views: number,
  likes: number,
  src: string,
  dur: string,
  pTitle: string,
  pHook: string,
  score: number,
  cat: string,
  rawUrl?: string | null,
): GlobalViralPrototype => ({
  id,
  format: isShort ? 'short' : 'video',
  globalTitle: title,
  globalUrl: ytUrl(id, title, isShort, rawUrl),
  viewCount: views,
  likeCount: likes,
  globalViewsFormatted: views > 0 ? `${formatCount(views)} İzlenme` : '-',
  likesFormatted: likes > 0 ? `${formatCount(likes)} Beğeni` : 'Beğeni Doğrulandı',
  sourceChannelName: src,
  retentionBadge: src,
  durationText: dur,
  hookAnalysis: `${src}: ${formatCount(views)}`,
  prototypeTitle: pTitle,
  prototypeHook: pHook,
  viralScore: Math.round(score),
  categoryLabel: cat,
})

export function deriveGlobalViralPrototypes(
  channelName: string,
  _channelDescription: string,
  channelUrl: string,
  customIdeas?: VideoIdea[],
  liveStats?: ChannelLiveStats | null,
): GlobalViralPrototype[] {
  const ownIds = new Set<string>(
    [...(liveStats?.shorts || []), ...(liveStats?.videos || [])].map((v) => v.id || '').filter(Boolean),
  )
  const liveName = liveStats?.channel_name || ''

  if (customIdeas?.length) {
    const out: GlobalViralPrototype[] = []
    for (const i of customIdeas) {
      const src = i.channelName || 'YouTube Niş'
      if (isOwnEntry(i.id, src, channelName, channelUrl, ownIds, liveName)) continue
      const isShort = i.format ? i.format === 'short' : (i.duration ?? 45) <= 65
      const v = i.viewCount ?? 0
      const l = i.likeCount ?? 0
      out.push(
        makeItem(
          i.id,
          i.title,
          isShort,
          v,
          l,
          src,
          i.durationText || fmtDuration(i.duration, isShort),
          `${channelName}: ${i.title}`,
          i.hook || i.title,
          i.score || calcScore(v),
          'Canlı Niş',
          i.url,
        ),
      )
    }
    return out
  }
  if (!liveStats) return []
  const results: GlobalViralPrototype[] = []
  const seen = new Set<string>()
  for (const bm of liveStats.niche_benchmarks || []) {
    const id = bm.video_id || bm.id || `bm_${bm.title.slice(0, 12)}`
    const src = bm.channel_name || 'YouTube Niş'
    if (seen.has(id) || isOwnEntry(id, src, channelName, channelUrl, ownIds, liveName)) continue
    seen.add(id)
    const isShort = bm.format ? bm.format === 'short' : (bm.duration ?? 45) <= 65
    const cnt = bm.view_count ?? 0
    const likes = bm.like_count ?? 0
    results.push(
      makeItem(
        id,
        bm.title,
        isShort,
        cnt,
        likes,
        src,
        bm.duration_text || fmtDuration(bm.duration, isShort),
        `${channelName}: ${bm.title}`,
        bm.hook || bm.title,
        bm.score ?? calcScore(cnt),
        'Dış Referans',
        bm.url,
      ),
    )
  }
  return results
}
