import { useCallback, useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { ChevronLeft, ChevronRight, Sparkles, X } from 'lucide-react'
import { useStudio } from '../context/StudioContext'

const TOUR_STEPS = [
  {
    id: 'welcome',
    route: '/',
    selector: '[data-tour="nav-home"]',
    title: 'Welcome to AI Content Director',
    description:
      'Your end-to-end AI short film production studio. Navigate between Home, My Collection, and Create Project from the top bar anytime.',
  },
  {
    id: 'create-project',
    route: '/',
    selector: '[data-tour="nav-create"]',
    title: 'Create a New Film Project',
    description:
      'Click Create Project to open the AI Studio, configure your film settings, and launch the automated Story, Character, Script, and Video workflow.',
  },
  {
    id: 'generation-mode',
    route: '/create/text-to-video',
    selector: '[data-tour="studio-mode"]',
    title: 'Generation Mode & Visual Style',
    description:
      'Choose Text to Video, Image to Video, or Flash Generation, and pick a Visual Style (3D Cartoon, Niji Style, 2D Cartoon, or Cinematic).',
  },
  {
    id: 'generate-story',
    route: '/create/text-to-video',
    selector: '[data-tour="studio-generate"]',
    title: 'Dynamic Prompt & AI Story Generation',
    description:
      'Your duration, main character, keywords, subtitles, music, and plot twist settings are combined dynamically to generate an editable Act-by-Act story.',
  },
  {
    id: 'my-collection',
    route: '/collection',
    selector: '[data-tour="nav-collection"]',
    title: 'My Collection & Resume Workflow',
    description:
      'Every project is saved in PostgreSQL with its live status. Open any card to resume from Story Review, Character Design, Script, Scene Production, or Final Video.',
  },
  {
    id: 'token-wallet',
    route: '/plans',
    selector: '[data-tour="nav-account"]',
    title: 'Token Wallet & Cooldown Regeneration',
    description:
      'Open your profile menu to check your Token Wallet, live cooldown regeneration timer, video quota, and permanent Film Unlock balance.',
  },
  {
    id: 'membership-unlock',
    route: '/plans',
    selector: '[data-tour="plans-tabs"]',
    title: 'Membership & Video Unlock',
    description:
      'Compare Free, Plus, and Pro plans or top up token packages. Tokens are used to permanently unlock full-resolution films in your collection.',
  },
  {
    id: 'settings-help',
    route: '/settings',
    selector: '[data-tour="settings-help"]',
    title: 'Help Center & Tutorial Replay',
    description:
      'You can replay this interactive tutorial anytime from Settings → Help Center, or click any ? icon across the app for instant feature explanations.',
  },
]

export default function OnboardingTutorial() {
  const { tutorialOpen, completeTutorial } = useStudio()
  const location = useLocation()
  const navigate = useNavigate()
  const [stepIdx, setStepIdx] = useState(0)
  const [rect, setRect] = useState(null)

  const currentStep = TOUR_STEPS[stepIdx] || TOUR_STEPS[0]

  const measureTarget = useCallback(() => {
    if (!tutorialOpen) return
    const el = document.querySelector(currentStep.selector)
    if (!el) {
      setRect(null)
      return
    }
    el.scrollIntoView({ behavior: 'smooth', block: 'center', inline: 'nearest' })
    const r = el.getBoundingClientRect()
    const pad = 8
    setRect({
      top: Math.max(4, r.top - pad),
      left: Math.max(4, r.left - pad),
      width: Math.min(window.innerWidth - 8, r.width + pad * 2),
      height: r.height + pad * 2,
      bottom: r.bottom + pad,
      right: r.right + pad,
    })
  }, [tutorialOpen, currentStep.selector])

  useEffect(() => {
    if (!tutorialOpen) {
      setStepIdx(0)
      return
    }
    if (currentStep.route && location.pathname !== currentStep.route) {
      navigate(currentStep.route)
    }
  }, [tutorialOpen, currentStep.route, location.pathname, navigate])

  useEffect(() => {
    if (!tutorialOpen) return undefined
    const t1 = setTimeout(measureTarget, 120)
    const t2 = setTimeout(measureTarget, 380)
    window.addEventListener('resize', measureTarget)
    window.addEventListener('scroll', measureTarget, true)
    return () => {
      clearTimeout(t1)
      clearTimeout(t2)
      window.removeEventListener('resize', measureTarget)
      window.removeEventListener('scroll', measureTarget, true)
    }
  }, [tutorialOpen, stepIdx, location.pathname, measureTarget])

  if (!tutorialOpen) return null

  const cardWidth = typeof window !== 'undefined' ? Math.min(360, window.innerWidth - 24) : 340
  const cardHeightEstimate = 215
  let cardTop = typeof window !== 'undefined' ? window.innerHeight / 2 - 100 : 200
  let cardLeft = typeof window !== 'undefined' ? window.innerWidth / 2 - cardWidth / 2 : 20

  if (rect && typeof window !== 'undefined') {
    const spaceBelow = window.innerHeight - rect.bottom
    const spaceAbove = rect.top
    if (spaceBelow >= cardHeightEstimate + 16) {
      cardTop = rect.bottom + 14
    } else if (spaceAbove >= cardHeightEstimate + 16) {
      cardTop = rect.top - cardHeightEstimate - 14
    } else {
      cardTop = Math.max(12, window.innerHeight - cardHeightEstimate - 16)
    }
    cardLeft = Math.max(12, Math.min(rect.left, window.innerWidth - cardWidth - 12))
  }

  const isFirst = stepIdx === 0
  const isLast = stepIdx === TOUR_STEPS.length - 1

  return (
    <div className="fixed inset-0 z-[90]" aria-modal="true" role="dialog">
      {/* Spotlight cutout or fallback dark backdrop */}
      {rect ? (
        <div
          style={{
            position: 'fixed',
            top: rect.top,
            left: rect.left,
            width: rect.width,
            height: rect.height,
            borderRadius: '14px',
            boxShadow: '0 0 0 9999px rgba(5, 8, 15, 0.78)',
            border: '2px solid #F97316',
            pointerEvents: 'none',
            transition: 'all 0.25s ease',
          }}
        />
      ) : (
        <div className="fixed inset-0 bg-[#05080F]/80 backdrop-blur-[2px]" />
      )}

      {/* Interactive Tooltip Card */}
      <div
        style={{
          position: 'fixed',
          top: cardTop,
          left: cardLeft,
          width: cardWidth,
          transition: 'all 0.25s ease',
        }}
        className="rounded-2xl bg-studio-nav border border-studio-borderStrong shadow-studio p-5 z-[95]"
      >
        <div className="flex items-center justify-between gap-2 mb-2.5">
          <span className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-studio-orange">
            <Sparkles className="w-3.5 h-3.5" />
            Step {stepIdx + 1} of {TOUR_STEPS.length}
          </span>
          <button
            type="button"
            onClick={completeTutorial}
            className="text-xs text-studio-muted hover:text-studio-text inline-flex items-center gap-1"
          >
            Skip <X className="w-3.5 h-3.5" />
          </button>
        </div>

        <h3 className="text-base font-bold text-studio-text">{currentStep.title}</h3>
        <p className="mt-1.5 text-xs leading-relaxed text-studio-muted">{currentStep.description}</p>

        {/* Progress Bar */}
        <div className="mt-4 w-full h-1.5 rounded-full bg-studio-track overflow-hidden">
          <div
            className="h-full rounded-full bg-studio-orange transition-all duration-300"
            style={{ width: `${Math.round(((stepIdx + 1) / TOUR_STEPS.length) * 100)}%` }}
          />
        </div>

        {/* Navigation Buttons */}
        <div className="mt-4 flex items-center justify-between gap-2">
          <button
            type="button"
            onClick={() => setStepIdx((i) => Math.max(0, i - 1))}
            disabled={isFirst}
            className="studio-btn-secondary px-3 py-1.5 text-xs inline-flex items-center gap-1 disabled:opacity-40"
          >
            <ChevronLeft className="w-3.5 h-3.5" />
            Previous
          </button>

          {isLast ? (
            <button
              type="button"
              onClick={completeTutorial}
              className="studio-btn-primary px-4 py-1.5 text-xs font-bold"
            >
              Finish
            </button>
          ) : (
            <button
              type="button"
              onClick={() => setStepIdx((i) => Math.min(TOUR_STEPS.length - 1, i + 1))}
              className="studio-btn-primary px-4 py-1.5 text-xs font-bold inline-flex items-center gap-1"
            >
              Next
              <ChevronRight className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>
    </div>
  )
}
