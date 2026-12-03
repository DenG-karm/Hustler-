import { useEffect, useRef } from 'react'

export interface StudioShortcutHandlers {
  hasPopover: boolean
  onClosePopover: () => void
  onTogglePlay: () => void
  onUndo: () => void
  onRedo: () => void
  onCopyScene?: () => void
  onPasteScene?: () => void
  onDuplicateScene?: () => void
  onPrevScene: () => void
  onNextScene: () => void
  onSeekBy: (deltaSec: number) => void
  onSplitScene: () => void
  onDeleteScene: () => void
  onResizeScene: (deltaSec: number) => void
  onSeekHome: () => void
  onToggleShortcuts: () => void
}

function isEditableTarget(el: EventTarget | null): boolean {
  if (!(el instanceof HTMLElement)) return false
  const tag = el.tagName
  if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return true
  return el.isContentEditable
}

export function useStudioShortcuts(handlers: StudioShortcutHandlers) {
  const ref = useRef(handlers)
  ref.current = handlers

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const h = ref.current
      if (e.key === 'Escape') {
        if (h.hasPopover) {
          e.preventDefault()
          h.onClosePopover()
        }
        return
      }
      if (isEditableTarget(e.target) || isEditableTarget(document.activeElement)) return
      if (e.altKey) return

      const lower = e.key.toLowerCase()
      if (e.ctrlKey || e.metaKey) {
        if ((lower === 'z' && e.shiftKey) || lower === 'y') {
          e.preventDefault(); h.onRedo()
        } else if (lower === 'z' && !e.shiftKey) {
          e.preventDefault(); h.onUndo()
        } else if (lower === 'c' && !e.shiftKey && !window.getSelection?.()?.toString()) {
          e.preventDefault(); h.onCopyScene?.()
        } else if (lower === 'v' && !e.shiftKey) {
          e.preventDefault(); h.onPasteScene?.()
        } else if (lower === 'd') {
          e.preventDefault(); h.onDuplicateScene?.()
        }
        return
      }

      if (e.code === 'Space' || e.key === ' ') { e.preventDefault(); h.onTogglePlay(); return }
      if (e.key === 'ArrowLeft') { e.preventDefault(); if (e.shiftKey) h.onSeekBy(-1); else h.onPrevScene(); return }
      if (e.key === 'ArrowRight') { e.preventDefault(); if (e.shiftKey) h.onSeekBy(1); else h.onNextScene(); return }
      if (e.code === 'KeyS' || lower === 's') { e.preventDefault(); h.onSplitScene(); return }
      if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); h.onDeleteScene(); return }
      if (e.key === '[') { e.preventDefault(); h.onResizeScene(-0.5); return }
      if (e.key === ']') { e.preventDefault(); h.onResizeScene(0.5); return }
      if (e.key === 'Home') { e.preventDefault(); h.onSeekHome(); return }
      if (e.key === '?') { e.preventDefault(); h.onToggleShortcuts() }
    }

    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [])
}
