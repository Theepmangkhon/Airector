import { useEffect } from 'react'
import { ChevronLeft, ChevronRight, RefreshCw, X } from 'lucide-react'
import { resolveMediaUrl } from '../services/storyApi'

export default function ImageLightboxModal({
  open,
  acts,
  activeIndex,
  visualStyleLabel,
  onClose,
  onSelectIndex,
  onRegenerate,
  t,
}) {
  const activeAct = open && activeIndex !== null ? acts[activeIndex] : null
  const imageUrl = activeAct ? resolveMediaUrl(activeAct.imageUrl) : null

  const availableIndices = acts
    .map((a, idx) => (resolveMediaUrl(a.imageUrl) ? idx : -1))
    .filter((idx) => idx !== -1)

  const currentPos = availableIndices.indexOf(activeIndex)
  const hasPrev = currentPos > 0
  const hasNext = currentPos !== -1 && currentPos < availableIndices.length - 1

  useEffect(() => {
    if (!open) return

    const onKeyDown = (e) => {
      if (e.key === 'Escape') onClose()
      if (e.key === 'ArrowLeft' && hasPrev) {
        onSelectIndex(availableIndices[currentPos - 1])
      }
      if (e.key === 'ArrowRight' && hasNext) {
        onSelectIndex(availableIndices[currentPos + 1])
      }
    }

    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [open, hasPrev, hasNext, currentPos, availableIndices, onClose, onSelectIndex])

  if (!open || !activeAct || !imageUrl) return null

  return (
    <div
      className="fixed inset-0 z-50 bg-black/85 backdrop-blur-xl flex items-center justify-center p-4 sm:p-8"
      onClick={onClose}
    >
      <div
        className="relative w-full max-w-[1040px] rounded-3xl border border-white/15 bg-[#090F20]/90 backdrop-blur-2xl shadow-[0_30px_100px_rgba(0,0,0,0.8)] overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Top Bar */}
        <div className="px-5 py-4 border-b border-white/10 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2.5 min-w-0">
            <span className="px-2.5 py-1 rounded-lg font-mono text-[11px] font-bold bg-studio-orange/20 border border-studio-orange/40 text-studio-orange">
              {t('approval.actPrefix')} {String(activeAct.actNumber || activeIndex + 1).padStart(2, '0')}
            </span>
            <h2 className="text-base font-bold text-white truncate">
              {activeAct.title || activeAct.label}
            </h2>
            {activeAct.mood && (
              <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-white/10 border border-white/15 text-white/90">
                {t(`approval.moods.${activeAct.mood}`)}
              </span>
            )}
            <span className="px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-white/5 border border-white/10 text-white/75">
              {visualStyleLabel}
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => {
                onRegenerate(activeIndex)
                onClose()
              }}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-white/10 hover:bg-white/15 border border-white/15 text-xs font-semibold text-white transition-colors"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              {t('approval.regenerateImage')}
            </button>

            <button
              type="button"
              onClick={onClose}
              aria-label={t('common.done')}
              className="w-9 h-9 rounded-xl bg-white/10 hover:bg-white/20 border border-white/15 flex items-center justify-center text-white transition-colors"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Large Preview */}
        <div className="relative bg-black flex items-center justify-center">
          <img
            src={imageUrl}
            alt={activeAct.title || activeAct.label}
            className="w-full max-h-[68vh] object-contain"
          />

          {hasPrev && (
            <button
              type="button"
              onClick={() => onSelectIndex(availableIndices[currentPos - 1])}
              aria-label="Previous Act"
              className="absolute left-3 top-1/2 -translate-y-1/2 w-10 h-10 rounded-full bg-black/65 hover:bg-black/85 border border-white/15 flex items-center justify-center text-white transition-colors"
            >
              <ChevronLeft className="w-5 h-5" />
            </button>
          )}

          {hasNext && (
            <button
              type="button"
              onClick={() => onSelectIndex(availableIndices[currentPos + 1])}
              aria-label="Next Act"
              className="absolute right-3 top-1/2 -translate-y-1/2 w-10 h-10 rounded-full bg-black/65 hover:bg-black/85 border border-white/15 flex items-center justify-center text-white transition-colors"
            >
              <ChevronRight className="w-5 h-5" />
            </button>
          )}
        </div>

        {/* Bottom Narrative Summary */}
        <div className="px-6 py-4 border-t border-white/10 bg-[#0B1123]/95">
          <p className="text-xs text-slate-300 leading-relaxed whitespace-pre-line">
            {activeAct.text}
          </p>
        </div>
      </div>
    </div>
  )
}
