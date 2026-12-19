import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  AlertCircle,
  ArrowRight,
  ChevronDown,
  Clapperboard,
  Film,
  FolderOpen,
  Loader2,
  Pencil,
  RefreshCw,
  Search,
  Trash2,
  Zap,
} from 'lucide-react'
import HelpTooltip from '../components/HelpTooltip'
import { useStudio } from '../context/StudioContext'
import { deleteProject, resolveMediaUrl, updateProject } from '../services/storyApi'
import { getProjectRoute, getStatusMeta } from '../utils/projectRouting'

const FILTER_CATEGORIES = ['All', 'In Progress', 'Needs Review', 'Completed', 'Failed', 'Draft']
const STYLE_OPTIONS = ['All Styles', 'Cinematic Style', 'Niji Style', '3D Cartoon', '2D Cartoon']

function getDefaultThumbForStyle(style) {
  const s = (style || '').toLowerCase()
  if (s.includes('niji')) return '/images/sakura-bridge.png'
  if (s.includes('3d')) return '/images/emerald-sky.png'
  if (s.includes('2d')) return '/images/skyline-whiskers.png'
  return '/images/neon-rain-detective.png'
}

export default function MyCollectionPage() {
  const navigate = useNavigate()
  const {
    user,
    projects,
    projectsLoading,
    projectsError,
    refreshProjects,
    openFeedback,
    t,
  } = useStudio()

  const [activeFilter, setActiveFilter] = useState('All')
  const [search, setSearch] = useState('')
  const [styleFilter, setStyleFilter] = useState('All Styles')
  const [editingProject, setEditingProject] = useState(null)
  const [editTitle, setEditTitle] = useState('')
  const [deletingId, setDeletingId] = useState(null)

  useEffect(() => {
    if (user.isAuthenticated) {
      refreshProjects()
    }
  }, [user.isAuthenticated, refreshProjects])

  // Auto-refresh when any project has an active background job
  const hasActiveJobs = useMemo(
    () =>
      projects.some((p) =>
        [
          'GENERATING_STORY',
          'GENERATING_CHARACTERS',
          'GENERATING_SCRIPT',
          'GENERATING_SCENES',
          'ASSEMBLING_VIDEO',
        ].includes(p.project_status)
      ),
    [projects]
  )

  useEffect(() => {
    if (!hasActiveJobs || !user.isAuthenticated) return
    const timer = setInterval(() => {
      refreshProjects()
    }, 3000)
    return () => clearInterval(timer)
  }, [hasActiveJobs, user.isAuthenticated, refreshProjects])

  const counts = useMemo(() => {
    const map = {
      All: projects.length,
      'In Progress': 0,
      'Needs Review': 0,
      Completed: 0,
      Failed: 0,
      Draft: 0,
    }
    projects.forEach((p) => {
      const cat = getStatusMeta(p.project_status).category
      if (map[cat] !== undefined) map[cat] += 1
    })
    return map
  }, [projects])

  const filteredProjects = useMemo(() => {
    return projects.filter((proj) => {
      const meta = getStatusMeta(proj.project_status)
      if (activeFilter !== 'All' && meta.category !== activeFilter) return false
      if (styleFilter !== 'All Styles') {
        const projStyle = proj.visual_style || ''
        if (!projStyle.toLowerCase().includes(styleFilter.replace(' Style', '').toLowerCase())) {
          return false
        }
      }
      if (search.trim()) {
        const q = search.toLowerCase()
        if (
          !(proj.project_name || '').toLowerCase().includes(q) &&
          !(proj.visual_style || '').toLowerCase().includes(q) &&
          !(proj.generation_mode || '').toLowerCase().includes(q)
        ) {
          return false
        }
      }
      return true
    })
  }, [projects, activeFilter, styleFilter, search])

  const handleDelete = async (project) => {
    setDeletingId(project.project_id)
    try {
      await deleteProject(project.project_id)
      await refreshProjects()
      openFeedback('Project Deleted', `"${project.project_name}" and its media assets were deleted.`, 'PROJECT MANAGEMENT')
    } catch (err) {
      openFeedback('Delete Failed', err.message || 'Unable to delete project.', 'ERROR')
    } finally {
      setDeletingId(null)
    }
  }

  const handleSaveEdit = async (e) => {
    e.preventDefault()
    if (!editingProject || !editTitle.trim()) return
    try {
      await updateProject(editingProject.project_id, { project_name: editTitle.trim() })
      setEditingProject(null)
      await refreshProjects()
    } catch (err) {
      openFeedback('Update Failed', err.message || 'Unable to rename project.', 'ERROR')
    }
  }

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
          <h1 className="text-3xl font-extrabold tracking-tight text-studio-text flex items-center gap-2">
            {t('collection.title')}
            <HelpTooltip
              title="My Collection"
              content="Your saved AI film projects. Click any project to resume from its exact workflow stage, unlock videos permanently, or play completed films."
            />
          </h1>
          <p className="mt-1.5 text-sm text-studio-muted">{t('collection.subtitle')}</p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="inline-flex items-center gap-3.5 rounded-full bg-studio-card border border-studio-border px-4 py-2">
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
            <HelpTooltip
              title="Token Wallet & Video Unlock"
              content="Tokens regenerate automatically over time below capacity and can be spent to permanently unlock full-resolution videos."
            />
          </div>

          <button
            type="button"
            onClick={() => navigate('/create/text-to-video')}
            className="studio-btn-primary text-xs px-4 py-2.5"
          >
            <Clapperboard className="w-3.5 h-3.5" />
            {t('nav.createProject')}
          </button>
        </div>
      </div>

      {/* Filter & Search Bar */}
      <div className="mt-7 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="inline-flex flex-wrap items-center gap-1 rounded-full bg-studio-card border border-studio-border p-1">
          {FILTER_CATEGORIES.map((filter) => {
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
                {filter} ({counts[filter] || 0})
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
              {STYLE_OPTIONS.map((st) => (
                <option key={st} value={st} className="bg-studio-card text-studio-text">
                  {st}
                </option>
              ))}
            </select>
            <ChevronDown className="w-3.5 h-3.5 text-studio-muted absolute right-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
          </div>
        </div>
      </div>

      {/* Unauthenticated Gate */}
      {!user.isAuthenticated ? (
        <div className="mt-8 studio-card p-12 text-center">
          <Film className="w-8 h-8 text-studio-orange mx-auto mb-3" />
          <p className="text-sm font-semibold text-studio-text">Sign in to view your projects</p>
          <p className="text-xs text-studio-muted mt-1">
            Your short film projects, drafts, and generated videos are stored privately per account.
          </p>
          <button
            type="button"
            onClick={() => navigate('/login')}
            className="studio-btn-primary text-xs px-5 py-2.5 mt-4"
          >
            {t('nav.signIn')}
          </button>
        </div>
      ) : projectsLoading && projects.length === 0 ? (
        <div className="mt-6 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {[1, 2, 3].map((n) => (
            <div key={n} className="studio-card overflow-hidden animate-pulse">
              <div className="aspect-[16/9] bg-studio-elevated" />
              <div className="p-4 space-y-2.5">
                <div className="h-4 w-2/3 bg-studio-elevated rounded" />
                <div className="h-3 w-1/2 bg-studio-elevated rounded" />
              </div>
            </div>
          ))}
        </div>
      ) : projectsError ? (
        <div className="mt-8 studio-card p-8 text-center border-rose-500/40">
          <AlertCircle className="w-7 h-7 text-rose-400 mx-auto mb-2" />
          <p className="text-sm font-semibold text-studio-text">Unable to load projects</p>
          <p className="text-xs text-studio-muted mt-1">{projectsError}</p>
          <button
            type="button"
            onClick={refreshProjects}
            className="studio-btn-secondary text-xs px-4 py-2 mt-4"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Retry
          </button>
        </div>
      ) : filteredProjects.length === 0 ? (
        <div className="mt-8 studio-card p-12 text-center">
          <Film className="w-8 h-8 text-studio-orange mx-auto mb-3" />
          <p className="text-sm font-semibold text-studio-text">
            {projects.length === 0 ? 'No projects yet' : t('collection.noMatchTitle')}
          </p>
          <p className="text-xs text-studio-muted mt-1">
            {projects.length === 0
              ? 'Create your first AI short film project to begin directing.'
              : t('collection.noMatchDesc')}
          </p>
          {projects.length === 0 && (
            <button
              type="button"
              onClick={() => navigate('/create/text-to-video')}
              className="studio-btn-primary text-xs px-5 py-2.5 mt-4"
            >
              {t('nav.createProject')}
            </button>
          )}
        </div>
      ) : (
        <div className="mt-6 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {filteredProjects.map((project) => {
            const meta = getStatusMeta(project.project_status)
            const latestJob = project.latest_job
            const isActiveJob =
              latestJob && (latestJob.job_status === 'QUEUED' || latestJob.job_status === 'PROCESSING')
            const thumb =
              resolveMediaUrl(project.thumbnail_url) ||
              getDefaultThumbForStyle(project.visual_style)
            const createdStr = project.created_at
              ? new Date(project.created_at).toLocaleDateString('en-US', {
                  month: 'short',
                  day: 'numeric',
                  year: 'numeric',
                })
              : ''

            return (
              <div
                key={project.project_id}
                className="studio-card overflow-hidden flex flex-col hover:border-studio-borderStrong transition-all group"
              >
                {/* Thumbnail */}
                <div
                  onClick={() => navigate(getProjectRoute(project))}
                  className="relative aspect-[16/9] bg-studio-input overflow-hidden cursor-pointer"
                >
                  <img
                    src={thumb}
                    alt={project.project_name}
                    className={`w-full h-full object-cover transition-transform duration-500 group-hover:scale-[1.03] ${
                      project.thumbnail_url ? '' : 'opacity-65'
                    }`}
                  />
                  <div className="absolute inset-0 bg-gradient-to-t from-black/60 via-transparent to-black/25" />

                  <span
                    className={`absolute top-3 left-3 inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border backdrop-blur-sm ${meta.badgeClass}`}
                  >
                    {isActiveJob && <Loader2 className="w-3 h-3 animate-spin" />}
                    {meta.label}
                    {isActiveJob && latestJob.progress_percent
                      ? ` · ${latestJob.progress_percent}%`
                      : ''}
                  </span>

                  <span className="absolute bottom-3 right-3 px-2 py-0.5 rounded bg-black/75 font-mono text-[11px] text-white">
                    {project.target_duration_minutes}:00
                  </span>
                </div>

                {/* Body */}
                <div className="p-4 flex-1 flex flex-col justify-between">
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="text-sm font-bold text-studio-text line-clamp-1">
                        {project.project_name}
                      </h3>
                      <div className="flex items-center gap-1 shrink-0">
                        <button
                          type="button"
                          onClick={() => navigate(`/projects/${project.project_id}/media`)}
                          title="Open Project Media Library"
                          className="p-1.5 rounded-lg text-studio-muted hover:text-studio-orange hover:bg-studio-elevated transition-colors"
                        >
                          <FolderOpen className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setEditingProject(project)
                            setEditTitle(project.project_name)
                          }}
                          title="Rename project"
                          className="p-1.5 rounded-lg text-studio-muted hover:text-studio-text hover:bg-studio-elevated transition-colors"
                        >
                          <Pencil className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDelete(project)}
                          disabled={deletingId === project.project_id}
                          title="Delete project"
                          className="p-1.5 rounded-lg text-studio-muted hover:text-rose-400 hover:bg-rose-500/10 transition-colors"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>

                    <p className="text-xs text-studio-muted mt-1">
                      {project.visual_style} · {project.generation_mode}
                    </p>

                    {project.project_status === 'FAILED' && (project.failed_stage || project.error_message) && (
                      <p className="text-[11px] text-rose-400 mt-1.5 line-clamp-2">
                        {project.failed_stage ? (
                          <span className="font-semibold">
                            [{project.failed_stage.replace(/_/g, ' ')}]{' '}
                          </span>
                        ) : null}
                        {project.error_message || 'Generation failed.'}
                      </p>
                    )}
                  </div>

                  <div className="mt-4 pt-3.5 border-t border-studio-border flex items-center justify-between gap-2">
                    <span className="font-mono text-[11px] text-studio-muted">{createdStr}</span>

                    <button
                      type="button"
                      onClick={() => navigate(getProjectRoute(project))}
                      className={`px-3.5 py-1.5 rounded-lg text-xs font-bold transition-colors ${
                        project.project_status === 'COMPLETED'
                          ? 'bg-studio-orange hover:bg-studio-orangeHover text-[#090C14]'
                          : project.project_status === 'FAILED'
                          ? 'bg-rose-500/15 border border-rose-500/40 text-rose-300 hover:bg-rose-500/25'
                          : meta.category === 'Needs Review'
                          ? 'bg-amber-400 hover:bg-amber-300 text-[#090C14]'
                          : 'bg-studio-elevated border border-studio-border hover:border-studio-borderStrong text-studio-text'
                      }`}
                    >
                      {meta.actionLabel}
                    </button>
                  </div>
                </div>
              </div>
            )
          })}
        </div>
      )}

      {/* Rename Project Modal */}
      {editingProject && (
        <div
          className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4"
          onClick={() => setEditingProject(null)}
        >
          <form
            onSubmit={handleSaveEdit}
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-[420px] rounded-2xl bg-studio-nav border border-studio-border shadow-studio p-6 space-y-4"
          >
            <h2 className="text-lg font-bold text-studio-text">Rename Project</h2>
            <input
              type="text"
              value={editTitle}
              onChange={(e) => setEditTitle(e.target.value)}
              required
              className="studio-input"
            />
            <div className="flex justify-end gap-2.5 pt-2">
              <button
                type="button"
                onClick={() => setEditingProject(null)}
                className="studio-btn-secondary text-xs px-4 py-2"
              >
                {t('common.cancel')}
              </button>
              <button type="submit" className="studio-btn-primary text-xs px-5 py-2">
                Save
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  )
}
