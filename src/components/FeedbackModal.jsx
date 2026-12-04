import { useStudio } from '../context/StudioContext'

export default function FeedbackModal() {
  const { feedbackModal, closeFeedback, t } = useStudio()

  if (!feedbackModal.open) return null

  return (
    <div
      className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4"
      onClick={closeFeedback}
    >
      <div
        className="w-full max-w-[440px] rounded-2xl bg-studio-nav border border-studio-border shadow-studio p-6"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="text-[11px] font-bold tracking-[0.14em] uppercase text-studio-orange">
          {feedbackModal.kicker}
        </div>
        <h2 className="text-xl font-bold text-studio-text tracking-tight mt-2">
          {feedbackModal.title}
        </h2>
        <p className="text-sm text-studio-muted mt-1.5 leading-relaxed">
          {feedbackModal.message}
        </p>

        <button
          type="button"
          onClick={closeFeedback}
          className="studio-btn-primary w-full mt-6 py-3"
        >
          {t('common.done')}
        </button>
      </div>
    </div>
  )
}
