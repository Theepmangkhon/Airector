import { Link } from 'react-router-dom'
import { Check } from 'lucide-react'

const STAGES = [
  { key: 'story', label: '1. Story Review', path: 'story' },
  { key: 'characters', label: '2. Character Design', path: 'characters' },
  { key: 'script', label: '3. Script & Scenes', path: 'script' },
  { key: 'progress', label: '4. Production & Assembly', path: 'progress' },
  { key: 'player', label: '5. Final Film', path: 'player' },
  { key: 'media', label: 'Media Library', path: 'media' },
]

export default function WorkflowStepper({ projectId, activeStage, projectStatus, storyApproved, charsApproved, hasScenes }) {
  const isCompleted = projectStatus === 'COMPLETED'

  const isStageAccessible = (key) => {
    if (key === 'story') return true
    if (key === 'characters') return Boolean(storyApproved)
    if (key === 'script') return Boolean(storyApproved && charsApproved)
    if (key === 'progress') return Boolean(hasScenes || projectStatus === 'GENERATING_SCENES' || projectStatus === 'ASSEMBLING_VIDEO' || projectStatus === 'FAILED' || isCompleted)
    if (key === 'player') return isCompleted
    if (key === 'media') return true
    return false
  }

  return (
    <div className="mt-5 mb-6 flex flex-wrap items-center gap-2 rounded-2xl border border-studio-border bg-studio-card/80 p-2">
      {STAGES.map((stage, idx) => {
        const active = activeStage === stage.key
        const accessible = isStageAccessible(stage.key)
        const to =
          stage.key === 'player'
            ? `/player/${projectId}`
            : `/projects/${projectId}/${stage.path}`

        const stageIndex = STAGES.findIndex((s) => s.key === activeStage)
        const done = isCompleted || (accessible && idx < stageIndex)

        if (!accessible) {
          return (
            <span
              key={stage.key}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium text-studio-subtle cursor-not-allowed"
            >
              {stage.label}
            </span>
          )
        }

        return (
          <Link
            key={stage.key}
            to={to}
            className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-xs font-semibold transition-all ${
              active
                ? 'bg-studio-orange text-[#090C14]'
                : done
                ? 'bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 hover:bg-emerald-500/20'
                : 'text-studio-muted hover:text-studio-text hover:bg-studio-elevated/60'
            }`}
          >
            {done && !active && <Check className="w-3 h-3" />}
            {stage.label}
          </Link>
        )
      })}
    </div>
  )
}
