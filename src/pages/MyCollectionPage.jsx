import { useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowRight, ChevronDown, Search, Zap } from 'lucide-react'
import { useStudio } from '../context/StudioContext'

const FILTERS = ['All', 'Unlocked', 'Preview Only', 'Needs Approval', 'Rendering']
const STYLES = ['All Styles', 'Cinematic', 'Niji Style', '3D Cartoon', '2D Cartoon']

export default function MyCollectionPage() {
  const navigate = useNavigate()
  const { user, films, openUnlockModal, t } = useStudio()
  const [activeFilter, setActiveFilter] = useState('All')
  const [search, setSearch] = useState('')
  const [styleFilter, setStyleFilter] = useState('All Styles')

  const counts = useMemo(() => {
    return {
      All: films.length,
      Unlocked: films.filter((f) => f.status === 'Unlocked').length,
      'Preview Only': films.filter((f) => f.status === 'Preview Only').length,
      'Needs Approval': films.filter((f) => f.status === 'Needs Approval').length,
      Rendering: films.filter((f) => f.status === 'Rendering').length,
    }
  }, [films])

  const filteredFilms = useMemo(() => {
    return films.filter((film) => {
      if (activeFilter !== 'All' && film.status !== activeFilter) return false
      if (styleFilter !== 'All Styles' && film.style !== styleFilter) return false
      if (search.trim()) {
        const q = search.toLowerCase()
        if (
          !film.title.toLowerCase().includes(q) &&
          !film.style.toLowerCase().includes(q) &&
          !film.mode.toLowerCase().includes(q)
        ) {
          return false
        }
      }
      return true
    })
  }, [films, activeFilter, styleFilter, search])

  return (
    <div className="max-w-[1320px] mx-auto px-4 sm:px-8 pt-7 pb-16">
      {/* Breadcrumb */}
      <div className="flex items-center gap-2 text-xs text-studio-muted mb-3">
        <Link to="/" className="hover:text-studio-text transition-colors">
          {t('common.home')}
        </Link>
        <span>/</span>
        <span className="text-studio-text">{t('collection.title')}</span>
      </div>

      {/* Header + Token Wallet Pill */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold tracking-tight text-studio-text">
            {t('collection.title')}
          </h1>
          <p className="mt-1.5 text-sm text-studio-muted">{t('collection.subtitle')}</p>
        </div>

        <div className="inline-flex items-center gap-3.5 rounded-full bg-studio-card border border-studio-border px-4 py-2 self-start lg:self-auto">
          <span className="inline-flex items-center gap-2 text-xs font-mono font-bold text-studio-text">
            <Zap className="w-4 h-4 text-studio-orange fill-studio-orange" />
            {user.tokens.toLocaleString()} {t('common.tokens')}
          </span>
          <span className="h-4 w-px bg-studio-border" />
          <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-amber-500/15 border border-amber-500/30 dark:text-amber-400 text-amber-700">
            {t('billing.planLabel', { plan: user.plan })}
          </span>
          <Link
            to="/plans?tab=token"
            className="text-xs font-semibold text-studio-orange hover:underline inline-flex items-center gap-1"
          >
            {t('collection.topUp')}
            <ArrowRight className="w-3 h-3" />
          </Link>
        </div>
      </div>

      {/* Filter & Search Bar */}
      <div className="mt-7 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="inline-flex flex-wrap items-center gap-1 rounded-full bg-studio-card border border-studio-border p-1">
          {FILTERS.map((filter) => {
            const active = activeFilter === filter
            return (
              <button
                key={filter}
                type="button"
                onClick={() => setActiveFilter(filter)}
                className={`px-3.5 py-1.5 rounded-full text-xs font-medium transition-all ${
                  active
                    ? 'bg-studio-orange text-[#090C14] font-semibold'
                    : 'text-studio-muted hover:text-studio-text'
                }`}
              >
                {t(`collection.filters.${filter}`)} ({counts[filter]})
              </button>
            )
          })}
        </div>

        <div className="flex items-center gap-3">
          <div className="relative flex-1 sm:w-[230px]">
            <Search className="w-3.5 h-3.5 text-studio-subtle absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={t('collection.searchPlaceholder')}
              className="w-full bg-studio-card border border-studio-border rounded-xl pl-9 pr-3 py-2 text-xs text-studio-text placeholder:text-studio-subtle focus:outline-none focus:border-studio-orange/70"
            />
          </div>

          <div className="relative">
            <select
              value={styleFilter}
              onChange={(e) => setStyleFilter(e.target.value)}
              className="appearance-none bg-studio-card border border-studio-border rounded-xl pl-3.5 pr-8 py-2 text-xs text-studio-text focus:outline-none focus:border-studio-orange/70 cursor-pointer"
            >
              {STYLES.map((st) => (
                <option key={st} value={st} className="bg-studio-card text-studio-text">
                  {st === 'All Styles' ? t('collection.allStyles') : t(`collection.styles.${st}`)}
                </option>
              ))}
            </select>
            <ChevronDown className="w-3.5 h-3.5 text-studio-muted absolute right-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
          </div>
        </div>
      </div>

      {/* Film Grid */}
      {filteredFilms.length === 0 ? (
        <div className="mt-8 studio-card p-12 text-center">
          <p className="text-sm font-semibold text-studio-text">{t('collection.noMatchTitle')}</p>
          <p className="text-xs text-studio-muted mt-1">{t('collection.noMatchDesc')}</p>
        </div>
      ) : (
        <div className="mt-6 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {filteredFilms.map((film) => {
            const isUnlocked = film.status === 'Unlocked'
            const isPreview = film.status === 'Preview Only'
            const isApproval = film.status === 'Needs Approval'
            const isRendering = film.status === 'Rendering'

            const badgeClass = isUnlocked
              ? 'bg-emerald-950/85 border-emerald-500/40 text-emerald-400'
              : isPreview
              ? 'bg-[#12192E]/90 border-studio-borderStrong text-white'
              : isApproval
              ? 'bg-amber-950/85 border-amber-500/40 text-amber-300'
              : 'bg-amber-950/85 border-studio-orange/50 text-studio-orange'

            const badgeText = isRendering
              ? t('collection.statuses.Rendering', { progress: film.progress || 66 })
              : t(`collection.statuses.${film.status}`)

            const modeKey =
              film.mode === 'Image to Video'
                ? 'imageToVideo'
                : film.mode === 'Flash Generate'
                ? 'flashGenerate'
                : 'textToVideo'

            return (
              <div
                key={film.id}
                className="studio-card overflow-hidden flex flex-col hover:border-studio-borderStrong transition-all group"
              >
                {/* Thumbnail */}
                <div className="relative aspect-[16/9] bg-studio-input overflow-hidden">
                  <img
                    src={film.thumbnail}
                    alt={film.title}
                    className="w-full h-full object-cover group-hover:scale-[1.03] transition-transform duration-500"
                  />
                  <div className="absolute inset-0 bg-gradient-to-t from-black/50 via-transparent to-black/25" />

                  <span
                    className={`absolute top-3 left-3 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border backdrop-blur-sm ${badgeClass}`}
                  >
                    {badgeText}
                  </span>

                  <span className="absolute bottom-3 right-3 px-2 py-0.5 rounded bg-black/75 font-mono text-[11px] text-white">
                    {film.duration}
                  </span>
                </div>

                {/* Body */}
                <div className="p-4 flex-1 flex flex-col justify-between">
                  <div>
                    <h3 className="text-sm font-bold text-studio-text">{film.title}</h3>
                    <p className="text-xs text-studio-muted mt-1">
                      {t(`collection.styles.${film.style}`)} · {t(`create.tabs.${modeKey}`)}
                    </p>
                  </div>

                  <div className="mt-4 pt-3.5 border-t border-studio-border flex items-center justify-between gap-2">
                    <span
                      className={`font-mono text-[11px] ${
                        isRendering ? 'text-studio-orange' : 'text-studio-muted'
                      }`}
                    >
                      {isRendering
                        ? t('collection.etaLeft')
                        : film.date === 'Draft Ready'
                        ? t('collection.draftReady')
                        : film.date}
                    </span>

                    {isUnlocked && (
                      <button
                        type="button"
                        onClick={() => navigate(`/player/${film.id}`)}
                        className="px-3.5 py-1.5 rounded-lg bg-studio-orange hover:bg-studio-orangeHover text-[#090C14] text-xs font-bold transition-colors"
                      >
                        {t('collection.watchFilm')}
                      </button>
                    )}

                    {isPreview && (
                      <button
                        type="button"
                        onClick={() => openUnlockModal(film)}
                        className="px-3.5 py-1.5 rounded-lg border border-studio-orange/70 bg-studio-orange/10 hover:bg-studio-orange/20 text-studio-orange text-xs font-semibold transition-colors"
                      >
                        {t('collection.unlockTokens', { cost: film.unlockCost || 120 })}
                      </button>
                    )}

                    {isApproval && (
                      <button
                        type="button"
                        onClick={() => navigate('/create/approval')}
                        className="px-3.5 py-1.5 rounded-lg bg-amber-400 hover:bg-amber-300 text-[#090C14] text-xs font-bold transition-colors"
                      >
                        {t('collection.reviewApprove')}
                      </button>
                    )}

                    {isRendering && (
                      <button
                        type="button"
                        onClick={() => navigate(`/create/status/${film.id}`)}
                        className="px-3.5 py-1.5 rounded-lg bg-studio-elevated border border-studio-border hover:border-studio-borderStrong text-studio-text text-xs font-medium transition-colors"
                      >
                        {t('collection.viewProgress')}
                      </button>
                    )}
                  </div>
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
