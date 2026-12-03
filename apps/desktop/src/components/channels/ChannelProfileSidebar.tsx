import { useState, type FC, type FormEvent } from 'react'
import type { ChannelAnalytics, ChannelItem, ChannelLiveStats, RealVideoItem } from '../../store/flowTypes'
import { AppIcon } from '../ui/AppIcon'
import { resolveChannelAvatar } from './channelMetadata'
import { ChannelDistributionChart, ViralMultiplierCard, ViewTierDistributionCard } from './charts/ChannelDistributionChart'
import { DurationBracketChart, PerformanceBenchSummaryChart } from './charts/ChannelPerformanceCharts'
import { ChannelTrendChart } from './charts/ChannelTrendChart'
import {
  BADGE_CYAN,
  B_SEP,
  CARD_CLS,
  INP_CLS,
  TXT_MAIN,
  openExternalWithToast,
  type ChannelProfileData,
  type WorkspaceTabId,
} from './channelTypes'

export const CreateChannelForm: FC<{
  name: string
  channelUrl: string
  description: string
  onNameChange: (v: string) => void
  onUrlChange: (v: string) => void
  onDescriptionChange: (v: string) => void
  onCancel: () => void
  onSubmit: (e: FormEvent) => void
}> = ({ name, channelUrl, description, onNameChange, onUrlChange, onDescriptionChange, onCancel, onSubmit }) => (
  <div className="ch-form-wrap">
    <form onSubmit={onSubmit} className={`w-full max-w-xl ${CARD_CLS} space-y-3`}>
      <div className="ch-hd">
        <h3 className={`text-sm font-semibold ${TXT_MAIN}`}>Yeni Kanal</h3>
        <button type="button" onClick={onCancel} className="text-xs text-zinc-500 cursor-pointer">Kapat</button>
      </div>
      {[
        ['Başlık *', 'text', name, onNameChange],
        ['URL *', 'url', channelUrl, onUrlChange],
      ].map(([lbl, t, val, fn]) => (
        <div key={lbl as string}>
          <label className="ch-lbl">{lbl as string}</label>
          <input type={t as string} required value={val as string} onChange={(e) => (fn as (v: string) => void)(e.target.value)} className={INP_CLS} />
        </div>
      ))}
      <div>
        <label className="ch-lbl">Açıklama</label>
        <textarea rows={2} value={description} onChange={(e) => onDescriptionChange(e.target.value)} className={`${INP_CLS} resize-none`} />
      </div>
      <div className="flex justify-end gap-2 pt-2">
        <button type="button" onClick={onCancel} className="px-3 py-1.5 rounded-xl text-xs text-zinc-500 cursor-pointer">İptal</button>
        <button type="submit" disabled={!name.trim() || !channelUrl.trim()} className="px-4 py-1.5 rounded-xl text-xs font-semibold bg-[#0A192F] text-white cursor-pointer disabled:opacity-50">Kaydet</button>
      </div>
    </form>
  </div>
)

