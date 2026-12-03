import { useState, type FC, type ReactNode } from 'react'
import { clipboardWrite } from '../../lib/clipboard'

function renderInline(text: string): ReactNode[] {
  return text.split(/(`[^`]+`|\*\*[^*]+\*\*)/g).map((part, idx) => {
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return <code key={idx} className="ai-ic">{part.slice(1, -1)}</code>
    }
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return <strong key={idx} className="font-semibold text-[#07090E]">{part.slice(2, -2)}</strong>
    }
    return part
  })
}

export const AiMessageRenderer: FC<{ text: string }> = ({ text }) => {
  const [copiedBlock, setCopiedBlock] = useState<number | null>(null)
  const segments = text.split(/```/g)

  const copyCode = (idx: number, raw: string) => {
    void clipboardWrite(raw).catch(() => {})
    setCopiedBlock(idx)
    window.setTimeout(() => setCopiedBlock((cur) => (cur === idx ? null : cur)), 1500)
  }

  return (
    <div className="ai-msg">
      {segments.map((seg, si) => {
        if (si % 2 === 1) {
          const nl = seg.indexOf('\n')
          const first = nl >= 0 ? seg.slice(0, nl).trim() : ''
          const hasLang = Boolean(first && /^[a-z0-9_-]{1,16}$/i.test(first))
          const code = (hasLang && nl >= 0 ? seg.slice(nl + 1) : seg).trim()
          return (
            <div key={si} className="ai-code">
              <div className="ai-code-h">
                <span>{hasLang ? first : 'Prompt / Kod'}</span>
                <button
                  type="button"
                  onClick={(e) => { e.stopPropagation(); copyCode(si, code) }}
                  className="cursor-pointer font-semibold text-slate-200 hover:text-white"
                >
                  {copiedBlock === si ? 'Kopyalandı' : 'Kopyala'}
                </button>
              </div>
              <pre className="whitespace-pre-wrap break-words font-mono text-[11px] leading-relaxed p-2">{code}</pre>
            </div>
          )
        }
        return seg.split('\n').map((rawLine, li) => {
          const line = rawLine.trim()
          if (!line) return null
          const hMatch = /^#{1,3}\s+(.+)$/.exec(line)
          if (hMatch) return <h4 key={`${si}_${li}`} className="ai-h">{renderInline(hMatch[1])}</h4>
          const numMatch = /^(\d+\.)\s+(.+)$/.exec(line)
          if (numMatch) {
            return (
              <div key={`${si}_${li}`} className="ai-li">
                <span className="font-mono text-[11px] font-bold text-[#0A192F] shrink-0">{numMatch[1]}</span>
                <span>{renderInline(numMatch[2])}</span>
              </div>
            )
          }
          const bulMatch = /^[-*]\s+(.+)$/.exec(line)
          if (bulMatch) {
            return (
              <div key={`${si}_${li}`} className="ai-li">
                <span className="text-[#0A192F] font-bold shrink-0">•</span>
                <span>{renderInline(bulMatch[1])}</span>
              </div>
            )
          }
          return <p key={`${si}_${li}`}>{renderInline(line)}</p>
        })
      })}
    </div>
  )
}
