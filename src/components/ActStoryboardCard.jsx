import { useState } from 'react'
import {
  AlertCircle,
  ChevronDown,
  ChevronUp,
  Expand,
  Film,
  Loader2,
  RefreshCw,
  Sparkles,
} from 'lucide-react'
import { resolveMediaUrl } from '../services/storyApi'

const MOOD_OPTIONS = ['Mystery', 'Action', 'Dark', 'Emotional', 'Romantic']

const MOOD_STYLES = {
  Mystery:
    'dark:bg-indigo-500/15 bg-indigo-50 dark:border-indigo-400/35 border-indigo-200 dark:text-indigo-300 text-indigo-700',
  Action:
    'dark:bg-orange-500/15 bg-orange-50 dark:border-orange-400/35 border-orange-200 dark:text-orange-300 text-orange-700',
  Dark:
    'dark:bg-slate-500/20 bg-slate-100 dark:border-slate-400/30 border-slate-300 dark:text-slate-200 text-slate-700',
  Emotional:
    'dark:bg-sky-500/15 bg-sky-50 dark:border-sky-400/35 border-sky-200 dark:text-sky-300 text-sky-700',
  Romantic:
    'dark:bg-rose-500/15 bg-rose-50 dark:border-rose-400/35 border-rose-200 dark:text-rose-300 text-rose-700',
}

