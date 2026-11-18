import type { FC, RefObject } from 'react'
import type { ChannelItem } from '../../store/flowTypes'
import { AppIcon } from '../ui/AppIcon'
import { ChannelMediaPoolCard } from './ChannelMediaPoolCard'
import { AddShortsTemplateCard, ShortsTemplateCard } from './ChannelWorkspaceCards'
import {
  BADGE_BASE,
  BADGE_BLUE,
  BADGE_CYAN,
  BG_ACT,
  BTN_DARK,
  BTN_OUT,
  B_BOX,
  B_SEP,
  CARD_CLS,
  INP_CLS,
  TXT_MAIN,
  defaultSlots,
  themeToSubtitleStyle,
  type ChannelMediaAsset,
  type ChannelShortsTemplate,
  type NlePresetBlueprint,
} from './channelTypes'

interface ChannelTemplatesTabProps {
  activeChannel: ChannelItem
  tplFileRef: RefObject<HTMLInputElement | null>
  templateSubTab: 'gallery' | 'extract'
  setTemplateSubTab: (tab: 'gallery' | 'extract') => void
  isPickingFile: boolean
  onPickShortsTemplate: () => void
  onUploadFilePicked: (file: File) => void
  pendingProto: { title: string; hook: string } | null
  setPendingProto: (p: { title: string; hook: string } | null) => void
  activeTemplates: ChannelShortsTemplate[]
  onSelectTemplate: (tpl: ChannelShortsTemplate) => void
  onDeleteTemplate: (id: string) => void
  onSetTplTopic: (v: string) => void
  onSelectShortsTemplate: (tpl: ChannelShortsTemplate) => void
  cloneShortUrl: string
  setCloneShortUrl: (v: string) => void
  isCloningUrl: boolean
  onCloneTemplateFromUrl: (url: string) => void
  nlePresets: NlePresetBlueprint[]
  channelAssets?: ChannelMediaAsset[]
  isPoolBusy?: boolean
  onAddPoolAsset?: (kind: 'broll_video' | 'broll_image' | 'bgm') => void
  onDeletePoolAsset?: (assetId: string) => void
}

