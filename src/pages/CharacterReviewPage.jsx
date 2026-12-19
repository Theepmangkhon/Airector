import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import HelpTooltip from '../components/HelpTooltip'
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  FolderOpen,
  ImagePlus,
  Loader2,
  RefreshCw,
  Save,
  Upload,
  User,
  ZoomIn,
} from 'lucide-react'
import { useStudio } from '../context/StudioContext'
import WorkflowStepper from '../components/WorkflowStepper'
import MediaReferencePickerModal from '../components/MediaReferencePickerModal'
import CharacterImagePreviewModal from '../components/CharacterImagePreviewModal'

const ALLOWED_IMAGE_TYPES = new Set(['image/png', 'image/jpeg', 'image/webp', 'image/gif'])
const MAX_IMAGE_SIZE_BYTES = 25 * 1024 * 1024
import {
  approveCharacters,
  getGenerationJob,
  getProjectBundle,
  regenerateCharacter,
  regenerateCharacterImage,
  regenerateCharacterReferenceView,
  regenerateCharacterSpriteSheet,
  resolveMediaUrl,
  retryGenerationJob,
  startCharacterGeneration,
  startScriptGeneration,
  updateCharacter,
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

export default function CharacterReviewPage() {
  const { projectId } = useParams()
  const navigate = useNavigate()
  const { refreshProjects, openFeedback, t } = useStudio()

  const [bundle, setBundle] = useState(null)
  const [characters, setCharacters] = useState([])
  const [loading, setLoading] = useState(true)
  const [savingId, setSavingId] = useState(null)
  const [approving, setApproving] = useState(false)
  const [regenerating, setRegenerating] = useState(false)
  const [charJobBusy, setCharJobBusy] = useState({})
  const [charJobError, setCharJobError] = useState({})
  const [pickerState, setPickerState] = useState({ charId: null, slot: 'reference' })
  const [uploadingKey, setUploadingKey] = useState(null)
  const [previewModal, setPreviewModal] = useState({
    open: false,
    imageUrl: null,
    characterName: '',
    imageType: '',
  })

  const loadBundle = useCallback(async () => {
    try {
      const data = await getProjectBundle(projectId)
      setBundle(data)
      setCharacters(data?.characters || [])
      return data
    } finally {
      setLoading(false)
    }
  }, [projectId])

  useEffect(() => {
    loadBundle()
  }, [loadBundle])

  const projectStatus = bundle?.project?.project_status
  useEffect(() => {
    if (projectStatus !== 'GENERATING_CHARACTERS') return
    const timer = setInterval(async () => {
      const latest = await loadBundle()
      if (latest?.project?.project_status !== 'GENERATING_CHARACTERS') {
        refreshProjects()
      }
    }, 1800)
    return () => clearInterval(timer)
  }, [projectStatus, loadBundle, refreshProjects])

  const handleFieldChange = (charId, field, value) => {
    setCharacters((prev) =>
      prev.map((c) => (c.character_id === charId ? { ...c, [field]: value } : c))
    )
  }

  const handleSaveCharacter = async (char) => {
    setSavingId(char.character_id)
    try {
      await updateCharacter(projectId, char.character_id, {
        character_name: char.character_name,
        role: char.role,
        personality: char.personality,
        background_story: char.background_story,
        appearance: char.appearance,
        costume: char.costume,
        voice_profile: char.voice_profile,
      })
      openFeedback('Character Saved', `"${char.character_name}" saved to database.`, 'CHARACTER DESIGNER')
    } catch (err) {
      openFeedback('Save Failed', err.message, 'ERROR')
    } finally {
      setSavingId(null)
    }
  }

  const handleSelectLibraryAsset = async (asset) => {
    const { charId, slot } = pickerState
    if (!charId || !asset) return
    try {
      const payload =
        slot === 'sprite_sheet'
          ? { sprite_sheet_asset_id: asset.asset_id }
          : { reference_asset_id: asset.asset_id }
      const res = await updateCharacter(projectId, charId, payload)
      setCharacters((prev) =>
        prev.map((c) => (c.character_id === charId ? res.character : c))
      )
      openFeedback(
        slot === 'sprite_sheet' ? 'Sprite Sheet Linked' : 'Reference Linked',
        `Selected "${asset.asset_name}" from Media Library.`,
        'CHARACTER DESIGNER'
      )
    } catch (err) {
      openFeedback('Reference Failed', err.message || 'Unable to link reference.', 'ERROR')
    } finally {
      setPickerState({ charId: null, slot: 'reference' })
    }
  }

  const handleUploadCharacterImage = (charId, slot, file) => {
    if (!file) return
    const key = `${charId}:${slot}`
    if (uploadingKey === key) return

    if (!ALLOWED_IMAGE_TYPES.has(file.type)) {
      openFeedback(
        'Invalid File Format',
        'Please upload a PNG, JPG, WEBP, or GIF image.',
        'ERROR'
      )
      return
    }
    if (file.size > MAX_IMAGE_SIZE_BYTES) {
      openFeedback(
        'File Too Large',
        'Image exceeds the maximum allowed size of 25 MB.',
        'ERROR'
      )
      return
    }

    setUploadingKey(key)
    const reader = new FileReader()
    reader.onload = async () => {
      if (typeof reader.result !== 'string') {
        setUploadingKey(null)
        return
      }
      try {
        const payload =
          slot === 'sprite_sheet'
            ? { sprite_sheet_image_data_url: reader.result }
            : { reference_image_data_url: reader.result }
        const res = await updateCharacter(projectId, charId, payload)
        setCharacters((prev) =>
          prev.map((c) => (c.character_id === charId ? res.character : c))
        )
        openFeedback(
          slot === 'sprite_sheet' ? 'Sprite Sheet Saved' : 'Reference Image Saved',
          'Image uploaded and linked to this character.',
          'CHARACTER DESIGNER'
        )
      } catch (err) {
        openFeedback('Upload Failed', err.message, 'ERROR')
      } finally {
        setUploadingKey(null)
      }
    }
    reader.onerror = () => {
      openFeedback('Upload Failed', 'Unable to read the selected image file.', 'ERROR')
      setUploadingKey(null)
    }
    reader.readAsDataURL(file)
  }

  const handleRegenerateCast = async () => {
    setRegenerating(true)
    try {
      await startCharacterGeneration(projectId)
      await loadBundle()
      refreshProjects()
    } catch (err) {
      openFeedback('Regenerate Failed', err.message, 'ERROR')
    } finally {
      setRegenerating(false)
    }
  }

  const pollCharRegenJob = useCallback(
    (charId, target, jobId) => {
      const busyKey = `${charId}:${target}`
      const tick = async () => {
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
              [targetErrKey]: job.error_message || 'Image regeneration failed.',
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

  const handleApproveAndGenerateScript = async () => {
    setApproving(true)
    try {
      for (const c of characters) {
        await updateCharacter(projectId, c.character_id, {
          character_name: c.character_name,
          personality: c.personality,
          background_story: c.background_story,
          appearance: c.appearance,
          costume: c.costume,
          voice_profile: c.voice_profile,
        })
      }
      await approveCharacters(projectId)
      await startScriptGeneration(projectId)
      await refreshProjects()
      navigate(`/projects/${projectId}/script`)
    } catch (err) {
      openFeedback('Approval Failed', err.message, 'ERROR')
    } finally {
      setApproving(false)
    }
  }

  const handleRetryFailed = async () => {
    const failedJob = (bundle?.jobs || []).find(
      (j) => j.job_type === 'CHARACTER_DESIGN' && j.job_status === 'FAILED'
    )
    if (failedJob) {
      await retryGenerationJob(failedJob.job_id)
    } else {
      await startCharacterGeneration(projectId)
    }
    await loadBundle()
    refreshProjects()
  }

  if (loading) {
    return (
      <div className="max-w-[1320px] mx-auto px-4 sm:px-8 py-16 flex items-center justify-center gap-3 text-studio-muted">
        <Loader2 className="w-5 h-5 animate-spin text-studio-orange" />
        Loading AI Character Designer...
      </div>
    )
  }

  const project = bundle?.project
  if (!project) return null

  const storyApproved = bundle?.story?.approval_status === 'APPROVED'
  const charsApproved =
    characters.length > 0 && characters.every((c) => c.approval_status === 'APPROVED')

  return (
    <div className="max-w-[1320px] mx-auto px-4 sm:px-8 pt-7 pb-16">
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
            {t('approval.characterDesigner')}
          </h1>
          <p className="mt-1 text-sm text-studio-muted">
            Review, edit, or attach reference portraits before AI Scriptwriter begins (FR-18 – FR-23).
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={handleRegenerateCast}
            disabled={regenerating || project.project_status === 'GENERATING_CHARACTERS'}
            className="studio-btn-secondary text-xs px-4 py-2.5"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${regenerating ? 'animate-spin' : ''}`} />
            Regenerate Cast
          </button>

          <div className="inline-flex items-center gap-1.5">
            <button
              type="button"
              onClick={handleApproveAndGenerateScript}
              disabled={approving || characters.length === 0 || project.project_status === 'GENERATING_CHARACTERS'}
              className="studio-btn-primary text-xs px-5 py-2.5"
            >
              {approving ? 'Starting Scriptwriter...' : 'Approve Characters & Generate Script'}
              <ArrowRight className="w-4 h-4" />
            </button>
            <HelpTooltip
              title="Approve Characters & Script"
              content="Saves your approved character designs as references and triggers the AI Scriptwriter to generate timed scenes and dialogue."
            />
          </div>
        </div>
      </div>

      <WorkflowStepper
        projectId={projectId}
        activeStage="characters"
        projectStatus={project.project_status}
        storyApproved={storyApproved}
        charsApproved={charsApproved}
        hasScenes={bundle?.scenes?.length > 0}
      />

      {project.project_status === 'GENERATING_CHARACTERS' && (
        <div className="studio-card p-10 text-center">
          <Loader2 className="w-10 h-10 text-studio-orange animate-spin mx-auto mb-4" />
          <h2 className="text-lg font-bold text-studio-text">
            {(() => {
              const latest = (bundle?.jobs || []).find((j) => j.job_type === 'CHARACTER_DESIGN')
              return latest?.event_message || 'Generating Characters...'
            })()}
          </h2>
          <p className="text-xs text-studio-muted mt-1.5">
            Style Lock: <span className="text-studio-orange font-semibold">{project.visual_style}</span> · Real asynchronous job running on backend.
          </p>
        </div>
      )}

      {project.project_status === 'FAILED' && project.failed_stage === 'CHARACTER_DESIGN' && (
        <div className="studio-card p-8 border-rose-500/40 text-center">
          <AlertCircle className="w-9 h-9 text-rose-400 mx-auto mb-3" />
          <h2 className="text-lg font-bold text-studio-text">Character Design Failed</h2>
          <p className="text-xs text-rose-300 mt-1.5">{project.error_message}</p>
          <button type="button" onClick={handleRetryFailed} className="studio-btn-primary text-xs px-5 py-2.5 mt-5">
            <RefreshCw className="w-3.5 h-3.5" />
            Retry Character Design
          </button>
        </div>
      )}

      {project.project_status !== 'GENERATING_CHARACTERS' && characters.length > 0 && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          {characters.map((char) => {
            const refUrl = resolveMediaUrl(char.reference_image_url)
            const spriteUrl = resolveMediaUrl(char.sprite_sheet_image_url)
            const refBusy = uploadingKey === `${char.character_id}:reference`
            const spriteBusy = uploadingKey === `${char.character_id}:sprite_sheet`
            return (
              <div key={char.character_id} className="studio-card p-6 space-y-4">
                <div className="flex items-start justify-between gap-3 pb-3 border-b border-studio-border">
                  <div className="flex-1 min-w-0 space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <input
                        type="text"
                        value={char.character_name}
                        onChange={(e) =>
                          handleFieldChange(char.character_id, 'character_name', e.target.value)
                        }
                        className="studio-input py-1.5 text-sm font-bold"
                      />
                      <span className="px-2.5 py-1 rounded-lg bg-studio-orange/15 border border-studio-orange/35 font-mono text-[10px] font-bold text-studio-orange shrink-0">
                        {char.role}
                      </span>
                    </div>
                    <div className="flex items-center justify-between text-[11px] text-studio-muted">
                      <span>Voice: {char.voice_profile || 'Expressive'}</span>
                      {char.approval_status === 'APPROVED' && (
                        <span className="inline-flex items-center gap-1 text-emerald-400 font-semibold">
                          <CheckCircle2 className="w-3 h-3" /> Approved
                        </span>
                      )}
                    </div>
                  </div>
                </div>

                {/* Character Master Portrait (Canonical Reference) */}
                <div className="flex flex-col sm:flex-row gap-4 items-start">
                  <div className="w-40 shrink-0 space-y-2">
                    <span className="block text-[10px] font-semibold uppercase tracking-wider text-studio-muted">
                      Character Master Portrait
                    </span>
                    <div className="relative aspect-[3/4] rounded-2xl border border-studio-border bg-studio-input overflow-hidden flex items-center justify-center group">
                      {refUrl ? (
                        <button
                          type="button"
                          onClick={() =>
                            setPreviewModal({
                              open: true,
                              imageUrl: refUrl,
                              characterName: char.character_name,
                              imageType: 'Character Master Portrait',
                            })
                          }
                          aria-label={`Preview ${char.character_name} Character Master Portrait`}
                          className="w-full h-full block cursor-zoom-in focus:outline-none focus:ring-2 focus:ring-studio-orange"
                        >
                          <img
                            src={refUrl}
                            alt={`${char.character_name} Master Portrait`}
                            className="w-full h-full object-cover transition-transform duration-200 group-hover:scale-105"
                          />
                          <span className="absolute top-2 right-2 w-7 h-7 rounded-lg bg-black/65 border border-white/15 flex items-center justify-center text-white opacity-0 group-hover:opacity-100 transition-opacity">
                            <ZoomIn className="w-4 h-4" />
                          </span>
                        </button>
                      ) : (
                        <div className="flex flex-col items-center justify-center text-studio-subtle p-3 text-center">
                          <User className="w-8 h-8 mb-1 opacity-70" />
                          <span className="text-[11px]">Upload portrait</span>
                        </div>
                      )}
                    </div>
                    <div className="flex items-center gap-1.5">
                      <label
                        className={`flex-1 inline-flex items-center justify-center gap-1 px-2 py-1.5 rounded-lg border border-studio-border bg-studio-input hover:border-studio-orange text-[11px] font-medium text-studio-text cursor-pointer transition-colors ${
                          refBusy ? 'opacity-50 pointer-events-none' : ''
                        }`}
                      >
                        <Upload className="w-3 h-3" />
                        {refBusy ? 'Uploading...' : refUrl ? 'Replace' : 'Upload'}
                        <input
                          type="file"
                          accept="image/png,image/jpeg,image/webp,image/gif"
                          className="hidden"
                          disabled={refBusy}
                          onChange={(e) => {
                            handleUploadCharacterImage(char.character_id, 'reference', e.target.files?.[0])
                            e.target.value = ''
                          }}
                        />
                      </label>
                      <button
                        type="button"
                        onClick={() => setPickerState({ charId: char.character_id, slot: 'reference' })}
                        title="Select from Media Library"
                        className="px-2 py-1.5 rounded-lg border border-studio-border bg-studio-input hover:border-studio-orange text-studio-text hover:text-studio-orange transition-colors"
                      >
                        <FolderOpen className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>

                  {/* Optional legacy reference image / sprite sheet (collapsed, never required) */}
                  <details className="flex-1 w-full rounded-xl border border-studio-border bg-studio-input/40 p-3">
                    <summary className="cursor-pointer text-[11px] font-semibold text-studio-muted hover:text-studio-text select-none">
                      Optional Extra Reference / Legacy Sprite Sheet
                    </summary>
                    <div className="mt-3 space-y-2">
                      <p className="text-[11px] text-studio-subtle leading-relaxed">
                        Not required for scene generation. Airector uses the Master Portrait above as the canonical identity reference for dynamic scenes.
                      </p>
                      {spriteUrl && (
                        <button
                          type="button"
                          onClick={() =>
                            setPreviewModal({
                              open: true,
                              imageUrl: spriteUrl,
                              characterName: char.character_name,
                              imageType: 'Optional Sprite Sheet',
                            })
                          }
                          className="block w-full max-w-[260px] rounded-lg overflow-hidden border border-studio-border bg-studio-card cursor-zoom-in"
                        >
                          <img
                            src={spriteUrl}
                            alt={`${char.character_name} Optional Sprite Sheet`}
                            className="w-full h-auto object-contain"
                          />
                        </button>
                      )}
                      <div className="flex items-center gap-1.5 max-w-[260px]">
                        <label
                          className={`flex-1 inline-flex items-center justify-center gap-1 px-2 py-1.5 rounded-lg border border-studio-border bg-studio-card hover:border-studio-orange text-[11px] font-medium text-studio-text cursor-pointer transition-colors ${
                            spriteBusy ? 'opacity-50 pointer-events-none' : ''
                          }`}
                        >
                          <Upload className="w-3 h-3" />
                          {spriteBusy ? 'Uploading...' : spriteUrl ? 'Replace' : 'Upload Optional'}
                          <input
                            type="file"
                            accept="image/png,image/jpeg,image/webp,image/gif"
                            className="hidden"
                            disabled={spriteBusy}
                            onChange={(e) => {
                              handleUploadCharacterImage(char.character_id, 'sprite_sheet', e.target.files?.[0])
                              e.target.value = ''
                            }}
                          />
                        </label>
                        <button
                          type="button"
                          onClick={() => setPickerState({ charId: char.character_id, slot: 'sprite_sheet' })}
                          title="Select from Media Library"
                          className="px-2 py-1.5 rounded-lg border border-studio-border bg-studio-card hover:border-studio-orange text-studio-text hover:text-studio-orange transition-colors"
                        >
                          <FolderOpen className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  </details>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                  <div>
                    <label className="block text-[11px] font-semibold text-studio-muted mb-1">
                      Personality
                    </label>
                    <textarea
                      rows={2}
                      value={char.personality || ''}
                      onChange={(e) =>
                        handleFieldChange(char.character_id, 'personality', e.target.value)
                      }
                      className="studio-input text-xs resize-none"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-studio-muted mb-1">
                      Costume &amp; Wardrobe
                    </label>
                    <textarea
                      rows={2}
                      value={char.costume || ''}
                      onChange={(e) =>
                        handleFieldChange(char.character_id, 'costume', e.target.value)
                      }
                      className="studio-input text-xs resize-none"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-studio-muted mb-1">
                      Appearance (Facial / Hair / Proportions)
                    </label>
                    <textarea
                      rows={2}
                      value={char.appearance || ''}
                      onChange={(e) =>
                        handleFieldChange(char.character_id, 'appearance', e.target.value)
                      }
                      className="studio-input text-xs resize-none"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-studio-muted mb-1">
                      Background Story
                    </label>
                    <textarea
                      rows={2}
                      value={char.background_story || ''}
                      onChange={(e) =>
                        handleFieldChange(char.character_id, 'background_story', e.target.value)
                      }
                      className="studio-input text-xs resize-none"
                    />
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                  <button
                    type="button"
                    disabled={Boolean(charJobBusy[`${char.character_id}:reference`])}
                    onClick={() => handleRegenerateSingleCharAsset(char.character_id, 'reference')}
                    className="studio-btn-secondary text-[11px] px-3 py-1.5 border-studio-orange/40"
                  >
                    <RefreshCw
                      className={`w-3 h-3 text-studio-orange ${
                        charJobBusy[`${char.character_id}:reference`] ? 'animate-spin' : ''
                      }`}
                    />
                    {charJobBusy[`${char.character_id}:reference`]
                      ? 'Generating Portrait...'
                      : 'Regenerate Portrait'}
                  </button>

                  <button
                    type="button"
                    onClick={() => handleSaveCharacter(char)}
                    disabled={savingId === char.character_id}
                    className="studio-btn-secondary text-xs px-3.5 py-1.5"
                  >
                    <Save className="w-3.5 h-3.5" />
                    {savingId === char.character_id ? 'Saving...' : 'Save Character'}
                  </button>
                </div>

                {charJobError[char.character_id] && (
                  <p className="text-[11px] text-rose-300 bg-rose-500/10 border border-rose-500/30 rounded-lg px-3 py-2">
                    {charJobError[char.character_id]}
                  </p>
                )}
              </div>
            )
          })}
        </div>
      )}

      <MediaReferencePickerModal
        open={Boolean(pickerState.charId)}
        projectId={projectId}
        title={
          pickerState.slot === 'sprite_sheet'
            ? 'Select Character Sprite Sheet'
            : 'Select Character Reference Image'
        }
        category="references/characters"
        selectedAssetId={
          pickerState.slot === 'sprite_sheet'
            ? characters.find((c) => c.character_id === pickerState.charId)?.sprite_sheet_asset_id || null
            : characters.find((c) => c.character_id === pickerState.charId)?.reference_asset_id || null
        }
        onSelect={handleSelectLibraryAsset}
        onClose={() => setPickerState({ charId: null, slot: 'reference' })}
      />

      <CharacterImagePreviewModal
        open={previewModal.open}
        imageUrl={previewModal.imageUrl}
        characterName={previewModal.characterName}
        imageType={previewModal.imageType}
        onClose={() =>
          setPreviewModal({ open: false, imageUrl: null, characterName: '', imageType: '' })
        }
      />
    </div>
  )
}
