import { Link, useNavigate } from 'react-router-dom'
import { CreditCard, ShieldCheck } from 'lucide-react'
import { useStudio } from '../context/StudioContext'

export default function PaymentMethodsPage() {
  const navigate = useNavigate()
  const {
    user,
    cards,
    setDefaultCard,
    removeCard,
    promptPayEnabled,
    setPromptPayEnabled,
    openFeedback,
    t,
  } = useStudio()

  return (
    <div className="max-w-[1320px] mx-auto px-4 sm:px-8 pt-7 pb-16">
      {/* Breadcrumb */}
      <div className="flex items-center gap-2 text-xs text-studio-muted mb-3">
        <Link to="/" className="hover:text-studio-text transition-colors">
          {t('common.home')}
        </Link>
        <span>/</span>
        <Link to="/billing/history" className="hover:text-studio-text transition-colors">
          {t('payments.billingCrumb')}
        </Link>
        <span>/</span>
        <span className="text-studio-text">{t('payments.title')}</span>
      </div>

      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold tracking-tight text-studio-text">
            {t('payments.title')}
          </h1>
          <p className="mt-1.5 text-sm text-studio-muted">{t('payments.subtitle')}</p>
        </div>

        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => navigate('/billing/history')}
            className="studio-btn-secondary text-xs px-4 py-2.5"
          >
            {t('payments.viewHistory')}
          </button>
          <button
            type="button"
            onClick={() => navigate('/billing/link-card')}
            className="studio-btn-primary text-xs px-4 py-2.5"
          >
            <CreditCard className="w-4 h-4" />
            {t('payments.linkCard')}
          </button>
        </div>
      </div>

      {/* Main Grid */}
      <div className="mt-7 grid grid-cols-1 lg:grid-cols-[1.45fr_0.85fr] gap-5 items-start">
        {/* Saved Cards */}
        <div className="studio-card p-6">
          <div className="flex items-center justify-between pb-4 border-b border-studio-border">
            <h2 className="text-base font-bold text-studio-text">{t('payments.savedCards')}</h2>
            <span className="font-mono text-[11px] tracking-wider text-studio-muted">
              {cards.length}{' '}
              {cards.length === 1 ? t('payments.cardSingular') : t('payments.cardPlural')}
            </span>
          </div>

          <div className="mt-5 space-y-3.5">
            {cards.map((card) => (
              <div
                key={card.id}
                className={`rounded-xl p-4 border flex flex-col sm:flex-row sm:items-center justify-between gap-4 ${
                  card.isDefault
                    ? 'border-studio-orange bg-studio-input/60'
                    : 'border-studio-border bg-studio-input/40'
                }`}
              >
                <div className="flex items-center gap-4">
                  <div className="w-14 h-10 rounded-lg border border-studio-border bg-studio-card flex items-center justify-center font-mono text-xs font-bold text-studio-text shrink-0">
                    {card.brand}
                  </div>
                  <div>
                    <div className="flex items-center gap-2.5">
                      <span className="font-mono text-sm font-semibold text-studio-text tracking-wider">
                        •••• •••• •••• {card.last4}
                      </span>
                      {card.isDefault && (
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-amber-500/15 border border-amber-500/30 dark:text-amber-400 text-amber-700">
                          {t('payments.defaultBadge')}
                        </span>
                      )}
                    </div>
                    <div className="text-xs text-studio-muted mt-1">
                      {t('payments.expires')} {card.expiry} · {card.holder}
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  {card.isDefault ? (
                    <button
                      type="button"
                      onClick={() =>
                        openFeedback(
                          t('payments.cardSettingsTitle'),
                          t('payments.cardSettingsMsg', {
                            brand: card.brand,
                            last4: card.last4,
                          }),
                          t('payments.cardSettingsKicker')
                        )
                      }
                      className="studio-btn-secondary text-xs px-3.5 py-1.5"
                    >
                      {t('payments.manage')}
                    </button>
                  ) : (
                    <>
                      <button
                        type="button"
                        onClick={() => setDefaultCard(card.id)}
                        className="studio-btn-secondary text-xs px-3 py-1.5"
                      >
                        {t('payments.setDefault')}
                      </button>
                      <button
                        type="button"
                        onClick={() => removeCard(card.id)}
                        className="px-3 py-1.5 rounded-xl border border-rose-500/30 bg-rose-500/5 hover:bg-rose-500/15 dark:text-rose-400 text-rose-600 text-xs font-medium transition-colors"
                      >
                        {t('payments.remove')}
                      </button>
                    </>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Right Info Stack */}
        <div className="space-y-4">
          <div className="studio-card p-5">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-sm font-bold text-studio-text">{t('payments.promptPay')}</h3>
              <span className="px-2.5 py-0.5 rounded-full text-[11px] font-medium dark:bg-emerald-500/10 bg-emerald-50 dark:border-emerald-500/30 border-emerald-300 dark:text-emerald-400 text-emerald-700 border">
                {t('payments.instant')}
              </span>
            </div>
            <p className="mt-2 text-xs text-studio-muted leading-relaxed">
              {t('payments.promptPayDesc')}
            </p>
            <button
              type="button"
              onClick={() => setPromptPayEnabled((p) => !p)}
              className={`mt-4 w-full py-2.5 rounded-xl text-xs font-semibold border transition-colors ${
                promptPayEnabled
                  ? 'dark:border-emerald-500/50 border-emerald-400 dark:bg-emerald-500/15 bg-emerald-50 dark:text-emerald-300 text-emerald-700'
                  : 'border-studio-border bg-studio-elevated/80 hover:border-studio-borderStrong text-studio-text'
              }`}
            >
              {promptPayEnabled ? t('payments.promptPayEnabled') : t('payments.promptPayEnable')}
            </button>
          </div>

          <div className="studio-card p-5">
            <h3 className="text-sm font-bold text-studio-text">{t('payments.billingContact')}</h3>
            <p className="mt-1.5 text-xs text-studio-muted">{t('payments.receiptsSentTo')}</p>
            <div className="mt-2 font-mono text-xs font-semibold text-studio-text">
              {user.email}
            </div>
          </div>

          <div className="studio-card p-5 flex items-start gap-3">
            <ShieldCheck className="w-5 h-5 dark:text-emerald-400 text-emerald-600 shrink-0 mt-0.5" />
            <div>
              <h3 className="text-xs font-bold text-studio-text">{t('payments.encryptedTitle')}</h3>
              <p className="mt-1 text-xs text-studio-muted leading-relaxed">
                {t('payments.encryptedDesc')}
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
