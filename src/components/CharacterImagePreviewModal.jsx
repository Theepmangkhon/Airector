import { useEffect } from 'react'
import { X } from 'lucide-react'
import { resolveMediaUrl } from '../services/storyApi'

export default function CharacterImagePreviewModal({
  open,
  imageUrl,
  characterName,
  imageType,
  onClose,
}) {
  const resolved = open ? resolveMediaUrl(imageUrl) : null

  useEffect(() => {
    if (!open) return

    const onKeyDown = (e) => {
      if (e.key === 'Escape') onClose()
    }

    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [open, onClose])

  if (!open || !resolved) return null

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`${characterName || 'Character'} — ${imageType || 'Reference Image'}`}
      className="fixed inset-0 z-50 bg-black/85 backdrop-blur-xl flex items-center justify-center p-4 sm:p-8"
      onClick={onClose}
    >
      <div
        className="relative w-full max-w-[960px] rounded-3xl border border-white/15 bg-[#090F20]/95 backdrop-blur-2xl shadow-[0_30px_100px_rgba(0,0,0,0.8)] overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Top bar */}
        <div className="px-5 py-4 border-b border-white/10 flex items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2.5 min-w-0">
            <h2 className="text-base font-bold text-white truncate">
              {characterName || 'Character'}
            </h2>
            {imageType && (
              <span className="px-2.5 py-0.5 rounded-full font-mono text-[10px] font-bold tracking-wider uppercase bg-studio-orange/20 border border-studio-orange/40 text-studio-orange">
                {imageType}
              </span>
            )}
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close preview"
            className="w-9 h-9 rounded-xl bg-white/10 hover:bg-white/20 border border-white/15 flex items-center justify-center text-white transition-colors shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Image preview */}
        <div className="bg-black flex items-center justify-center p-2 sm:p-4">
          <img
            src={resolved}
            alt={`${characterName || 'Character'} ${imageType || 'Preview'}`}
            className="max-w-full max-h-[75vh] object-contain rounded-xl"
          />
        </div>
      </div>
    </div>
  )
}
