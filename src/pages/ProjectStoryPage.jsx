import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import HelpTooltip from '../components/HelpTooltip'
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  ImagePlus,
  Loader2,
  RefreshCw,
  Save,
  Sparkles,
} from 'lucide-react'
import { useStudio } from '../context/StudioContext'
import ActStoryboardCard from '../components/ActStoryboardCard'
import ImageLightboxModal from '../components/ImageLightboxModal'
import WorkflowStepper from '../components/WorkflowStepper'
import {
  approveStory,
  getActImageJob,
  getProjectActImages,
  getProjectBundle,
  requestActImage,
  retryGenerationJob,
  startCharacterGeneration,
  startStoryGeneration,
  updateStory,
} from '../services/storyApi'

export default function ProjectStoryPage() {
  const { projectId } = useParams()
  const navigate = useNavigate()
  const { refreshProjects, openFeedback, t } = useStudio()

  const [bundle, setBundle] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [acts, setActs] = useState([])
  const [synopsis, setSynopsis] = useState('')
  const [saving, setSaving] = useState(false)
  const [approving, setApproving] = useState(false)
  const [regenerating, setRegenerating] = useState(false)
  const [lightboxIndex, setLightboxIndex] = useState(null)

  const pollingTimersRef = useRef({})
  const mountedRef = useRef(true)

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
      Object.values(pollingTimersRef.current).forEach((tm) => clearTimeout(tm))
    }
  }, [])

  const hydrateActsFromBundle = useCallback(async (data) => {
    const story = data?.story
    if (!story) {
      setActs([])
      return
    }
    setSynopsis(story.synopsis || '')
    const baseActs = (story.chapters || []).map((ch, idx) => ({
      chapterId: ch.chapter_id,
      actNumber: ch.chapter_number || idx + 1,
      label: `Chapter ${ch.chapter_number}: ${ch.title}`,
      title: ch.title,
      text: ch.content || ch.summary || '',
      keyEvents: ch.key_events || [],
      mood: ch.mood || 'Mystery',
      imageUrl: ch.image_url || null,
      assetId: ch.image_asset_id || null,
      jobId: null,
      generationStatus: ch.image_url ? 'completed' : 'idle',
      visualComposition: ch.visual_composition || null,
      promptUsed: ch.prompt_used || null,
      errorMessage: null,
    }))

    try {
      const persisted = await getProjectActImages(projectId)
      if (persisted?.acts?.length) {
        persisted.acts.forEach((p) => {
          if (baseActs[p.act_index]) {
            baseActs[p.act_index] = {
              ...baseActs[p.act_index],
              imageUrl: p.image_url || baseActs[p.act_index].imageUrl,
              assetId: p.asset_id || baseActs[p.act_index].assetId,
              jobId: p.job_id || null,
              generationStatus: p.status || baseActs[p.act_index].generationStatus,
              mood: p.mood || baseActs[p.act_index].mood,
              visualComposition: p.visual_composition || baseActs[p.act_index].visualComposition,
              promptUsed: p.prompt_used || baseActs[p.act_index].promptUsed,
              errorMessage: p.error_message || null,
            }
          }
        })
      }
    } catch {
      // ignore if no act illustrations yet
    }

    if (mountedRef.current) {
      setActs(baseActs)
    }
  }, [projectId])

  const loadBundle = useCallback(async () => {
    try {
      const data = await getProjectBundle(projectId)
      if (!mountedRef.current) return
      setBundle(data)
      setError('')
      await hydrateActsFromBundle(data)
      return data
    } catch (err) {
      if (mountedRef.current) setError(err.message || 'Unable to load project.')
      return null
    } finally {
      if (mountedRef.current) setLoading(false)
    }
  }, [projectId, hydrateActsFromBundle])

  useEffect(() => {
    loadBundle()
  }, [loadBundle])

  // Poll while story generation job is active
  const projectStatus = bundle?.project?.project_status
  useEffect(() => {
    if (projectStatus !== 'GENERATING_STORY') return
    const timer = setInterval(async () => {
      const latest = await loadBundle()
      if (latest?.project?.project_status !== 'GENERATING_STORY') {
        refreshProjects()
      }
    }, 1800)
    return () => clearInterval(timer)
  }, [projectStatus, loadBundle, refreshProjects])

  const pollActImageJob = useCallback((actIndex, jobId) => {
    if (pollingTimersRef.current[actIndex]) clearTimeout(pollingTimersRef.current[actIndex])
    const tick = async () => {
      if (!mountedRef.current) return
      try {
        const job = await getActImageJob(jobId)
        setActs((prev) =>
          prev.map((a, idx) =>
            idx === actIndex
              ? {
                  ...a,
                  jobId: job.job_id,
                  generationStatus: job.status,
                  imageUrl: job.image_url || a.imageUrl,
                  assetId: job.asset_id || a.assetId,
                  mood: job.mood || a.mood,
                  visualComposition: job.visual_composition || a.visualComposition,
                  promptUsed: job.prompt_used || a.promptUsed,
                  errorMessage: job.status === 'failed' ? job.error_message : null,
                }
              : a
          )
        )
        if (job.status === 'queued' || job.status === 'processing') {
          pollingTimersRef.current[actIndex] = setTimeout(tick, 1400)
        }
      } catch (err) {
        setActs((prev) =>
          prev.map((a, idx) =>
            idx === actIndex ? { ...a, generationStatus: 'failed', errorMessage: err.message } : a
          )
        )
      }
    }
    pollingTimersRef.current[actIndex] = setTimeout(tick, 900)
  }, [])

  const handleGenerateActImage = async (actIndex) => {
    const act = acts[actIndex]
    const project = bundle?.project
    if (!act || !project) return

    setActs((prev) =>
      prev.map((a, idx) =>
        idx === actIndex ? { ...a, generationStatus: 'queued', errorMessage: null } : a
      )
    )

    try {
      const job = await requestActImage({
        project_id: projectId,
        act_index: actIndex,
        act_number: act.actNumber,
        act_title: act.title || act.label,
        story_title: bundle?.story?.title || project.project_name,
        story_summary: act.text,
        key_events: act.keyEvents || [],
        mood: act.mood || null,
        visual_style: project.visual_style || 'Cinematic Style',
        negative_prompt: project.negative_prompt || '',
        characters: project.main_character_input
          ? [{ name: 'Protagonist', role: 'LEAD', description: project.main_character_input }]
          : [],
        previous_acts_context: acts.slice(0, actIndex).map((p) => `${p.title}: ${p.text.slice(0, 120)}`),
      })
      pollActImageJob(actIndex, job.job_id)
    } catch (err) {
      setActs((prev) =>
        prev.map((a, idx) =>
          idx === actIndex ? { ...a, generationStatus: 'failed', errorMessage: err.message } : a
        )
      )
    }
  }

  const handleGenerateAllImages = () => {
    acts.forEach((act, idx) => {
      if (act.generationStatus !== 'queued' && act.generationStatus !== 'processing') {
        handleGenerateActImage(idx)
      }
    })
  }

  const handleActTextChange = (idx, newText) => {
    setActs((prev) =>
      prev.map((a, i) => (i === idx ? { ...a, text: newText } : a))
    )
  }

  const handleMoodChange = (idx, mood) => {
    setActs((prev) =>
      prev.map((a, i) => (i === idx ? { ...a, mood } : a))
    )
  }

  const handleSaveStory = async () => {
    setSaving(true)
    try {
      await updateStory(projectId, {
        synopsis,
        chapters: acts.map((a) => ({
          chapter_id: a.chapterId,
          content: a.text,
          summary: a.text.split('\n')[0] || a.text,
          mood: a.mood,
        })),
      })
      openFeedback('Story Saved', 'Your plot edits have been saved to the database.', 'STORY REVIEW')
    } catch (err) {
      openFeedback('Save Failed', err.message, 'ERROR')
    } finally {
      setSaving(false)
    }
  }

  const handleRegenerateStory = async () => {
    setRegenerating(true)
    try {
      await startStoryGeneration(projectId)
      await loadBundle()
      refreshProjects()
    } catch (err) {
      openFeedback('Regeneration Failed', err.message, 'ERROR')
    } finally {
      setRegenerating(false)
    }
  }

  const handleApproveAndContinue = async () => {
    setApproving(true)
    try {
      await updateStory(projectId, {
        synopsis,
        chapters: acts.map((a) => ({
          chapter_id: a.chapterId,
          content: a.text,
          summary: a.text.split('\n')[0] || a.text,
          mood: a.mood,
        })),
      })
      await approveStory(projectId)
      await startCharacterGeneration(projectId)
      await refreshProjects()
      navigate(`/projects/${projectId}/characters`)
    } catch (err) {
      openFeedback('Approval Failed', err.message, 'ERROR')
    } finally {
      setApproving(false)
    }
  }

  const handleRetryFailed = async () => {
    const failedJob = (bundle?.jobs || []).find(
      (j) => j.job_type === 'STORY_GENERATION' && j.job_status === 'FAILED'
    )
    try {
      if (failedJob) {
        await retryGenerationJob(failedJob.job_id)
      } else {
        await startStoryGeneration(projectId)
      }
      await loadBundle()
      refreshProjects()
    } catch (err) {
      openFeedback('Retry Failed', err.message, 'ERROR')
    }
  }

  if (loading) {
    return (
      <div className="max-w-[1320px] mx-auto px-4 sm:px-8 py-16 flex items-center justify-center gap-3 text-studio-muted">
        <Loader2 className="w-5 h-5 animate-spin text-studio-orange" />
        Loading story blueprint...
      </div>
    )
  }

  if (error || !bundle?.project) {
    return (
      <div className="max-w-[780px] mx-auto px-4 sm:px-8 py-16">
        <div className="studio-card p-8 text-center">
          <AlertCircle className="w-8 h-8 text-rose-400 mx-auto mb-3" />
          <h2 className="text-lg font-bold text-studio-text">Project Unavailable</h2>
          <p className="text-xs text-studio-muted mt-1">{error || 'Project not found.'}</p>
          <Link to="/collection" className="studio-btn-primary text-xs px-5 py-2.5 mt-5">
            Back to My Collection
          </Link>
        </div>
      </div>
    )
  }

  const { project, story, characters, scenes } = bundle
  const storyApproved = story?.approval_status === 'APPROVED'
  const charsApproved =
    characters?.length > 0 && characters.every((c) => c.approval_status === 'APPROVED')

  return (
    <div className="max-w-[1360px] mx-auto px-4 sm:px-8 pt-7 pb-16">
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

      <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold tracking-tight text-studio-text">
            {t('approval.title')}
          </h1>
          <p className="mt-1 text-sm text-studio-muted">
            {project.visual_style} · {project.target_duration_minutes}m (Max{' '}
            {project.max_duration_minutes}m) · {project.generation_mode}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {story && (
            <>
              <button
                type="button"
                onClick={handleGenerateAllImages}
                className="studio-btn-secondary text-xs px-4 py-2.5 border-studio-orange/40"
              >
                <ImagePlus className="w-3.5 h-3.5 text-studio-orange" />
                {t('approval.generateAllImages')}
              </button>
              <button
                type="button"
                onClick={handleSaveStory}
                disabled={saving}
                className="studio-btn-secondary text-xs px-4 py-2.5"
              >
                <Save className="w-3.5 h-3.5" />
                {saving ? 'Saving...' : 'Save Edits'}
              </button>
              <button
                type="button"
                onClick={handleRegenerateStory}
                disabled={regenerating}
                className="studio-btn-secondary text-xs px-4 py-2.5"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${regenerating ? 'animate-spin' : ''}`} />
                {t('approval.regenerateDraft')}
              </button>
              <div className="inline-flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={handleApproveAndContinue}
                  disabled={approving}
                  className="studio-btn-primary text-xs px-5 py-2.5"
                >
                  {approving ? 'Starting Character Designer...' : 'Approve Story & Design Characters'}
                  <ArrowRight className="w-4 h-4" />
                </button>
                <HelpTooltip
                  title="Approve Story & Generate Characters"
                  content="Locks in the approved plot and launches the AI Character Designer to create consistent cast profiles and visual references."
                />
              </div>
            </>
          )}
        </div>
      </div>

      <WorkflowStepper
        projectId={projectId}
        activeStage="story"
        projectStatus={project.project_status}
        storyApproved={storyApproved}
        charsApproved={charsApproved}
        hasScenes={scenes?.length > 0}
      />

      {/* Generating State */}
      {project.project_status === 'GENERATING_STORY' && (
        <div className="studio-card p-10 text-center">
          <Loader2 className="w-10 h-10 text-studio-orange animate-spin mx-auto mb-4" />
          <h2 className="text-lg font-bold text-studio-text">
            AI Story Director is crafting your plot...
          </h2>
          <p className="text-xs text-studio-muted mt-1.5 max-w-[460px] mx-auto">
            Using your dynamic configuration ({project.visual_style},{' '}
            {project.target_duration_minutes} min, Plot Twist:{' '}
            {project.plot_twist_enabled ? 'ON' : 'OFF'}). You can refresh or navigate away and
            resume anytime from My Collection.
          </p>
        </div>
      )}

      {/* Failed State */}
      {project.project_status === 'FAILED' && project.failed_stage === 'STORY_GENERATION' && (
        <div className="studio-card p-8 border-rose-500/40 text-center">
          <AlertCircle className="w-9 h-9 text-rose-400 mx-auto mb-3" />
          <h2 className="text-lg font-bold text-studio-text">Story Generation Failed</h2>
          <p className="text-xs text-rose-300 mt-1.5 max-w-[520px] mx-auto">
            {project.error_message || 'An error occurred while generating the story.'}
          </p>
          <button
            type="button"
            onClick={handleRetryFailed}
            className="studio-btn-primary text-xs px-5 py-2.5 mt-5"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Retry Story Generation
          </button>
        </div>
      )}

      {/* Story Blueprint + Act Storyboard */}
      {story && project.project_status !== 'GENERATING_STORY' && (
        <div className="space-y-6">
          <div className="studio-card p-6">
            <div className="flex flex-wrap items-start justify-between gap-3 pb-4 border-b border-studio-border">
              <div>
                <h2 className="text-xl font-bold text-studio-text">{story.title}</h2>
                <p className="text-sm text-studio-orange mt-1">{story.tagline}</p>
              </div>
              <span
                className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold border ${
                  storyApproved
                    ? 'bg-emerald-500/10 border-emerald-500/40 text-emerald-400'
                    : 'bg-amber-500/10 border-amber-500/40 text-amber-300'
                }`}
              >
                <CheckCircle2 className="w-3.5 h-3.5" />
                {storyApproved ? 'Story Approved' : 'Awaiting Approval'}
              </span>
            </div>

            <div className="mt-4">
              <label className="block text-xs font-semibold text-studio-muted mb-2">
                Synopsis (Editable)
              </label>
              <textarea
                rows={3}
                value={synopsis}
                onChange={(e) => setSynopsis(e.target.value)}
                className="studio-input text-xs leading-relaxed"
              />
            </div>

            <div className="mt-3 flex flex-wrap gap-3 text-xs text-studio-muted">
              {story.genre?.length > 0 && <span>Genre: {story.genre.join(', ')}</span>}
              {story.theme && <span>· Theme: {story.theme}</span>}
              <span className="inline-flex items-center gap-1 text-studio-orange">
                <Sparkles className="w-3 h-3" />
                Version {story.version}
              </span>
            </div>
          </div>

          <div className="space-y-5">
            {acts.map((act, idx) => (
              <ActStoryboardCard
                key={act.chapterId || idx}
                act={act}
                index={idx}
                visualStyleLabel={project.visual_style}
                onTextChange={handleActTextChange}
                onMoodChange={handleMoodChange}
                onGenerateImage={handleGenerateActImage}
                onOpenLightbox={setLightboxIndex}
                t={t}
              />
            ))}
          </div>
        </div>
      )}

      <ImageLightboxModal
        open={lightboxIndex !== null}
        acts={acts}
        activeIndex={lightboxIndex}
        visualStyleLabel={project.visual_style}
        onClose={() => setLightboxIndex(null)}
        onSelectIndex={setLightboxIndex}
        onRegenerate={handleGenerateActImage}
        t={t}
      />
    </div>
  )
}
