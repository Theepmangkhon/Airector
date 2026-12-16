import { Zap } from 'lucide-react'
import { useStudio } from '../context/StudioContext'
import HelpTooltip from './HelpTooltip'

export default function UnlockModal() {
  const { user, unlockModal, closeUnlockModal, confirmUnlockFilm, t } = useStudio()

  if (!unlockModal.open || !unlockModal.film) return null

  const film = unlockModal.film
  const price = film.unlockCost || 120

  return (
    <div
      className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4"
      onClick={closeUnlockModal}
    >
      <div
        className="w-full max-w-[440px] rounded-2xl bg-studio-nav border border-studio-border shadow-studio p-6"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Top Row */}
        <div className="flex items-start justify-between mb-6">
          <div className="w-11 h-11 rounded-xl bg-amber-500/15 border border-amber-500/20 flex items-center justify-center">
            <Zap className="w-5 h-5 text-amber-400 fill-amber-400" />
          </div>
          <div className="text-right">
            <div className="text-[11px] text-studio-muted">{t('popover.tokenWallet')}</div>
            <div className="font-mono text-sm font-bold text-studio-text mt-0.5">
              {user.tokens.toLocaleString()} {t('common.tokens')}
            </div>
          </div>
        </div>

        {/* Title & Subtitle */}
        <h2 className="text-xl font-bold text-studio-text tracking-tight flex items-center gap-2">
          {t('modals.unlockTitle')}
          <HelpTooltip
            title="Video Unlock"
            content="Tokens are deducted once from your wallet to permanently unlock full-resolution playback and download access for this film."
          />
        </h2>
        <p className="text-sm text-studio-muted mt-1.5">
          {t('modals.unlockDescPrefix')}{' '}
          <span className="text-studio-text font-medium">{film.title}</span>.
        </p>

        {/* Price Box */}
        <div className="mt-5 rounded-xl bg-studio-card border border-studio-border px-4 py-3.5 flex items-center justify-between">
          <span className="text-xs text-studio-muted">{t('modals.price')}</span>
          <span className="font-mono text-lg font-bold text-studio-text">
            {price} {t('common.tokens')}
          </span>
        </div>

        {/* Actions */}
        <div className="mt-6 grid grid-cols-2 gap-3">
          <button
            type="button"
            onClick={closeUnlockModal}
            className="studio-btn-secondary w-full py-3"
          >
            {t('modals.dontBuy')}
          </button>
          <button
            type="button"
            onClick={() => confirmUnlockFilm(film.id)}
            className="studio-btn-primary w-full py-3"
          >
            {t('modals.buyNow')}
          </button>
        </div>
      </div>
    </div>
  )
}
