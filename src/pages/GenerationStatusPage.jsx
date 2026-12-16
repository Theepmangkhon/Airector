import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import HelpTooltip from '../components/HelpTooltip'
import {
  AlertCircle,
  CheckCircle2,
  Clapperboard,
  Clock,
  Loader2,
  Minimize2,
  Play,
  RefreshCw,
} from 'lucide-react'
import { useStudio } from '../context/StudioContext'
import WorkflowStepper from '../components/WorkflowStepper'
import {
  assembleFinalVideo,
  getGenerationJob,
  getProjectBundle,
  retryGenerationJob,
} from '../services/storyApi'

export default function GenerationStatusPage() {
  const { projectId: paramProjectId, id } = useParams()
  const projectId = paramProjectId || id
  const navigate = useNavigate()
  const { refreshProjects, openFeedback, t } = useStudio()

  const [bundle, setBundle] = useState(null)
  const [activeJob, setActiveJob] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [actionBusy, setActionBusy] = useState(false)

  const loadData = useCallback(async () => {
    if (!projectId) return null
    try {
      const data = await getProjectBundle(projectId)
      setBundle(data)
      setError('')
      const latest = (data.jobs || [])[0] || null
      if (latest?.job_id) {
        try {
          const jRes = await getGenerationJob(latest.job_id)
          setActiveJob(jRes.job)
        } catch {
          setActiveJob(latest)
        }
      } else {
        setActiveJob(null)
      }
      return data
    } catch (err) {
      setError(err.message || 'Unable to load project status.')
      return null
    } finally {
      setLoading(false)
    }
  }, [projectId])

  useEffect(() => {
    loadData()
  }, [loadData])

  const projectStatus = bundle?.project?.project_status
  const jobStatus = activeJob?.job_status

  useEffect(() => {
    const activeStates = new Set([
      'GENERATING_STORY',
      'GENERATING_CHARACTERS',
      'GENERATING_SCRIPT',
      'GENERATING_SCENES',
      'ASSEMBLING_VIDEO',
    ])
    const isRunning =
      activeStates.has(projectStatus) ||
      jobStatus === 'QUEUED' ||
      jobStatus === 'PROCESSING'
    if (!isRunning) return

    const timer = setInterval(async () => {
      const updated = await loadData()
      if (updated?.project?.project_status === 'COMPLETED') {
        refreshProjects()
      }
    }, 1500)
    return () => clearInterval(timer)
  }, [projectStatus, jobStatus, loadData, refreshProjects])

  const handleRetry = async () => {
    if (!activeJob) return
    setActionBusy(true)
    try {
      await retryGenerationJob(activeJob.job_id)
      await loadData()
      refreshProjects()
    } catch (err) {
      openFeedback('Retry Failed', err.message, 'ERROR')
    } finally {
      setActionBusy(false)
    }
  }

  const handleAssemble = async () => {
    setActionBusy(true)
    try {
      await assembleFinalVideo(projectId)
      await loadData()
      refreshProjects()
    } catch (err) {
      openFeedback('Assembly Failed', err.message, 'ERROR')
    } finally {
      setActionBusy(false)
    }
  }

  if (loading) {
    return (
      <div className="max-w-[920px] mx-auto px-4 sm:px-8 py-16 flex items-center justify-center gap-3 text-studio-muted">
        <Loader2 className="w-5 h-5 animate-spin text-studio-orange" />
        Loading real-time production status...
      </div>
    )
  }

  if (error || !bundle?.project) {
    return (
      <div className="max-w-[780px] mx-auto px-4 sm:px-8 py-16">
        <div className="studio-card p-8 text-center">
          <AlertCircle className="w-8 h-8 text-rose-400 mx-auto mb-3" />
          <h2 className="text-lg font-bold text-studio-text">Status Unavailable</h2>
          <p className="text-xs text-studio-muted mt-1">{error || 'Project not found.'}</p>
          <Link to="/collection" className="studio-btn-primary text-xs px-5 py-2.5 mt-5">
            Back to My Collection
          </Link>
        </div>
      </div>
    )
  }

  const { project, story, characters, scenes } = bundle
  const storyDone = story?.approval_status === 'APPROVED'
  const charsDone = characters?.length > 0 && characters.every((c) => c.approval_status === 'APPROVED')
  const scenesCount = scenes?.length || 0
  const producedScenes = (scenes || []).filter((s) => s.generation_status === 'COMPLETED').length
  const progressPct =
    project.project_status === 'COMPLETED'
      ? 100
      : activeJob?.progress_percent ?? (producedScenes > 0 && scenesCount > 0 ? Math.round((producedScenes / scenesCount) * 100) : 0)

  const pipelineRows = [
    {
      label: '1. Story & Plot Approved',
      state: storyDone ? 'Completed' : project.project_status === 'GENERATING_STORY' ? 'Active' : 'Pending',
    },
    {
      label: '2. Characters Designed & Approved',
      state: charsDone ? 'Completed' : project.project_status === 'GENERATING_CHARACTERS' ? 'Active' : 'Pending',
    },
    {
      label: '3. Script & Scene Breakdown',
      state: scenesCount > 0 ? 'Completed' : project.project_status === 'GENERATING_SCRIPT' ? 'Active' : 'Pending',
    },
    {
      label: `4. Scene Production (${producedScenes} / ${scenesCount} scenes)`,
      state:
        project.project_status === 'GENERATING_SCENES'
          ? 'Active'
          : producedScenes > 0 && producedScenes === scenesCount
          ? 'Completed'
          : project.project_status === 'FAILED' && project.failed_stage === 'SCENE_PRODUCTION'
          ? 'Failed'
          : 'Pending',
    },
    {
      label: '5. AI Editor Video Assembly, Subtitles & Music',
      state:
        project.project_status === 'COMPLETED'
          ? 'Completed'
          : project.project_status === 'ASSEMBLING_VIDEO'
          ? 'Active'
          : project.project_status === 'FAILED' && project.failed_stage === 'VIDEO_ASSEMBLY'
          ? 'Failed'
          : 'Pending',
    },
  ]

  const isFailed = project.project_status === 'FAILED' || activeJob?.job_status === 'FAILED'
  const isCompleted = project.project_status === 'COMPLETED'

  return (
    <div className="max-w-[1040px] mx-auto px-4 sm:px-8 pt-7 pb-16">
      <div className="flex flex-wrap items-center gap-2 text-xs text-studio-muted mb-2">
        <Link to="/" className="hover:text-studio-text">
          {t('common.home')}
        </Link>
        <span>/</span>
        <Link to="/collection" className="hover:text-studio-text">
          {t('nav.collection')}
        </Link>
        <span>/</span>
        <span className="text-studio-text">{project.project_name}</span>
      </div>

      <WorkflowStepper
        projectId={projectId}
        activeStage="progress"
        projectStatus={project.project_status}
        storyApproved={storyDone}
        charsApproved={charsDone}
        hasScenes={scenesCount > 0}
      />

      <div className="studio-card p-6 sm:p-8 shadow-studio">
        <div className="flex items-start justify-between gap-4">
          <div>
            <span className="inline-flex items-center px-2.5 py-1 rounded-md font-mono text-[10px] font-semibold tracking-wider bg-amber-500/10 border border-amber-500/25 dark:text-amber-400 text-amber-600">
              {activeJob ? `${activeJob.job_type} · ${activeJob.job_id}` : project.project_status}
            </span>
            <h1 className="mt-3 text-2xl sm:text-[26px] font-extrabold tracking-tight text-studio-text">
              {project.project_name}
            </h1>
            <p className="mt-1 text-xs text-studio-muted">
              {project.visual_style} · {project.generation_mode} · {project.target_duration_minutes}m Target
            </p>
          </div>

          <button
            type="button"
            onClick={() => navigate('/collection')}
            aria-label={t('status.minimize')}
            className="w-9 h-9 rounded-full border border-studio-border bg-studio-input flex items-center justify-center text-studio-muted hover:text-studio-text"
          >
            <Minimize2 className="w-4 h-4" />
          </button>
        </div>

        {/* Real Progress Card */}
        <div className="mt-6 rounded-xl border border-studio-border bg-studio-input/60 p-5">
          <div className="flex items-end justify-between gap-3">
            <div>
              <div className="text-[11px] text-studio-muted">Current Stage</div>
              <div className="text-base font-bold text-studio-text mt-0.5">
                {project.project_status}
              </div>
            </div>
            <div className="text-right">
              <div className="font-mono text-2xl font-bold text-studio-orange leading-none">
                {progressPct}%
              </div>
              <div className="font-mono text-[11px] text-studio-muted mt-1">
                {activeJob ? activeJob.job_status : 'READY'}
              </div>
            </div>
          </div>

          <div className="mt-4 h-2 rounded-full bg-studio-track overflow-hidden">
            <div
              className={`h-full rounded-full transition-all duration-500 ${
                isFailed ? 'bg-rose-500' : isCompleted ? 'bg-emerald-500' : 'bg-studio-orange'
              }`}
              style={{ width: `${Math.max(progressPct, isFailed ? 100 : 4)}%` }}
            />
          </div>
        </div>

        {/* Error & Retry Box */}
        {isFailed && (
          <div className="mt-5 rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="flex items-start gap-3">
              <AlertCircle className="w-5 h-5 text-rose-400 shrink-0 mt-0.5" />
              <div>
                <div className="text-xs font-bold text-rose-200">
                  Stage Failed ({project.failed_stage || activeJob?.job_type})
                </div>
                <p className="text-xs text-rose-300 mt-0.5">
                  {activeJob?.error_message || project.error_message || 'Job failed.'}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <button
                type="button"
                onClick={handleRetry}
                disabled={actionBusy}
                className="studio-btn-primary text-xs px-4 py-2"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${actionBusy ? 'animate-spin' : ''}`} />
                Retry Job
              </button>
              {scenesCount > 0 && (
                <button
                  type="button"
                  onClick={handleAssemble}
                  disabled={actionBusy}
                  className="studio-btn-secondary text-xs px-3.5 py-2"
                >
                  Assemble Without AI Images
                </button>
              )}
            </div>
          </div>
        )}

        {/* Pipeline List */}
        <div className="mt-6 space-y-2.5">
          {pipelineRows.map((step) => {
            const isDone = step.state === 'Completed'
            const isActive = step.state === 'Active'
            const isErr = step.state === 'Failed'
            return (
              <div
                key={step.label}
                className={`rounded-xl px-4 py-3 border flex items-center justify-between gap-3 ${
                  isActive
                    ? 'border-studio-orange/80 bg-studio-orange/10'
                    : isErr
                    ? 'border-rose-500/40 bg-rose-500/10'
                    : 'border-studio-border bg-studio-input/50'
                }`}
              >
                <div className="flex items-center gap-3">
                  {isDone ? (
                    <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
                  ) : isActive ? (
                    <RefreshCw className="w-4 h-4 text-studio-orange animate-spin shrink-0" />
                  ) : isErr ? (
                    <AlertCircle className="w-4 h-4 text-rose-400 shrink-0" />
                  ) : (
                    <Clock className="w-4 h-4 text-studio-subtle shrink-0" />
                  )}
                  <span className="text-xs font-medium text-studio-text">{step.label}</span>
                </div>
                <span className="font-mono text-[11px] text-studio-muted">{step.state}</span>
              </div>
            )
          })}
        </div>

        {/* Job Event Logs */}
        {activeJob?.events?.length > 0 && (
          <div className="mt-6 rounded-xl border border-studio-border bg-studio-input/40 p-4">
            <h3 className="text-xs font-bold text-studio-text mb-2">Job Audit Log</h3>
            <div className="space-y-1.5 max-h-36 overflow-auto font-mono text-[11px] text-studio-muted">
              {activeJob.events.map((ev) => (
                <div key={ev.event_id} className="flex items-start justify-between gap-3">
                  <span>• {ev.event_message}</span>
                  <span className="text-studio-subtle shrink-0">
                    {new Date(ev.created_at).toLocaleTimeString()}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Footer Actions */}
        <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
          <button
            type="button"
            onClick={() => navigate('/collection')}
            className="studio-btn-secondary text-xs px-4 py-2.5"
          >
            Back to My Collection
          </button>

          <div className="flex flex-wrap items-center gap-2.5">
            {scenesCount > 0 && !isCompleted && (
              <div className="inline-flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={handleAssemble}
                  disabled={actionBusy || project.project_status === 'ASSEMBLING_VIDEO'}
                  className="studio-btn-secondary text-xs px-4 py-2.5 border-studio-orange/40"
                >
                  <Clapperboard className="w-3.5 h-3.5 text-studio-orange" />
                  Assemble Final Video
                </button>
                <HelpTooltip
                  title="Assemble Final Video"
                  content="Combines all produced scenes in narrative order, adds subtitles/music if enabled, and validates final runtime against the 115% limit."
                />
              </div>
            )}

            {isCompleted && (
              <button
                type="button"
                onClick={() => navigate(`/player/${projectId}`)}
                className="studio-btn-primary text-xs px-5 py-2.5"
              >
                <Play className="w-3.5 h-3.5 fill-current" />
                Watch Completed Film
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
