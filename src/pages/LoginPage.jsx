import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Globe } from 'lucide-react'
import { useStudio } from '../context/StudioContext'

const PREVIEW_THUMBS = [
  '/images/neon-rain-detective.png',
  '/images/sakura-bridge.png',
  '/images/emerald-sky.png',
  '/images/skyline-whiskers.png',
  null,
  '/images/obsidian-monolith.png',
  '/images/clockwork-lantern.png',
  '/images/neon-rain-detective.png',
  '/images/sakura-bridge.png',
]

export default function LoginPage() {
  const { login, openFeedback, signInWithProvider, t } = useStudio()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setNotice('')
    setLoading(true)
    try {
      await login(email, password)
      navigate('/', { replace: true })
    } catch (err) {
      setError(err.message || 'Unable to sign in. Please check your details.')
    } finally {
      setLoading(false)
    }
  }

  const handleResetPassword = () => {
    openFeedback(
      t('auth.resetTitle'),
      t('auth.resetMsg', { email }),
      t('auth.accountRecovery')
    )
  }

  const handleProviderLogin = async (provider) => {
    setError('')
    try { await signInWithProvider(provider) }
    catch (err) { setError(err.message || `Unable to sign in with ${provider}.`) }
  }

  return (
    <div className="max-w-[1320px] mx-auto px-4 sm:px-8 py-12 lg:py-16">
      <div className="grid grid-cols-1 lg:grid-cols-[440px_1fr] gap-12 items-center">
        {/* Left Auth Card */}
        <div>
          <h1 className="text-3xl font-extrabold tracking-tight text-studio-text">
            {t('auth.welcomeBack')}
          </h1>
          <p className="mt-2 text-sm text-studio-muted">{t('auth.signInSubtitle')}</p>

          <form onSubmit={handleSubmit} className="mt-7 studio-card p-6 space-y-4">
            <div>
              <label className="block text-xs font-medium text-studio-muted mb-2">
                {t('auth.email')}
              </label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                className="studio-input"
              />
            </div>

            <div>
              <div className="flex items-center justify-between mb-2">
                <label className="text-xs font-medium text-studio-muted">
                  {t('auth.password')}
                </label>
                <button
                  type="button"
                  onClick={handleResetPassword}
                  className="text-xs font-medium text-studio-orange hover:underline"
                >
                  {t('auth.forgotPassword')}
                </button>
              </div>
              <div className="relative">
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                  className="studio-input pr-14"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  className="absolute right-3.5 top-1/2 -translate-y-1/2 text-xs text-studio-muted hover:text-studio-text"
                >
                  {showPassword ? t('common.hide') : t('common.show')}
                </button>
              </div>
            </div>

            {error && <p role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-400">{error}</p>}
            {notice && <p role="status" className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-400">{notice}</p>}
            <button type="submit" disabled={loading} className="studio-btn-primary w-full py-3 mt-1 disabled:opacity-60">
              {loading ? 'Signing in…' : t('auth.signInBtn')}
            </button>

            <div className="relative flex items-center justify-center py-2">
              <span className="border-t border-studio-border w-full" />
              <span className="px-3 bg-studio-card text-[11px] text-studio-subtle whitespace-nowrap">
                {t('auth.orContinueWith')}
              </span>
              <span className="border-t border-studio-border w-full" />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <button
                type="button"
                onClick={() => handleProviderLogin('google')}
                className="studio-btn-secondary py-2.5 text-xs"
              >
                <Globe className="w-3.5 h-3.5" />
                Google
              </button>
              <button
                type="button"
                onClick={() => handleProviderLogin('facebook')}
                className="studio-btn-secondary py-2.5 text-xs"
              >
                <Globe className="w-3.5 h-3.5" />
                Facebook
              </button>
            </div>
          </form>

          <p className="mt-5 text-center text-xs text-studio-muted">
            {t('auth.noAccount')}{' '}
            <Link to="/register" className="font-semibold text-studio-orange hover:underline">
              {t('auth.signUpLink')}
            </Link>
          </p>
        </div>

        {/* Right 3x3 Showcase Grid */}
        <div className="hidden lg:block">
          <div className="grid grid-cols-3 gap-4">
            {PREVIEW_THUMBS.map((src, idx) =>
              src ? (
                <div
                  key={idx}
                  className="h-[155px] rounded-2xl bg-studio-card border border-studio-border overflow-hidden relative group"
                >
                  <img
                    src={src}
                    alt="Film preview"
                    className="w-full h-full object-cover dark:opacity-25 opacity-80 dark:group-hover:opacity-50 group-hover:opacity-100 transition-opacity duration-300"
                  />
                </div>
              ) : (
                <div
                  key={idx}
                  className="h-[155px] rounded-2xl bg-studio-card border border-studio-border flex flex-col items-center justify-center text-center"
                >
                  <span className="text-lg font-extrabold text-studio-orange">Airector</span>
                  <span className="text-[11px] text-studio-muted mt-1">{t('auth.studioTag')}</span>
                </div>
              )
            )}
          </div>

          <div className="mt-4 flex items-center justify-between text-xs">
            <span className="font-semibold text-studio-text">{t('auth.tagline')}</span>
            <span className="text-studio-subtle">{t('auth.modesSummary')}</span>
          </div>
        </div>
      </div>
    </div>
  )
}