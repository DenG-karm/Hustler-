import React, { useEffect, useRef } from 'react'
import { useFlowStore } from '../../store/flowStore'
import { AppIcon } from './AppIcon'

const AUTO_DISMISS_MS = 6000

const shouldAutoDismissToast = (status: number, code?: string): boolean => {
  const upper = (code || '').toUpperCase()
  return status === 200 || upper === 'DISCOVERY_DEGRADED' || upper.includes('WARNING')
}

/**
 * Toast Bildirim Konteyneri (K-703)
 * Sağ üstte konumlanır; bilgilendirme/uyarı bildirimlerini 6 sn sonra otomatik kapatır.
 */
export const ToastContainer: React.FC = () => {
  const toasts = useFlowStore((s) => s.toasts)
  const dismissToast = useFlowStore((s) => s.dismissToast)
  const timersRef = useRef<Map<string, number>>(new Map())

  useEffect(() => {
    const activeIds = new Set(toasts.map((t) => t.id))
    for (const [id, handle] of timersRef.current.entries()) {
      if (!activeIds.has(id)) {
        window.clearTimeout(handle)
        timersRef.current.delete(id)
      }
    }
    for (const toast of toasts) {
      if (timersRef.current.has(toast.id) || !shouldAutoDismissToast(toast.status, toast.code)) continue
      const handle = window.setTimeout(() => {
        timersRef.current.delete(toast.id)
        dismissToast(toast.id)
      }, AUTO_DISMISS_MS)
      timersRef.current.set(toast.id, handle)
    }
  }, [toasts, dismissToast])

  useEffect(() => () => {
    for (const handle of timersRef.current.values()) window.clearTimeout(handle)
    timersRef.current.clear()
  }, [])

  if (toasts.length === 0) return null

  return (
    <div
      className="fixed top-14 right-4 z-50 flex flex-col gap-2 max-w-sm w-full pointer-events-none"
      data-testid="toast-container"
    >
      {toasts.map((toast) => {
        const isWarning = Boolean(toast.code?.includes('WARNING') || toast.code === 'DISCOVERY_DEGRADED')
        const isSuccess = toast.status === 200 && !isWarning
        const toneClasses = isSuccess
          ? 'border-emerald-500/30 text-emerald-700'
          : isWarning
            ? 'border-warning/40 text-warning'
            : 'border-destructive/35 text-destructive'
        const ledColor = isSuccess ? 'bg-emerald-400' : isWarning ? 'bg-warning' : 'bg-destructive'

        return (
          <div
            key={toast.id}
            className={`pointer-events-auto p-3.5 rounded-lg border studio-panel backdrop-blur bg-surface/95 transition-all animate-in slide-in-from-top-2 ${toneClasses}`}
            data-testid={`toast-${toast.id}`}
            role="alert"
          >
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-start gap-2.5 min-w-0">
                <span className={`w-2 h-2 rounded-full mt-1 shrink-0 ${ledColor}`} />
                <div className="space-y-0.5 min-w-0">
                  <div className="flex items-center gap-1.5">
                    <h4 className="text-[12px] font-semibold text-[#07090E] truncate">{toast.title}</h4>
                    {toast.code && (
                      <span className="text-[9px] font-mono px-1.5 py-0.5 rounded bg-[#EEF2F6] text-[#334155] shrink-0">
                        {toast.code}
                      </span>
                    )}
                  </div>
                  <p className="text-[11px] text-[#334155] leading-snug">{toast.message}</p>
                </div>
              </div>
              <button
                onClick={() => dismissToast(toast.id)}
                className="text-slate-500 hover:text-[#07090E] text-xs px-1.5 py-0.5 rounded-md hover:bg-[#F1F5F9] font-mono transition-colors shrink-0 outline-none ring-0 focus:outline-none focus:ring-0"
                aria-label="Kapat"
                data-testid={`toast-close-${toast.id}`}
              >
                <AppIcon name="close" className="w-3 h-3" />
              </button>
            </div>
          </div>
        )
      })}
    </div>
  )
}

