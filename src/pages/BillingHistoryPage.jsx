import { useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { CircleDot, Clock, Search } from 'lucide-react'
import { useStudio } from '../context/StudioContext'

export default function BillingHistoryPage() {
  const navigate = useNavigate()
  const { user, transactions, t } = useStudio()
  const [filter, setFilter] = useState('all')
  const [search, setSearch] = useState('')

  const txnFilters = [
    { id: 'all', label: t('billing.filters.all') },
    { id: 'usage', label: t('billing.filters.usage') },
    { id: 'payment', label: t('billing.filters.payment') },
  ]

  const filteredTransactions = useMemo(() => {
    return transactions.filter((txn) => {
      if (filter !== 'all' && txn.type !== filter) return false
      if (search.trim()) {
        const q = search.toLowerCase()
        if (
          !txn.id.toLowerCase().includes(q) &&
          !txn.description.toLowerCase().includes(q) &&
          !txn.method.toLowerCase().includes(q)
        ) {
          return false
        }
      }
      return true
    })
  }, [transactions, filter, search])

  const planMonthlyPrice = user.plan === 'Pro' ? '699' : user.plan === 'Free' ? '0' : '399'

  return (
    <div className="max-w-[1320px] mx-auto px-4 sm:px-8 pt-7 pb-16">
      {/* Breadcrumb */}
      <div className="flex items-center gap-2 text-xs text-studio-muted mb-3">
        <Link to="/" className="hover:text-studio-text transition-colors">
          {t('common.home')}
        </Link>
        <span>/</span>
        <span className="text-studio-text">{t('billing.title')}</span>
      </div>

      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold tracking-tight text-studio-text">
            {t('billing.title')}
          </h1>
          <p className="mt-1.5 text-sm text-studio-muted">{t('billing.subtitle')}</p>
        </div>

        <button
          type="button"
          onClick={() => navigate('/plans?tab=token')}
          className="studio-btn-primary text-xs px-4 py-2.5 self-start sm:self-auto"
        >
          {t('billing.topUpTokens')}
        </button>
      </div>

      {/* 3 KPI Summary Cards */}
      <div className="mt-6 grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="studio-card p-5 flex items-center justify-between">
          <div>
            <div className="text-xs text-studio-muted">{t('billing.availableBalance')}</div>
            <div className="font-mono text-2xl font-bold text-studio-text mt-1.5">
              {user.tokens.toLocaleString()} {t('common.tokens')}
            </div>
          </div>
          <CircleDot className="w-6 h-6 text-studio-orange" />
        </div>

        <div className="studio-card p-5 flex items-center justify-between">
          <div>
            <div className="text-xs text-studio-muted">{t('billing.activeSub')}</div>
            <div className="text-2xl font-bold text-studio-text mt-1.5">
              {t('billing.planLabel', { plan: user.plan })}
            </div>
          </div>
          <span className="px-3 py-1 rounded-full font-mono text-xs font-semibold bg-amber-500/15 border border-amber-500/35 dark:text-amber-400 text-amber-700">
            {t('billing.perMonth', { price: planMonthlyPrice })}
          </span>
        </div>

        <div className="studio-card p-5 flex items-center justify-between">
          <div>
            <div className="text-xs text-studio-muted">{t('billing.videoQuotaLeft')}</div>
            <div className="font-mono text-2xl font-bold text-studio-text mt-1.5">
              {user.quotaRemaining}
            </div>
          </div>
          <Clock className="w-6 h-6 dark:text-emerald-400 text-emerald-600" />
        </div>
      </div>

      {/* Filter Pills + Search */}
      <div className="mt-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="inline-flex flex-wrap items-center gap-1 rounded-xl bg-studio-card border border-studio-border p-1 self-start">
          {txnFilters.map((f) => (
            <button
              key={f.id}
              type="button"
              onClick={() => setFilter(f.id)}
              className={`px-3.5 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                filter === f.id
                  ? 'bg-studio-orange text-[#090C14] font-semibold'
                  : 'text-studio-muted hover:text-studio-text'
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>

        <div className="relative w-full sm:w-[270px]">
          <Search className="w-3.5 h-3.5 text-studio-subtle absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={t('billing.searchPlaceholder')}
            className="w-full bg-studio-card border border-studio-border rounded-xl pl-9 pr-3 py-2 text-xs text-studio-text placeholder:text-studio-subtle focus:outline-none focus:border-studio-orange/70"
          />
        </div>
      </div>

      {/* Transactions Table */}
      <div className="mt-5 studio-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-studio-border text-[11px] font-medium text-studio-muted">
                <th className="py-3.5 px-5">{t('billing.cols.date')}</th>
                <th className="py-3.5 px-4">{t('billing.cols.id')}</th>
                <th className="py-3.5 px-4">{t('billing.cols.desc')}</th>
                <th className="py-3.5 px-4">{t('billing.cols.method')}</th>
                <th className="py-3.5 px-4 text-right">{t('billing.cols.amount')}</th>
                <th className="py-3.5 px-5 text-right">{t('billing.cols.status')}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-studio-border text-xs">
              {filteredTransactions.map((txn) => (
                <tr key={txn.id} className="hover:bg-studio-elevated/30 transition-colors">
                  <td className="py-4 px-5 font-mono text-studio-muted whitespace-nowrap">
                    {txn.date}
                  </td>
                  <td className="py-4 px-4 font-mono text-studio-muted whitespace-nowrap">
                    {txn.id}
                  </td>
                  <td className="py-4 px-4 text-studio-text font-medium">{txn.description}</td>
                  <td className="py-4 px-4 text-studio-muted whitespace-nowrap">{txn.method}</td>
                  <td
                    className={`py-4 px-4 text-right font-mono font-semibold whitespace-nowrap ${
                      txn.amountTone === 'negative'
                        ? 'dark:text-rose-400 text-rose-600'
                        : txn.amountTone === 'positive'
                        ? 'dark:text-emerald-400 text-emerald-600'
                        : 'text-studio-text'
                    }`}
                  >
                    {txn.amount}
                  </td>
                  <td className="py-4 px-5 text-right whitespace-nowrap">
                    <span className="inline-flex px-2.5 py-0.5 rounded-full text-[11px] font-medium dark:bg-emerald-500/10 bg-emerald-50 dark:border-emerald-500/30 border-emerald-300 dark:text-emerald-400 text-emerald-700 border">
                      {t(`billing.statuses.${txn.status}`)}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
