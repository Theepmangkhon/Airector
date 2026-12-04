import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowLeft, Lock } from 'lucide-react'
import { useStudio } from '../context/StudioContext'

export default function LinkCardPage() {
  const navigate = useNavigate()
  const { user, addCard, openFeedback, t } = useStudio()

  const [holder, setHolder] = useState(user.name || 'Narin K.')
  const [cardNumber, setCardNumber] = useState('4242 4242 4242 4242')
  const [expiry, setExpiry] = useState('08/28')
  const [cvv, setCvv] = useState('123')
  const [isDefault, setIsDefault] = useState(true)

  const digits = cardNumber.replace(/\D/g, '')
  const brand = digits.startsWith('5') ? 'MASTERCARD' : digits.startsWith('35') ? 'JCB' : 'VISA'
  const first4 = digits.slice(0, 4) || '4242'
  const last4 = digits.slice(-4) || '4242'

  const handleSubmit = (e) => {
    e.preventDefault()
    addCard({ holder, number: cardNumber, expiry, setDefault: isDefault })
    openFeedback(
      t('linkCard.cardLinkedTitle'),
      t('linkCard.cardLinkedMsg', { brand, last4 }),
      t('linkCard.cardLinkedKicker')
    )
    navigate('/billing/payment-methods')
  }

  return (
    <div className="max-w-[1320px] mx-auto px-4 sm:px-8 pt-7 pb-16">
      {/* Breadcrumb */}
      <div className="flex flex-wrap items-center gap-2 text-xs text-studio-muted mb-3">
        <Link to="/" className="hover:text-studio-text transition-colors">
          {t('common.home')}
        </Link>
        <span>/</span>
        <Link to="/billing/payment-methods" className="hover:text-studio-text transition-colors">
          {t('payments.title')}
        </Link>
        <span>/</span>
        <span className="text-studio-text">{t('linkCard.title')}</span>
      </div>

      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold tracking-tight text-studio-text">
            {t('linkCard.title')}
          </h1>
          <p className="mt-1.5 text-sm text-studio-muted">{t('linkCard.subtitle')}</p>
        </div>

        <button
          type="button"
          onClick={() => navigate('/billing/payment-methods')}
          className="studio-btn-secondary text-xs px-4 py-2.5 self-start sm:self-auto"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          {t('linkCard.back')}
        </button>
      </div>

      {/* Main Grid */}
      <div className="mt-7 grid grid-cols-1 lg:grid-cols-[380px_1fr] gap-5 items-start">
        {/* Left Card Preview */}
        <div className="space-y-4">
          <div className="rounded-2xl border border-studio-orange bg-studio-card p-6 shadow-orangeGlow">
            <div className="flex items-center justify-between">
              <span className="font-mono text-[11px] font-bold tracking-widest text-studio-orange">
                AIRECTOR PAY
              </span>
              <span className="font-mono text-xs font-bold text-studio-text">{brand}</span>
            </div>

            <div className="my-8 font-mono text-xl font-bold tracking-[0.2em] text-studio-text">
              {first4} •••• •••• {last4}
            </div>

            <div className="flex items-end justify-between">
              <div>
                <div className="font-mono text-[10px] text-studio-subtle uppercase">
                  {t('linkCard.cardholder')}
                </div>
                <div className="text-xs font-bold text-studio-text uppercase mt-0.5">
                  {holder || 'NARIN K.'}
                </div>
              </div>
              <div className="text-right">
                <div className="font-mono text-[10px] text-studio-subtle uppercase">
                  {t('linkCard.expires')}
                </div>
                <div className="font-mono text-xs font-bold text-studio-text mt-0.5">
                  {expiry || '08/28'}
                </div>
              </div>
            </div>
          </div>

          <div className="studio-card p-5">
            <h3 className="text-sm font-bold text-studio-text mb-3">
              {t('linkCard.acceptedNetworks')}
            </h3>
            <div className="flex flex-wrap gap-2">
              {['VISA', 'Mastercard', 'JCB'].map((net) => (
                <span
                  key={net}
                  className="px-3 py-1 rounded-lg border border-studio-border bg-studio-input font-mono text-[11px] text-studio-muted"
                >
                  {net}
                </span>
              ))}
            </div>
          </div>

          <div className="studio-card p-5 flex items-start gap-3">
            <Lock className="w-4 h-4 dark:text-emerald-400 text-emerald-600 shrink-0 mt-0.5" />
            <div>
              <h3 className="text-xs font-bold text-studio-text">{t('linkCard.pciTitle')}</h3>
              <p className="mt-1 text-xs text-studio-muted leading-relaxed">
                {t('linkCard.pciDesc')}
              </p>
            </div>
          </div>
        </div>

        {/* Right Form */}
        <form onSubmit={handleSubmit} className="studio-card p-6 space-y-5">
          <div className="pb-4 border-b border-studio-border">
            <h2 className="text-base font-bold text-studio-text">{t('linkCard.cardDetails')}</h2>
          </div>

          <div>
            <label className="block text-xs font-medium text-studio-muted mb-2">
              {t('linkCard.cardholderName')}
            </label>
            <input
              type="text"
              value={holder}
              onChange={(e) => setHolder(e.target.value)}
              required
              className="studio-input"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-studio-muted mb-2">
              {t('linkCard.cardNumber')}
            </label>
            <input
              type="text"
              value={cardNumber}
              onChange={(e) => setCardNumber(e.target.value)}
              required
              className="studio-input font-mono"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-studio-muted mb-2">
                {t('linkCard.expiryDate')}
              </label>
              <input
                type="text"
                value={expiry}
                onChange={(e) => setExpiry(e.target.value)}
                required
                className="studio-input font-mono"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-studio-muted mb-2">
                {t('linkCard.cvv')}
              </label>
              <input
                type="password"
                maxLength={4}
                value={cvv}
                onChange={(e) => setCvv(e.target.value)}
                required
                className="studio-input font-mono"
              />
            </div>
          </div>

          <label className="flex items-center gap-2.5 text-xs text-studio-muted cursor-pointer">
            <input
              type="checkbox"
              checked={isDefault}
              onChange={(e) => setIsDefault(e.target.checked)}
              className="w-4 h-4 rounded-full accent-studio-orange"
            />
            {t('linkCard.setDefault')}
          </label>

          <div className="pt-4 border-t border-studio-border flex items-center justify-end gap-3">
            <button
              type="button"
              onClick={() => navigate('/billing/payment-methods')}
              className="studio-btn-secondary text-xs px-5 py-2.5"
            >
              {t('common.cancel')}
            </button>
            <button type="submit" className="studio-btn-primary text-xs px-5 py-2.5">
              {t('linkCard.saveCard')}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