export default function ActStoryboardCard({
  act,
  index,
  visualStyleLabel,
  onTextChange,
  onMoodChange,
  onGenerateImage,
  onOpenLightbox,
  t,
}) {
  const [showVisualNotes, setShowVisualNotes] = useState(false)

  const status = act.generationStatus || (act.imageUrl ? 'completed' : 'idle')
  const isBusy = status === 'queued' || status === 'processing'
  const isFailed = status === 'failed'
  const resolvedImageUrl = resolveMediaUrl(act.imageUrl)
  const hasImage = Boolean(resolvedImageUrl)

  const moodClass = MOOD_STYLES[act.mood] || MOOD_STYLES.Mystery

  const statusBadge = {
    idle: {
      label: t('approval.imgStatusIdle'),
      cls: 'dark:bg-white/5 bg-slate-100 dark:border-white/10 border-slate-200 text-studio-muted',
    },
    queued: {
      label: t('approval.imgStatusQueued'),
      cls: 'dark:bg-amber-500/15 bg-amber-50 dark:border-amber-400/35 border-amber-200 dark:text-amber-300 text-amber-700',
    },
    processing: {
      label: t('approval.imgStatusProcessing'),
      cls: 'dark:bg-studio-orange/15 bg-orange-50 dark:border-studio-orange/40 border-orange-300 text-studio-orange',
    },
    completed: {
      label: t('approval.imgStatusCompleted'),
      cls: 'dark:bg-emerald-500/15 bg-emerald-50 dark:border-emerald-400/35 border-emerald-200 dark:text-emerald-300 text-emerald-700',
    },
    failed: {
      label: t('approval.imgStatusFailed'),
      cls: 'dark:bg-rose-500/15 bg-rose-50 dark:border-rose-400/35 border-rose-200 dark:text-rose-300 text-rose-700',
    },
  }[status] || {
    label: t('approval.imgStatusIdle'),
    cls: 'dark:bg-white/5 bg-slate-100 border-studio-border text-studio-muted',
  }

  return (
    <article className="group relative rounded-2xl border border-studio-border/90 dark:bg-[#0D1528]/70 bg-white/85 backdrop-blur-xl shadow-[0_14px_40px_rgba(0,0,0,0.22)] hover:border-studio-borderStrong transition-all duration-300 overflow-hidden">
      {/* Top Glass Header */}
      <div className="px-5 py-3.5 border-b border-studio-border/80 flex flex-wrap items-center justify-between gap-3 dark:bg-white/[0.02] bg-slate-50/70">
        <div className="flex items-center gap-2.5 min-w-0">
          <span className="inline-flex items-center px-2.5 py-1 rounded-lg font-mono text-[11px] font-bold tracking-wider bg-studio-orange/15 border border-studio-orange/35 text-studio-orange shrink-0">
            {t('approval.actPrefix')} {String(act.actNumber || index + 1).padStart(2, '0')}
          </span>
          <h3 className="text-sm font-bold text-studio-text truncate">
            {act.title || act.label}
          </h3>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {/* Mood Selector Pill */}
          <label className="inline-flex items-center gap-1.5 text-[11px] font-semibold">
            <span className="sr-only">{t('approval.moodLabel')}</span>
            <select
              value={act.mood || 'Mystery'}
              onChange={(e) => onMoodChange(index, e.target.value)}
              className={`appearance-none cursor-pointer px-2.5 py-1 rounded-full border text-[11px] font-semibold focus:outline-none transition-colors ${moodClass}`}
              title={t('approval.moodLabel')}
            >
              {MOOD_OPTIONS.map((m) => (
                <option key={m} value={m} className="bg-studio-card text-studio-text">
                  {t(`approval.moods.${m}`)}
                </option>
              ))}
            </select>
          </label>

          {/* Generation Status Badge */}
          <span
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-[11px] font-semibold ${statusBadge.cls}`}
          >
            {isBusy && <Loader2 className="w-3 h-3 animate-spin" />}
            {statusBadge.label}
          </span>
        </div>
      </div>

      {/* Main Storyboard Content: Cinematic Visual + Narrative */}
      <div className="p-5 grid grid-cols-1 xl:grid-cols-[1.08fr_1fr] gap-5 items-start">
        {/* Left: 16:9 Cinematic Illustration Frame */}
        <div className="space-y-2.5">
          <div className="relative aspect-video w-full rounded-2xl overflow-hidden border border-studio-border/80 dark:bg-[#060B18] bg-slate-100 shadow-inner">
            {hasImage && (
              <>
                <img
                  src={resolvedImageUrl}
                  alt={act.title || act.label}
                  onClick={() => !isBusy && onOpenLightbox(index)}
                  className={`w-full h-full object-cover transition-all duration-500 ${
                    isBusy
                      ? 'opacity-40 scale-[1.01] blur-[1px]'
                      : 'cursor-zoom-in group-hover:scale-[1.02]'
                  }`}
                />
                <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/70 via-transparent to-black/20" />
              </>
            )}

            {/* Empty / Placeholder State */}
            {!hasImage && !isBusy && !isFailed && (
              <div className="absolute inset-0 flex flex-col items-center justify-center p-6 text-center dark:bg-[radial-gradient(circle_at_top,rgba(255,98,0,0.12),transparent_60%)] bg-[radial-gradient(circle_at_top,rgba(255,98,0,0.08),transparent_60%)]">
                <div className="w-12 h-12 rounded-2xl dark:bg-white/5 bg-white border border-studio-border flex items-center justify-center shadow-sm mb-3">
                  <Film className="w-5 h-5 text-studio-orange" />
                </div>
                <p className="text-xs font-semibold text-studio-text">
                  {t('approval.noImageTitle')}
                </p>
                <p className="text-[11px] text-studio-muted mt-1 max-w-[260px] leading-relaxed">
                  {t('approval.noImageDesc', { style: visualStyleLabel })}
                </p>
                <button
                  type="button"
                  onClick={() => onGenerateImage(index)}
                  className="mt-4 studio-btn-primary text-xs px-4 py-2 shadow-orangeGlow"
                >
                  <Sparkles className="w-3.5 h-3.5" />
                  {t('approval.generateImage')}
                </button>
              </div>
            )}

            {/* Loading / Generating Overlay */}
            {isBusy && (
              <div className="absolute inset-0 flex flex-col items-center justify-center p-5 text-center dark:bg-[#05091A]/75 bg-white/80 backdrop-blur-md">
                <div className="w-11 h-11 rounded-2xl bg-studio-orange/15 border border-studio-orange/35 flex items-center justify-center mb-3">
                  <Loader2 className="w-5 h-5 text-studio-orange animate-spin" />
                </div>
                <div className="text-xs font-bold text-studio-text">
                  {status === 'queued'
                    ? t('approval.queuedMsg')
                    : t('approval.generatingMsg')}
                </div>
                <p className="text-[11px] text-studio-muted mt-1 max-w-[260px]">
                  {t('approval.consistencyHint')}
                </p>
              </div>
            )}

            {/* Error Overlay */}
            {isFailed && !isBusy && (
              <div className="absolute inset-0 flex flex-col items-center justify-center p-5 text-center dark:bg-[#130912]/90 bg-rose-50/95 backdrop-blur-md">
                <div className="w-10 h-10 rounded-xl bg-rose-500/15 border border-rose-500/35 flex items-center justify-center mb-2.5">
                  <AlertCircle className="w-5 h-5 text-rose-400" />
                </div>
                <div className="text-xs font-bold dark:text-rose-200 text-rose-800">
                  {t('approval.generationFailed')}
                </div>
                <p className="text-[11px] dark:text-rose-200/80 text-rose-700 mt-1 max-w-[300px] line-clamp-3 leading-relaxed">
                  {act.errorMessage || t('approval.genericError')}
                </p>
                <button
                  type="button"
                  onClick={() => onGenerateImage(index)}
                  className="mt-3.5 inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-studio-orange hover:bg-studio-orangeHover text-[#090C14] text-xs font-bold transition-colors"
                >
                  <RefreshCw className="w-3.5 h-3.5" />
                  {t('approval.retryGenerate')}
                </button>
              </div>
            )}

            {/* Top-left Style Tag & Top-right Quick Actions when Image Exists */}
            {hasImage && !isBusy && !isFailed && (
              <>
                <span className="absolute top-3 left-3 px-2.5 py-1 rounded-full text-[10px] font-semibold bg-black/60 backdrop-blur-md border border-white/15 text-white">
                  {visualStyleLabel}
                </span>

                <div className="absolute top-3 right-3 flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => onGenerateImage(index)}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl bg-black/65 hover:bg-black/85 backdrop-blur-md border border-white/15 text-[11px] font-semibold text-white transition-colors"
                    title={t('approval.regenerateImage')}
                  >
                    <RefreshCw className="w-3 h-3" />
                    <span className="hidden sm:inline">{t('approval.regenerateImage')}</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => onOpenLightbox(index)}
                    aria-label={t('approval.previewImage')}
                    className="w-8 h-8 rounded-xl bg-black/65 hover:bg-black/85 backdrop-blur-md border border-white/15 flex items-center justify-center text-white transition-colors"
                    title={t('approval.previewImage')}
                  >
                    <Expand className="w-3.5 h-3.5" />
                  </button>
                </div>

                {/* Bottom Glass Caption Bar */}
                <div className="pointer-events-none absolute inset-x-3 bottom-3 px-3 py-2 rounded-xl bg-black/55 backdrop-blur-md border border-white/10 flex items-center justify-between gap-2 text-[11px] text-white/90">
                  <span className="truncate font-medium">
                    {act.title || act.label}
                  </span>
                  <span className="font-mono text-[10px] text-white/75 shrink-0">
                    16:9
                  </span>
                </div>
              </>
            )}
          </div>

          {/* Optional Scene Visual Notes Toggle */}
          {(act.visualComposition || act.promptUsed) && (
            <div className="rounded-xl border border-studio-border/70 dark:bg-white/[0.02] bg-slate-50/80 px-3.5 py-2">
              <button
                type="button"
                onClick={() => setShowVisualNotes((p) => !p)}
                className="w-full flex items-center justify-between text-[11px] font-medium text-studio-muted hover:text-studio-text transition-colors"
              >
                <span>{t('approval.sceneVisualInfo')}</span>
                {showVisualNotes ? (
                  <ChevronUp className="w-3.5 h-3.5" />
                ) : (
                  <ChevronDown className="w-3.5 h-3.5" />
                )}
              </button>

              {showVisualNotes && (
                <div className="mt-2 pt-2 border-t border-studio-border/60 space-y-1.5 text-[11px] text-studio-muted leading-relaxed">
                  {act.visualComposition && (
                    <p>
                      <span className="font-semibold text-studio-text">
                        {t('approval.compositionLabel')}:{' '}
                      </span>
                      {act.visualComposition}
                    </p>
                  )}
                  {act.promptUsed && (
                    <p className="line-clamp-4">
                      <span className="font-semibold text-studio-text">
                        {t('approval.promptUsedLabel')}:{' '}
                      </span>
                      {act.promptUsed}
                    </p>
                  )}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Right: Story Description, Editable Plot & Key Events */}
        <div className="space-y-3.5">
          <div>
            <div className="flex items-center justify-between mb-1.5">
              <label className="text-[11px] font-semibold uppercase tracking-wider text-studio-orange">
                {t('approval.narrativeSummary')}
              </label>
              <span className="text-[11px] text-studio-subtle">{t('approval.editableHint')}</span>
            </div>

            <textarea
              rows={5}
              value={act.text}
              onChange={(e) => onTextChange(index, e.target.value)}
              className="studio-input resize-y text-xs leading-relaxed dark:bg-[#070C1B]/80 bg-white"
            />
          </div>

          {/* Highlighted Key Events */}
          {act.keyEvents && act.keyEvents.length > 0 && (
            <div className="rounded-xl border border-studio-border/80 dark:bg-white/[0.025] bg-slate-50/75 p-3.5">
              <div className="text-[11px] font-semibold text-studio-text mb-2">
                {t('approval.keyEventsLabel')}
              </div>
              <ul className="space-y-1.5">
                {act.keyEvents.map((ev, evIdx) => (
                  <li
                    key={evIdx}
                    className="flex items-start gap-2 text-xs text-studio-muted leading-relaxed"
                  >
                    <span className="w-1.5 h-1.5 rounded-full bg-studio-orange mt-1.5 shrink-0" />
                    <span>{ev}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </div>
    </article>
  )
}
