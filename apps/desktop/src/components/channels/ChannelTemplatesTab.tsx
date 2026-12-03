import { useRef, type FC, type RefObject } from 'react'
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
  B_SEP,
  CARD_CLS,
  INP_CLS,
  TXT_MAIN,
  defaultSlots,
  exportTemplateJson,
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
  extractMode?: 'broll' | 'blueprint'
  setExtractMode?: (m: 'broll' | 'blueprint') => void
  extractSensitivity?: 'low' | 'normal' | 'high'
  setExtractSensitivity?: (s: 'low' | 'normal' | 'high') => void
  extractAudioStt?: boolean
  setExtractAudioStt?: (v: boolean) => void
  onImportTemplateJson?: (raw: Record<string, unknown>) => void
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
  extractMode = 'broll',
  setExtractMode,
  extractSensitivity = 'normal',
  setExtractSensitivity,
  extractAudioStt = true,
  setExtractAudioStt,
  onImportTemplateJson,
  channelAssets = [],
  isPoolBusy = false,
  onAddPoolAsset,
  onDeletePoolAsset,
}) => {
  const jsonImportRef = useRef<HTMLInputElement>(null)

  return (
  <div className="space-y-4" data-testid="channel-templates-panel">
    <input
      ref={jsonImportRef}
      type="file"
      accept=".json,application/json"
      className="hidden"
      data-testid="template-json-import-input"
      onChange={(e) => {
        const f = e.target.files?.[0]
        if (f && onImportTemplateJson) {
          void f.text().then((txt) => {
            try {
              const parsed = JSON.parse(txt) as unknown
              if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
                onImportTemplateJson(parsed as Record<string, unknown>)
              }
            } catch { /* ignore invalid json */ }
          })
        }
        e.target.value = ''
      }}
    />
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

    <div className="ch-subbar">
      <div className="ch-seg-wrap">
        <button
          type="button"
          onClick={() => setTemplateSubTab('gallery')}
          className={`ch-seg-btn ${templateSubTab === 'gallery' ? `${BG_ACT} shadow-xs` : 'text-[#64748B] hover:text-[#07090E]'}`}
        >
          <span>Şablonlar</span>
        </button>
        <button
          type="button"
          onClick={() => setTemplateSubTab('extract')}
          className={`ch-seg-btn ${templateSubTab === 'extract' ? `${BG_ACT} shadow-xs` : 'text-[#64748B] hover:text-[#07090E]'}`}
        >
          <span>Şablon Çıkart</span>
        </button>
      </div>

      {templateSubTab === 'gallery' && (
        <div className="flex items-center gap-2 flex-wrap">
          {onImportTemplateJson && (
            <button
              type="button"
              onClick={() => jsonImportRef.current?.click()}
              className={`${BTN_OUT} ch-act-row`}
            >
              <span>.JSON İçe Aktar</span>
            </button>
          )}
          <button
            type="button"
            onClick={onPickShortsTemplate}
            disabled={isPickingFile}
            className={`${BTN_OUT} ch-act-row`}
          >
            <AppIcon name="plus" className="w-3.5 h-3.5" />
            <span>+ Video Şablon Yükle</span>
          </button>
        </div>
      )}
    </div>

    {templateSubTab === 'gallery' && (
      <div className="space-y-4">
        {pendingProto && (
          <div className="ch-proto-ban">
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
                className={`${BTN_OUT} bg-[#0A192F] text-white border-transparent font-medium`}
              >
                Şablonsuz Serbest Başla
              </button>
              <button type="button" onClick={() => setPendingProto(null)} className={`${BTN_OUT} text-zinc-500`}>İptal</button>
            </div>
          </div>
        )}

        <div className="ch-deck" style={{ perspective: '1400px' }}>
          {activeTemplates.map((tpl) => (
            <ShortsTemplateCard
              key={tpl.id}
              template={tpl}
              onSelect={onSelectTemplate}
              onDelete={onDeleteTemplate}
              onExportJson={exportTemplateJson}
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
              <div className={`ch-ext-ico ${BADGE_CYAN}`}>
                <AppIcon name="film" className="w-4 h-4" />
              </div>
              <div>
                <h4 className={`text-xs font-bold ${TXT_MAIN}`}>YouTube Shorts Bağlantısından Şablon Çıkart</h4>
                <p className="text-[11px] text-zinc-500">Hedef videoyu 9:16 dikey formatta indirir, FFmpeg ile sahne kesim noktalarını ve zamanlamalı altyazı katmanlarını otomatik ayrıştırır.</p>
              </div>
            </div>
            <span className={`${BADGE_BASE} ${BADGE_CYAN} font-mono shrink-0`}>FFMPEG + TRANSCRIPT</span>
          </div>
          <div className="ch-tbar">
            <label className="inline-flex items-center gap-1.5 text-zinc-600">
              <span className="font-semibold">Mod:</span>
              <select aria-label="Çıkartma Modu" value={extractMode} onChange={(e) => setExtractMode?.(e.target.value as 'broll' | 'blueprint')} className="ch-sel">
                <option value="broll">Temiz İskelet [B-Roll]</option>
                <option value="blueprint">Referans Katmanı [Blueprint]</option>
              </select>
            </label>
            <label className="inline-flex items-center gap-1.5 text-zinc-600">
              <span className="font-semibold">Kesim Hassasiyeti:</span>
              <select aria-label="Kesim Hassasiyeti" value={extractSensitivity} onChange={(e) => setExtractSensitivity?.(e.target.value as 'low' | 'normal' | 'high')} className="ch-sel">
                <option value="low">Düşük</option>
                <option value="normal">Normal</option>
                <option value="high">Hızlı</option>
              </select>
            </label>
            <label className="inline-flex items-center gap-1.5 cursor-pointer text-zinc-700 font-medium">
              <input type="checkbox" checked={extractAudioStt} onChange={(e) => setExtractAudioStt?.(e.target.checked)} className="rounded" />
              <span>Konuşma Çıkar (YT + Groq STT)</span>
            </label>
          </div>
          <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2 pt-1">
            <input
              type="url"
              value={cloneShortUrl}
              onChange={(e) => setCloneShortUrl(e.target.value)}
              placeholder="YouTube Shorts bağlantısı yapıştırın (https://youtube.com/shorts/...)..."
              className={`${INP_CLS} flex-1`}
            />
            <button type="button" disabled={!cloneShortUrl.trim() || isCloningUrl} onClick={() => onCloneTemplateFromUrl(cloneShortUrl)} className="ch-ext-btn">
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
          <div className="ch-tgrid">
            {nlePresets.map((pr) => {
              const totalDur = Math.max(1, pr.duration_sec ?? 45)
              return (
                <div key={pr.id} className="ch-preset-card transition-all">
                  <div className="space-y-2">
                    <div className="flex items-center justify-between gap-1">
                      <div className="flex items-center gap-1.5 flex-wrap">
                        <span className={`${BADGE_BASE} ${BADGE_CYAN} font-mono`}>{pr.category}</span>
                        {pr.fit_score != null && (
                          <span className={`${BADGE_BASE} ${pr.fit_score >= 80 ? 'ch-fit-hi' : pr.fit_score >= 60 ? 'ch-fit-md' : 'ch-fit-lo'} font-mono`}>
                            %{pr.fit_score} UYUM
                          </span>
                        )}
                      </div>
                      <span className="text-[10px] font-mono font-bold text-zinc-400">{pr.slots.length} KESİM • {totalDur}SN</span>
                    </div>
                    <h5 className={`text-xs font-bold ${TXT_MAIN}`}>{pr.title}</h5>
                    <p className="text-[11px] text-zinc-500 line-clamp-2 leading-relaxed">{pr.description}</p>
                    {pr.fit_reason && <div className="ch-fit-box">{pr.fit_reason}</div>}

                    <div className="space-y-1 pt-1">
                      <div className="flex items-center justify-between text-[9px] font-mono text-zinc-400">
                        <span>Ritim Dağılımı</span>
                        <span>{pr.slots.length} Sahne</span>
                      </div>
                      <div className="ch-rhythm">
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
                          <span className="ch-tag-sm">Font: {st.font.toUpperCase()}</span>
                          <span className="ch-tag-sm">Y: %{st.yPct}</span>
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
}
