import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowRight, CheckCircle2, RefreshCw } from 'lucide-react'
import { INITIAL_FILMS } from '../data/airectorData'
import { useStudio } from '../context/StudioContext'

export default function ApprovalPage() {
  const navigate = useNavigate()
  const { draftProject, launchProductionFromDraft, t } = useStudio()

  const [plotApproved, setPlotApproved] = useState(true)
  const [castLocked, setCastLocked] = useState(true)
  const [acts, setActs] = useState(INITIAL_FILMS[0].acts)
  const [regenerating, setRegenerating] = useState(false)

  const handleRegenerate = () => {
    setRegenerating(true)
    setTimeout(() => {
      setRegenerating(false)
    }, 450)
  }

  const handleActChange = (idx, newText) => {
    setActs((prev) => prev.map((a, i) => (i === idx ? { ...a, text: newText } : a)))
  }

  const handleApproveAndStart = () => {
    const newFilm = launchProductionFromDraft()
    navigate(`/create/status/${newFilm.id}`)
  }

  const styleLabel = t(`create.options.${draftProject.style}`)
  const lengthLabel = t(`create.options.${draftProject.length}`)

  return (
    <div className="max-w-[1320px] mx-auto px-4 sm:px-8 pt-7 pb-14">
      {/* Breadcrumb */}
      <div className="flex flex-wrap items-center gap-2 text-xs text-studio-muted mb-3">
        <Link to="/" className="hover:text-studio-text transition-colors">
          {t('common.home')}
        </Link>
        <span>/</span>
        <Link to="/create/text-to-video" className="hover:text-studio-text transition-colors">
          {t('create.breadcrumb')}
        </Link>
        <span>/</span>
        <span className="text-studio-text">{t('approval.breadcrumb')}</span>
      </div>

      {/* Header Row */}
      <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold tracking-tight text-studio-text">
            {t('approval.title')}
          </h1>
          <p className="mt-1.5 text-sm text-studio-muted">{t('approval.subtitle')}</p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={handleRegenerate}
            className="studio-btn-secondary text-xs px-4 py-2.5"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${regenerating ? 'animate-spin' : ''}`} />
            {t('approval.regenerateDraft')}
          </button>
          <button
            type="button"
            onClick={handleApproveAndStart}
            className="studio-btn-primary text-xs px-5 py-2.5"
          >
            {t('approval.approveStart')}
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Two-Column Blueprint & Cast */}
      <div className="mt-7 grid grid-cols-1 lg:grid-cols-[1.35fr_0.95fr] gap-5 items-start">
        {/* Plot Blueprint */}
        <div className="studio-card p-6">
          <div className="flex flex-wrap items-start justify-between gap-3 pb-4 border-b border-studio-border">
            <div>
              <h2 className="text-base font-bold text-studio-text">
                {t('approval.plotBlueprint')}
              </h2>
              <p className="text-xs text-studio-muted mt-1">
                {styleLabel} · {lengthLabel} {t('approval.target')} · {t('approval.scenesCount')}
              </p>
            </div>

            <button
              type="button"
              onClick={() => setPlotApproved((p) => !p)}
              className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold border transition-colors ${
                plotApproved
                  ? 'dark:bg-emerald-500/10 bg-emerald-50 dark:border-emerald-500/40 border-emerald-300 dark:text-emerald-400 text-emerald-700'
                  : 'bg-studio-input border-studio-border text-studio-muted'
              }`}
            >
              <CheckCircle2 className="w-3.5 h-3.5" />
              {plotApproved ? t('approval.plotApproved') : t('approval.approvePlot')}
            </button>
          </div>

          <div className="mt-5 space-y-4">
            {acts.map((act, idx) => (
              <div key={act.label}>
                <div className="text-xs font-semibold text-studio-orange mb-2">
                  {t(`approval.acts.${act.label}`)}
                </div>
                <textarea
                  rows={2}
                  value={act.text}
                  onChange={(e) => handleActChange(idx, e.target.value)}
                  className="studio-input resize-none text-xs leading-relaxed"
                />
              </div>
            ))}
          </div>
        </div>

        {/* Character Designer */}
        <div className="studio-card p-6">
          <div className="flex flex-wrap items-start justify-between gap-3 pb-4 border-b border-studio-border">
            <div>
              <h2 className="text-base font-bold text-studio-text">
                {t('approval.characterDesigner')}
              </h2>
              <p className="text-xs text-studio-muted mt-1">{t('approval.characterSub')}</p>
            </div>

            <button
              type="button"
              onClick={() => setCastLocked((p) => !p)}
              className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold border transition-colors ${
                castLocked
                  ? 'dark:bg-emerald-500/10 bg-emerald-50 dark:border-emerald-500/40 border-emerald-300 dark:text-emerald-400 text-emerald-700'
                  : 'bg-studio-input border-studio-border text-studio-muted'
              }`}
            >
              <CheckCircle2 className="w-3.5 h-3.5" />
              {castLocked ? t('approval.castLocked') : t('approval.lockCast')}
            </button>
          </div>

          <div className="mt-5 space-y-3.5">
            {INITIAL_FILMS[0].cast.map((member, index) => (
              <div
                key={member.name}
                className="rounded-xl border border-studio-border bg-studio-input/60 p-4 flex items-start gap-4"
              >
                <div className="w-[74px] h-[74px] rounded-xl border border-studio-border bg-studio-card overflow-hidden shrink-0">
                  <img
                    src={
                      index === 0
                        ? '/images/neon-rain-detective.png'
                        : '/images/emerald-sky.png'
                    }
                    alt={member.name}
                    className="w-full h-full object-cover opacity-75"
                  />
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-sm font-bold text-studio-text">{member.name}</h3>
                    <span
                      className={`font-mono text-[10px] font-bold tracking-wider ${
                        member.role === 'LEAD' ? 'text-studio-orange' : 'text-studio-muted'
                      }`}
                    >
                      {t(`approval.roles.${member.role}`)}
                    </span>
                  </div>
                  <p className="mt-1.5 text-xs text-studio-muted leading-relaxed">
                    {member.description}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
