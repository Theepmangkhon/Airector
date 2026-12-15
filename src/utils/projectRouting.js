export function getModeSlug(mode) {
  if (mode === 'Image to Video') return 'image-to-video'
  if (mode === 'Flash Generate' || mode === 'Flash Generation') return 'flash'
  return 'text-to-video'
}

export function getProjectRoute(project) {
  if (!project) return '/collection'
  const id = project.project_id || project.id
  const status = project.project_status || 'DRAFT'

  switch (status) {
    case 'DRAFT':
      return `/create/${getModeSlug(project.generation_mode)}?projectId=${encodeURIComponent(id)}`
    case 'GENERATING_STORY':
    case 'STORY_REVIEW':
      return `/projects/${id}/story`
    case 'GENERATING_CHARACTERS':
    case 'CHARACTER_REVIEW':
      return `/projects/${id}/characters`
    case 'GENERATING_SCRIPT':
    case 'SCRIPT_READY':
      return `/projects/${id}/script`
    case 'GENERATING_SCENES':
    case 'ASSEMBLING_VIDEO':
      return `/projects/${id}/progress`
    case 'COMPLETED':
      return `/player/${id}`
    case 'FAILED': {
      const stage = project.failed_stage
      if (stage === 'STORY_GENERATION') return `/projects/${id}/story`
      if (stage === 'CHARACTER_DESIGN') return `/projects/${id}/characters`
      if (stage === 'SCRIPT_GENERATION') return `/projects/${id}/script`
      return `/projects/${id}/progress`
    }
    default:
      return `/projects/${id}/story`
  }
}

export const WORKFLOW_STATUS_META = {
  DRAFT: {
    label: 'Draft',
    actionLabel: 'Continue Setup',
    badgeClass: 'bg-slate-800/80 border-slate-600/50 text-slate-200',
    category: 'Draft',
  },
  GENERATING_STORY: {
    label: 'Generating Story',
    actionLabel: 'View Progress',
    badgeClass: 'bg-amber-950/85 border-studio-orange/50 text-studio-orange',
    category: 'In Progress',
  },
  STORY_REVIEW: {
    label: 'Story Review',
    actionLabel: 'Review Story',
    badgeClass: 'bg-amber-950/85 border-amber-500/45 text-amber-300',
    category: 'Needs Review',
  },
  GENERATING_CHARACTERS: {
    label: 'Designing Cast',
    actionLabel: 'View Progress',
    badgeClass: 'bg-amber-950/85 border-studio-orange/50 text-studio-orange',
    category: 'In Progress',
  },
  CHARACTER_REVIEW: {
    label: 'Character Review',
    actionLabel: 'Review Cast',
    badgeClass: 'bg-amber-950/85 border-amber-500/45 text-amber-300',
    category: 'Needs Review',
  },
  GENERATING_SCRIPT: {
    label: 'Writing Script',
    actionLabel: 'View Progress',
    badgeClass: 'bg-amber-950/85 border-studio-orange/50 text-studio-orange',
    category: 'In Progress',
  },
  SCRIPT_READY: {
    label: 'Script Ready',
    actionLabel: 'Produce Scenes',
    badgeClass: 'bg-indigo-950/85 border-indigo-400/45 text-indigo-300',
    category: 'Needs Review',
  },
  GENERATING_SCENES: {
    label: 'Generating Scenes',
    actionLabel: 'View Progress',
    badgeClass: 'bg-amber-950/85 border-studio-orange/50 text-studio-orange',
    category: 'In Progress',
  },
  ASSEMBLING_VIDEO: {
    label: 'Assembling Video',
    actionLabel: 'View Progress',
    badgeClass: 'bg-amber-950/85 border-studio-orange/50 text-studio-orange',
    category: 'In Progress',
  },
  COMPLETED: {
    label: 'Completed',
    actionLabel: 'Watch Film',
    badgeClass: 'bg-emerald-950/85 border-emerald-500/40 text-emerald-400',
    category: 'Completed',
  },
  FAILED: {
    label: 'Failed',
    actionLabel: 'Inspect & Retry',
    badgeClass: 'bg-rose-950/85 border-rose-500/45 text-rose-300',
    category: 'Failed',
  },
}

export function getStatusMeta(status) {
  return WORKFLOW_STATUS_META[status] || WORKFLOW_STATUS_META.DRAFT
}
