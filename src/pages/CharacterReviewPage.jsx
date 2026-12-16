import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import HelpTooltip from '../components/HelpTooltip'
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  FolderOpen,
  Loader2,
  RefreshCw,
  Save,
  Upload,
  User,
} from 'lucide-react'
import { useStudio } from '../context/StudioContext'
import WorkflowStepper from '../components/WorkflowStepper'
import MediaReferencePickerModal from '../components/MediaReferencePickerModal'
import {
  approveCharacters,
  getProjectBundle,
  resolveMediaUrl,
  retryGenerationJob,
  startCharacterGeneration,
  startScriptGeneration,
  updateCharacter,
} from '../services/storyApi'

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
  const [pickerCharId, setPickerCharId] = useState(null)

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
    if (!pickerCharId || !asset) return
    try {
      const res = await updateCharacter(projectId, pickerCharId, {
        reference_asset_id: asset.asset_id,
      })
      setCharacters((prev) =>
        prev.map((c) => (c.character_id === pickerCharId ? res.character : c))
      )
      openFeedback('Reference Linked', `Selected "${asset.asset_name}" from Media Library.`, 'CHARACTER DESIGNER')
    } catch (err) {
      openFeedback('Reference Failed', err.message || 'Unable to link reference.', 'ERROR')
    } finally {
      setPickerCharId(null)
    }
  }

  const handleUploadPortrait = (charId, file) => {
    if (!file) return
    const reader = new FileReader()
    reader.onload = async () => {
      if (typeof reader.result !== 'string') return
      try {
        const res = await updateCharacter(projectId, charId, {
          reference_image_data_url: reader.result,
        })
        setCharacters((prev) =>
          prev.map((c) => (c.character_id === charId ? res.character : c))
        )
      } catch (err) {
        openFeedback('Upload Failed', err.message, 'ERROR')
      }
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
            AI Character Designer is creating your cast...
          </h2>
          <p className="text-xs text-studio-muted mt-1.5">
            Building personality, backstory, appearance, costume, and voice profile from your approved story.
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
            return (
              <div key={char.character_id} className="studio-card p-6 space-y-4">
                <div className="flex items-start gap-4 pb-4 border-b border-studio-border">
                  <div className="w-24 h-24 rounded-2xl border border-studio-border bg-studio-input overflow-hidden flex items-center justify-center shrink-0 relative group">
                    {refUrl ? (
                      <img src={refUrl} alt={char.character_name} className="w-full h-full object-cover" />
                    ) : (
                      <User className="w-8 h-8 text-studio-subtle" />
                    )}
                    <label className="absolute inset-0 bg-black/60 opacity-0 group-hover:opacity-100 flex flex-col items-center justify-center text-[10px] text-white font-semibold cursor-pointer transition-opacity">
                      <Upload className="w-3.5 h-3.5 mb-1" />
                      Upload Ref
                      <input
                        type="file"
                        accept="image/png,image/jpeg,image/webp"
                        className="hidden"
                        onChange={(e) => handleUploadPortrait(char.character_id, e.target.files?.[0])}
                      />
                    </label>
                  </div>

                  <div className="flex-1 min-w-0 space-y-2">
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
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => setPickerCharId(char.character_id)}
                          className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md border border-studio-border hover:border-studio-orange text-studio-text hover:text-studio-orange transition-colors"
                        >
                          <FolderOpen className="w-3 h-3" />
                          Library Ref
                        </button>
                        {char.approval_status === 'APPROVED' && (
                          <span className="inline-flex items-center gap-1 text-emerald-400 font-semibold">
                            <CheckCircle2 className="w-3 h-3" /> Approved
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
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

                <div className="flex justify-end pt-1">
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
              </div>
            )
          })}
        </div>
      )}

      <MediaReferencePickerModal
        open={Boolean(pickerCharId)}
        projectId={projectId}
        title="Select Character Reference Image"
        category="references/characters"
        selectedAssetId={
          characters.find((c) => c.character_id === pickerCharId)?.reference_asset_id || null
        }
        onSelect={handleSelectLibraryAsset}
        onClose={() => setPickerCharId(null)}
      />
    </div>
  )
}
