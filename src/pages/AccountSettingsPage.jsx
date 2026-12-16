import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { AlertTriangle, Eye, EyeOff, HelpCircle, Moon, PlayCircle, Sun, X } from 'lucide-react'
import { useStudio } from '../context/StudioContext'
import HelpTooltip from '../components/HelpTooltip'

export default function AccountSettingsPage() {
  const navigate = useNavigate()
  const {
    theme,
    setTheme,
    toggleTheme,
    user,
    setUser,
    preferences,
    setPreferences,
    connectedAccounts,
    setConnectedAccounts,
    openFeedback,
    logout,
    startTutorial,
    deleteUserAccount,
    t,
  } = useStudio()

  const [displayName, setDisplayName] = useState(user.name)
  const [email, setEmail] = useState(user.email)
  const [currentPassword, setCurrentPassword] = useState('••••••••••••')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')

  const [deleteModalOpen, setDeleteModalOpen] = useState(false)
  const [deletePassword, setDeletePassword] = useState('')
  const [showDeletePassword, setShowDeletePassword] = useState(false)
  const [deleteLoading, setDeleteLoading] = useState(false)
  const [deleteError, setDeleteError] = useState('')

  const handleConfirmDeleteAccount = async (e) => {
    e.preventDefault()
    if (!deletePassword) {
      setDeleteError('Please enter your current password to confirm account deletion.')
      return
    }
    setDeleteLoading(true)
    setDeleteError('')
    try {
      await deleteUserAccount(deletePassword)
      setDeleteModalOpen(false)
      setDeletePassword('')
      openFeedback(
        'Account Deleted',
        'Your account and all associated projects have been permanently deleted.',
        'Account'
      )
      navigate('/login', { replace: true })
    } catch (err) {
      setDeleteError(err.message || 'Unable to delete account. Please check your password and try again.')
    } finally {
      setDeleteLoading(false)
    }
  }

  const handleSaveProfile = (e) => {
    e.preventDefault()
    const initials = (displayName || 'NK')
      .trim()
      .split(/\s+/)
      .map((s) => s[0])
      .join('')
      .slice(0, 2)
      .toUpperCase()
    setUser((prev) => ({
      ...prev,
      name: displayName,
      email,
      initials: initials || prev.initials,
    }))
    openFeedback()
  }

  const handleUpdatePassword = (e) => {
    e.preventDefault()
    if (newPassword.length < 8) {
      openFeedback(
        t('settings.passwordShortTitle'),
        t('settings.passwordShortMsg'),
        t('settings.securityValKicker')
      )
      return
    }
    if (newPassword !== confirmPassword) {
      openFeedback(
        t('settings.passwordMismatchTitle'),
        t('settings.passwordMismatchMsg'),
        t('settings.securityValKicker')
      )
      return
    }
    setNewPassword('')
    setConfirmPassword('')
    openFeedback(
      t('settings.passwordUpdatedTitle'),
      t('settings.passwordUpdatedMsg'),
      t('settings.securityUpdKicker')
    )
  }

  const prefRows = [
    { key: 'notifyOnRender', label: t('settings.notifyOnRender') },
    { key: 'requireApproval', label: t('settings.requireApproval') },
    { key: 'bilingualSubtitles', label: t('settings.bilingualSubtitles') },
  ]

  return (
    <div className="max-w-[1320px] mx-auto px-4 sm:px-8 pt-7 pb-16">
      {/* Breadcrumb */}
      <div className="flex items-center gap-2 text-xs text-studio-muted mb-3">
        <Link to="/" className="hover:text-studio-text transition-colors">
          {t('common.home')}
        </Link>
        <span>/</span>
        <span className="text-studio-text">{t('settings.title')}</span>
      </div>

      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold tracking-tight text-studio-text">
            {t('settings.title')}
          </h1>
          <p className="mt-1.5 text-sm text-studio-muted">{t('settings.subtitle')}</p>
        </div>

        <button
          type="button"
          onClick={() => navigate('/plans')}
          className="studio-btn-secondary text-xs px-4 py-2.5 self-start sm:self-auto"
        >
          {t('settings.managePlan')}
        </button>
      </div>

      {/* Two-Column Settings Layout */}
      <div className="mt-7 grid grid-cols-1 lg:grid-cols-[440px_1fr] gap-5 items-start">
        {/* Left Column */}
        <div className="space-y-4">
          {/* Profile Summary */}
          <div className="studio-card p-5 flex items-center justify-between gap-3">
            <div className="flex items-center gap-3.5 min-w-0">
              <div className="w-12 h-12 rounded-full bg-studio-elevated border border-studio-borderStrong flex items-center justify-center text-sm font-bold text-studio-text shrink-0">
                {user.initials}
              </div>
              <div className="min-w-0">
                <div className="text-sm font-bold text-studio-text truncate">{user.name}</div>
                <div className="text-xs text-studio-muted truncate">{user.email}</div>
              </div>
            </div>
            <span className="px-3 py-0.5 rounded-full text-[11px] font-semibold border border-studio-orange/60 bg-studio-orange/15 text-studio-orange shrink-0">
              {user.plan}
            </span>
          </div>

          {/* Appearance / Theme */}
          <div className="studio-card p-5">
            <div className="flex items-center justify-between gap-3 mb-4">
              <div>
                <h2 className="text-sm font-bold text-studio-text">{t('settings.appearance')}</h2>
                <p className="text-xs text-studio-muted mt-0.5">{t('settings.appearanceDesc')}</p>
              </div>
              <button
                type="button"
                role="switch"
                aria-checked={theme === 'light'}
                aria-label="Toggle Light Mode"
                onClick={toggleTheme}
                className={`relative inline-flex h-6 w-11 shrink-0 items-center rounded-full border transition-colors ${
                  theme === 'light'
                    ? 'bg-studio-orange border-studio-orange'
                    : 'bg-studio-input border-studio-borderStrong'
                }`}
              >
                <span
                  className={`inline-block h-4 w-4 transform rounded-full bg-white shadow transition-transform ${
                    theme === 'light' ? 'translate-x-6' : 'translate-x-1'
                  }`}
                />
              </button>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <button
                type="button"
                onClick={() => setTheme('dark')}
                className={`rounded-xl border p-3 text-left transition-all flex items-center gap-3 ${
                  theme === 'dark'
                    ? 'border-studio-orange bg-studio-orange/10 text-studio-text'
                    : 'border-studio-border bg-studio-input/60 text-studio-muted hover:text-studio-text hover:border-studio-borderStrong'
                }`}
              >
                <span
                  className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 ${
                    theme === 'dark'
                      ? 'bg-studio-orange text-[#090C14]'
                      : 'bg-studio-elevated text-studio-muted'
                  }`}
                >
                  <Moon className="w-4 h-4" />
                </span>
                <div>
                  <div className="text-xs font-semibold">{t('settings.darkStudio')}</div>
                  <div className="text-[11px] text-studio-muted">{t('settings.darkStudioSub')}</div>
                </div>
              </button>

              <button
                type="button"
                onClick={() => setTheme('light')}
                className={`rounded-xl border p-3 text-left transition-all flex items-center gap-3 ${
                  theme === 'light'
                    ? 'border-studio-orange bg-studio-orange/10 text-studio-text'
                    : 'border-studio-border bg-studio-input/60 text-studio-muted hover:text-studio-text hover:border-studio-borderStrong'
                }`}
              >
                <span
                  className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 ${
                    theme === 'light'
                      ? 'bg-studio-orange text-[#090C14]'
                      : 'bg-studio-elevated text-studio-muted'
                  }`}
                >
                  <Sun className="w-4 h-4" />
                </span>
                <div>
                  <div className="text-xs font-semibold">{t('settings.lightMode')}</div>
                  <div className="text-[11px] text-studio-muted">{t('settings.lightModeSub')}</div>
                </div>
              </button>
            </div>
          </div>

          {/* Studio & Notification Preferences */}
          <div className="studio-card p-5">
            <h2 className="text-sm font-bold text-studio-text mb-4">
              {t('settings.preferencesTitle')}
            </h2>
            <div className="space-y-3.5">
              {prefRows.map((row) => {
                const enabled = preferences[row.key]
                return (
                  <button
                    key={row.key}
                    type="button"
                    onClick={() =>
                      setPreferences((prev) => ({ ...prev, [row.key]: !prev[row.key] }))
                    }
                    className="w-full flex items-center justify-between gap-3 text-left text-xs text-studio-text hover:opacity-90"
                  >
                    <span>{row.label}</span>
                    <span
                      className={`w-5 h-5 rounded-full border flex items-center justify-center shrink-0 transition-colors ${
                        enabled
                          ? 'bg-studio-orange border-studio-orange text-[#090C14]'
                          : 'border-studio-borderStrong bg-studio-input'
                      }`}
                    >
                      {enabled && <span className="text-[11px] font-bold">✓</span>}
                    </span>
                  </button>
                )
              })}
            </div>
          </div>

          {/* Connected Accounts */}
          <div className="studio-card p-5">
            <h2 className="text-sm font-bold text-studio-text mb-4">
              {t('settings.connectedAccounts')}
            </h2>
            <div className="space-y-3">
              <div className="rounded-xl border border-studio-border bg-studio-input/60 px-4 py-3 flex items-center justify-between">
                <span className="text-xs font-semibold text-studio-text">Google</span>
                <button
                  type="button"
                  onClick={() =>
                    setConnectedAccounts((prev) => ({ ...prev, google: !prev.google }))
                  }
                  className={`px-2.5 py-0.5 rounded-full text-[11px] font-medium border ${
                    connectedAccounts.google
                      ? 'dark:bg-emerald-500/10 bg-emerald-50 dark:border-emerald-500/30 border-emerald-300 dark:text-emerald-400 text-emerald-700'
                      : 'text-studio-orange border-transparent'
                  }`}
                >
                  {connectedAccounts.google ? t('settings.connected') : t('settings.connect')}
                </button>
              </div>

              <div className="rounded-xl border border-studio-border bg-studio-input/60 px-4 py-3 flex items-center justify-between">
                <span className="text-xs font-semibold text-studio-text">Facebook</span>
                <button
                  type="button"
                  onClick={() =>
                    setConnectedAccounts((prev) => ({ ...prev, facebook: !prev.facebook }))
                  }
                  className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${
                    connectedAccounts.facebook
                      ? 'dark:bg-emerald-500/10 bg-emerald-50 dark:border-emerald-500/30 border-emerald-300 dark:text-emerald-400 text-emerald-700'
                      : 'text-studio-orange border-transparent hover:underline'
                  }`}
                >
                  {connectedAccounts.facebook ? t('settings.connected') : t('settings.connect')}
                </button>
              </div>
            </div>
          </div>

          {/* Help Center & Onboarding */}
          <div data-tour="settings-help" className="studio-card p-5 flex items-center justify-between gap-4">
            <div>
              <h2 className="text-sm font-bold text-studio-text flex items-center gap-1.5">
                <HelpCircle className="w-4 h-4 text-studio-orange" />
                Help Center &amp; Onboarding
                <HelpTooltip
                  title="Interactive Tutorial"
                  content="Replay the guided walkthrough anytime to review project creation, AI workflows, token regeneration, and video unlocks."
                />
              </h2>
              <p className="text-xs text-studio-muted mt-1">
                Replay the step-by-step interactive studio tutorial or explore feature tooltips.
              </p>
            </div>
            <button
              type="button"
              onClick={startTutorial}
              className="studio-btn-secondary px-3.5 py-2 text-xs inline-flex items-center gap-1.5 shrink-0"
            >
              <PlayCircle className="w-3.5 h-3.5 text-studio-orange" />
              Restart Tutorial
            </button>
          </div>

          {/* Danger Zone */}
          <div className="rounded-2xl border border-rose-500/35 dark:bg-rose-950/15 bg-rose-50 p-5 flex items-center justify-between gap-4">
            <div>
              <h2 className="text-xs font-bold dark:text-rose-400 text-rose-600 flex items-center gap-1.5">
                {t('settings.dangerZone')}
                <HelpTooltip
                  title="Delete Account"
                  content="Permanently deletes your account, projects, and wallet data after verifying your current password."
                />
              </h2>
              <p className="text-xs text-studio-muted mt-1">{t('settings.dangerDesc')}</p>
            </div>
            <button
              type="button"
              onClick={() => {
                setDeletePassword('')
                setDeleteError('')
                setShowDeletePassword(false)
                setDeleteModalOpen(true)
              }}
              className="px-3.5 py-2 rounded-xl border border-rose-500/45 dark:bg-rose-500/10 bg-white dark:hover:bg-rose-500/20 hover:bg-rose-100 dark:text-rose-300 text-rose-600 text-xs font-semibold shrink-0 transition-colors"
            >
              {t('settings.deleteAccount')}
            </button>
          </div>
        </div>

        {/* Right Column Forms */}
        <div className="space-y-5">
          {/* Profile Details */}
          <form onSubmit={handleSaveProfile} className="studio-card p-6">
            <h2 className="text-base font-bold text-studio-text pb-4 border-b border-studio-border">
              {t('settings.profileDetails')}
            </h2>

            <div className="mt-5 grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-medium text-studio-muted mb-2">
                  {t('settings.displayName')}
                </label>
                <input
                  type="text"
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  className="studio-input"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-studio-muted mb-2">
                  {t('settings.emailAddress')}
                </label>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="studio-input"
                />
              </div>
            </div>

            <div className="mt-5 flex justify-end">
              <button type="submit" className="studio-btn-primary text-xs px-5 py-2.5">
                {t('settings.saveProfile')}
              </button>
            </div>
          </form>

          {/* Security & Password */}
          <form onSubmit={handleUpdatePassword} className="studio-card p-6">
            <h2 className="text-base font-bold text-studio-text pb-4 border-b border-studio-border">
              {t('settings.securityPassword')}
            </h2>

            <div className="mt-5 space-y-4">
              <div>
                <label className="block text-xs font-medium text-studio-muted mb-2">
                  {t('settings.currentPassword')}
                </label>
                <input
                  type="password"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  className="studio-input"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-medium text-studio-muted mb-2">
                    {t('settings.newPassword')}
                  </label>
                  <input
                    type="password"
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    placeholder={t('settings.min8Chars')}
                    className="studio-input"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-studio-muted mb-2">
                    {t('settings.confirmNewPassword')}
                  </label>
                  <input
                    type="password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    placeholder={t('settings.reenterNewPassword')}
                    className="studio-input"
                  />
                </div>
              </div>
            </div>

            <div className="mt-6 flex justify-end">
              <button type="submit" className="studio-btn-secondary text-xs px-5 py-2.5">
                {t('settings.updatePassword')}
              </button>
            </div>
          </form>
        </div>
      </div>

      {/* Delete Account Password Confirmation Modal */}
      {deleteModalOpen && (
        <div
          className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
          onClick={() => !deleteLoading && setDeleteModalOpen(false)}
        >
          <div
            className="w-full max-w-[440px] rounded-2xl bg-studio-nav border border-rose-500/40 shadow-studio p-6"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3">
              <div className="w-10 h-10 rounded-xl bg-rose-500/15 border border-rose-500/30 flex items-center justify-center text-rose-400 shrink-0">
                <AlertTriangle className="w-5 h-5" />
              </div>
              <button
                type="button"
                disabled={deleteLoading}
                onClick={() => setDeleteModalOpen(false)}
                className="text-studio-muted hover:text-studio-text p-1 rounded-lg"
                aria-label="Close modal"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <h3 className="mt-4 text-lg font-bold text-studio-text">
              {t('settings.deleteAccount')}
            </h3>
            <p className="mt-1.5 text-xs leading-relaxed text-studio-muted">
              Are you sure you want to permanently delete your account? This action cannot be undone. All of your projects, stories, characters, scenes, and wallet records will be permanently removed.
            </p>

            <form onSubmit={handleConfirmDeleteAccount} className="mt-5 space-y-4">
              <div>
                <label className="block text-xs font-medium text-studio-muted mb-1.5">
                  {t('settings.currentPassword')}
                </label>
                <div className="relative">
                  <input
                    type={showDeletePassword ? 'text' : 'password'}
                    value={deletePassword}
                    onChange={(e) => setDeletePassword(e.target.value)}
                    placeholder="Enter your current password"
                    autoFocus
                    className="studio-input pr-10"
                    disabled={deleteLoading}
                  />
                  <button
                    type="button"
                    onClick={() => setShowDeletePassword((v) => !v)}
                    aria-label={showDeletePassword ? 'Hide password' : 'Show password'}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-studio-muted hover:text-studio-text"
                  >
                    {showDeletePassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>

              {deleteError && (
                <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
                  {deleteError}
                </div>
              )}

              <div className="grid grid-cols-2 gap-3 pt-1">
                <button
                  type="button"
                  disabled={deleteLoading}
                  onClick={() => setDeleteModalOpen(false)}
                  className="studio-btn-secondary w-full py-2.5 text-xs"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={deleteLoading}
                  className="w-full py-2.5 rounded-xl bg-rose-600 hover:bg-rose-500 disabled:opacity-60 text-white text-xs font-bold transition-colors"
                >
                  {deleteLoading ? 'Deleting...' : 'Confirm Delete'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