export const ChannelProfileSidebar: FC<{
  activeChannel: ChannelItem
  liveStats: ChannelLiveStats | null | undefined
  isLiveStatsLoading: boolean
  deskImgFailed?: boolean
  onDeskImgError?: () => void
  totalContent: number
  videoRatio: number
  shortsRatio: number
  channelProfile: ChannelProfileData | null
  isProfileLoading: boolean
  isEditingProfile: boolean
  editProfileForm: Partial<ChannelProfileData>
  setEditProfileForm: (updater: (prev: Partial<ChannelProfileData>) => Partial<ChannelProfileData>) => void
  setIsEditingProfile: (v: boolean) => void
  onRefreshProfile: () => void
  onStartEditProfile: () => void
  onSaveProfileOverride: () => void
  activeWorkspaceTab: WorkspaceTabId
  effectiveAnalytics: ChannelAnalytics | undefined
}> = ({
  activeChannel,
  liveStats,
  isLiveStatsLoading,
  totalContent,
  videoRatio,
  shortsRatio,
  channelProfile,
  isProfileLoading,
  isEditingProfile,
  editProfileForm,
  setEditProfileForm,
  setIsEditingProfile,
  onRefreshProfile,
  onStartEditProfile,
  onSaveProfileOverride,
}) => {
  const [failedUrl, setFailedUrl] = useState<string | null>(null)
  const avatarData = resolveChannelAvatar(activeChannel.channel_url, activeChannel.name)
  const effectiveAvatarUrl = liveStats?.avatar_url || activeChannel.avatar_url || avatarData.avatarUrl
  const imgFailed = !effectiveAvatarUrl || failedUrl === effectiveAvatarUrl

  return (
    <div className="ch-hero-grid" data-testid="channel-hero-strip">
      <div className={`${CARD_CLS} lg:col-span-5 space-y-4`}>
        <div className="flex items-start gap-3 min-w-0">
          <div className="ch-av-box">
            {!imgFailed ? (
              <img src={effectiveAvatarUrl} alt={activeChannel.name} referrerPolicy="no-referrer" onError={() => setFailedUrl(effectiveAvatarUrl)} className="w-full h-full object-cover" />
            ) : (
              <span className="text-xl font-bold text-[#07090E]">{avatarData.fallbackLetter}</span>
            )}
            <div className="ch-av-play"><AppIcon name="play" className="w-2.5 h-2.5 text-white" /></div>
          </div>
          <div className="space-y-1 min-w-0 flex-1">
            <h2 className={`text-base font-bold ${TXT_MAIN} truncate`}>{liveStats?.channel_name || activeChannel.name}</h2>
            <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold ${BADGE_CYAN}`}>
              <AppIcon name="check" className="w-3 h-3" /> Doğrulanmış
            </span>
            <button type="button" onClick={() => void openExternalWithToast(activeChannel.channel_url)} title={activeChannel.channel_url} className="ch-url-btn">
              <span className="truncate">{activeChannel.channel_url.replace(/^https?:\/\/(www\.)?/, '')}</span>
              <AppIcon name="trend" className="w-3 h-3 shrink-0" />
            </button>
          </div>
        </div>

        {(liveStats?.description || activeChannel.description) && (
          <p className={`text-xs text-zinc-500 line-clamp-3 pt-1 border-t ${B_SEP}`}>{liveStats?.description || activeChannel.description}</p>
        )}

        <div className={`grid grid-cols-2 gap-2 pt-1 border-t ${B_SEP}`}>
          {[
            ['Abone', liveStats?.subscribers_formatted || (isLiveStatsLoading ? '...' : '-')],
            ['Toplam / Aralık', liveStats?.channel_total_videos_formatted ? `${liveStats.channel_total_videos_formatted} / ${totalContent}` : totalContent],
          ].map(([k, v]) => (
            <div key={String(k)} className="ch-stat">
              <span className="text-[10px] uppercase text-zinc-400 block">{k}</span>
              <span className={`text-sm font-bold font-mono ${TXT_MAIN} block`}>{v}</span>
            </div>
          ))}
        </div>

        <div className={`space-y-1 pt-1 border-t ${B_SEP}`}>
          <div className="ch-row text-[11px] text-zinc-500">
            <span>Format</span>
            <span className="font-mono">%{videoRatio} / %{shortsRatio}</span>
          </div>
          <div className="w-full h-1.5 rounded-full overflow-hidden bg-[#E2E8F0] flex">
            <div style={{ width: `${videoRatio}%` }} className="bg-[#0A192F]" />
            <div style={{ width: `${shortsRatio}%` }} className="bg-[#64748B]" />
          </div>
        </div>
      </div>

      <div className={`${CARD_CLS} lg:col-span-7 space-y-3`}>
        <div className="ch-hd">
          <div className="flex items-center gap-2">
            <div className="ch-ico-box">
              <AppIcon name="bolt" className="w-4 h-4" />
            </div>
            <h3 className={`text-xs font-bold ${TXT_MAIN}`}>AI Kimlik & Profil</h3>
          </div>
          <div className="flex items-center gap-1.5">
            <button type="button" disabled={isProfileLoading} onClick={onRefreshProfile} className="ch-mini-btn" title="Profili Yeniden Analiz Et">
              <AppIcon name="spin" className={`w-2.5 h-2.5 ${isProfileLoading ? 'animate-spin' : ''}`} />
              <span>{isProfileLoading ? '...' : 'Yenile'}</span>
            </button>
            {!isEditingProfile ? (
              <button type="button" onClick={onStartEditProfile} className="ch-mini-pri">
                Düzenle
              </button>
            ) : (
              <button type="button" onClick={onSaveProfileOverride} disabled={isProfileLoading} className="ch-mini-pri bg-emerald-600">
                Kaydet
              </button>
            )}
          </div>
        </div>

        {isEditingProfile ? (
          <div className="space-y-2 text-xs">
            {[
              ['Niş Adı', 'niche_label', 'Örn: Psikoloji & İnsan Davranışı'],
              ['İçerik Tarzı', 'content_style', 'Örn: anlatı/gizem, veri/analiz, eğitim, kıyaslama'],
              ['Hedef Kitle', 'audience', 'Hedef kitle tanımı...'],
              ['Anlatım Tonu', 'tone', 'Örn: gizemli, analitik, tempolu'],
            ].map(([lbl, key, placeholder]) => (
              <div key={key}>
                <label className="ch-lbl-xs">{lbl}</label>
                <input
                  type="text"
                  value={String((editProfileForm as Record<string, unknown>)[key] || '')}
                  onChange={(e) => setEditProfileForm((p) => ({ ...p, [key]: e.target.value }))}
                  className={INP_CLS}
                  placeholder={placeholder}
                />
              </div>
            ))}
            <div className="flex justify-end pt-1">
              <button type="button" onClick={() => setIsEditingProfile(false)} className="text-[10px] text-[#64748B] cursor-pointer">İptal</button>
            </div>
          </div>
        ) : channelProfile ? (
          <div className="space-y-2.5 text-xs">
            <div className="ch-row gap-1">
              <span className="font-bold text-sm text-[#0A192F] truncate">{channelProfile.niche_label}</span>
              <div className="flex items-center gap-1 shrink-0">
                <span className={channelProfile.confidence >= 0.7 ? 'ch-conf-ok' : 'ch-conf-lo'}>
                  %{Math.round(channelProfile.confidence * 100)} Güven
                </span>
                <span className="ch-kw text-[9px] text-[#64748B]">{channelProfile.source}</span>
              </div>
            </div>

            {channelProfile.confidence < 0.7 && (
              <div className="ch-warn-box space-y-1">
                <p>Kimlik düşük güvenle çıkarıldı, kanal açıklamasını zenginleştirin veya elle düzenleyin.</p>
                <button type="button" disabled={isProfileLoading} onClick={onRefreshProfile} className="px-2 py-0.5 rounded bg-amber-500/20 font-semibold cursor-pointer">
                  Yeniden Analiz Et
                </button>
              </div>
            )}

            <div className="space-y-1 text-[11px] text-[#334155]">
              <div>
                <span className="ch-lbl-xs">İçerik Tarzı & Ton</span>
                <span>{channelProfile.content_style} • {channelProfile.tone}</span>
              </div>
              <div>
                <span className="ch-lbl-xs">Hedef Kitle</span>
                <p className="line-clamp-2">{channelProfile.audience}</p>
              </div>
            </div>

            {channelProfile.niche_keywords?.length > 0 && (
              <div className="flex flex-wrap gap-1 pt-1">
                {channelProfile.niche_keywords.map((kw) => (
                  <span key={kw} className="ch-kw">#{kw}</span>
                ))}
              </div>
            )}
          </div>
        ) : (
          <div className="text-[11px] text-zinc-400 py-3 text-center">
            {isProfileLoading ? 'Profil analiz ediliyor...' : 'Profil verisi bulunamadı.'}
          </div>
        )}
      </div>
    </div>
  )
}

export const ChannelAnalyticsTab: FC<{
  timeCategory: '1_month' | '1_year' | 'all'
  setTimeCategory: (v: '1_month' | '1_year' | 'all') => void
  TimeFilterComponent: FC<{ value: '1_month' | '1_year' | 'all'; onChange: (val: '1_month' | '1_year' | 'all') => void }>
  avgViewsFormatted: string | null | undefined
  isLiveStatsLoading: boolean
  allVideosCount: number
  totalVideosCount: number
  totalShortsCount: number
  effectiveAnalytics: ChannelAnalytics
  filteredVideos?: RealVideoItem[]
}> = ({
  timeCategory,
  setTimeCategory,
  TimeFilterComponent,
  avgViewsFormatted,
  isLiveStatsLoading,
  allVideosCount,
  totalVideosCount,
  totalShortsCount,
  effectiveAnalytics,
  filteredVideos = [],
}) => (
  <div className="space-y-4">
    <TimeFilterComponent value={timeCategory} onChange={setTimeCategory} />
    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
      {[
        ['Ort. İzlenme', avgViewsFormatted || (isLiveStatsLoading ? '...' : '-'), `${allVideosCount} İçerik`],
        ['Medyan İzlenme', effectiveAnalytics.summary.median_views_formatted || '-', `Tepe: ${effectiveAnalytics.summary.max_views_formatted || '-'}`],
        ['Videolar', `${totalVideosCount} Video`, 'Uzun Format'],
        ['Shorts', `${totalShortsCount} Shorts`, '9:16 Kurgu'],
      ].map(([l, v, s]) => (
        <div key={l} className={`${CARD_CLS} ch-kpi space-y-1`}>
          <span className="text-[10px] text-zinc-400 uppercase block">{l}</span>
          <span className="ch-kpi-v">{v}</span>
          <span className="text-[10px] text-zinc-400 block truncate">{s}</span>
        </div>
      ))}
    </div>

    <div className="ch-chart-row">
      <ChannelTrendChart variant="video" analytics={effectiveAnalytics} title="Uzun Trend" subtitle="3-içerik ortalama" colorTheme="blue" />
      <ChannelTrendChart variant="short" analytics={effectiveAnalytics} title="Shorts Trend" subtitle="3-içerik ortalama" colorTheme="cyan" />
    </div>

    <div className="ch-chart-row">
      <ChannelDistributionChart analytics={effectiveAnalytics} />
      <DurationBracketChart videos={filteredVideos} />
    </div>

    <div className="ch-chart-row">
      <ChannelTrendChart variant="all" analytics={effectiveAnalytics} title="Genel Kanal Trendi" subtitle="Tüm formatlar birleşik seyir" colorTheme="blue" />
      <PerformanceBenchSummaryChart analytics={effectiveAnalytics} />
    </div>

    <div className="ch-chart-row">
      <ViralMultiplierCard outliers={effectiveAnalytics?.outliers} />
      <ViewTierDistributionCard tiers={effectiveAnalytics?.view_tiers} />
    </div>
  </div>
)
