import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Globe } from 'lucide-react'
import { useStudio } from '../context/StudioContext'

export default function RegisterPage() {
  const { register, signInWithProvider, t } = useStudio()
  const navigate = useNavigate()
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [agreed, setAgreed] = useState(false)
  const [showPass, setShowPass] = useState(false)
  const [showConfirm, setShowConfirm] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const styleGallery = [
    { label: t('auth.styles.characterStudy'), image: '/images/neon-rain-detective.png' },
    { label: t('auth.styles.fantasyStory'), image: '/images/emerald-sky.png' },
    { label: t('auth.styles.threeDCharacter'), image: '/images/clockwork-lantern.png' },
    { label: t('auth.styles.cinematic'), image: '/images/obsidian-monolith.png' },
    { label: t('auth.styles.sciFiOdyssey'), image: '/images/skyline-whiskers.png' },
    { label: t('auth.styles.nijiStyle'), image: '/images/sakura-bridge.png' },
  ]

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setNotice('')
    if (password !== confirm) { setError(t('auth.passwordMismatchMsg')); return }
    if (password.length < 8) { setError('Password must be at least 8 characters.'); return }
    if (!agreed) { setError(t('auth.acceptTermsMsg')); return }
    setLoading(true)
    try {
      const data = await register(name, email, password)
      if (data.session) navigate('/', { replace: true })
      else setNotice('Account created. Please check your email to confirm your account before signing in.')
    } catch (err) {
      setError(err.message || 'Unable to create your account.')
    } finally {
      setLoading(false)
    }
  }

  const handleProviderRegister = async (provider) => {
    setError('')
    try { await signInWithProvider(provider) }
    catch (err) { setError(err.message || `Unable to continue with ${provider}.`) }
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
                required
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
                required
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
                  minLength={8}
                  required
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
                  required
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

            {error && <p role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-400">{error}</p>}
            {notice && <p role="status" className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-400">{notice}</p>}
            <button type="submit" disabled={loading} className="studio-btn-primary w-full py-3 disabled:opacity-60">
              {loading ? 'Creating account…' : t('auth.createAccountBtn')}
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
                onClick={() => handleProviderRegister('google')}
                className="studio-btn-secondary py-2.5 text-xs"
              >
                <Globe className="w-3.5 h-3.5" />
                Google
              </button>
              <button
                type="button"
                onClick={() => handleProviderRegister('facebook')}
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