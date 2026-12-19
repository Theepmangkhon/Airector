import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowRight, CheckCircle2, ImagePlus, RefreshCw, Sparkles, Upload, ZoomIn } from 'lucide-react'
import { INITIAL_FILMS } from '../data/airectorData'
import { useStudio } from '../context/StudioContext'
import ActStoryboardCard from '../components/ActStoryboardCard'
import ImageLightboxModal from '../components/ImageLightboxModal'
import CharacterImagePreviewModal from '../components/CharacterImagePreviewModal'
import { getActImageJob, getProjectActImages, requestActImage } from '../services/storyApi'

const ALLOWED_IMAGE_TYPES = new Set(['image/png', 'image/jpeg', 'image/webp', 'image/gif'])
const MAX_IMAGE_SIZE_BYTES = 25 * 1024 * 1024

function inferMoodFromText(text, actNumber) {
  const lower = (text || '').toLowerCase()
  if (/(love|sakura|warm|heart|romance|tender)/.test(lower)) return 'Romantic'
  if (/(chase|ambush|fight|evad|drone|battle|escape|race)/.test(lower)) return 'Action'
  if (/(encrypt|secret|reveal|twist|erased|shard|mystery|signal)/.test(lower)) return 'Mystery'
  if (/(dawn|clear|hope|vanished|memory|loss|tears)/.test(lower)) return 'Emotional'
  if (/(rain|neon|night|dark|obsidian|shadow)/.test(lower)) return 'Dark'
  return ['Mystery', 'Action', 'Dark', 'Emotional'][Math.min(Math.max(actNumber - 1, 0), 3)]
}

function extractBulletEvents(text) {
  return (text || '')
    .split('\n')
    .map((line) => line.trim())
    .filter((line) => line.startsWith('•') || line.startsWith('-'))
    .map((line) => line.replace(/^[•-]\s*/, '').trim())
    .filter(Boolean)
}

function buildActsFromStory(generatedStory) {
  if (generatedStory) {
    const chapters = (generatedStory.chapters || []).map((chapter, idx) => {
      const text = [
        chapter.summary,
        ...(chapter.key_events || []).map((event) => `• ${event}`),
      ]
        .filter(Boolean)
        .join('\n')

      return {
        actNumber: chapter.chapter_number || idx + 1,
        label: `Chapter ${chapter.chapter_number}: ${chapter.title}`,
        title: chapter.title || `Act ${chapter.chapter_number || idx + 1}`,
        text,
        keyEvents: chapter.key_events || [],
        mood: inferMoodFromText(text, chapter.chapter_number || idx + 1),
        imageUrl: null,
        assetId: null,
        jobId: null,
        generationStatus: 'idle',
        visualComposition: null,
        promptUsed: null,
        errorMessage: null,
      }
    })

    const twist = generatedStory.plot_twist_chapter
    if (twist) {
      const twistText = [
        `Setup: ${twist.setup}`,
        `Revelation: ${twist.revelation}`,
        `Impact: ${twist.impact}`,
        `Ending: ${twist.ending}`,
      ].join('\n\n')

      chapters.push({
        actNumber: twist.chapter_number || chapters.length + 1,
        label: `Chapter ${twist.chapter_number}: ${twist.title}`,
        title: twist.title || 'Plot Twist',
        text: twistText,
        keyEvents: [twist.setup, twist.revelation, twist.impact].filter(Boolean),
        mood: inferMoodFromText(twistText, 4),
        imageUrl: null,
        assetId: null,
        jobId: null,
        generationStatus: 'idle',
        visualComposition: null,
        promptUsed: null,
        errorMessage: null,
      })
    }

    if (chapters.length > 0) return chapters
  }

  return INITIAL_FILMS[0].acts.map((act, idx) => ({
    actNumber: idx + 1,
    label: act.label,
    title: act.label,
    text: act.text,
    keyEvents: [],
    mood: inferMoodFromText(act.text, idx + 1),
    imageUrl: null,
    assetId: null,
    jobId: null,
    generationStatus: 'idle',
    visualComposition: null,
    promptUsed: null,
    errorMessage: null,
  }))
}

