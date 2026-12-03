import { useState, type FC } from 'react'
import { getIpcClient } from '../../../lib/ipc'
import { INP_CLS, mapTpl, type ChannelShortsTemplate } from '../channelTypes'

export interface ChannelAutomationRule {
  channel_id: string
  enabled: boolean
  brief_prompt: string
  cadence: 'daily' | 'weekly' | 'interval_hours'
  run_hour: number
  run_minute: number
  interval_hours: number
  template_id: string | null
  duration_sec: number
  mode: 'balanced' | 'fast' | 'deep'
  generate_audio: boolean
  last_run_at: number | null
  next_run_at: number | null
  last_template_id: string | null
  last_status: string
  last_error: string
  unread_draft_count: number
}

interface StudioAutomationDrawerProps {
  channelId: string
  channelName: string
  initialRule: ChannelAutomationRule
  templates: ChannelShortsTemplate[]
  onClose: () => void
  onSaved: (rule: ChannelAutomationRule) => void
  onRunCompleted: (rule: ChannelAutomationRule, tpl: ChannelShortsTemplate | null) => void
  onOpenTemplateById: (tplId: string) => void
}

export const StudioAutomationDrawer: FC<StudioAutomationDrawerProps> = ({
  channelId, channelName, initialRule, templates, onClose, onSaved, onRunCompleted, onOpenTemplateById,
}) => {
  const [form, setForm] = useState<ChannelAutomationRule>(initialRule)
  const [isSaving, setIsSaving] = useState(false)
  const [isRunning, setIsRunning] = useState(false)
  const [notice, setNotice] = useState('')

  const handleSave = async () => {
    if (isSaving) return
    setIsSaving(true)
    setNotice('')
    try {
      const res = await getIpcClient().proxyRequest('PUT', `/api/v1/channels/${channelId}/automation`, {
        enabled: form.enabled, brief_prompt: form.brief_prompt, cadence: form.cadence,
        run_hour: form.run_hour, run_minute: form.run_minute, interval_hours: form.interval_hours,
        template_id: form.template_id || null, duration_sec: form.duration_sec, mode: form.mode, generate_audio: form.generate_audio,
      })
      const saved = (res?.body as { automation?: ChannelAutomationRule } | undefined)?.automation
      if (res && res.status < 400 && saved) {
        setForm(saved); onSaved(saved); setNotice('Otomasyon kaydedildi.')
      } else setNotice('Kayıt başarısız.')
    } finally { setIsSaving(false) }
  }

  const handleRunNow = async () => {
    if (isRunning) return
    setIsRunning(true)
    setNotice('')
    try {
      const res = await getIpcClient().proxyRequest('POST', `/api/v1/channels/${channelId}/automation/run-now`, {})
      const b = (res?.body ?? {}) as { status?: string; error?: string; automation?: ChannelAutomationRule; template?: Record<string, unknown> }
      if (res && res.status < 400 && b.automation) {
        const mapped = b.template ? mapTpl(b.template, channelId) : null
        setForm(b.automation); onRunCompleted(b.automation, mapped)
        setNotice(b.status === 'failed' ? `Hata: ${b.error || 'Başarısız'}` : 'Taslak üretildi.')
      } else setNotice('Çalıştırılamadı.')
    } finally { setIsRunning(false) }
  }

  const nextRunText = form.enabled && form.next_run_at ? new Date(form.next_run_at * 1000).toLocaleString('tr-TR', { hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit' }) : 'Pasif'

  return (
    <div data-testid="studio-automation-drawer" className="ch-st-ref-pop space-y-2.5">
      <div className="flex items-center justify-between">
        <div>
          <div className="text-xs font-bold text-[#0A192F]">Kanal Otomasyonu • {channelName}</div>
          <div className="text-[10px] font-mono text-[#64748B]">Sonraki: {nextRunText} • Durum: {form.last_status}</div>
        </div>
        <button type="button" aria-label="Otomasyonu Kapat" onClick={onClose} className="text-xs text-zinc-400 hover:text-[#0A192F] cursor-pointer">✕</button>
      </div>

      <label className="flex items-center gap-2 text-xs font-semibold text-[#0A192F] cursor-pointer">
        <input type="checkbox" data-testid="automation-enabled-toggle" checked={form.enabled} onChange={(e) => setForm((f) => ({ ...f, enabled: e.target.checked }))} />
        <span>Zamanlayıcı Aktif</span>
      </label>

      <textarea
        rows={2} data-testid="automation-brief-input" value={form.brief_prompt}
        onChange={(e) => setForm((f) => ({ ...f, brief_prompt: e.target.value }))}
        placeholder="Periyodik Shorts brief'i yazın..." className={`${INP_CLS} resize-none text-xs`}
      />

      <div className="grid grid-cols-3 gap-1.5 text-[11px]">
        <select aria-label="Sıklık" data-testid="automation-cadence-select" value={form.cadence} onChange={(e) => setForm((f) => ({ ...f, cadence: e.target.value as ChannelAutomationRule['cadence'] }))} className="ch-st-sel max-w-full">
          <option value="daily">Günlük</option>
          <option value="weekly">Haftalık</option>
          <option value="interval_hours">Her X Saatte</option>
        </select>
        {form.cadence === 'interval_hours' ? (
          <input type="number" min={1} max={168} aria-label="Saat Aralığı" value={form.interval_hours} onChange={(e) => setForm((f) => ({ ...f, interval_hours: Number(e.target.value || 1) }))} className={INP_CLS} />
        ) : (
          <div className="flex items-center gap-1">
            <input type="number" min={0} max={23} aria-label="Saat" value={form.run_hour} onChange={(e) => setForm((f) => ({ ...f, run_hour: Number(e.target.value || 0) }))} className={`${INP_CLS} !px-1.5 text-center`} />
            <span>:</span>
            <input type="number" min={0} max={59} aria-label="Dakika" value={form.run_minute} onChange={(e) => setForm((f) => ({ ...f, run_minute: Number(e.target.value || 0) }))} className={`${INP_CLS} !px-1.5 text-center`} />
          </div>
        )}
        <select aria-label="Otomasyon Modu" value={form.mode} onChange={(e) => setForm((f) => ({ ...f, mode: e.target.value as ChannelAutomationRule['mode'] }))} className="ch-st-sel max-w-full">
          <option value="balanced">Dengeli</option>
          <option value="fast">Hızlı</option>
          <option value="deep">Derin</option>
        </select>
      </div>

      <div className="grid grid-cols-2 gap-1.5 text-[11px]">
        <select aria-label="Otomasyon Formatı" value={form.template_id ?? ''} onChange={(e) => setForm((f) => ({ ...f, template_id: e.target.value || null }))} className="ch-st-sel max-w-full">
          <option value="">Format: Otomatik</option>
          {templates.map((t) => <option key={t.id} value={t.id}>{t.title}</option>)}
        </select>
        <select aria-label="Otomasyon Süresi" value={form.duration_sec} onChange={(e) => setForm((f) => ({ ...f, duration_sec: Number(e.target.value) }))} className="ch-st-sel max-w-full">
          <option value={25}>25sn</option><option value={35}>35sn</option><option value={45}>45sn</option><option value={60}>60sn</option>
        </select>
      </div>

      {form.last_error && <div className="text-[10px] text-rose-700 bg-rose-50 rounded px-2 py-1">{form.last_error}</div>}
      {notice && <div className="text-[10px] text-[#1E40AF] font-medium">{notice}</div>}

      <div className="flex flex-wrap items-center justify-between gap-1.5 pt-1">
        <div className="flex items-center gap-1.5">
          <button type="button" data-testid="automation-save-btn" disabled={isSaving} onClick={() => void handleSave()} className="ch-st-pill ch-st-pill-on">{isSaving ? '...' : 'Kaydet'}</button>
          <button type="button" data-testid="automation-run-now-btn" disabled={isRunning} onClick={() => void handleRunNow()} className="ch-st-pill">{isRunning ? 'Üretiliyor...' : 'Şimdi Çalıştır'}</button>
        </div>
        {form.last_template_id && (
          <button type="button" data-testid="automation-open-last-btn" onClick={() => { onOpenTemplateById(form.last_template_id as string); onClose() }} className="text-[11px] font-semibold text-[#2563EB] hover:underline cursor-pointer">
            Son Taslağı Aç →
          </button>
        )}
      </div>
    </div>
  )
}
