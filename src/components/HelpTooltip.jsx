import { useEffect, useRef, useState } from 'react'
import { HelpCircle, X } from 'lucide-react'

/**
 * Subtle contextual '?' help icon with hover/click popover and viewport clamping.
 */
export default function HelpTooltip({ title, content, className = '' }) {
  const [open, setOpen] = useState(false)
  const [pos, setPos] = useState({ top: 0, left: 0, placement: 'top' })
  const triggerRef = useRef(null)
  const popoverRef = useRef(null)

  const updatePosition = () => {
    const btn = triggerRef.current
    if (!btn) return
    const rect = btn.getBoundingClientRect()
    const popWidth = Math.min(280, window.innerWidth - 24)
    const spaceAbove = rect.top
    const placement = spaceAbove > 140 ? 'top' : 'bottom'

    let left = rect.left + rect.width / 2 - popWidth / 2
    left = Math.max(12, Math.min(left, window.innerWidth - popWidth - 12))

    const top =
      placement === 'top'
        ? Math.max(12, rect.top - 10)
        : Math.min(window.innerHeight - 12, rect.bottom + 10)

    setPos({ top, left, placement, width: popWidth })
  }

  useEffect(() => {
    if (!open) return undefined
    updatePosition()
    const onResize = () => updatePosition()
    const onKey = (e) => {
      if (e.key === 'Escape') setOpen(false)
    }
    const onClickOutside = (e) => {
      if (
        triggerRef.current &&
        !triggerRef.current.contains(e.target) &&
        popoverRef.current &&
        !popoverRef.current.contains(e.target)
      ) {
        setOpen(false)
      }
    }
    window.addEventListener('resize', onResize)
    window.addEventListener('scroll', onResize, true)
    document.addEventListener('keydown', onKey)
    document.addEventListener('mousedown', onClickOutside)
    return () => {
      window.removeEventListener('resize', onResize)
      window.removeEventListener('scroll', onResize, true)
      document.removeEventListener('keydown', onKey)
      document.removeEventListener('mousedown', onClickOutside)
    }
  }, [open])

  return (
    <span
      className={`inline-flex items-center align-middle ${className}`}
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
    >
      <button
        ref={triggerRef}
        type="button"
        onClick={(e) => {
          e.preventDefault()
          e.stopPropagation()
          setOpen((prev) => !prev)
        }}
        aria-label={title ? `Help: ${title}` : 'Help'}
        className="inline-flex items-center justify-center w-4 h-4 rounded-full text-studio-subtle hover:text-studio-orange hover:bg-studio-orange/10 transition-colors focus:outline-none focus:ring-1 focus:ring-studio-orange/60"
      >
        <HelpCircle className="w-3.5 h-3.5" />
      </button>

      {open && (
        <div
          ref={popoverRef}
          role="tooltip"
          onClick={(e) => e.stopPropagation()}
          style={{
            position: 'fixed',
            top: pos.top,
            left: pos.left,
            width: pos.width || 260,
            transform: pos.placement === 'top' ? 'translateY(-100%)' : 'translateY(0)',
            zIndex: 80,
          }}
          className="rounded-xl bg-studio-nav/95 backdrop-blur-md border border-studio-borderStrong shadow-studio p-3 text-left pointer-events-auto"
        >
          <div className="flex items-start justify-between gap-2">
            {title && <div className="text-xs font-bold text-studio-text">{title}</div>}
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="text-studio-subtle hover:text-studio-text p-0.5 rounded"
              aria-label="Close tooltip"
            >
              <X className="w-3 h-3" />
            </button>
          </div>
          <p className="mt-1 text-[11px] leading-relaxed text-studio-muted">{content}</p>
        </div>
      )}
    </span>
  )
}
