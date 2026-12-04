import { useNavigate, useParams } from 'react-router-dom'
import { CheckCircle2, Clock, Minimize2, RefreshCw, Sparkles } from 'lucide-react'
import { useStudio } from '../context/StudioContext'

export default function GenerationStatusPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { films, draftProject, t } = useStudio()

  const activeFilm =
    films.find((f) => f.id === id) ||
    films.find((f) => f.status === 'Rendering') ||
    films[0]

  const stepLabels = t('status.steps')
  const pipeline = [
    { label: stepLabels[0], state: 'Completed' },
    { label: stepLabels[1], state: 'Completed' },
    { label: stepLabels[2], state: 'Completed' },
    { label: stepLabels[3], state: 'Active' },
    { label: stepLabels[4], state: 'Queued' },
  ]

  const modeKey =
    draftProject.mode === 'Image to Video'
      ? 'imageToVideo'
      : draftProject.mode === 'Flash Generate'
      ? 'flashGenerate'
      : 'textToVideo'

  return (
    <div className="max-w-[920px] mx-auto px-4 sm:px-8 py-12">
      <div className="studio-card p-6 sm:p-8 shadow-studio">
        {/* Top Meta & Minimize Icon */}
        <div className="flex items-start justify-between gap-4">
          <div>
            <span className="inline-flex items-center px-2.5 py-1 rounded-md font-mono text-[10px] font-semibold tracking-wider bg-amber-500/10 border border-amber-500/25 dark:text-amber-400 text-amber-600">
              {t('status.asyncJob')}
            </span>
            <h1 className="mt-3 text-2xl sm:text-[26px] font-extrabold tracking-tight text-studio-text">
              {t('status.generating')} {activeFilm?.title || 'Neon Rain Detective'}
            </h1>
            <p className="mt-1 text-xs text-studio-muted">
              {t(`create.options.${draftProject.style}`)} · {t(`create.tabs.${modeKey}`)} ·{' '}
              {t(`create.options.${draftProject.length}`)} {t('approval.target')}
            </p>
          </div>

          <button
            type="button"
            onClick={() => navigate('/collection')}
            aria-label={t('status.minimize')}
            className="w-9 h-9 rounded-full border border-studio-border bg-studio-input flex items-center justify-center text-studio-muted hover:text-studio-text hover:border-studio-borderStrong transition-colors"
          >
            <Minimize2 className="w-4 h-4" />
          </button>
        </div>

        {/* Overall Progress Box */}
        <div className="mt-6 rounded-xl border border-studio-border bg-studio-input/60 p-5">
          <div className="flex items-end justify-between gap-3">
            <div>
              <div className="text-[11px] text-studio-muted">{t('status.overallProgress')}</div>
              <div className="text-base font-bold text-studio-text mt-0.5">
                {t('status.renderingScene')}
              </div>
            </div>
            <div className="text-right">
              <div className="font-mono text-2xl font-bold text-studio-orange leading-none">
                66%
              </div>
              <div className="font-mono text-[11px] text-studio-muted mt-1">
                {t('status.estLeft')}
              </div>
            </div>
          </div>

          <div className="mt-4 h-2 rounded-full bg-studio-track overflow-hidden">
            <div className="h-full w-[66%] rounded-full bg-studio-orange transition-all duration-500" />
          </div>

          <div className="mt-3 flex items-center justify-between text-[11px]">
            <span className="text-studio-subtle">{t('status.refLockActive')}</span>
            <span className="font-mono text-studio-muted">{t('status.scenesRatio')}</span>
          </div>
        </div>

        {/* Pipeline List */}
        <div className="mt-6">
          <h2 className="text-xs font-semibold text-studio-text mb-3">
            {t('status.pipelineTitle')}
          </h2>
          <div className="space-y-2.5">
            {pipeline.map((step) => {
              const isDone = step.state === 'Completed'
              const isActive = step.state === 'Active'
              return (
                <div
                  key={step.label}
                  className={`rounded-xl px-4 py-3 border flex items-center justify-between gap-3 ${
                    isActive
                      ? 'border-studio-orange/80 bg-studio-orange/10'
                      : 'border-studio-border bg-studio-input/50'
                  }`}
                >
                  <div className="flex items-center gap-3">
                    {isDone ? (
                      <CheckCircle2 className="w-4 h-4 dark:text-emerald-400 text-emerald-600 shrink-0" />
                    ) : isActive ? (
                      <RefreshCw className="w-4 h-4 text-studio-orange animate-spin shrink-0" />
                    ) : (
                      <Clock className="w-4 h-4 text-studio-subtle shrink-0" />
                    )}
                    <span
                      className={`text-xs font-medium ${
                        isActive
                          ? 'text-studio-text font-semibold'
                          : isDone
                          ? 'text-studio-text'
                          : 'text-studio-muted'
                      }`}
                    >
                      {step.label}
                    </span>
                  </div>

                  <span
                    className={`font-mono text-[11px] ${
                      isDone
                        ? 'dark:text-emerald-400 text-emerald-600'
                        : isActive
                        ? 'text-studio-orange'
                        : 'text-studio-subtle'
                    }`}
                  >
                    {t(`status.states.${step.state}`)}
                  </span>
                </div>
              )
            })}
          </div>
        </div>

        {/* Prompt Strip */}
        <div className="mt-5 rounded-xl border border-studio-border bg-studio-input/50 px-4 py-3 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <Sparkles className="w-4 h-4 text-studio-orange shrink-0" />
            <span className="text-xs text-studio-muted truncate">
              {activeFilm?.story || draftProject.story}
            </span>
          </div>
          <span className="font-mono text-[11px] text-studio-subtle shrink-0">16:9 HD</span>
        </div>

        {/* Footer */}
        <div className="mt-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <p className="text-xs text-studio-muted max-w-[380px] leading-relaxed">
            {t('status.browseNote')}
          </p>

          <div className="flex items-center gap-2.5 shrink-0">
            <button
              type="button"
              onClick={() => navigate('/collection')}
              className="studio-btn-secondary text-xs px-4 py-2.5"
            >
              {t('status.minimize')}
            </button>
            <button
              type="button"
              onClick={() => navigate(`/player/${activeFilm?.id || 'neon-rain-detective'}`)}
              className="studio-btn-primary text-xs px-5 py-2.5"
            >
              {t('status.openPreview')}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
