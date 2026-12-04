import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Globe } from 'lucide-react'
import { useStudio } from '../context/StudioContext'

export default function RegisterPage() {
  const { register, openFeedback, t } = useStudio()
  const navigate = useNavigate()
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [agreed, setAgreed] = useState(false)
  const [showPass, setShowPass] = useState(false)
  const [showConfirm, setShowConfirm] = useState(false)

  const styleGallery = [
    { label: t('auth.styles.characterStudy'), image: '/images/neon-rain-detective.png' },
    { label: t('auth.styles.fantasyStory'), image: '/images/emerald-sky.png' },
    { label: t('auth.styles.threeDCharacter'), image: '/images/clockwork-lantern.png' },
    { label: t('auth.styles.cinematic'), image: '/images/obsidian-monolith.png' },
    { label: t('auth.styles.sciFiOdyssey'), image: '/images/skyline-whiskers.png' },
    { label: t('auth.styles.nijiStyle'), image: '/images/sakura-bridge.png' },
  ]

  const handleSubmit = (e) => {
    e.preventDefault()
    if (password !== confirm) {
      openFeedback(
        t('auth.passwordMismatchTitle'),
        t('auth.passwordMismatchMsg'),
        t('auth.validationKicker')
      )
      return
    }
    if (!agreed) {
      openFeedback(
        t('auth.acceptTermsTitle'),
        t('auth.acceptTermsMsg'),
        t('auth.validationKicker')
      )
      return
    }
    register(name || 'Narin K.', email || 'narin.k@airector.studio')
    navigate('/')
  }

  return (
    <div className="max-w-[1320px] mx-auto px-4 sm:px-8 py-10 lg:py-14">
      <div className="grid grid-cols-1 lg:grid-cols-[440px_1fr] gap-12 items-center">
        {/* Left Registration Card */}
        <div>
          <h1 className="text-3xl font-extrabold tracking-tight text-studio-text">
            {t('auth.createAccountTitle')}
          </h1>
          <p className="mt-2 text-sm text-studio-muted">{t('auth.createAccountSubtitle')}</p>

          <form onSubmit={handleSubmit} className="mt-6 studio-card p-6 space-y-4">
            <div>
              <label className="block text-xs font-medium text-studio-muted mb-2">
                {t('auth.displayName')}
              </label>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder={t('auth.yourNamePlaceholder')}
                className="studio-input"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-studio-muted mb-2">
                {t('auth.email')}
              </label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="studio-input"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-studio-muted mb-2">
                {t('auth.password')}
              </label>
              <div className="relative">
                <input
                  type={showPass ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={t('auth.enterPasswordPlaceholder')}
                  className="studio-input pr-14"
                />
                <button
                  type="button"
                  onClick={() => setShowPass((p) => !p)}
                  className="absolute right-3.5 top-1/2 -translate-y-1/2 text-xs text-studio-muted hover:text-studio-text"
                >
                  {showPass ? t('common.hide') : t('common.show')}
                </button>
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-studio-muted mb-2">
                {t('auth.confirmPassword')}
              </label>
              <div className="relative">
                <input
                  type={showConfirm ? 'text' : 'password'}
                  value={confirm}
                  onChange={(e) => setConfirm(e.target.value)}
                  placeholder={t('auth.reenterPasswordPlaceholder')}
                  className="studio-input pr-14"
                />
                <button
                  type="button"
                  onClick={() => setShowConfirm((p) => !p)}
                  className="absolute right-3.5 top-1/2 -translate-y-1/2 text-xs text-studio-muted hover:text-studio-text"
                >
                  {showConfirm ? t('common.hide') : t('common.show')}
                </button>
              </div>
            </div>

            <label className="flex items-center gap-2.5 text-xs text-studio-muted cursor-pointer pt-1">
              <input
                type="checkbox"
                checked={agreed}
                onChange={(e) => setAgreed(e.target.checked)}
                className="w-4 h-4 rounded-full accent-studio-orange"
              />
              {t('auth.agreeTerms')}
            </label>

            <button type="submit" className="studio-btn-primary w-full py-3">
              {t('auth.createAccountBtn')}
            </button>

            <div className="relative flex items-center justify-center py-1.5">
              <span className="border-t border-studio-border w-full" />
              <span className="px-3 bg-studio-card text-[11px] text-studio-subtle whitespace-nowrap">
                {t('auth.orSignUpWith')}
              </span>
              <span className="border-t border-studio-border w-full" />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <button
                type="button"
                onClick={() => {
                  register(name || 'Narin K.', email || 'narin.k@airector.studio')
                  navigate('/')
                }}
                className="studio-btn-secondary py-2.5 text-xs"
              >
                <Globe className="w-3.5 h-3.5" />
                Google
              </button>
              <button
                type="button"
                onClick={() => {
                  register(name || 'Narin K.', email || 'narin.k@airector.studio')
                  navigate('/')
                }}
                className="studio-btn-secondary py-2.5 text-xs"
              >
                <Globe className="w-3.5 h-3.5" />
                Facebook
              </button>
            </div>
          </form>

          <p className="mt-5 text-center text-xs text-studio-muted">
            {t('auth.alreadyHaveAccount')}{' '}
            <Link to="/login" className="font-semibold text-studio-orange hover:underline">
              {t('auth.signInLink')}
            </Link>
          </p>
        </div>

        {/* Right Style Gallery Grid */}
        <div className="hidden lg:block">
          <div className="grid grid-cols-3 gap-4">
            {styleGallery.map((item) => (
              <div
                key={item.label}
                className="h-[255px] rounded-2xl bg-studio-card border border-studio-border overflow-hidden flex flex-col group"
              >
                <div className="flex-1 overflow-hidden relative">
                  <img
                    src={item.image}
                    alt={item.label}
                    className="w-full h-full object-cover dark:opacity-30 opacity-85 dark:group-hover:opacity-60 group-hover:opacity-100 group-hover:scale-105 transition-all duration-500"
                  />
                </div>
                <div className="border-t border-studio-border px-3.5 py-2.5 text-xs font-medium text-studio-text bg-studio-card">
                  {item.label}
                </div>
              </div>
            ))}
          </div>

          <div className="mt-4">
            <div className="text-sm font-semibold text-studio-text">{t('auth.tagline')}</div>
            <div className="text-xs text-studio-subtle mt-1">{t('auth.modesSummary')}</div>
          </div>
        </div>
      </div>
    </div>
  )
}
