import { Link, useNavigate } from 'react-router-dom'
import {
  Award,
  Clock,
  CreditCard,
  Film,
  LogOut,
  ReceiptText,
  Settings,
  Zap,
} from 'lucide-react'
import { useStudio } from '../context/StudioContext'
import HelpTooltip from './HelpTooltip'

function formatCountdown(totalSeconds) {
  const sec = Math.max(0, Math.floor(Number(totalSeconds) || 0))
  const h = String(Math.floor(sec / 3600)).padStart(2, '0')
  const m = String(Math.floor((sec % 3600) / 60)).padStart(2, '0')
  const s = String(sec % 60).padStart(2, '0')
  return `${h}:${m}:${s}`
}

export default function AccountPopover({ onClose }) {
  const { user, wallet, projects, logout, t } = useStudio()
  const navigate = useNavigate()

  const handleNavigate = (path) => {
    onClose()
    navigate(path)
  }

  const handleLogout = async () => {
    onClose()
    try {
      await logout()
      navigate('/login', { replace: true })
    } catch (error) {
      console.error('Sign out failed:', error.message)
    }
  }

  return (
    <div className="absolute right-0 mt-3 w-[312px] rounded-2xl bg-studio-nav border border-studio-border shadow-studio p-3 z-50">
      {/* User Header Card */}
      <div className="flex items-center justify-between gap-3 rounded-xl bg-studio-card border border-studio-border p-3 mb-2.5">
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-10 h-10 rounded-full border border-studio-orange/80 bg-studio-elevated flex items-center justify-center text-xs font-bold text-studio-orange shrink-0">
            {user.initials === 'NK' ? 'SJ' : user.initials}
          </div>
          <div className="min-w-0">
            <div className="text-sm font-semibold text-studio-text truncate">
              {user.quickMenuName || user.name}
            </div>
            <div className="text-[11px] text-studio-muted truncate">
              {user.quickMenuEmail || user.email}
            </div>
          </div>
        </div>
        <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold border border-studio-orange/60 bg-studio-orange/15 text-studio-orange shrink-0">
          {user.plan}
        </span>
      </div>

      {/* Token Wallet Box */}
      <div className="rounded-xl bg-studio-card border border-studio-border p-3.5 mb-2.5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-3">
            <Zap className="w-4 h-4 text-amber-400 fill-amber-400 shrink-0" />
            <div>
              <div className="text-[11px] text-studio-muted flex items-center gap-1">
                <span>{t('popover.tokenWallet')}</span>
                <HelpTooltip
                  title="Token Wallet"
                  content="Shows your available tokens, maximum regeneration capacity, and live cooldown timer for automatic passive token recovery."
                />
              </div>
              <div className="font-mono text-base font-bold text-studio-text tracking-tight">
                Token: {wallet.balance.toLocaleString()} / {wallet.max_capacity.toLocaleString()}
              </div>
            </div>
          </div>
          <button
            type="button"
            onClick={() => handleNavigate('/plans?tab=token')}
            className="px-3 py-1.5 rounded-full bg-studio-orange hover:bg-studio-orangeHover text-[#090C14] text-xs font-bold transition-colors"
          >
            {t('common.topUp')}
          </button>
        </div>

        {/* Cooldown Regeneration Status */}
        {wallet.regen_enabled && (
          <div className="mt-3 rounded-lg bg-studio-bg/70 border border-studio-border/80 px-2.5 py-2">
            {wallet.is_full ? (
              <div className="text-[11px] font-medium text-emerald-400">
                Token balance is full.
              </div>
            ) : (
              <>
                <div className="flex items-center justify-between text-[11px]">
                  <span className="text-studio-muted flex items-center gap-1">
                    <Clock className="w-3 h-3 text-studio-orange" />
                    Next token (+{wallet.regen_amount}) will be added in:
                  </span>
                  <span className="font-mono font-semibold text-studio-text">
                    {formatCountdown(wallet.next_regen_in_seconds)}
                  </span>
                </div>
                <div className="mt-1.5 w-full h-1.5 rounded-full bg-studio-track overflow-hidden">
                  <div
                    className="h-full rounded-full bg-studio-orange transition-all duration-500"
                    style={{ width: `${wallet.progress_percent || 0}%` }}
                  />
                </div>
              </>
            )}
          </div>
        )}

        <div className="border-t border-studio-border my-3" />

        <div className="flex items-center justify-between text-xs">
          <span className="text-studio-muted">{t('popover.videoQuotaLeft')}</span>
          <span className="font-mono text-studio-text">{user.quotaRemaining}</span>
        </div>
      </div>

      {/* Menu List */}
      <div className="space-y-0.5 text-[13px]">
        <Link
          to="/collection"
          onClick={onClose}
          className="flex items-center justify-between px-3 py-2.5 rounded-xl text-studio-text hover:bg-studio-card transition-colors"
        >
          <span className="flex items-center gap-3">
            <Film className="w-4 h-4 text-studio-muted" />
            {t('popover.myCollection')}
          </span>
          <span className="font-mono text-xs text-studio-muted">{projects.length}</span>
        </Link>

        <Link
          to="/plans"
          onClick={onClose}
          className="flex items-center gap-3 px-3 py-2.5 rounded-xl text-studio-text hover:bg-studio-card transition-colors"
        >
          <Award className="w-4 h-4 text-studio-muted" />
          {t('popover.subscriptionPlan')}
        </Link>

        <Link
          to="/billing/payment-methods"
          onClick={onClose}
          className="flex items-center gap-3 px-3 py-2.5 rounded-xl text-studio-text hover:bg-studio-card transition-colors"
        >
          <CreditCard className="w-4 h-4 text-studio-muted" />
          {t('popover.paymentMethods')}
        </Link>

        <Link
          to="/billing/history"
          onClick={onClose}
          className="flex items-center gap-3 px-3 py-2.5 rounded-xl text-studio-text hover:bg-studio-card transition-colors"
        >
          <ReceiptText className="w-4 h-4 text-studio-muted" />
          {t('popover.billingHistory')}
        </Link>

        <Link
          to="/settings"
          onClick={onClose}
          className="flex items-center gap-3 px-3 py-2.5 rounded-xl text-studio-text hover:bg-studio-card transition-colors"
        >
          <Settings className="w-4 h-4 text-studio-muted" />
          {t('popover.accountSettings')}
        </Link>
      </div>

      <div className="border-t border-studio-border my-2" />

      <button
        type="button"
        onClick={handleLogout}
        className="w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-[13px] font-medium dark:text-rose-400 text-rose-600 hover:bg-rose-500/10 transition-colors"
      >
        <LogOut className="w-4 h-4" />
        {t('popover.logOut')}
      </button>
    </div>
  )
}