export default function ApprovalPage() {
  const navigate = useNavigate()

  const {
    draftProject,
    generatedStory,
    approvalProjectId,
    actDraftsByProject,
    setActDraftsByProject,
    characterRefsByProject,
    setCharacterRefsByProject,
    launchProductionFromDraft,
    openFeedback,
    t,
  } = useStudio()

  const [plotApproved, setPlotApproved] = useState(true)
  const [castLocked, setCastLocked] = useState(true)
  const [regenerating, setRegenerating] = useState(false)
  const [lightboxIndex, setLightboxIndex] = useState(null)
  const [previewModal, setPreviewModal] = useState({
    open: false,
    imageUrl: null,
    characterName: '',
    imageType: '',
  })
  const [uploadingKey, setUploadingKey] = useState(null)

  const pollingTimersRef = useRef({})
  const isMountedRef = useRef(true)

  // Initialize Acts from saved state or generatedStory / demo fallback
  const [acts, setActs] = useState(() => {
    const saved = actDraftsByProject?.[approvalProjectId]
    if (Array.isArray(saved) && saved.length > 0) {
      return saved
    }
    return buildActsFromStory(generatedStory)
  })

  // Sync when generatedStory or approvalProjectId changes
  useEffect(() => {
    const saved = actDraftsByProject?.[approvalProjectId]
    if (Array.isArray(saved) && saved.length > 0) {
      setActs(saved)
    } else {
      setActs(buildActsFromStory(generatedStory))
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [approvalProjectId, generatedStory])

  // Persist Acts back into StudioContext (and localStorage)
  useEffect(() => {
    setActDraftsByProject((prev) => ({
      ...prev,
      [approvalProjectId]: acts,
    }))
  }, [acts, approvalProjectId, setActDraftsByProject])

  const clearPollTimer = useCallback((actIndex) => {
    const timer = pollingTimersRef.current[actIndex]
    if (timer) {
      clearTimeout(timer)
      delete pollingTimersRef.current[actIndex]
    }
  }, [])

  useEffect(() => {
    isMountedRef.current = true
    return () => {
      isMountedRef.current = false
      Object.values(pollingTimersRef.current).forEach((timer) => clearTimeout(timer))
      pollingTimersRef.current = {}
    }
  }, [])

  const applyJobStateToAct = useCallback((actIndex, job) => {
    if (!isMountedRef.current || !job) return
    setActs((prev) =>
      prev.map((act, idx) => {
        if (idx !== actIndex) return act
        return {
          ...act,
          jobId: job.job_id || act.jobId,
          generationStatus: job.status,
          imageUrl: job.image_url !== undefined && job.image_url !== null ? job.image_url : act.imageUrl,
          assetId: job.asset_id || act.assetId,
          mood: job.mood || act.mood,
          visualComposition: job.visual_composition || act.visualComposition,
          promptUsed: job.prompt_used || act.promptUsed,
          errorMessage: job.status === 'failed' ? job.error_message || t('approval.genericError') : null,
        }
      })
    )
  }, [t])

  const pollJobStatus = useCallback(
    (actIndex, jobId) => {
      clearPollTimer(actIndex)

      const tick = async () => {
        if (!isMountedRef.current) return
        try {
          const job = await getActImageJob(jobId)
          applyJobStateToAct(actIndex, job)

          if (job.status === 'queued' || job.status === 'processing') {
            pollingTimersRef.current[actIndex] = setTimeout(tick, 1400)
          } else {
            clearPollTimer(actIndex)
          }
        } catch (err) {
          if (!isMountedRef.current) return
          setActs((prev) =>
            prev.map((act, idx) =>
              idx === actIndex
                ? {
                    ...act,
                    generationStatus: 'failed',
                    errorMessage: err.message || t('approval.genericError'),
                  }
                : act
            )
          )
          clearPollTimer(actIndex)
        }
      }

      pollingTimersRef.current[actIndex] = setTimeout(tick, 900)
    },
    [applyJobStateToAct, clearPollTimer, t]
  )

  // Hydrate persisted Act illustrations from backend when revisiting Review Plot
  useEffect(() => {
    let cancelled = false

    async function hydrateFromBackend() {
      try {
        const res = await getProjectActImages(approvalProjectId)
        if (cancelled || !res?.acts?.length) return

        setActs((prev) =>
          prev.map((act, idx) => {
            const match = res.acts.find((item) => item.act_index === idx)
            if (!match) return act
            return {
              ...act,
              imageUrl: match.image_url || act.imageUrl,
              assetId: match.asset_id || act.assetId,
              jobId: match.job_id || act.jobId,
              generationStatus: match.status || act.generationStatus,
              mood: match.mood || act.mood,
              visualComposition: match.visual_composition || act.visualComposition,
              promptUsed: match.prompt_used || act.promptUsed,
              errorMessage: match.error_message || null,
            }
          })
        )

        res.acts.forEach((item) => {
          if ((item.status === 'queued' || item.status === 'processing') && item.job_id) {
            pollJobStatus(item.act_index, item.job_id)
          }
        })
      } catch {
        // Backend offline or no persisted acts yet — keep local state intact
      }
    }

    hydrateFromBackend()
    return () => {
      cancelled = true
    }
  }, [approvalProjectId, pollJobStatus])

  // Build Character Reference list from AI Character Designer (with persisted ref & sprite sheet)
  const castMembers = useMemo(() => {
    const savedRefs = characterRefsByProject?.[approvalProjectId] || {}
    return INITIAL_FILMS[0].cast.map((member, index) => {
      const charSaved = savedRefs[member.name] || {}
      return {
        ...member,
        description:
          index === 0 && draftProject.mainCharacter
            ? `${draftProject.mainCharacter}. ${member.description}`
            : member.description,
        referenceImageUrl:
          charSaved.referenceImageUrl !== undefined
            ? charSaved.referenceImageUrl
            : index === 0
            ? '/images/neon-rain-detective.png'
            : '/images/emerald-sky.png',
        spriteSheetImageUrl: charSaved.spriteSheetImageUrl || null,
      }
    })
  }, [approvalProjectId, characterRefsByProject, draftProject.mainCharacter])

  const handleUploadCharacterRef = (characterName, field, file) => {
    if (!file) return
    const key = `${characterName}:${field}`
    if (uploadingKey === key) return

    if (!ALLOWED_IMAGE_TYPES.has(file.type)) {
      openFeedback(
        'Invalid File Format',
        'Please upload a PNG, JPG, WEBP, or GIF image.',
        'CHARACTER REFERENCE'
      )
      return
    }
    if (file.size > MAX_IMAGE_SIZE_BYTES) {
      openFeedback(
        'File Too Large',
        'Image must be smaller than 25 MB.',
        'CHARACTER REFERENCE'
      )
      return
    }

    setUploadingKey(key)
    const reader = new FileReader()
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setCharacterRefsByProject((prev) => ({
          ...prev,
          [approvalProjectId]: {
            ...(prev?.[approvalProjectId] || {}),
            [characterName]: {
              ...(prev?.[approvalProjectId]?.[characterName] || {}),
              [field]: reader.result,
            },
          },
        }))
      }
      setUploadingKey(null)
    }
    reader.onerror = () => {
      openFeedback('Upload Failed', 'Unable to read the selected image file.', 'ERROR')
      setUploadingKey(null)
    }
    reader.readAsDataURL(file)
  }

  const handleRegenerate = () => {
    setRegenerating(true)
    setTimeout(() => {
      setRegenerating(false)
    }, 450)
  }

  // Edit Act narrative without losing its illustration
  const handleActChange = (idx, newText) => {
    const parsedEvents = extractBulletEvents(newText)
    setActs((prev) =>
      prev.map((act, i) =>
        i === idx
          ? {
              ...act,
              text: newText,
              keyEvents: parsedEvents.length > 0 ? parsedEvents : act.keyEvents,
            }
          : act
      )
    )
  }

  const handleMoodChange = (idx, newMood) => {
    setActs((prev) =>
      prev.map((act, i) => (i === idx ? { ...act, mood: newMood } : act))
    )
  }

  // Trigger asynchronous illustration generation for one Act
  const handleGenerateActImage = useCallback(
    async (actIndex) => {
      const targetAct = acts[actIndex]
      if (!targetAct) return

      setActs((prev) =>
        prev.map((act, idx) =>
          idx === actIndex
            ? { ...act, generationStatus: 'queued', errorMessage: null }
            : act
        )
      )

      const previousContext = acts
        .slice(0, actIndex)
        .map((prevAct, idx) => `Act ${prevAct.actNumber || idx + 1} (${prevAct.title}): ${prevAct.text.slice(0, 140)}`)

      try {
        const job = await requestActImage({
          project_id: approvalProjectId,
          act_index: actIndex,
          act_number: targetAct.actNumber || actIndex + 1,
          act_title: targetAct.title || targetAct.label,
          story_title: generatedStory?.story_title || draftProject.title || 'AI Short Film',
          story_summary: targetAct.text,
          key_events: targetAct.keyEvents || [],
          mood: targetAct.mood || null,
          visual_style: draftProject.style || 'Cinematic',
          negative_prompt: draftProject.negativePrompt || '',
          characters: castMembers.map((c) => ({
            name: c.name,
            role: c.role,
            description: c.description,
            reference_image_url: c.referenceImageUrl,
            sprite_sheet_image_url: c.spriteSheetImageUrl || null,
          })),
          previous_acts_context: previousContext,
        })

        applyJobStateToAct(actIndex, job)
        if (job.status === 'queued' || job.status === 'processing') {
          pollJobStatus(actIndex, job.job_id)
        }
      } catch (err) {
        setActs((prev) =>
          prev.map((act, idx) =>
            idx === actIndex
              ? {
                  ...act,
                  generationStatus: 'failed',
                  errorMessage: err.message || t('approval.genericError'),
                }
              : act
          )
        )
      }
    },
    [acts, approvalProjectId, applyJobStateToAct, castMembers, draftProject, generatedStory, pollJobStatus, t]
  )

  const handleGenerateAllImages = () => {
    acts.forEach((act, idx) => {
      const busy = act.generationStatus === 'queued' || act.generationStatus === 'processing'
      if (!busy) {
        handleGenerateActImage(idx)
      }
    })
  }

  const handleApproveAndStart = () => {
    const newFilm = launchProductionFromDraft()
    navigate(`/create/status/${newFilm.id}`)
  }

  const styleLabel = t(`create.options.${draftProject.style}`)
  const lengthLabel = t(`create.options.${draftProject.length}`)

  const illustratedCount = acts.filter((a) => Boolean(a.imageUrl)).length
  const anyGenerating = acts.some(
    (a) => a.generationStatus === 'queued' || a.generationStatus === 'processing'
  )

  return (
    <div className="max-w-[1380px] mx-auto px-4 sm:px-8 pt-7 pb-16">
      {/* Breadcrumb */}
      <div className="flex flex-wrap items-center gap-2 text-xs text-studio-muted mb-3">
        <Link to="/" className="hover:text-studio-text transition-colors">
          {t('common.home')}
        </Link>
        <span>/</span>
        <Link to="/create/text-to-video" className="hover:text-studio-text transition-colors">
          {t('create.breadcrumb')}
        </Link>
        <span>/</span>
        <span className="text-studio-text">{t('approval.breadcrumb')}</span>
      </div>

      {/* Header */}
      <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold tracking-tight text-studio-text">
            {t('approval.title')}
          </h1>
          <p className="mt-1.5 text-sm text-studio-muted">{t('approval.subtitle')}</p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={handleGenerateAllImages}
            disabled={anyGenerating}
            className="studio-btn-secondary text-xs px-4 py-2.5 border-studio-orange/40 hover:border-studio-orange/80"
          >
            <ImagePlus className="w-3.5 h-3.5 text-studio-orange" />
            {anyGenerating ? t('approval.generatingAll') : t('approval.generateAllImages')}
          </button>

          <button
            type="button"
            onClick={handleRegenerate}
            disabled={regenerating}
            className="studio-btn-secondary text-xs px-4 py-2.5"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${regenerating ? 'animate-spin' : ''}`} />
            {t('approval.regenerateDraft')}
          </button>

          <button
            type="button"
            onClick={handleApproveAndStart}
            className="studio-btn-primary text-xs px-5 py-2.5"
          >
            {t('approval.approveStart')}
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Blueprint & Character Designer */}
      <div className="mt-7 grid grid-cols-1 lg:grid-cols-[1.58fr_0.78fr] gap-6 items-start">
        {/* Visual Storyboard Plot Blueprint */}
        <div className="rounded-3xl border border-studio-border dark:bg-studio-card/85 bg-white/80 backdrop-blur-xl p-5 sm:p-6 shadow-studio">
          <div className="flex flex-wrap items-start justify-between gap-3 pb-4 border-b border-studio-border">
            <div>
              <h2 className="text-base font-bold text-studio-text">
                {t('approval.plotBlueprint')}
              </h2>
              <p className="text-xs text-studio-muted mt-1">
                {styleLabel} · {lengthLabel} {t('approval.target')} · {acts.length}{' '}
                {t('approval.actPrefix')}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium dark:bg-white/5 bg-slate-100 border border-studio-border text-studio-muted">
                <Sparkles className="w-3 h-3 text-studio-orange" />
                {t('approval.illustratedCount', {
                  done: illustratedCount,
                  total: acts.length,
                })}
              </span>

              <button
                type="button"
                onClick={() => setPlotApproved((prev) => !prev)}
                className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold border transition-colors ${
                  plotApproved
                    ? 'dark:bg-emerald-500/10 bg-emerald-50 dark:border-emerald-500/40 border-emerald-300 dark:text-emerald-400 text-emerald-700'
                    : 'bg-studio-input border-studio-border text-studio-muted'
                }`}
              >
                <CheckCircle2 className="w-3.5 h-3.5" />
                {plotApproved ? t('approval.plotApproved') : t('approval.approvePlot')}
              </button>
            </div>
          </div>

          {/* Gemini Story Information */}
          {generatedStory && (
            <div className="mt-5 rounded-2xl border border-studio-border dark:bg-white/[0.03] bg-slate-50/90 backdrop-blur-md p-4">
              <h3 className="text-lg font-bold text-studio-text">
                {generatedStory.story_title}
              </h3>
              <p className="mt-1 text-sm text-studio-orange">{generatedStory.tagline}</p>
              <p className="mt-2.5 text-xs leading-relaxed text-studio-muted">
                {generatedStory.synopsis}
              </p>
              <div className="mt-3 flex flex-wrap gap-3 text-xs text-studio-muted">
                {generatedStory.genre?.length > 0 && (
                  <span>Genre: {generatedStory.genre.join(', ')}</span>
                )}
                {generatedStory.main_theme && (
                  <span>· Main Theme: {generatedStory.main_theme}</span>
                )}
              </div>
            </div>
          )}

          {/* Act-by-Act Visual Storyboard Cards */}
          <div className="mt-5 space-y-5">
            {acts.map((act, idx) => (
              <ActStoryboardCard
                key={`${act.actNumber}-${idx}`}
                act={act}
                index={idx}
                visualStyleLabel={styleLabel}
                onTextChange={handleActChange}
                onMoodChange={handleMoodChange}
                onGenerateImage={handleGenerateActImage}
                onOpenLightbox={setLightboxIndex}
                t={t}
              />
            ))}
          </div>
        </div>

        {/* AI Character Designer */}
        <div className="rounded-3xl border border-studio-border dark:bg-studio-card/85 bg-white/80 backdrop-blur-xl p-6 shadow-studio lg:sticky lg:top-24">
          <div className="flex flex-wrap items-start justify-between gap-3 pb-4 border-b border-studio-border">
            <div>
              <h2 className="text-base font-bold text-studio-text">
                {t('approval.characterDesigner')}
              </h2>
              <p className="text-xs text-studio-muted mt-1">{t('approval.characterSub')}</p>
            </div>

            <button
              type="button"
              onClick={() => setCastLocked((prev) => !prev)}
              className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold border transition-colors ${
                castLocked
                  ? 'dark:bg-emerald-500/10 bg-emerald-50 dark:border-emerald-500/40 border-emerald-300 dark:text-emerald-400 text-emerald-700'
                  : 'bg-studio-input border-studio-border text-studio-muted'
              }`}
            >
              <CheckCircle2 className="w-3.5 h-3.5" />
              {castLocked ? t('approval.castLocked') : t('approval.lockCast')}
            </button>
          </div>

          <div className="mt-5 space-y-4">
            {castMembers.map((member) => {
              const refBusy = uploadingKey === `${member.name}:referenceImageUrl`
              const spriteBusy = uploadingKey === `${member.name}:spriteSheetImageUrl`
              return (
                <div
                  key={member.name}
                  className="rounded-2xl border border-studio-border bg-studio-input/60 p-4 space-y-3.5"
                >
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="text-sm font-bold text-studio-text">{member.name}</h3>
                    <span
                      className={`font-mono text-[10px] font-bold tracking-wider ${
                        member.role === 'LEAD' ? 'text-studio-orange' : 'text-studio-muted'
                      }`}
                    >
                      {t(`approval.roles.${member.role}`)}
                    </span>
                  </div>

                  <p className="text-xs text-studio-muted leading-relaxed">
                    {member.description}
                  </p>

                  {/* Two Separate Reference Image Slots */}
                  <div className="grid grid-cols-2 gap-3 pt-1">
                    {/* 1. Character Reference Image */}
                    <div className="space-y-1.5">
                      <span className="block text-[10px] font-semibold text-studio-muted uppercase tracking-wider">
                        Character Reference Image
                      </span>
                      <div className="relative aspect-square rounded-xl border border-studio-border bg-studio-card overflow-hidden group">
                        {member.referenceImageUrl ? (
                          <button
                            type="button"
                            onClick={() =>
                              setPreviewModal({
                                open: true,
                                imageUrl: member.referenceImageUrl,
                                characterName: member.name,
                                imageType: 'Character Reference Image',
                              })
                            }
                            aria-label={`Preview ${member.name} Character Reference Image`}
                            className="w-full h-full block cursor-zoom-in focus:outline-none focus:ring-2 focus:ring-studio-orange"
                          >
                            <img
                              src={member.referenceImageUrl}
                              alt={`${member.name} Character Reference`}
                              className="w-full h-full object-cover transition-transform duration-200 group-hover:scale-105"
                            />
                            <span className="absolute top-1.5 right-1.5 w-6 h-6 rounded-lg bg-black/65 border border-white/15 flex items-center justify-center text-white opacity-0 group-hover:opacity-100 transition-opacity">
                              <ZoomIn className="w-3.5 h-3.5" />
                            </span>
                          </button>
                        ) : (
                          <div className="w-full h-full flex flex-col items-center justify-center text-center p-2 border-dashed border border-studio-borderStrong rounded-xl text-studio-subtle">
                            <ImagePlus className="w-5 h-5 mb-1 opacity-70" />
                            <span className="text-[10px]">No reference</span>
                          </div>
                        )}
                      </div>
                      <label
                        className={`w-full inline-flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-studio-border bg-studio-card hover:border-studio-orange text-[11px] font-medium text-studio-text cursor-pointer transition-colors ${
                          refBusy ? 'opacity-50 pointer-events-none' : ''
                        }`}
                      >
                        <Upload className="w-3 h-3" />
                        {refBusy
                          ? 'Uploading...'
                          : member.referenceImageUrl
                          ? 'Replace'
                          : 'Upload'}
                        <input
                          type="file"
                          accept="image/png,image/jpeg,image/webp,image/gif"
                          className="hidden"
                          disabled={refBusy}
                          onChange={(e) => {
                            handleUploadCharacterRef(
                              member.name,
                              'referenceImageUrl',
                              e.target.files?.[0]
                            )
                            e.target.value = ''
                          }}
                        />
                      </label>
                    </div>

                    {/* 2. Sprite Sheet */}
                    <div className="space-y-1.5">
                      <span className="block text-[10px] font-semibold text-studio-muted uppercase tracking-wider">
                        Sprite Sheet
                      </span>
                      <div className="relative aspect-square rounded-xl border border-studio-border bg-studio-card overflow-hidden group">
                        {member.spriteSheetImageUrl ? (
                          <button
                            type="button"
                            onClick={() =>
                              setPreviewModal({
                                open: true,
                                imageUrl: member.spriteSheetImageUrl,
                                characterName: member.name,
                                imageType: 'Sprite Sheet',
                              })
                            }
                            aria-label={`Preview ${member.name} Sprite Sheet`}
                            className="w-full h-full block cursor-zoom-in focus:outline-none focus:ring-2 focus:ring-studio-orange"
                          >
                            <img
                              src={member.spriteSheetImageUrl}
                              alt={`${member.name} Sprite Sheet`}
                              className="w-full h-full object-cover transition-transform duration-200 group-hover:scale-105"
                            />
                            <span className="absolute top-1.5 right-1.5 w-6 h-6 rounded-lg bg-black/65 border border-white/15 flex items-center justify-center text-white opacity-0 group-hover:opacity-100 transition-opacity">
                              <ZoomIn className="w-3.5 h-3.5" />
                            </span>
                          </button>
                        ) : (
                          <div className="w-full h-full flex flex-col items-center justify-center text-center p-2 border border-dashed border-studio-borderStrong rounded-xl text-studio-subtle">
                            <ImagePlus className="w-5 h-5 mb-1 opacity-70" />
                            <span className="text-[10px]">No sprite sheet</span>
                          </div>
                        )}
                      </div>
                      <label
                        className={`w-full inline-flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-studio-border bg-studio-card hover:border-studio-orange text-[11px] font-medium text-studio-text cursor-pointer transition-colors ${
                          spriteBusy ? 'opacity-50 pointer-events-none' : ''
                        }`}
                      >
                        <Upload className="w-3 h-3" />
                        {spriteBusy
                          ? 'Uploading...'
                          : member.spriteSheetImageUrl
                          ? 'Replace'
                          : 'Upload'}
                        <input
                          type="file"
                          accept="image/png,image/jpeg,image/webp,image/gif"
                          className="hidden"
                          disabled={spriteBusy}
                          onChange={(e) => {
                            handleUploadCharacterRef(
                              member.name,
                              'spriteSheetImageUrl',
                              e.target.files?.[0]
                            )
                            e.target.value = ''
                          }}
                        />
                      </label>
                    </div>
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      </div>

      {/* Lightbox Image Preview Modal */}
      <ImageLightboxModal
        open={lightboxIndex !== null}
        acts={acts}
        activeIndex={lightboxIndex}
        visualStyleLabel={styleLabel}
        onClose={() => setLightboxIndex(null)}
        onSelectIndex={setLightboxIndex}
        onRegenerate={handleGenerateActImage}
        t={t}
      />

      {/* Character Reference / Sprite Sheet Preview Modal */}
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
