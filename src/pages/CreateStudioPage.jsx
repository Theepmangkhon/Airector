import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import {
  ArrowRight,
  ChevronDown,
  Eye,
  FolderOpen,
  Plus,
  Save,
  Shuffle,
  Sparkles,
  Trash2,
  Upload,
  X,
  Zap,
  ZoomIn,
} from 'lucide-react'
import { FLASH_SURPRISE_SEEDS } from '../data/airectorData'
import { useStudio } from '../context/StudioContext'
import HelpTooltip from '../components/HelpTooltip'
import MediaReferencePickerModal from '../components/MediaReferencePickerModal'
import CharacterImagePreviewModal from '../components/CharacterImagePreviewModal'
import {
  addProjectCharacterReference,
  createProject,
  deleteProjectCharacterReference,
  getProjectBundle,
  previewDynamicPrompt,
  resolveMediaUrl,
  startStoryGeneration,
  updateProject,
  updateProjectCharacterReference,
} from '../services/storyApi'
import { getProjectRoute, getStatusMeta } from '../utils/projectRouting'

const MODEL_CATEGORIES = ['3D Cartoon', 'Niji Style', 'Cinematic Style', '2D Cartoon', 'Other']
const FLASH_STYLES = ['3D Cartoon', 'Niji Style', 'Cinematic Style', '2D Cartoon']
const FLASH_GENRES = ['Sci-Fi Adventure', 'Mystery Noir', 'Heartwarming', 'Action']
const LENGTH_OPTIONS = ['10 Minute', '30 Minute', '60 Minute']
const ASPECT_RATIOS = ['16:9', '9:16', '1:1']
const CAMERA_MOTIONS = ['Auto', 'Pan', 'Zoom in']
const MOTION_STRENGTHS = ['Subtle', 'Balanced', 'Dynamic']
const MIN_CHAR_IMAGES = 1
const MAX_CHAR_IMAGES = 5
const ALLOWED_IMAGE_TYPES = new Set(['image/png', 'image/jpeg', 'image/webp', 'image/gif'])
const MAX_IMAGE_SIZE_BYTES = 25 * 1024 * 1024

function parseMinutes(lenStr) {
  if (String(lenStr).includes('60')) return 60
  if (String(lenStr).includes('30')) return 30
  return 10
}

