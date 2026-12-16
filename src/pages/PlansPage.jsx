import { useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { Check, CircleDot, Clock, Zap } from 'lucide-react'
import { SUBSCRIPTION_PLANS, TOKEN_PACKAGES } from '../data/airectorData'
import { useStudio } from '../context/StudioContext'
import HelpTooltip from '../components/HelpTooltip'

function formatCountdown(totalSeconds) {
  const sec = Math.max(0, Math.floor(Number(totalSeconds) || 0))
  const h = String(Math.floor(sec / 3600)).padStart(2, '0')
  const m = String(Math.floor((sec % 3600) / 60)).padStart(2, '0')
  const s = String(sec % 60).padStart(2, '0')
  return `${h}:${m}:${s}`
}

export default function PlansPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const navigate = useNavigate()
  const { user, wallet, switchPlan, topUpTokens, t } = useStudio()

  const initialTab = searchParams.get('tab') === 'token' ? 'Token' : 'Subscription'
  const [tab, setTab] = useState(initialTab)

  useEffect(() => {
    setTab(searchParams.get('tab') === 'token' ? 'Token' : 'Subscription')
  }, [searchParams])

  const handleTabChange = (next) => {
    setTab(next)
    setSearchParams(next === 'Token' ? { tab: 'token' } : {})
  }

  return (
    <div className="max-w-[1220px] mx-auto px-4 sm:px-8 pt-12 pb-20">
      {/* Centered Header */}
      <div className="text-center max-w-[660px] mx-auto">
        <h1 className="text-3xl sm:text-4xl font-extrabold tracking-tight text-studio-text">
          {t('plans.title')}
        </h1>
        <p className="mt-3 text-sm text-studio-muted">
          {tab === 'Subscription' ? t('plans.subDesc') : t('plans.tokenDesc')}
        </p>

        {/* Segmented Pill Toggle */}
        <div
          data-tour="plans-tabs"
          className="mt-7 inline-flex items-center gap-2"
        >
          <div className="inline-flex items-center rounded-xl bg-studio-card border border-studio-border p-1">
            {[
              { id: 'Subscription', label: t('plans.tabSub') },
              { id: 'Token', label: t('plans.tabToken') },
            ].map((item) => {
              const active = tab === item.id
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => handleTabChange(item.id)}
                  className={`px-5 py-2 rounded-lg text-xs font-semibold transition-all ${
                    active
                      ? 'bg-studio-orange text-[#090C14]'
                      : 'text-studio-muted hover:text-studio-text'
                  }`}
                >
                  {item.label}
                </button>
              )
            })}
          </div>
          <HelpTooltip
            title="Membership & Token Top-Ups"
            content="Compare Free, Plus, and Pro membership benefits or purchase token packages. Monthly grants and purchased tokens stay separate from passive token regeneration."
          />
        </div>

        {/* Live Token Wallet & Cooldown Status Banner */}
        {user.isAuthenticated && (
          <div className="mt-6 rounded-2xl bg-studio-card border border-studio-border p-4 text-left">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2.5">
                <Zap className="w-4 h-4 text-amber-400 fill-amber-400 shrink-0" />
                <div>
                  <div className="text-[11px] text-studio-muted">Token Wallet ({user.plan} Plan)</div>
                  <div className="font-mono text-sm font-bold text-studio-text">
                    Token: {wallet.balance.toLocaleString()} / {wallet.max_capacity.toLocaleString()}
                  </div>
                </div>
              </div>

              {wallet.regen_enabled && (
                <div className="flex items-center gap-2 text-xs">
                  {wallet.is_full ? (
                    <span className="font-medium text-emerald-400">Token balance is full.</span>
                  ) : (
                    <span className="text-studio-muted inline-flex items-center gap-1.5">
                      <Clock className="w-3.5 h-3.5 text-studio-orange" />
                      Next token (+{wallet.regen_amount}) in{' '}
                      <span className="font-mono font-bold text-studio-text">
                        {formatCountdown(wallet.next_regen_in_seconds)}
                      </span>
                    </span>
                  )}
                </div>
              )}
            </div>

            {wallet.regen_enabled && !wallet.is_full && (
              <div className="mt-3 w-full h-1.5 rounded-full bg-studio-track overflow-hidden">
                <div
                  className="h-full rounded-full bg-studio-orange transition-all duration-500"
                  style={{ width: `${wallet.progress_percent || 0}%` }}
                />
              </div>
            )}
          </div>
        )}
      </div>

      {/* Subscription Cards */}
      {tab === 'Subscription' ? (
        <div className="mt-10 grid grid-cols-1 md:grid-cols-3 gap-5">
          {SUBSCRIPTION_PLANS.map((plan) => {
            const isCurrent = user.plan === plan.id
            return (
              <div
                key={plan.id}
                className={`studio-card p-6 flex flex-col justify-between ${
                  isCurrent ? 'border-studio-orange shadow-orangeGlow' : ''
                }`}
              >
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <h2 className="text-lg font-bold text-studio-text">
                      {t(`plans.planTitles.${plan.id}`)}
                    </h2>
                    {isCurrent && (
                      <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-amber-500/15 border border-amber-500/35 dark:text-amber-400 text-amber-700">
                        {t('plans.current')}
                      </span>
                    )}
                  </div>
                  <p className="mt-2 text-xs text-studio-muted leading-relaxed min-h-[36px]">
                    {t(`plans.planSubtitles.${plan.id}`)}
                  </p>

                  <div className="mt-6 flex items-baseline gap-2">
                    <span className="text-3xl font-extrabold text-studio-text">{plan.price}</span>
                    <span className="text-xs text-studio-muted">{t('plans.period')}</span>
                  </div>

                  <div className="border-t border-studio-border my-5" />

                  <div className="text-xs font-semibold text-studio-text mb-3">
                    {t('plans.benefits')}
                  </div>
                  <ul className="space-y-3">
                    {plan.benefits.map((b) => (
                      <li key={b} className="flex items-start gap-2.5 text-xs text-studio-muted">
                        <Check
                          className={`w-4 h-4 shrink-0 mt-0.5 ${
                            plan.checkTone === 'orange'
                              ? 'text-studio-orange'
                              : 'dark:text-emerald-400 text-emerald-600'
                          }`}
                        />
                        <span>{t(`plans.planBenefits.${b}`)}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="mt-8">
                  {isCurrent ? (
                    <button
                      type="button"
                      onClick={() => navigate('/billing/history')}
                      className="w-full py-2.5 rounded-xl border border-studio-orange/70 bg-studio-orange/10 hover:bg-studio-orange/20 text-studio-orange text-xs font-semibold transition-colors"
                    >
                      {t('plans.manageBilling')}
                    </button>
                  ) : plan.id === 'Free' ? (
                    <button
                      type="button"
                      onClick={() => switchPlan('Free')}
                      className="studio-btn-secondary w-full py-2.5 text-xs"
                    >
                      {t('plans.included')}
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => switchPlan(plan.id)}
                      className="studio-btn-primary w-full py-2.5 text-xs"
                    >
                      {plan.id === 'Pro'
                        ? t('plans.goToPro')
                        : t('plans.switchTo', { plan: plan.id })}
                    </button>
                  )}
                </div>
              </div>
            )
          })}
        </div>
      ) : (
        /* Token Packages 3x2 Grid */
        <div className="mt-10 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {TOKEN_PACKAGES.map((pkg) => {
            const badgeColors = {
              amber:
                'bg-amber-500/15 border-amber-500/40 dark:text-amber-400 text-amber-700',
              orange: 'bg-studio-orange text-[#090C14] border-studio-orange font-bold',
              green:
                'dark:bg-emerald-950/90 bg-emerald-50 dark:border-emerald-500/50 border-emerald-300 dark:text-emerald-400 text-emerald-700',
            }
            return (
              <div
                key={pkg.id}
                className={`relative studio-card p-5 flex items-center justify-between gap-4 ${
                  pkg.featured ? 'border-studio-orange shadow-orangeGlow' : ''
                }`}
              >
                {pkg.badge && (
                  <span
                    className={`absolute -top-2.5 right-4 px-2.5 py-0.5 rounded-full text-[10px] font-semibold border ${
                      badgeColors[pkg.badge.tone]
                    }`}
                  >
                    {t(`plans.tokenBadges.${pkg.badge.text}`)}
                  </span>
                )}

                <div className="flex items-center gap-3.5">
                  <div className="w-11 h-11 rounded-xl bg-studio-orange/15 border border-studio-orange/25 flex items-center justify-center shrink-0">
                    <CircleDot className="w-5 h-5 text-studio-orange" />
                  </div>
                  <div>
                    <div className="text-base font-bold text-studio-text">
                      {pkg.tokens.toLocaleString()} {t('common.token')}
                    </div>
                    <div className="font-mono text-xs text-studio-muted mt-0.5">{pkg.price}</div>
                  </div>
                </div>

                <button
                  type="button"
                  onClick={() => topUpTokens(pkg)}
                  className="studio-btn-primary text-xs px-4 py-2 shrink-0"
                >
                  {t('plans.buyNow')}
                </button>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
