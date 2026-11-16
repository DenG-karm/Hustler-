import type { FC, PointerEvent as ReactPointerEvent, RefObject } from 'react'
import { AppIcon } from '../../ui/AppIcon'
import type { TemplateSlotItem } from '../ChannelsScreen'
import { CIRC_BTN, TR_SHORT, T_BLOCK, baseName, fmt, type AudioMix, type StudioSharedCue } from './studioShared'

interface StudioTimelineProps {
  timelineRef: RefObject<HTMLDivElement | null>
  duration: number
  time: number
  isPlaying: boolean
  slots: TemplateSlotItem[]
  cues: StudioSharedCue[]
  activeCue?: StudioSharedCue
  previewIdx: number
  safeSelectedIdx: number
  mediaReadyPercent: number
  isAudioReady: boolean
  hasOrigAudio: boolean
  autoDuck: boolean
  audioPath?: string
  bgmPath?: string
  mix: AudioMix
  onSeek: (t: number) => void
  onTogglePlay: () => void
  onSelectScene: (idx: number) => void
  onOpenFxTab: (idx: number) => void
  onPointerSeek: (e: ReactPointerEvent<HTMLDivElement>) => void
  onSplitScene?: () => void
  onResizeScene?: (deltaSec: number) => void
  onAlignToAudio?: () => void
}

const WAVE_BARS = Array.from({ length: 48 }, (_, i) => 22 + Math.round(Math.abs(Math.sin(i * 0.65) * 65 + Math.cos(i * 1.1) * 13)))

