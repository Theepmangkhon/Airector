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
  User,
  ZoomIn,
} from 'lucide-react'
import { useStudio } from '../context/StudioContext'
import ActStoryboardCard from '../components/ActStoryboardCard'
import ImageLightboxModal from '../components/ImageLightboxModal'
import CharacterImagePreviewModal from '../components/CharacterImagePreviewModal'
import WorkflowStepper from '../components/WorkflowStepper'
import {
  approveStory,
  getActImageJob,
  getGenerationJob,
  getProjectActImages,
  getProjectBundle,
  regenerateCharacter,
  regenerateCharacterImage,
  regenerateCharacterReferenceView,
  regenerateCharacterSpriteSheet,
  requestActImage,
  resolveMediaUrl,
  retryGenerationJob,
  startCharacterGeneration,
  startStoryGeneration,
  updateStory,
} from '../services/storyApi'

const REFERENCE_VIEW_DEFS = [
  { key: 'front', label: 'Front' },
  { key: 'three_quarter', label: '3/4 Front' },
  { key: 'side', label: 'Side' },
  { key: 'back', label: 'Back' },
  { key: 'three_quarter_back', label: '3/4 Back' },
  { key: 'face', label: 'Face' },
]

function withCacheBust(url, versionKey) {
  if (!url || !versionKey || url.includes('?')) return url
  return `${url}?v=${encodeURIComponent(versionKey)}`
}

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
  const [charJobBusy, setCharJobBusy] = useState({})
  const [charJobError, setCharJobError] = useState({})
  const [previewCharModal, setPreviewCharModal] = useState({
    open: false,
    imageUrl: null,
    characterName: '',
    imageType: '',
  })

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

  // Poll while story or character generation job is active
  const projectStatus = bundle?.project?.project_status
  useEffect(() => {
    if (projectStatus !== 'GENERATING_STORY' && projectStatus !== 'GENERATING_CHARACTERS') return
    const timer = setInterval(async () => {
      const latest = await loadBundle()
      const nextStatus = latest?.project?.project_status
      if (nextStatus !== 'GENERATING_STORY' && nextStatus !== 'GENERATING_CHARACTERS') {
        refreshProjects()
      }
    }, 1800)
    return () => clearInterval(timer)
  }, [projectStatus, loadBundle, refreshProjects])

  const pollCharRegenJob = useCallback(
    (charId, target, jobId) => {
      const busyKey = `${charId}:${target}`
      const tick = async () => {
        if (!mountedRef.current) return
        try {
          const res = await getGenerationJob(jobId)
          const job = res?.job
          if (!job) return
          const status = String(job.job_status || '').toUpperCase()
          if (status === 'QUEUED' || status === 'PROCESSING') {
            setCharJobBusy((prev) => ({
              ...prev,
              [busyKey]: job.event_message || 'Processing...',
            }))
            setTimeout(tick, 1400)
          } else if (status === 'COMPLETED') {
            setCharJobBusy((prev) => {
              const next = { ...prev }
              delete next[busyKey]
              return next
            })
            setCharJobError((prev) => {
              const next = { ...prev }
              delete next[charId]
              return next
            })
            await loadBundle()
          } else {
            setCharJobBusy((prev) => {
              const next = { ...prev }
              delete next[busyKey]
              return next
            })
            const targetErrKey = String(target).startsWith('view:')
              ? `${charId}:${target}`
              : charId
            setCharJobError((prev) => ({
              ...prev,
              [targetErrKey]: job.error_message || 'Regeneration failed.',
            }))
          }
        } catch (err) {
          setCharJobBusy((prev) => {
            const next = { ...prev }
            delete next[busyKey]
            return next
          })
          setCharJobError((prev) => ({
            ...prev,
            [charId]: err.message || 'Unable to check job status.',
          }))
        }
      }
      setTimeout(tick, 900)
    },
    [loadBundle]
  )

  const handleRegenerateSingleCharAsset = async (charId, target) => {
    const busyKey = `${charId}:${target}`
    if (charJobBusy[busyKey]) return
    setCharJobError((prev) => {
      const next = { ...prev }
      delete next[charId]
      return next
    })
    setCharJobBusy((prev) => ({
      ...prev,
      [busyKey]:
        target === 'sprite_sheet'
          ? 'Generating Sprite Sheets...'
          : target === 'both'
          ? 'Regenerating Character...'
          : 'Generating Character Images...',
    }))
    try {
      const fn =
        target === 'sprite_sheet'
          ? regenerateCharacterSpriteSheet
          : target === 'both'
          ? regenerateCharacter
          : regenerateCharacterImage
      const res = await fn(projectId, charId)
      if (res?.job?.job_id) {
        pollCharRegenJob(charId, target, res.job.job_id)
      }
    } catch (err) {
      setCharJobBusy((prev) => {
        const next = { ...prev }
        delete next[busyKey]
        return next
      })
      setCharJobError((prev) => ({
        ...prev,
        [charId]: err.message || 'Regeneration failed.',
      }))
    }
  }

  const handleRegenerateSingleView = async (charId, viewKey) => {
    const busyKey = `${charId}:view:${viewKey}`
    if (charJobBusy[busyKey]) return
    setCharJobError((prev) => {
      const next = { ...prev }
      delete next[busyKey]
      return next
    })
    setCharJobBusy((prev) => ({ ...prev, [busyKey]: `Generating ${viewKey}...` }))
    try {
      const res = await regenerateCharacterReferenceView(projectId, charId, viewKey)
      if (res?.job?.job_id) {
        pollCharRegenJob(charId, `view:${viewKey}`, res.job.job_id)
      }
    } catch (err) {
      setCharJobBusy((prev) => {
        const next = { ...prev }
        delete next[busyKey]
        return next
      })
      setCharJobError((prev) => ({
        ...prev,
        [busyKey]: err.message || 'View regeneration failed.',
      }))
    }
  }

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
        characters:
          bundle?.characters?.length > 0
            ? bundle.characters.map((c) => ({
                name: c.character_name,
                role: c.role || 'LEAD',
                description: `${c.appearance || ''}. ${c.costume || ''}`.trim(),
                reference_image_url: c.reference_image_url || null,
                sprite_sheet_image_url: c.sprite_sheet_image_url || null,
              }))
            : project.main_character_input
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

      {/* Real Backend Generation Status Banner (Story / Character Stages) */}
      {(project.project_status === 'GENERATING_STORY' ||
        project.project_status === 'GENERATING_CHARACTERS') && (
        <div className="studio-card p-10 text-center">
          <Loader2 className="w-10 h-10 text-studio-orange animate-spin mx-auto mb-4" />
          <h2 className="text-lg font-bold text-studio-text">
            {(() => {
              const latest = (bundle?.jobs || [])[0]
              if (latest?.event_message) return latest.event_message
              return project.project_status === 'GENERATING_CHARACTERS'
                ? 'Generating Characters...'
                : 'Generating Story...'
            })()}
          </h2>
          <p className="text-xs text-studio-muted mt-1.5 max-w-[520px] mx-auto">
            Visual Style: <span className="text-studio-orange font-semibold">{project.visual_style}</span> ·{' '}
            {project.target_duration_minutes} min · Plot Twist:{' '}
            {project.plot_twist_enabled ? 'ON' : 'OFF'}. Status reflects the active backend AI job.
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
              {acts.length > 0 && <span>· Structure: {acts.length} chapters</span>}
              {project.visual_style && <span>· Style: {project.visual_style}</span>}
              <span className="inline-flex items-center gap-1 text-studio-orange">
                <Sparkles className="w-3 h-3" />
                Version {story.version}
              </span>
            </div>
          </div>

          {/* Real AI-Generated Characters Section */}
          <div className="studio-card p-6 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-studio-border">
              <div>
                <h2 className="text-base font-bold text-studio-text">
                  Characters ({characters?.length || 0})
                </h2>
                <p className="text-xs text-studio-muted mt-0.5">
                  Canonical character master portraits and profiles stored in PostgreSQL &amp; MinIO for dynamic scene generation.
                </p>
              </div>
              {characters?.length > 0 && (
                <Link
                  to={`/projects/${projectId}/characters`}
                  className="studio-btn-secondary text-xs px-3.5 py-2"
                >
                  Open Full Character Editor
                  <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              )}
            </div>

            {!characters || characters.length === 0 ? (
              <div className="rounded-xl border border-dashed border-studio-borderStrong bg-studio-input/50 p-6 text-center space-y-2">
                <p className="text-xs text-studio-muted">
                  No characters generated yet. Click <span className="text-studio-text font-semibold">Approve Story &amp; Design Characters</span> above to generate character profiles and master portraits using the <span className="text-studio-orange font-semibold">{project.visual_style}</span> style.
                </p>
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {characters.map((char) => {
                  const refUrl = resolveMediaUrl(char.reference_image_url)
                  const spriteUrl = resolveMediaUrl(char.sprite_sheet_image_url)
                  const busyRef = Boolean(charJobBusy[`${char.character_id}:reference`])
                  const busySprite = Boolean(charJobBusy[`${char.character_id}:sprite_sheet`])
                  const busyBoth = Boolean(charJobBusy[`${char.character_id}:both`])
                  return (
                    <div
                      key={char.character_id}
                      className="rounded-2xl border border-studio-border bg-studio-input/60 p-4 space-y-3"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <h3 className="text-sm font-bold text-studio-text">{char.character_name}</h3>
                          <p className="text-[11px] text-studio-muted mt-0.5 line-clamp-2">
                            {char.personality}
                          </p>
                        </div>
                        <span className="px-2 py-0.5 rounded-md bg-studio-orange/15 border border-studio-orange/35 font-mono text-[10px] font-bold text-studio-orange shrink-0">
                          {char.role}
                        </span>
                      </div>

                      <div className="flex items-start gap-3.5">
                        <div className="w-28 shrink-0 space-y-1">
                          <span className="block text-[9px] font-semibold uppercase tracking-wider text-studio-muted">
                            Master Portrait
                          </span>
                          <div className="relative aspect-[3/4] rounded-xl border border-studio-border bg-studio-card overflow-hidden flex items-center justify-center group">
                            {refUrl ? (
                              <button
                                type="button"
                                onClick={() =>
                                  setPreviewCharModal({
                                    open: true,
                                    imageUrl: refUrl,
                                    characterName: char.character_name,
                                    imageType: 'Character Master Portrait',
                                  })
                                }
                                className="w-full h-full block cursor-zoom-in"
                              >
                                <img
                                  src={refUrl}
                                  alt={`${char.character_name} Master Portrait`}
                                  className="w-full h-full object-cover group-hover:scale-105 transition-transform"
                                />
                                <span className="absolute top-1.5 right-1.5 w-6 h-6 rounded-md bg-black/65 border border-white/15 flex items-center justify-center text-white opacity-0 group-hover:opacity-100 transition-opacity">
                                  <ZoomIn className="w-3.5 h-3.5" />
                                </span>
                              </button>
                            ) : (
                              <div className="flex flex-col items-center text-studio-subtle text-[10px] text-center p-2">
                                <User className="w-6 h-6 mb-1 opacity-70" />
                                No portrait
                              </div>
                            )}
                          </div>
                        </div>

                        <div className="flex-1 min-w-0 text-[11px] text-studio-muted space-y-1.5 pt-4">
                          {char.appearance && (
                            <p>
                              <span className="text-studio-text font-semibold">Appearance:</span>{' '}
                              {char.appearance}
                            </p>
                          )}
                          {char.costume && (
                            <p>
                              <span className="text-studio-text font-semibold">Costume:</span>{' '}
                              {char.costume}
                            </p>
                          )}
                        </div>
                      </div>

                      <div className="flex flex-wrap gap-1.5 pt-1">
                        <button
                          type="button"
                          disabled={busyRef}
                          onClick={() => handleRegenerateSingleCharAsset(char.character_id, 'reference')}
                          className="studio-btn-secondary text-[10px] px-2.5 py-1.5 border-studio-orange/40"
                        >
                          <RefreshCw className={`w-3 h-3 text-studio-orange ${busyRef ? 'animate-spin' : ''}`} />
                          {busyRef ? 'Generating Portrait...' : 'Regenerate Portrait'}
                        </button>
                      </div>

                      {charJobError[char.character_id] && (
                        <p className="text-[11px] text-rose-300 bg-rose-500/10 border border-rose-500/30 rounded-lg px-2.5 py-1.5">
                          {charJobError[char.character_id]}
                        </p>
                      )}
                    </div>
                  )
                })}
              </div>
            )}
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

      <CharacterImagePreviewModal
        open={previewCharModal.open}
        imageUrl={previewCharModal.imageUrl}
        characterName={previewCharModal.characterName}
        imageType={previewCharModal.imageType}
        onClose={() =>
          setPreviewCharModal({ open: false, imageUrl: null, characterName: '', imageType: '' })
        }
      />
    </div>
  )
}
