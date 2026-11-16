import React from 'react'
import { useFlowStore } from '../../../store/flowStore'

export const StatusBar: React.FC = () => {
  const connectionState = useFlowStore((s) => s.connectionState)
  const reconnectAttempt = useFlowStore((s) => s.reconnectAttempt)

  return (
    <footer
      className="h-9 w-full bg-white border-t border-[#E2E8F0] text-[#07090E] px-4 flex items-center justify-between text-[11px] select-none shrink-0 z-20"
      data-testid="studio-status-bar"
    >
      {/* SOL: Canlı Sidecar & SQLite Durumu */}
      <div className="flex items-center gap-3">
        <div
          className="flex items-center gap-2 text-[#64748B]"
          data-testid="status-pill-sidecar"
        >
          <span
            className={`w-2 h-2 rounded-full shrink-0 ${
              connectionState === 'connected'
                ? 'bg-emerald-500'
                : connectionState === 'connecting' || connectionState === 'reconnecting'
                ? 'bg-warning animate-ping'
                : 'bg-destructive'
            }`}
          />
          <span className="text-[#07090E] font-medium">
            {connectionState === 'connected'
              ? 'Sidecar Çevrimiçi'
              : connectionState === 'connecting'
              ? 'Sidecar Bağlanıyor...'
              : connectionState === 'reconnecting'
              ? `Yeniden Bağlanılıyor (${reconnectAttempt})`
              : 'Sidecar Çevrimdışı'}
          </span>
        </div>

        <span className="hidden md:inline text-[#CBD5E1]">•</span>

        <div
          className="hidden md:flex items-center gap-1.5 text-[#64748B] font-mono text-[10px]"
          data-testid="status-pill-sqlite"
        >
          <span className="w-1.5 h-1.5 rounded-full bg-[#0A192F]" />
          <span>SQLite: WAL</span>
        </div>

        <span className="hidden lg:inline text-[#CBD5E1]">•</span>

        <div className="hidden lg:flex items-center gap-1.5 text-[#64748B] font-mono text-[10px]">
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
          <span>JobObject</span>
        </div>
      </div>

      {/* SAĞ: Sürüm & İzolasyon Özeti */}
      <div className="flex items-center gap-2 text-[10px] font-mono text-[#64748B]">
        <span className="px-2 py-0.5 rounded bg-[#F7F9FC] border border-[#E2E8F0]">v1.0.0 • ZERO-NET</span>
      </div>
    </footer>
  )
}