export const ChannelTemplatesTab: FC<ChannelTemplatesTabProps> = ({
  activeChannel,
  tplFileRef,
  templateSubTab,
  setTemplateSubTab,
  isPickingFile,
  onPickShortsTemplate,
  onUploadFilePicked,
  pendingProto,
  setPendingProto,
  activeTemplates,
  onSelectTemplate,
  onDeleteTemplate,
  onSetTplTopic,
  onSelectShortsTemplate,
  cloneShortUrl,
  setCloneShortUrl,
  isCloningUrl,
  onCloneTemplateFromUrl,
  nlePresets,
  channelAssets = [],
  isPoolBusy = false,
  onAddPoolAsset,
  onDeletePoolAsset,
}) => (
  <div className="space-y-4" data-testid="channel-templates-panel">
    <input
      ref={tplFileRef}
      type="file"
      accept="video/mp4,video/quicktime,video/webm,video/*"
      className="hidden"
      data-testid="template-file-input"
      onChange={(e) => {
        const f = e.target.files?.[0]
        if (f) onUploadFilePicked(f)
        e.target.value = ''
      }}
    />

    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-2 border-b border-[#E2E8F0]">
      <div className="inline-flex p-1 rounded-xl bg-[#F7F9FC] border border-[#E2E8F0]">
        <button
          type="button"
          onClick={() => setTemplateSubTab('gallery')}
          className={`px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5 ${
            templateSubTab === 'gallery' ? `${BG_ACT} shadow-xs` : 'text-[#64748B] hover:text-[#07090E]'
          }`}
        >
          <span>Şablonlar</span>
        </button>
        <button
          type="button"
          onClick={() => setTemplateSubTab('extract')}
          className={`px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5 ${
            templateSubTab === 'extract' ? `${BG_ACT} shadow-xs` : 'text-[#64748B] hover:text-[#07090E]'
          }`}
        >
          <span>Şablon Çıkart</span>
        </button>
      </div>

      {templateSubTab === 'gallery' && (
        <button
          type="button"
          onClick={onPickShortsTemplate}
          disabled={isPickingFile}
          className={`${BTN_OUT} inline-flex items-center gap-1.5 font-semibold text-xs`}
        >
          <AppIcon name="plus" className="w-3.5 h-3.5" />
          <span>+ Video Şablon Yükle</span>
        </button>
      )}
    </div>

    {templateSubTab === 'gallery' && (
      <div className="space-y-4">
        {pendingProto && (
          <div className="p-3 rounded-xl border border-[#0A192F]/25 bg-[#0A192F]/5 flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 text-xs">
            <div className="space-y-0.5">
              <div className="flex items-center gap-1.5 font-bold text-[#0A192F]">
                <AppIcon name="spark" className="w-3.5 h-3.5" />
                <span>Seçilen Fikir: {pendingProto.title}</span>
              </div>
              <p className="text-zinc-500 text-[11px]">Üretim stüdyosuna geçmek için bir 9:16 Shorts şablonu seçin veya serbest başlayın.</p>
            </div>
            <div className="flex items-center gap-1.5 shrink-0">
              <button
                type="button"
                onClick={() => {
                  onSetTplTopic(`${pendingProto.title} — ${pendingProto.hook}`)
                  onSelectShortsTemplate({
                    id: `free_${Date.now()}`,
                    channelId: activeChannel.id,
                    title: pendingProto.title,
                    filePath: '',
                    format: '9:16',
                    addedAt: Date.now(),
                    durationSec: 30,
                    slots: defaultSlots(30),
                    narrationScript: pendingProto.hook,
                  })
                  setPendingProto(null)
                }}
                className={`${BTN_OUT} bg-[#0A192F] hover:bg-[#0F2544] text-white border-transparent font-medium`}
              >
                Şablonsuz Serbest Başla
              </button>
              <button type="button" onClick={() => setPendingProto(null)} className={`${BTN_OUT} text-zinc-500`}>İptal</button>
            </div>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-6 p-3 min-h-[360px] overflow-x-auto select-none" style={{ perspective: '1400px' }}>
          {activeTemplates.map((tpl) => (
            <ShortsTemplateCard
              key={tpl.id}
              template={tpl}
              onSelect={onSelectTemplate}
              onDelete={onDeleteTemplate}
            />
          ))}
          <AddShortsTemplateCard onClick={onPickShortsTemplate} disabled={isPickingFile} />
        </div>

        {onAddPoolAsset && onDeletePoolAsset && (
          <ChannelMediaPoolCard
            assets={channelAssets}
            isBusy={isPoolBusy}
            onAddAsset={onAddPoolAsset}
            onDeleteAsset={onDeletePoolAsset}
          />
        )}
      </div>
    )}

    {templateSubTab === 'extract' && (
      <div className="space-y-5">
        <div className={`${CARD_CLS} space-y-3`}>
          <div className="flex items-start justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <div className={`w-8 h-8 rounded-xl flex items-center justify-center ${BADGE_CYAN}`}>
                <AppIcon name="film" className="w-4 h-4" />
              </div>
              <div>
                <h4 className={`text-xs font-bold ${TXT_MAIN}`}>YouTube Shorts Bağlantısından Şablon Çıkart</h4>
                <p className="text-[11px] text-zinc-500">Hedef videoyu 9:16 dikey formatta indirir, FFmpeg ile sahne kesim noktalarını ve zamanlamalı altyazı katmanlarını otomatik ayrıştırır.</p>
              </div>
            </div>
            <span className={`${BADGE_BASE} ${BADGE_CYAN} font-mono shrink-0`}>FFMPEG + TRANSCRIPT</span>
          </div>
          <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2 pt-1">
            <input
              type="url"
              value={cloneShortUrl}
              onChange={(e) => setCloneShortUrl(e.target.value)}
              placeholder="YouTube Shorts bağlantısı yapıştırın (https://youtube.com/shorts/...)..."
              className={`${INP_CLS} flex-1`}
            />
            <button
              type="button"
              disabled={!cloneShortUrl.trim() || isCloningUrl}
              onClick={() => onCloneTemplateFromUrl(cloneShortUrl)}
              className="px-4 py-2 rounded-xl text-xs font-bold bg-[#0A192F] hover:bg-[#0F2544] text-white disabled:opacity-40 cursor-pointer shrink-0"
            >
              {isCloningUrl ? 'Çıkartılıyor...' : 'Şablon Çıkart'}
            </button>
          </div>
        </div>

        <div className={`${CARD_CLS} space-y-4`}>
          <div className={`pb-2.5 border-b ${B_SEP} flex items-center justify-between`}>
            <div>
              <h4 className={`text-xs font-bold ${TXT_MAIN}`}>Kanala Özel NLE Kurgu Kalıpları ({activeChannel.name} İçin Uyarlanmış {nlePresets.length} Kalıp)</h4>
              <p className="text-[11px] text-zinc-500">Kanalınızın nişine göre uyarlanmış dinamik sahne kurguları, altyazı tipografisi ve kamera hareketleri.</p>
            </div>
            <span className={`${BADGE_BASE} ${BADGE_BLUE} font-mono`}>{nlePresets.length} KALIP</span>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {nlePresets.map((pr) => {
              const totalDur = Math.max(1, pr.duration_sec ?? 45)
              return (
                <div key={pr.id} className={`p-4 rounded-xl border ${B_BOX} bg-[#F7F9FC] hover:border-[#0A192F] flex flex-col justify-between space-y-3 transition-all`}>
                  <div className="space-y-2">
                    <div className="flex items-center justify-between gap-1">
                      <div className="flex items-center gap-1.5 flex-wrap">
                        <span className={`${BADGE_BASE} ${BADGE_CYAN} font-mono`}>{pr.category}</span>
                        {pr.fit_score != null && (
                          <span className={`${BADGE_BASE} ${pr.fit_score >= 80 ? 'bg-emerald-500/10 text-emerald-700 border-emerald-500/20' : pr.fit_score >= 60 ? 'bg-[#0A192F]/10 text-[#0A192F] border-[#0A192F]/20' : 'bg-[#EEF2F6] text-[#334155] border-[#CBD5E1]'} font-mono`}>
                            %{pr.fit_score} UYUM
                          </span>
                        )}
                      </div>
                      <span className="text-[10px] font-mono font-bold text-zinc-400">{pr.slots.length} KESİM • {totalDur}SN</span>
                    </div>
                    <h5 className={`text-xs font-bold ${TXT_MAIN}`}>{pr.title}</h5>
                    <p className="text-[11px] text-zinc-500 line-clamp-2 leading-relaxed">{pr.description}</p>
                    {pr.fit_reason && (
                      <div className="p-2 rounded bg-[#0A192F]/5 border border-[#0A192F]/15 text-[10px] text-[#0A192F] leading-tight">
                        {pr.fit_reason}
                      </div>
                    )}

                    <div className="space-y-1 pt-1">
                      <div className="flex items-center justify-between text-[9px] font-mono text-zinc-400">
                        <span>Ritim Dağılımı</span>
                        <span>{pr.slots.length} Sahne</span>
                      </div>
                      <div className="h-1.5 rounded-full overflow-hidden flex gap-0.5 bg-[#E2E8F0] p-0.5">
                        {pr.slots.map((s, idx) => {
                          const segW = Math.max(4, Math.round(((s.end_sec - s.start_sec) / totalDur) * 100))
                          const barColors = ['bg-[#0A192F]', 'bg-[#0F2544]', 'bg-[#1E3A5F]', 'bg-[#334155]', 'bg-[#64748B]', 'bg-[#07090E]']
                          return (
                            <div
                              key={s.slot_id || idx}
                              style={{ width: `${segW}%` }}
                              className={`h-full rounded-xs ${barColors[idx % barColors.length]}`}
                              title={`${s.label}: ${s.start_sec}s - ${s.end_sec}s`}
                            />
                          )
                        })}
                      </div>
                    </div>

                    {pr.subtitle_style && (() => {
                      const st = themeToSubtitleStyle(pr.subtitle_style)
                      return (
                        <div className="flex flex-wrap items-center gap-1.5 pt-1 text-[10px] font-mono text-[#64748B]">
                          <span className="px-1.5 py-0.5 rounded bg-[#EEF2F6] text-[#334155] text-[9px]">Font: {st.font.toUpperCase()}</span>
                          <span className="px-1.5 py-0.5 rounded bg-[#EEF2F6] text-[#334155] text-[9px]">Y: %{st.yPct}</span>
                          <span className="w-2.5 h-2.5 rounded-full border border-white/20 inline-block" style={{ backgroundColor: st.color }} />
                        </div>
                      )
                    })()}
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      const topicTitle = pendingProto ? `${pendingProto.title} — ${pendingProto.hook}` : pr.title
                      onSetTplTopic(topicTitle)
                      onSelectShortsTemplate({
                        id: `free_${pr.id}_${Date.now()}`,
                        channelId: activeChannel.id,
                        title: pendingProto ? pendingProto.title : pr.title,
                        filePath: '',
                        format: '9:16',
                        addedAt: Date.now(),
                        durationSec: pr.duration_sec ?? 45,
                        slots: pr.slots.map((s) => ({ ...s })),
                        subtitleStyle: themeToSubtitleStyle(pr.subtitle_style),
                        narrationScript: pendingProto ? pendingProto.hook : '',
                      })
                      if (pendingProto) setPendingProto(null)
                    }}
                    className={`${BTN_DARK} w-full`}
                  >
                    <span>Kalıbı Stüdyoda Aç</span>
                    <AppIcon name="right" className="w-3 h-3" />
                  </button>
                </div>
              )
            })}
          </div>
        </div>
      </div>
    )}
  </div>
)