export const StudioTimeline: FC<StudioTimelineProps> = ({
  timelineRef,
  duration,
  time,
  isPlaying,
  slots,
  cues,
  activeCue,
  previewIdx,
  safeSelectedIdx,
  mediaReadyPercent,
  isAudioReady,
  hasOrigAudio,
  autoDuck,
  audioPath,
  bgmPath,
  mix,
  onSeek,
  onTogglePlay,
  onSelectScene,
  onOpenFxTab,
  onPointerSeek,
  onSplitScene,
  onResizeScene,
  onAlignToAudio,
}) => {
  const pct = (s: number) => `${(Math.min(s, duration) / Math.max(0.1, duration)) * 100}%`
  const slotW = (s: { start_sec: number; end_sec: number }) => ({ left: pct(s.start_sec), width: `calc(${pct(s.end_sec - s.start_sec)} - 2px)` })
  const duckPct = Math.round((mix.duck_level ?? 0.2) * 100)
  const audioSummary = isAudioReady && bgmPath ? 'TTS + BGM + SFX Hazır' : isAudioReady ? 'TTS + SFX Hazır' : 'Ses Yok'

  return (
    <section className="shrink-0 border-t border-[#1E293B] bg-[#07090E] text-white px-4 py-2 space-y-1.5">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <div className="flex items-center gap-2">
          <span className="text-[10px] font-mono font-semibold uppercase tracking-wider text-slate-300">5 Katmanlı NLE Zaman Çizelgesi ({duration}s)</span>
          {autoDuck && <span className="px-1.5 py-0.5 rounded bg-[#0A192F] text-white border border-[#1E293B] text-[9px] font-mono font-bold">Auto-Ducking %{duckPct}</span>}
        </div>
        <div data-testid="timeline-transport-bar" className="flex items-center gap-1.5">
          <button type="button" onClick={() => onSeek(0)} className={`w-7 h-7 text-slate-300 hover:text-white ${CIRC_BTN}`} aria-label="Başa sar">
            <AppIcon name="rewind" className="w-3.5 h-3.5" />
          </button>
          <button type="button" onClick={onTogglePlay} className={`w-8 h-8 bg-[#0A192F] hover:bg-[#0F2544] border border-white/20 text-white font-bold shadow-xs ${CIRC_BTN}`} aria-label={isPlaying ? 'Duraklat' : 'Oynat'}>
            <AppIcon name={isPlaying ? 'pause' : 'play'} className="w-3.5 h-3.5" />
          </button>
          <span className="text-xs font-mono text-slate-300 w-20 text-center">{fmt(time)} / {fmt(duration)}</span>
          {onAlignToAudio && (
            <button type="button" onClick={onAlignToAudio} className="px-2 py-1 rounded bg-[#0F172A] hover:bg-[#1E293B] border border-[#334155] text-[10px] font-mono text-cyan-300">Sese Hizala</button>
          )}
          {onSplitScene && (
            <button type="button" onClick={onSplitScene} className="px-2 py-1 rounded bg-[#0F172A] hover:bg-[#1E293B] border border-[#334155] text-[10px] font-mono text-amber-300">✂ Böl</button>
          )}
          {onResizeScene && (
            <>
              <button type="button" onClick={() => onResizeScene(-0.5)} className="px-1.5 py-1 rounded bg-[#0F172A] hover:bg-[#1E293B] border border-[#334155] text-[10px] font-mono text-slate-300">-0.5s</button>
              <button type="button" onClick={() => onResizeScene(0.5)} className="px-1.5 py-1 rounded bg-[#0F172A] hover:bg-[#1E293B] border border-[#334155] text-[10px] font-mono text-slate-300">+0.5s</button>
            </>
          )}
        </div>
        <span className="px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 text-[10px] font-mono font-semibold">
          %{mediaReadyPercent} Medya • {audioSummary}
        </span>
      </div>

      <div ref={timelineRef} onPointerDown={onPointerSeek} onPointerMove={onPointerSeek} className="grid grid-cols-[68px_1fr] gap-x-3 gap-y-1 items-center cursor-pointer select-none touch-none">
        <span className="text-[10px] font-mono text-slate-400 text-right">Görsel</span>
        <div className="relative h-6 rounded-lg bg-[#0F172A] border border-[#1E293B] overflow-hidden">
          {slots.map((s, idx) => (
            <div
              key={s.slot_id || idx}
              data-testid={`timeline-slot-${idx}`}
              style={slotW(s)}
              onClick={(e) => { e.stopPropagation(); onSelectScene(idx) }}
              className={`${T_BLOCK} font-mono cursor-pointer ${s.media_path ? 'bg-[#0A192F] text-white border-[#1E3A5F]' : 'bg-[#1E293B]/60 border-dashed border-[#334155] text-slate-300'} ${idx === previewIdx ? 'ring-2 ring-white' : ''}`}
            >
              {s.media_path ? baseName(s.media_path) : s.label}
            </div>
          ))}
          <div className="absolute inset-y-0 w-0.5 bg-white pointer-events-none z-20" style={{ left: pct(time) }} />
        </div>

        <span className="text-[10px] font-mono text-slate-400 text-right">Geçiş / SFX</span>
        <div className="relative h-5 rounded-lg bg-[#0F172A] border border-[#1E293B] overflow-hidden">
          {slots.map((s, idx) => (
            <div
              key={`fx_${s.slot_id || idx}`}
              style={slotW(s)}
              onClick={(e) => { e.stopPropagation(); onOpenFxTab(idx) }}
              className={`${T_BLOCK} font-mono cursor-pointer gap-1 ${
                safeSelectedIdx === idx ? 'bg-[#0A192F] text-white border-white/50 font-bold' : 'bg-[#1E293B]/70 text-slate-300 border-[#334155]'
              }`}
            >
              <span>{TR_SHORT[s.transition || 'crossfade'] || 'FADE'} • {s.motionEffect || 'zoom_in'}</span>
            </div>
          ))}
          {slots.map((s, idx) =>
            s.start_sec > 0 ? (
              <span
                key={`cut_${s.slot_id || idx}`}
                onClick={(e) => { e.stopPropagation(); onOpenFxTab(idx) }}
                style={{ left: pct(s.start_sec) }}
                className="absolute top-1/2 -translate-x-1/2 -translate-y-1/2 z-10 px-1.5 py-0 rounded-full bg-[#0A192F] border border-amber-400/60 text-[8px] font-mono font-bold text-amber-300 shadow-xs"
              >
                {TR_SHORT[s.transition || 'crossfade'] || 'FADE'}{s.sfx && s.sfx !== 'none' ? `+${s.sfx}` : ''}
              </span>
            ) : null,
          )}
          <div className="absolute inset-y-0 w-0.5 bg-white pointer-events-none z-20" style={{ left: pct(time) }} />
        </div>

        <span className="text-[10px] font-mono text-slate-400 text-right">Altyazı</span>
        <div className="relative h-5 rounded-lg bg-[#0F172A] border border-[#1E293B] overflow-hidden">
          {cues.map((c, idx) => (
            <div key={c.index || idx} style={slotW(c)} className={`${T_BLOCK} text-[9px] truncate ${activeCue?.index === c.index ? 'bg-[#0A192F] text-white border-white/50 font-semibold' : 'bg-[#1E293B]/80 text-slate-300 border-[#334155]'}`}>
              {c.text}
            </div>
          ))}
          <div className="absolute inset-y-0 w-0.5 bg-white pointer-events-none z-20" style={{ left: pct(time) }} />
        </div>

        <span className="text-[10px] font-mono text-slate-400 text-right">Konuşma</span>
        <div className="relative h-5 rounded-lg bg-[#0F172A] border border-[#1E293B] overflow-hidden flex items-center justify-between px-2 text-[9px] font-mono">
          <svg viewBox="0 0 240 20" preserveAspectRatio="none" aria-hidden="true" className={`absolute inset-0 w-full h-full pointer-events-none ${audioPath ? 'opacity-45' : 'opacity-15'}`}>
            {WAVE_BARS.map((h, i) => (
              <rect key={i} x={i * 5 + 1} y={(20 - (h * 0.16)) / 2} width={3} height={Math.max(2, h * 0.16)} rx={1} fill={audioPath ? '#22D3EE' : '#64748B'} />
            ))}
          </svg>
          <span className={`relative z-10 px-1.5 rounded bg-[#07090E]/80 ${audioPath ? 'text-cyan-300 font-semibold' : 'text-slate-400'}`}>
            {audioPath ? `TTS: Hazır (%${mix.voice})` : `TTS: Yok (%${mix.voice})`}
          </span>
          <span className={`relative z-10 px-1.5 rounded bg-[#07090E]/80 ${hasOrigAudio ? 'text-emerald-400' : 'text-slate-500'}`}>
            {hasOrigAudio ? `Kaynak Ses: %${mix.template}` : 'Kaynak Ses: Kapalı'}
          </span>
          <div className="absolute inset-y-0 w-0.5 bg-white pointer-events-none z-20" style={{ left: pct(time) }} />
        </div>

        <span className="text-[10px] font-mono text-slate-400 text-right">BGM &amp; SFX</span>
        <div className="relative h-5 rounded-lg bg-[#0F172A] border border-[#1E293B] overflow-hidden flex items-center px-2 gap-2 text-[9px] font-mono">
          <div className={`absolute inset-y-0.5 inset-x-1 rounded bg-emerald-500/20 border border-emerald-500/40 pointer-events-none ${bgmPath ? 'opacity-100' : 'opacity-40'}`} />
          <span className={`relative z-10 ${bgmPath ? 'text-emerald-300 font-semibold truncate max-w-[45%]' : 'text-slate-400'}`}>
            {bgmPath ? `BGM: ${baseName(bgmPath)} (%${mix.bgm ?? 35})` : `BGM: Yok (%${mix.bgm ?? 35})`}
          </span>
          <span className="relative z-10 text-slate-500">•</span>
          <span className="relative z-10 text-amber-300">SFX: %{mix.sfx ?? 80}</span>
          {mix.suppress_vocals && <span className="relative z-10 text-emerald-400">• Vokal Bastırıcı</span>}
          {slots.map((s, idx) =>
            s.start_sec > 0 && s.sfx && s.sfx !== 'none' ? (
              <span key={`sfxm_${s.slot_id || idx}`} style={{ left: pct(s.start_sec) }} title={`${s.sfx} (${s.start_sec}s)`} className="absolute top-0.5 -translate-x-1/2 z-10 text-[9px] text-amber-400 pointer-events-none">
                ▲
              </span>
            ) : null,
          )}
          <div className="absolute inset-y-0 w-0.5 bg-white pointer-events-none z-20" style={{ left: pct(time) }} />
        </div>

        <span />
        <div className="relative h-3.5 select-none">
          {Array.from({ length: Math.floor(duration / 5) + 1 }, (_, i) => i * 5).map((s) => (
            <span key={s} className="absolute top-0.5 text-[8px] font-mono text-slate-400 -translate-x-1/2" style={{ left: pct(s) }}>{s}s</span>
          ))}
          <span className="absolute top-0 -translate-x-1/2 px-1 rounded bg-white text-[#07090E] text-[8px] font-mono font-bold z-30 pointer-events-none" style={{ left: pct(time) }}>
            {fmt(time)}
          </span>
        </div>
      </div>
    </section>
  )
}