export default function CreateStudioPage() {
  const { mode } = useParams()
  const [searchParams] = useSearchParams()
  const editProjectId = searchParams.get('projectId')
  const navigate = useNavigate()
  const addFileInputRef = useRef(null)
  const replaceFileInputRefs = useRef({})
  const uploadLockRef = useRef(false)

  const {
    user,
    projects,
    refreshProjects,
    draftProject,
    createOrUpdateDraftProject,
    t,
  } = useStudio()

  const activeTab =
    mode === 'image-to-video'
      ? 'Image to Video'
      : mode === 'flash'
      ? 'Flash Generate'
      : 'Text to Video'

  const [projectTitle, setProjectTitle] = useState('')
  const [showRefPicker, setShowRefPicker] = useState(false)
  const [aspectRatio, setAspectRatio] = useState(draftProject.aspectRatio || '16:9')
  const [motionPrompt, setMotionPrompt] = useState(
    'A gentle breeze moves her hair as the camera slowly pushes in across the lantern-lit bridge. Soft cinematic light. Keep the character and composition consistent.'
  )
  const [imageNegative, setImageNegative] = useState(
    'Distortion, flickering, sudden camera movements'
  )
  const [sortBy, setSortBy] = useState('Latest')
  const [surpriseIdx, setSurpriseIdx] = useState(0)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [savingDraft, setSavingDraft] = useState(false)
  const [generationError, setGenerationError] = useState('')
  const [charImageError, setCharImageError] = useState('')
  const [charUploadBusy, setCharUploadBusy] = useState(false)
  const [previewCharModal, setPreviewCharModal] = useState({
    open: false,
    imageUrl: null,
    characterName: '',
    imageType: 'Character Reference Image',
  })
  const [promptPreview, setPromptPreview] = useState(null)
  const [previewLoading, setPreviewLoading] = useState(false)

  const characterImages = Array.isArray(draftProject.characterImages)
    ? draftProject.characterImages
    : []
  const charLimitReached = characterImages.length >= MAX_CHAR_IMAGES

  // Hydrate draft if resuming ?projectId=...
  useEffect(() => {
    if (!editProjectId || !user.isAuthenticated) return
    let cancelled = false
    getProjectBundle(editProjectId)
      .then(({ project }) => {
        if (cancelled || !project) return
        setProjectTitle(project.project_name || '')
        setAspectRatio(project.aspect_ratio || '16:9')
        const hydratedCharImages = Array.isArray(project.character_references) && project.character_references.length > 0
          ? project.character_references.map((ref, idx) => ({
              id: ref.id || `ref-${idx}`,
              characterName: ref.character_name || `Character ${idx + 1}`,
              imageUrl: ref.image_url || '',
              assetId: ref.asset_id || null,
              isPersisted: true,
            }))
          : project.thumbnail_url
          ? [
              {
                id: 'legacy-source-1',
                characterName: project.main_character_input || 'Character 1',
                imageUrl: project.thumbnail_url,
                assetId: project.source_image_asset_id || null,
                isPersisted: Boolean(project.source_image_asset_id),
              },
            ]
          : []
        createOrUpdateDraftProject({
          mode: project.generation_mode || 'Text to Video',
          style: project.visual_style || 'Cinematic Style',
          length: `${project.target_duration_minutes || 10} Minute`,
          mainCharacter: project.main_character_input || '',
          keywords: (project.keywords || []).join(', '),
          subtitle: Boolean(project.subtitle_enabled),
          music: Boolean(project.music_enabled),
          plotTwist: Boolean(project.plot_twist_enabled),
          story: project.user_prompt || '',
          negativePrompt: project.negative_prompt || '',
          cameraMotion: project.camera_motion || 'Auto',
          motionStrength: project.motion_strength || 'Balanced',
          flashGenre: project.flash_genre || 'Sci-Fi Adventure',
          flashSeed: project.user_prompt || '',
          sourceImage: hydratedCharImages[0]?.imageUrl || project.thumbnail_url || draftProject.sourceImage,
          characterImages: hydratedCharImages,
        })
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [editProjectId, user.isAuthenticated])

  const switchTab = (tab) => {
    createOrUpdateDraftProject({ mode: tab })
    const q = editProjectId ? `?projectId=${encodeURIComponent(editProjectId)}` : ''
    if (tab === 'Text to Video') navigate(`/create/text-to-video${q}`)
    else if (tab === 'Image to Video') navigate(`/create/image-to-video${q}`)
    else navigate(`/create/flash${q}`)
  }

  const validateImageFile = (file) => {
    if (!file) return 'No file selected.'
    if (!ALLOWED_IMAGE_TYPES.has(file.type)) {
      return `Unsupported format "${file.type || 'unknown'}". Please upload PNG, JPG, WEBP, or GIF.`
    }
    if (file.size > MAX_IMAGE_SIZE_BYTES) {
      return 'Image exceeds the maximum allowed size of 25 MB.'
    }
    return null
  }

  const readFileAsDataUrl = (file) =>
    new Promise((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => {
        if (typeof reader.result === 'string') resolve(reader.result)
        else reject(new Error('Unable to read image file.'))
      }
      reader.onerror = () => reject(new Error('Unable to read image file.'))
      reader.readAsDataURL(file)
    })

  const setCharacterImages = (nextList) => {
    createOrUpdateDraftProject({
      characterImages: nextList,
      sourceImage: nextList[0]?.imageUrl || '',
    })
  }

  const handleAddCharacterImage = async (e) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    setCharImageError('')

    if (uploadLockRef.current || charUploadBusy) return
    if (characterImages.length >= MAX_CHAR_IMAGES) {
      setCharImageError(`Maximum limit of ${MAX_CHAR_IMAGES} character reference images reached.`)
      return
    }
    const validationErr = validateImageFile(file)
    if (validationErr) {
      setCharImageError(validationErr)
      return
    }

    uploadLockRef.current = true
    setCharUploadBusy(true)
    try {
      const dataUrl = await readFileAsDataUrl(file)
      const defaultName = `Character ${characterImages.length + 1}`

      if (editProjectId && user.isAuthenticated) {
        const res = await addProjectCharacterReference(editProjectId, {
          character_name: defaultName,
          image_data_url: dataUrl,
        })
        const updated = (res.character_references || []).map((ref, idx) => ({
          id: ref.id || `ref-${idx}`,
          characterName: ref.character_name || `Character ${idx + 1}`,
          imageUrl: ref.image_url || '',
          assetId: ref.asset_id || null,
          isPersisted: true,
        }))
        setCharacterImages(updated)
      } else {
        const nextItem = {
          id: `local-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
          characterName: defaultName,
          imageUrl: dataUrl,
          assetId: null,
          isPersisted: false,
        }
        setCharacterImages([...characterImages, nextItem])
      }
    } catch (err) {
      setCharImageError(err.message || 'Failed to upload character image.')
    } finally {
      uploadLockRef.current = false
      setCharUploadBusy(false)
    }
  }

  const handleReplaceCharacterImage = async (refItem, file) => {
    if (!file || !refItem) return
    setCharImageError('')

    if (uploadLockRef.current || charUploadBusy) return
    const validationErr = validateImageFile(file)
    if (validationErr) {
      setCharImageError(validationErr)
      return
    }

    uploadLockRef.current = true
    setCharUploadBusy(true)
    try {
      const dataUrl = await readFileAsDataUrl(file)
      if (editProjectId && user.isAuthenticated && refItem.isPersisted) {
        const res = await updateProjectCharacterReference(editProjectId, refItem.id, {
          character_name: refItem.characterName,
          image_data_url: dataUrl,
        })
        const updated = (res.character_references || []).map((ref, idx) => ({
          id: ref.id || `ref-${idx}`,
          characterName: ref.character_name || `Character ${idx + 1}`,
          imageUrl: ref.image_url || '',
          assetId: ref.asset_id || null,
          isPersisted: true,
        }))
        setCharacterImages(updated)
      } else {
        setCharacterImages(
          characterImages.map((item) =>
            item.id === refItem.id
              ? { ...item, imageUrl: dataUrl, assetId: null, isSample: false }
              : item
          )
        )
      }
    } catch (err) {
      setCharImageError(err.message || 'Failed to replace character image.')
    } finally {
      uploadLockRef.current = false
      setCharUploadBusy(false)
    }
  }

  const handleRemoveCharacterImage = async (refItem) => {
    if (!refItem) return
    setCharImageError('')
    if (uploadLockRef.current || charUploadBusy) return

    if (editProjectId && user.isAuthenticated && refItem.isPersisted) {
      uploadLockRef.current = true
      setCharUploadBusy(true)
      try {
        const res = await deleteProjectCharacterReference(editProjectId, refItem.id)
        const updated = (res.character_references || []).map((ref, idx) => ({
          id: ref.id || `ref-${idx}`,
          characterName: ref.character_name || `Character ${idx + 1}`,
          imageUrl: ref.image_url || '',
          assetId: ref.asset_id || null,
          isPersisted: true,
        }))
        setCharacterImages(updated)
      } catch (err) {
        setCharImageError(err.message || 'Failed to remove character image.')
      } finally {
        uploadLockRef.current = false
        setCharUploadBusy(false)
      }
    } else {
      setCharacterImages(characterImages.filter((item) => item.id !== refItem.id))
    }
  }

  const handleCharacterNameChange = (refId, name) => {
    setCharacterImages(
      characterImages.map((item) =>
        item.id === refId ? { ...item, characterName: name } : item
      )
    )
  }

  const handleCharacterNameBlur = async (refItem) => {
    if (!editProjectId || !user.isAuthenticated || !refItem?.isPersisted) return
    const trimmed = (refItem.characterName || '').trim()
    if (!trimmed) return
    try {
      await updateProjectCharacterReference(editProjectId, refItem.id, {
        character_name: trimmed,
      })
    } catch (err) {
      setCharImageError(err.message || 'Unable to save character name.')
    }
  }

  const handleSurprise = () => {
    const nextIdx = (surpriseIdx + 1) % FLASH_SURPRISE_SEEDS.length
    setSurpriseIdx(nextIdx)
    createOrUpdateDraftProject({ flashSeed: FLASH_SURPRISE_SEEDS[nextIdx] })
  }

  const buildConfigPayload = () => {
    const keywords = [
      ...draftProject.keywords
        .split(',')
        .map((item) => item.trim())
        .filter(Boolean),
      ...(activeTab === 'Flash Generate' && draftProject.flashGenre
        ? [draftProject.flashGenre]
        : []),
    ].filter(Boolean)

    const userPrompt =
      activeTab === 'Flash Generate'
        ? draftProject.flashSeed
        : activeTab === 'Image to Video'
        ? motionPrompt
        : draftProject.story

    const derivedName =
      projectTitle.trim() ||
      (userPrompt || '').trim().split(/[.\n]/)[0].slice(0, 44).trim() ||
      'Untitled Short Film'

    return {
      project_name: derivedName,
      generation_mode: activeTab,
      visual_style: draftProject.style || 'Cinematic Style',
      target_duration_minutes: parseMinutes(draftProject.length),
      main_character: draftProject.mainCharacter || '',
      keywords: keywords.length > 0 ? keywords : ['Drama'],
      user_prompt: userPrompt || 'Create an interesting short film story.',
      negative_prompt:
        activeTab === 'Image to Video' ? imageNegative : draftProject.negativePrompt || '',
      subtitle_enabled: Boolean(draftProject.subtitle),
      music_enabled: Boolean(draftProject.music),
      plot_twist_enabled: Boolean(draftProject.plotTwist),
      camera_motion: draftProject.cameraMotion || 'Auto',
      motion_strength: draftProject.motionStrength || 'Balanced',
      flash_genre: draftProject.flashGenre || '',
      aspect_ratio: aspectRatio,
      source_image_data_url:
        activeTab === 'Image to Video' &&
        typeof characterImages[0]?.imageUrl === 'string' &&
        characterImages[0].imageUrl.startsWith('data:image/')
          ? characterImages[0].imageUrl
          : null,
      character_images:
        activeTab === 'Image to Video'
          ? characterImages.map((item, idx) => ({
              id: item.id,
              character_name: (item.characterName || '').trim() || `Character ${idx + 1}`,
              image_data_url:
                typeof item.imageUrl === 'string' && item.imageUrl.startsWith('data:image/')
                  ? item.imageUrl
                  : null,
              asset_id: item.assetId || null,
              image_url:
                typeof item.imageUrl === 'string' && !item.imageUrl.startsWith('data:image/')
                  ? item.imageUrl
                  : null,
            }))
          : [],
    }
  }

  const handlePreviewPrompt = async () => {
    setPreviewLoading(true)
    setGenerationError('')
    try {
      const res = await previewDynamicPrompt(buildConfigPayload())
      setPromptPreview(res)
    } catch (err) {
      setGenerationError(err.message || 'Unable to generate prompt preview.')
    } finally {
      setPreviewLoading(false)
    }
  }

  const persistProjectRecord = async () => {
    const payload = buildConfigPayload()
    if (editProjectId) {
      const res = await updateProject(editProjectId, {
        project_name: payload.project_name,
        generation_mode: payload.generation_mode,
        visual_style: payload.visual_style,
        target_duration_minutes: payload.target_duration_minutes,
        main_character_input: payload.main_character,
        keywords: payload.keywords,
        user_prompt: payload.user_prompt,
        negative_prompt: payload.negative_prompt,
        subtitle_enabled: payload.subtitle_enabled,
        music_enabled: payload.music_enabled,
        plot_twist_enabled: payload.plot_twist_enabled,
        camera_motion: payload.camera_motion,
        motion_strength: payload.motion_strength,
        flash_genre: payload.flash_genre,
        aspect_ratio: payload.aspect_ratio,
      })
      return res.project
    }
    const res = await createProject(payload)
    return res.project
  }

  const handleSaveDraft = async () => {
    if (!user.isAuthenticated) {
      navigate('/login')
      return
    }
    setSavingDraft(true)
    setGenerationError('')
    try {
      const project = await persistProjectRecord()
      await refreshProjects()
      navigate(`/create/${mode || 'text-to-video'}?projectId=${encodeURIComponent(project.project_id)}`)
    } catch (err) {
      setGenerationError(err.message || 'Unable to save draft.')
    } finally {
      setSavingDraft(false)
    }
  }

  const handleGenerate = async () => {
    if (!user.isAuthenticated) {
      setGenerationError('Please sign in first to create and save a project.')
      navigate('/login')
      return
    }
    if (activeTab === 'Image to Video') {
      if (characterImages.length < MIN_CHAR_IMAGES) {
        setCharImageError('Please upload at least 1 character reference image before generating.')
        setGenerationError('Please upload at least 1 character reference image.')
        return
      }
      if (characterImages.length > MAX_CHAR_IMAGES) {
        setCharImageError(`Maximum limit of ${MAX_CHAR_IMAGES} character reference images reached.`)
        setGenerationError(`Maximum ${MAX_CHAR_IMAGES} character images allowed.`)
        return
      }
    }
    setIsSubmitting(true)
    setGenerationError('')
    try {
      createOrUpdateDraftProject({ mode: activeTab, aspectRatio })
      const project = await persistProjectRecord()
      await startStoryGeneration(project.project_id)
      await refreshProjects()
      navigate(`/projects/${project.project_id}/story`)
    } catch (error) {
      setGenerationError(error.message || 'Unable to start story generation.')
    } finally {
      setIsSubmitting(false)
    }
  }

  const headerMeta = {
    'Text to Video': {
      title: t('create.headers.textTitle'),
      subtitle: t('create.headers.textSub'),
    },
    'Image to Video': {
      title: t('create.headers.imageTitle'),
      subtitle: t('create.headers.imageSub'),
    },
    'Flash Generate': {
      title: t('create.headers.flashTitle'),
      subtitle: t('create.headers.flashSub'),
    },
  }[activeTab]

  const tabItems = [
    { key: 'Text to Video', label: t('create.tabs.textToVideo') },
    { key: 'Image to Video', label: t('create.tabs.imageToVideo') },
    { key: 'Flash Generate', label: t('create.tabs.flashGenerate') },
  ]

  const sortedRecent = [...projects].sort((a, b) =>
    sortBy === 'Latest'
      ? new Date(b.updated_at) - new Date(a.updated_at)
      : new Date(a.updated_at) - new Date(b.updated_at)
  )

  const targetMinutes = parseMinutes(draftProject.length)
  const maxMinutes = (targetMinutes * 1.15).toFixed(1)

  const renderRecentCreations = () => (
    <div className="studio-card p-5">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-sm font-bold text-studio-text">{t('create.yourCreations')}</h3>
        <button
          type="button"
          onClick={() => setSortBy((prev) => (prev === 'Latest' ? 'Oldest' : 'Latest'))}
          className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border border-studio-border bg-studio-input text-[11px] text-studio-muted hover:text-studio-text"
        >
          {t('create.sortBy')} · {sortBy === 'Latest' ? t('create.latest') : t('create.oldest')}
          <ChevronDown className="w-3 h-3" />
        </button>
      </div>

      {sortedRecent.length === 0 ? (
        <div className="rounded-xl border border-dashed border-studio-borderStrong bg-studio-input/60 p-5 flex flex-col sm:flex-row items-center gap-5">
          <div className="w-[165px] h-[94px] rounded-xl border border-studio-border bg-studio-card flex flex-col items-center justify-center shrink-0">
            <span className="font-mono text-base font-bold text-studio-text">{aspectRatio}</span>
            <span className="font-mono text-[9px] tracking-widest text-studio-subtle mt-1">
              {activeTab === 'Image to Video' ? t('create.motionPreview') : t('create.videoPreview')}
            </span>
          </div>
          <div>
            <div className="text-sm font-semibold text-studio-text">
              {activeTab === 'Image to Video'
                ? t('create.imageReadyTitle')
                : t('create.nextStoryTitle')}
            </div>
            <p className="text-xs text-studio-muted mt-1">
              {activeTab === 'Image to Video'
                ? t('create.imageReadyDesc')
                : t('create.nextStoryDesc')}
            </p>
            <p className="text-[11px] text-studio-subtle mt-2">{t('create.noVideosSession')}</p>
          </div>
        </div>
      ) : (
        <div className="space-y-2.5">
          {sortedRecent.slice(0, 3).map((proj) => {
            const meta = getStatusMeta(proj.project_status)
            return (
              <button
                key={proj.project_id}
                type="button"
                onClick={() => navigate(getProjectRoute(proj))}
                className="w-full rounded-xl border border-studio-border bg-studio-input/70 hover:border-studio-borderStrong px-4 py-3 flex items-center justify-between gap-3 text-left transition-all"
              >
                <div className="min-w-0">
                  <div className="text-xs font-bold text-studio-text truncate">
                    {proj.project_name}
                  </div>
                  <div className="text-[11px] text-studio-muted mt-0.5">
                    {proj.visual_style} · {proj.target_duration_minutes}m · {proj.generation_mode}
                  </div>
                </div>
                <span
                  className={`px-2.5 py-0.5 rounded-full text-[10px] font-semibold border shrink-0 ${meta.badgeClass}`}
                >
                  {meta.label}
                </span>
              </button>
            )
          })}
        </div>
      )}
    </div>
  )

  return (
    <div className="max-w-[1320px] mx-auto px-4 sm:px-8 pt-7 pb-14">
      {/* Breadcrumb */}
      <div className="flex items-center gap-2 text-xs text-studio-muted mb-3">
        <Link to="/" className="hover:text-studio-text transition-colors">
          {t('common.home')}
        </Link>
        <span>/</span>
        <span className="text-studio-text">{t('create.breadcrumb')}</span>
      </div>

      {/* Heading */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <h1 className="text-3xl font-extrabold tracking-tight text-studio-text">
            {headerMeta.title}
          </h1>
          <p className="mt-1.5 text-sm text-studio-muted">{headerMeta.subtitle}</p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handlePreviewPrompt}
            disabled={previewLoading}
            className="studio-btn-secondary text-xs px-3.5 py-2"
          >
            <Eye className="w-3.5 h-3.5 text-studio-orange" />
            {previewLoading ? 'Building Preview...' : 'Preview Dynamic Prompt'}
          </button>
          <button
            type="button"
            onClick={handleSaveDraft}
            disabled={savingDraft}
            className="studio-btn-secondary text-xs px-3.5 py-2"
          >
            <Save className="w-3.5 h-3.5" />
            {savingDraft ? 'Saving...' : 'Save Draft'}
          </button>
        </div>
      </div>

      {/* Mode Switcher Bar */}
      <div data-tour="studio-mode" className="mt-6 studio-card px-2.5 py-2 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1.5">
          {tabItems.map((tab) => {
            const active = activeTab === tab.key
            return (
              <button
                key={tab.key}
                type="button"
                onClick={() => switchTab(tab.key)}
                className={`px-4 py-2 rounded-xl text-xs font-semibold transition-all ${
                  active
                    ? 'bg-studio-orange text-[#090C14]'
                    : 'text-studio-muted hover:text-studio-text hover:bg-studio-elevated/60'
                }`}
              >
                {tab.label}
              </button>
            )
          })}
          <HelpTooltip
            title="Generation Mode"
            content="Text to Video creates a film from a text premise; Image to Video animates a reference frame; Flash Generation produces a fast story-driven short."
          />
        </div>

        <span className="font-mono text-[11px] tracking-[0.16em] text-studio-subtle pr-3 hidden sm:inline">
          {t('create.studioTag')}
        </span>
      </div>

      {/* Dynamic Prompt Preview Drawer */}
      {promptPreview && (
        <div className="mt-5 studio-card p-5 border-studio-orange/50">
          <div className="flex items-center justify-between gap-3 pb-3 border-b border-studio-border">
            <div className="flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-studio-orange" />
              <h2 className="text-sm font-bold text-studio-text">
                Dynamic Configuration &amp; Prompt Preview
              </h2>
            </div>
            <button
              type="button"
              onClick={() => setPromptPreview(null)}
              className="text-studio-muted hover:text-studio-text"
            >
              <X className="w-4 h-4" />
            </button>
          </div>

          <div className="mt-3 flex flex-wrap gap-2">
            {(promptPreview.prompt_preview?.active_directives || []).map((dir, i) => (
              <span
                key={i}
                className="px-2.5 py-1 rounded-lg border border-studio-border bg-studio-input text-[11px] text-studio-text"
              >
                <span className="text-studio-orange font-semibold">{dir.category}:</span> {dir.label}
              </span>
            ))}
            <span className="px-2.5 py-1 rounded-lg border border-studio-border bg-studio-input text-[11px] text-studio-muted">
              Subtitle: {promptPreview.configuration.production_config.subtitle_enabled ? 'ON' : 'OFF'} ·
              Music: {promptPreview.configuration.production_config.music_enabled ? 'ON' : 'OFF'} ·
              Aspect: {promptPreview.configuration.aspect_ratio}
            </span>
          </div>

          <pre className="mt-3 p-3.5 rounded-xl bg-studio-input border border-studio-border text-[11px] font-mono text-studio-muted whitespace-pre-wrap leading-relaxed max-h-[220px] overflow-auto">
            {promptPreview.prompt_preview?.preview_text}
          </pre>
        </div>
      )}

      {/* Main Two-Column Studio Workspace */}
      <div className="mt-5 grid grid-cols-1 lg:grid-cols-[360px_1fr] gap-5 items-start">
        {/* LEFT PANEL - TEXT TO VIDEO */}
        {activeTab === 'Text to Video' && (
          <div className="studio-card p-5 space-y-5">
            <h2 className="text-base font-bold text-studio-text">{t('create.videoSettings')}</h2>

            <div>
              <label className="block text-xs font-medium text-studio-muted mb-2">
                Project Name (Optional)
              </label>
              <input
                type="text"
                value={projectTitle}
                onChange={(e) => setProjectTitle(e.target.value)}
                placeholder="Auto-generated from premise if blank"
                className="studio-input text-xs"
              />
            </div>

            <div>
              <label className="flex items-center gap-1.5 text-xs font-medium text-studio-muted mb-2.5">
                {t('create.modelCategory')}
                <HelpTooltip
                  title="Visual Style"
                  content="Sets the artistic direction across storyboards, characters, and scenes: 3D Cartoon, Niji Style (anime), 2D Cartoon, or Cinematic."
                />
              </label>
              <div className="flex flex-wrap gap-2">
                {MODEL_CATEGORIES.map((cat) => (
                  <button
                    key={cat}
                    type="button"
                    onClick={() => createOrUpdateDraftProject({ style: cat })}
                    className={`studio-chip ${
                      draftProject.style === cat ? 'studio-chip-active' : ''
                    }`}
                  >
                    {t(`create.options.${cat}`)}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <div className="flex items-center justify-between mb-2.5">
                <label className="text-xs font-medium text-studio-muted flex items-center gap-1.5">
                  {t('create.lengthOfVideo')}
                  <HelpTooltip
                    title="Target Duration"
                    content="Controls total scene pacing and enforces the 115% maximum runtime tolerance."
                  />
                </label>
                <span className="font-mono text-[11px] text-studio-subtle">
                  Max {maxMinutes}m (115%)
                </span>
              </div>
              <div className="grid grid-cols-3 gap-2">
                {LENGTH_OPTIONS.map((len) => (
                  <button
                    key={len}
                    type="button"
                    onClick={() => createOrUpdateDraftProject({ length: len })}
                    className={`studio-chip text-center ${
                      draftProject.length === len ? 'studio-chip-active' : ''
                    }`}
                  >
                    {t(`create.options.${len}`)}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-studio-muted mb-2">
                Aspect Ratio
              </label>
              <div className="grid grid-cols-3 gap-2">
                {ASPECT_RATIOS.map((ar) => (
                  <button
                    key={ar}
                    type="button"
                    onClick={() => setAspectRatio(ar)}
                    className={`studio-chip text-center font-mono ${
                      aspectRatio === ar ? 'studio-chip-active' : ''
                    }`}
                  >
                    {ar}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label className="flex items-center gap-1.5 text-xs font-medium text-studio-muted mb-2">
                {t('create.mainCharacter')}
                <HelpTooltip
                  title="Main Character"
                  content="Describe your protagonist's look, traits, and role so the AI Character Designer keeps visual consistency across all Acts and scenes."
                />
              </label>
              <textarea
                rows={2}
                value={draftProject.mainCharacter}
                onChange={(e) => createOrUpdateDraftProject({ mainCharacter: e.target.value })}
                className="studio-input resize-none text-xs leading-relaxed"
              />
            </div>

            <div>
              <label className="flex items-center gap-1.5 text-xs font-medium text-studio-muted mb-2">
                {t('create.keywords')}
                <HelpTooltip
                  title="Keywords"
                  content="Comma-separated themes, settings, or mood keywords woven into the AI story prompt."
                />
              </label>
              <input
                type="text"
                value={draftProject.keywords}
                onChange={(e) => createOrUpdateDraftProject({ keywords: e.target.value })}
                className="studio-input text-xs"
              />
            </div>

            <div>
              <label className="flex items-center gap-1.5 text-xs font-medium text-studio-muted mb-2.5">
                {t('create.advance')}
                <HelpTooltip
                  title="Production Options"
                  content="Toggle Subtitles, Background Music, and Plot Twist independently. Unselected options are excluded from AI generation."
                />
              </label>
              <div className="flex flex-wrap items-center gap-4 text-xs text-studio-text">
                {[
                  { key: 'subtitle', label: t('create.subtitleOpt') },
                  { key: 'music', label: t('create.musicOpt') },
                  { key: 'plotTwist', label: t('create.plotTwistOpt') },
                ].map((opt) => {
                  const enabled = Boolean(draftProject[opt.key])
                  return (
                    <button
                      key={opt.key}
                      type="button"
                      onClick={() => createOrUpdateDraftProject({ [opt.key]: !enabled })}
                      className="inline-flex items-center gap-2 text-xs text-studio-text hover:opacity-80"
                    >
                      <span
                        className={`w-4 h-4 rounded-full border flex items-center justify-center transition-colors ${
                          enabled
                            ? 'bg-studio-orange border-studio-orange text-[#090C14]'
                            : 'border-studio-borderStrong bg-studio-input'
                        }`}
                      >
                        {enabled && <span className="text-[10px] font-bold">✓</span>}
                      </span>
                      {opt.label}
                    </button>
                  )
                })}
              </div>
            </div>
          </div>
        )}

        {/* LEFT PANEL - IMAGE TO VIDEO */}
        {activeTab === 'Image to Video' && (
          <div className="studio-card p-5 space-y-5">
            <div>
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-base font-bold text-studio-text">
                  Character Reference Images
                </h2>
                <span
                  className={`font-mono text-xs font-bold px-2.5 py-0.5 rounded-full border ${
                    charLimitReached
                      ? 'border-amber-500/40 bg-amber-500/10 text-amber-400'
                      : 'border-studio-border bg-studio-input text-studio-muted'
                  }`}
                >
                  {characterImages.length}/{MAX_CHAR_IMAGES}
                </span>
              </div>
              <p className="text-xs text-studio-muted mt-1">
                Upload 1–5 character images to include in your story and preserve identity across scenes.
              </p>
            </div>

            {/* Responsive Thumbnail Grid */}
            <div className="grid grid-cols-2 gap-3">
              {characterImages.map((item, idx) => {
                const resolved = resolveMediaUrl(item.imageUrl)
                return (
                  <div
                    key={item.id}
                    className="rounded-xl border border-studio-border bg-studio-input/70 p-2 space-y-2"
                  >
                    <div className="relative aspect-square rounded-lg overflow-hidden bg-studio-card border border-studio-border group">
                      {resolved && (
                        <button
                          type="button"
                          onClick={() =>
                            setPreviewCharModal({
                              open: true,
                              imageUrl: resolved,
                              characterName: item.characterName || `Character ${idx + 1}`,
                              imageType: 'Character Reference Image',
                            })
                          }
                          aria-label={`Preview ${item.characterName || `Character ${idx + 1}`}`}
                          className="w-full h-full block cursor-zoom-in"
                        >
                          <img
                            src={resolved}
                            alt={item.characterName || `Character ${idx + 1}`}
                            className="w-full h-full object-cover transition-transform duration-200 group-hover:scale-105"
                          />
                          <span className="absolute top-1.5 right-1.5 w-6 h-6 rounded-md bg-black/65 border border-white/15 flex items-center justify-center text-white opacity-0 group-hover:opacity-100 transition-opacity">
                            <ZoomIn className="w-3.5 h-3.5" />
                          </span>
                        </button>
                      )}
                      {item.isSample && (
                        <span className="absolute top-1.5 left-1.5 font-mono text-[9px] font-semibold uppercase px-1.5 py-0.5 rounded bg-[#05091A]/85 border border-white/15 text-white">
                          Sample
                        </span>
                      )}
                    </div>

                    <input
                      type="text"
                      value={item.characterName}
                      onChange={(e) => handleCharacterNameChange(item.id, e.target.value)}
                      onBlur={() => handleCharacterNameBlur(item)}
                      placeholder={`Character ${idx + 1}`}
                      maxLength={60}
                      className="studio-input py-1 px-2 text-[11px] font-medium"
                    />

                    <div className="flex items-center gap-1.5">
                      <input
                        ref={(el) => {
                          if (el) replaceFileInputRefs.current[item.id] = el
                        }}
                        type="file"
                        accept="image/png,image/jpeg,image/webp,image/gif"
                        className="hidden"
                        disabled={charUploadBusy}
                        onChange={(e) => {
                          handleReplaceCharacterImage(item, e.target.files?.[0])
                          e.target.value = ''
                        }}
                      />
                      <button
                        type="button"
                        disabled={charUploadBusy}
                        onClick={() => replaceFileInputRefs.current[item.id]?.click()}
                        className="flex-1 inline-flex items-center justify-center gap-1 px-2 py-1 rounded-lg border border-studio-border bg-studio-card hover:border-studio-orange text-[10px] font-semibold text-studio-text transition-colors disabled:opacity-50"
                      >
                        <Upload className="w-3 h-3" />
                        Replace
                      </button>
                      <button
                        type="button"
                        disabled={charUploadBusy}
                        onClick={() => handleRemoveCharacterImage(item)}
                        aria-label={`Remove ${item.characterName || `Character ${idx + 1}`}`}
                        className="px-2 py-1 rounded-lg border border-studio-border bg-studio-card hover:border-rose-500/60 hover:text-rose-400 text-studio-muted transition-colors disabled:opacity-50"
                      >
                        <Trash2 className="w-3 h-3" />
                      </button>
                    </div>
                  </div>
                )
              })}

              {/* Add Character Image Tile */}
              {!charLimitReached && (
                <button
                  type="button"
                  disabled={charUploadBusy || charLimitReached}
                  onClick={() => addFileInputRef.current?.click()}
                  className="aspect-square min-h-[150px] rounded-xl border border-dashed border-studio-borderStrong bg-studio-input/40 hover:border-studio-orange hover:bg-studio-orange/5 flex flex-col items-center justify-center gap-1.5 text-studio-muted hover:text-studio-orange transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  <Plus className="w-6 h-6" />
                  <span className="text-[11px] font-semibold">
                    {charUploadBusy ? 'Uploading...' : 'Add Image'}
                  </span>
                </button>
              )}
            </div>

            <div>
              <input
                ref={addFileInputRef}
                type="file"
                accept="image/png,image/jpeg,image/webp,image/gif"
                onChange={handleAddCharacterImage}
                className="hidden"
                disabled={charLimitReached || charUploadBusy}
              />
              <button
                type="button"
                disabled={charLimitReached || charUploadBusy}
                onClick={() => addFileInputRef.current?.click()}
                className="studio-btn-secondary w-full py-2.5 text-xs disabled:opacity-50 disabled:cursor-not-allowed"
              >
                <Plus className="w-3.5 h-3.5" />
                {charUploadBusy
                  ? 'Uploading Image...'
                  : charLimitReached
                  ? `Limit Reached (${MAX_CHAR_IMAGES}/${MAX_CHAR_IMAGES})`
                  : `Add Character Image (${characterImages.length}/${MAX_CHAR_IMAGES})`}
              </button>

              {editProjectId && !charLimitReached && (
                <button
                  type="button"
                  onClick={() => setShowRefPicker(true)}
                  disabled={charUploadBusy}
                  className="studio-btn-secondary w-full py-2 text-xs mt-2"
                >
                  <FolderOpen className="w-3.5 h-3.5" />
                  Select from Project Media Library
                </button>
              )}

              {charLimitReached && (
                <p className="mt-2 rounded-lg border border-amber-500/35 bg-amber-500/10 px-3 py-2 text-[11px] text-amber-300 text-center">
                  Maximum of {MAX_CHAR_IMAGES} character reference images reached. Remove an image to add a different one.
                </p>
              )}

              {charImageError && (
                <p className="mt-2 rounded-lg border border-rose-500/35 bg-rose-500/10 px-3 py-2 text-[11px] text-rose-300">
                  {charImageError}
                </p>
              )}

              <p className="text-center text-[11px] text-studio-subtle mt-2">
                PNG, JPG, WEBP, GIF · Max 25 MB each · Min {MIN_CHAR_IMAGES}, Max {MAX_CHAR_IMAGES} images
              </p>
            </div>

            <div>
              <label className="block text-xs font-medium text-studio-muted mb-2.5">
                {t('create.cameraMotion')}
              </label>
              <div className="grid grid-cols-3 gap-2">
                {CAMERA_MOTIONS.map((m) => (
                  <button
                    key={m}
                    type="button"
                    onClick={() => createOrUpdateDraftProject({ cameraMotion: m })}
                    className={`studio-chip text-center ${
                      draftProject.cameraMotion === m ? 'studio-chip-active' : ''
                    }`}
                  >
                    {t(`create.options.${m}`)}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-studio-muted mb-2.5">
                {t('create.motionStrength')}
              </label>
              <div className="grid grid-cols-3 gap-2">
                {MOTION_STRENGTHS.map((s) => (
                  <button
                    key={s}
                    type="button"
                    onClick={() => createOrUpdateDraftProject({ motionStrength: s })}
                    className={`studio-chip text-center ${
                      draftProject.motionStrength === s ? 'studio-chip-active' : ''
                    }`}
                  >
                    {t(`create.options.${s}`)}
                  </button>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* LEFT PANEL - FLASH GENERATE */}
        {activeTab === 'Flash Generate' && (
          <div className="studio-card p-5 space-y-5">
            <h2 className="text-base font-bold text-studio-text">{t('create.flashPresets')}</h2>

            <div>
              <label className="block text-xs font-medium text-studio-muted mb-2.5">
                {t('create.visualStyle')}
              </label>
              <div className="flex flex-wrap gap-2">
                {FLASH_STYLES.map((st) => (
                  <button
                    key={st}
                    type="button"
                    onClick={() => createOrUpdateDraftProject({ style: st })}
                    className={`studio-chip ${
                      draftProject.style === st ? 'studio-chip-active' : ''
                    }`}
                  >
                    {t(`create.options.${st}`)}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-studio-muted mb-2.5">
                {t('create.genreTone')}
              </label>
              <div className="flex flex-wrap gap-2">
                {FLASH_GENRES.map((genre) => (
                  <button
                    key={genre}
                    type="button"
                    onClick={() => createOrUpdateDraftProject({ flashGenre: genre })}
                    className={`studio-chip ${
                      draftProject.flashGenre === genre ? 'studio-chip-active' : ''
                    }`}
                  >
                    {t(`create.options.${genre}`)}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-studio-muted mb-2.5">
                {t('create.targetLength')}
              </label>
              <div className="grid grid-cols-3 gap-2">
                {LENGTH_OPTIONS.map((len) => (
                  <button
                    key={len}
                    type="button"
                    onClick={() => createOrUpdateDraftProject({ length: len })}
                    className={`studio-chip text-center ${
                      draftProject.length === len ? 'studio-chip-active' : ''
                    }`}
                  >
                    {t(`create.options.${len}`)}
                  </button>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* RIGHT COLUMN */}
        <div className="space-y-5">
          {activeTab === 'Text to Video' && (
            <>
              <div className="studio-card p-5">
                <h2 className="text-base font-bold text-studio-text">{t('create.yourStory')}</h2>
                <textarea
                  rows={4}
                  value={draftProject.story}
                  onChange={(e) => createOrUpdateDraftProject({ story: e.target.value })}
                  className="studio-input mt-3.5 resize-none leading-relaxed"
                />

                <div className="mt-4">
                  <div className="flex items-center justify-between mb-2">
                    <label className="text-xs font-medium text-studio-muted">
                      {t('create.negativePrompt')}
                    </label>
                    <span className="font-mono text-[11px] text-studio-subtle">
                      {draftProject.negativePrompt.length} / 2,000
                    </span>
                  </div>
                  <input
                    type="text"
                    maxLength={2000}
                    value={draftProject.negativePrompt}
                    onChange={(e) =>
                      createOrUpdateDraftProject({ negativePrompt: e.target.value })
                    }
                    className="studio-input text-xs"
                  />
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 px-1">
                <span className="text-xs text-studio-muted">{t('create.readyNext')}</span>
                <div data-tour="studio-generate" className="inline-flex items-center gap-2">
                  <HelpTooltip
                    title="Generate Story"
                    content="Creates your project in Supabase PostgreSQL and launches the AI Story Director to generate your Act-by-Act plot for review."
                  />
                  <button
                    type="button"
                    onClick={handleGenerate}
                    disabled={isSubmitting}
                    className="studio-btn-primary px-5"
                  >
                    {isSubmitting ? 'Starting Production...' : t('create.generateNow')}
                    <ArrowRight className="w-4 h-4" />
                  </button>
                </div>
              </div>

              {generationError && (
                <p className="text-xs text-rose-400 px-1">{generationError}</p>
              )}

              {renderRecentCreations()}
            </>
          )}

          {activeTab === 'Image to Video' && (
            <>
              <div className="studio-card p-5">
                <div className="flex items-center justify-between">
                  <h2 className="text-base font-bold text-studio-text">
                    {t('create.describeMotion')}
                  </h2>
                  <button
                    type="button"
                    onClick={() =>
                      setMotionPrompt(
                        'A gentle breeze moves her hair as the camera slowly pushes in across the lantern-lit bridge. Soft cinematic light. Keep the character and composition consistent.'
                      )
                    }
                    className="font-mono text-[10px] tracking-wider uppercase px-2.5 py-1 rounded border border-studio-border bg-studio-input text-studio-muted hover:text-studio-text"
                  >
                    {t('create.exampleMotion')}
                  </button>
                </div>

                <textarea
                  rows={4}
                  value={motionPrompt}
                  onChange={(e) => setMotionPrompt(e.target.value)}
                  className="studio-input mt-3.5 resize-none leading-relaxed"
                />

                <div className="mt-4">
                  <label className="block text-xs font-medium text-studio-muted mb-2">
                    {t('create.negativePromptLower')}
                  </label>
                  <input
                    type="text"
                    value={imageNegative}
                    onChange={(e) => setImageNegative(e.target.value)}
                    className="studio-input text-xs"
                  />
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 px-1">
                <span className="text-xs text-studio-muted">{t('create.animateHint')}</span>
                <button
                  type="button"
                  onClick={handleGenerate}
                  disabled={isSubmitting}
                  className="studio-btn-primary px-5"
                >
                  {isSubmitting ? 'Starting Production...' : t('create.generateNow')}
                  <ArrowRight className="w-4 h-4" />
                </button>
              </div>

              {generationError && (
                <p className="text-xs text-rose-400 px-1">{generationError}</p>
              )}

              {renderRecentCreations()}
            </>
          )}

          {activeTab === 'Flash Generate' && (
            <>
              <div className="studio-card p-5">
                <div className="flex items-center justify-between">
                  <h2 className="text-base font-bold text-studio-text">{t('create.seedTitle')}</h2>
                  <button
                    type="button"
                    onClick={handleSurprise}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-studio-border bg-studio-input text-xs text-studio-muted hover:text-studio-text hover:border-studio-borderStrong transition-colors"
                  >
                    <Shuffle className="w-3.5 h-3.5 text-studio-orange" />
                    {t('create.surpriseMe')}
                  </button>
                </div>

                <textarea
                  rows={4}
                  value={draftProject.flashSeed}
                  onChange={(e) => createOrUpdateDraftProject({ flashSeed: e.target.value })}
                  className="studio-input mt-3.5 resize-none leading-relaxed"
                />

                <p className="mt-3 text-xs text-studio-muted">{t('create.flashHelper')}</p>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 px-1">
                <span className="text-xs text-studio-muted">{t('create.estDraftTime')}</span>
                <button
                  type="button"
                  onClick={handleGenerate}
                  disabled={isSubmitting}
                  className="studio-btn-primary px-5"
                >
                  <Zap className="w-4 h-4 fill-current" />
                  {isSubmitting ? 'Starting Production...' : t('create.generateInFlash')}
                </button>
              </div>

              {generationError && (
                <p className="text-xs text-rose-400 px-1">{generationError}</p>
              )}

              {renderRecentCreations()}
            </>
          )}
        </div>
      </div>

      {editProjectId && (
        <MediaReferencePickerModal
          open={showRefPicker}
          projectId={editProjectId}
          title="Select Character Reference Image"
          category="references/characters"
          onSelect={async (asset) => {
            if (!asset) return
            if (characterImages.length >= MAX_CHAR_IMAGES) {
              setCharImageError(`Maximum limit of ${MAX_CHAR_IMAGES} character reference images reached.`)
              return
            }
            setCharImageError('')
            try {
              const res = await addProjectCharacterReference(editProjectId, {
                character_name: `Character ${characterImages.length + 1}`,
                asset_id: asset.asset_id,
              })
              const updated = (res.character_references || []).map((ref, idx) => ({
                id: ref.id || `ref-${idx}`,
                characterName: ref.character_name || `Character ${idx + 1}`,
                imageUrl: ref.image_url || '',
                assetId: ref.asset_id || null,
                isPersisted: true,
              }))
              setCharacterImages(updated)
            } catch (err) {
              setCharImageError(err.message || 'Unable to add library image.')
            } finally {
              setShowRefPicker(false)
            }
          }}
          onClose={() => setShowRefPicker(false)}
        />
      )}

      <CharacterImagePreviewModal
        open={previewCharModal.open}
        imageUrl={previewCharModal.imageUrl}
        characterName={previewCharModal.characterName}
        imageType={previewCharModal.imageType}
        onClose={() =>
          setPreviewCharModal({
            open: false,
            imageUrl: null,
            characterName: '',
            imageType: 'Character Reference Image',
          })
        }
      />
    </div>
  )
}
