import { useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ArrowRight, ChevronDown, Shuffle, Upload, Zap } from 'lucide-react'
import { FLASH_SURPRISE_SEEDS } from '../data/airectorData'
import { useStudio } from '../context/StudioContext'
import { generateStory } from '../services/storyApi'
const MODEL_CATEGORIES = ['3D Cartoon', 'Niji Style', 'Cinematic Style', '2D Cartoon', 'Other']
const FLASH_STYLES = ['3D Cartoon', 'Niji Style', 'Cinematic Style', '2D Cartoon']
const FLASH_GENRES = ['Sci-Fi Adventure', 'Mystery Noir', 'Heartwarming', 'Action']
const LENGTH_OPTIONS = ['10 Minute', '30 Minute', '60 Minute']
const CAMERA_MOTIONS = ['Auto', 'Pan', 'Zoom in']
const MOTION_STRENGTHS = ['Subtle', 'Balanced', 'Dynamic']

export default function CreateStudioPage() {
  const { mode } = useParams()
  const navigate = useNavigate()
  const fileInputRef = useRef(null)
  const {
    draftProject,
    createOrUpdateDraftProject,
    generatedStory,
    setGeneratedStory,
    t
  } = useStudio()

  const activeTab =
    mode === 'image-to-video'
      ? 'Image to Video'
      : mode === 'flash'
      ? 'Flash Generate'
      : 'Text to Video'

  const [motionPrompt, setMotionPrompt] = useState(
    'A gentle breeze moves her hair as the camera slowly pushes in across the lantern-lit bridge. Soft cinematic light. Keep the character and composition consistent.'
  )
  const [imageNegative, setImageNegative] = useState(
    'Distortion, flickering, sudden camera movements'
  )
  const [sortBy, setSortBy] = useState('Latest')
  const [surpriseIdx, setSurpriseIdx] = useState(0)
  const [isGenerating, setIsGenerating] = useState(false)
  const [generationError, setGenerationError] = useState('')
  const switchTab = (tab) => {
    createOrUpdateDraftProject({ mode: tab })
    if (tab === 'Text to Video') navigate('/create/text-to-video')
    else if (tab === 'Image to Video') navigate('/create/image-to-video')
    else navigate('/create/flash')
  }

  const handleImageUpload = (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    const url = URL.createObjectURL(file)
    createOrUpdateDraftProject({ sourceImage: url })
  }

  const handleSurprise = () => {
    const nextIdx = (surpriseIdx + 1) % FLASH_SURPRISE_SEEDS.length
    setSurpriseIdx(nextIdx)
    createOrUpdateDraftProject({ flashSeed: FLASH_SURPRISE_SEEDS[nextIdx] })
  }

  const handleGenerate = async () => {
    try {
      // 1. เริ่มสถานะกำลังสร้าง
      setIsGenerating(true)
      setGenerationError('')

      // 2. บันทึกโหมดการสร้าง
      createOrUpdateDraftProject({ mode: activeTab })

      // 3. เตรียม Keywords
      const keywords = [
        ...draftProject.keywords
          .split(',')
          .map((item) => item.trim())
          .filter(Boolean),

        ...(activeTab === 'Flash Generate'
          ? [draftProject.flashGenre]
          : [])
      ].filter(Boolean)

      // 4. เลือก Prompt ตามโหมด
      const prompt = activeTab === 'Flash Generate'
        ? draftProject.flashSeed
        : draftProject.story

      // 5. เตรียมข้อมูลส่งไป Backend
      const payload = {
        keywords: keywords.length > 0 ? keywords : ['Drama'],
        main_character: {
          description: draftProject.mainCharacter
        },
        prompt: prompt || 'Create an interesting short film story.',
        negative_prompt: draftProject.negativePrompt || ''
      }

      // 6. เรียก Gemini API
      const result = await generateStory(payload)

      // 7. เก็บผลลัพธ์จาก AI ใน Context
      setGeneratedStory(result)

      // 8. ไปหน้า Approval เมื่อสำเร็จ
      navigate('/create/approval')

    } catch (error) {
      console.error('Story Generation Error:', error)

      setGenerationError(
        error.message || 'Unable to generate story. Please try again.'
      )

    } finally {
      setIsGenerating(false)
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
      <h1 className="text-3xl font-extrabold tracking-tight text-studio-text">
        {headerMeta.title}
      </h1>
      <p className="mt-1.5 text-sm text-studio-muted">{headerMeta.subtitle}</p>

      {/* Mode Switcher Bar */}
      <div className="mt-6 studio-card px-2.5 py-2 flex flex-wrap items-center justify-between gap-3">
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
        </div>

        <span className="font-mono text-[11px] tracking-[0.16em] text-studio-subtle pr-3 hidden sm:inline">
          {t('create.studioTag')}
        </span>
      </div>

      {/* Main Two-Column Studio Workspace */}
      <div className="mt-5 grid grid-cols-1 lg:grid-cols-[360px_1fr] gap-5 items-start">
        {/* LEFT PANEL */}
        {activeTab === 'Text to Video' && (
          <div className="studio-card p-5 space-y-5">
            <h2 className="text-base font-bold text-studio-text">{t('create.videoSettings')}</h2>

            <div>
              <label className="block text-xs font-medium text-studio-muted mb-2.5">
                {t('create.modelCategory')}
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
                <label className="text-xs font-medium text-studio-muted">
                  {t('create.lengthOfVideo')}
                </label>
                <span className="font-mono text-[11px] text-studio-subtle">
                  {t('create.maxLimit')}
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
                {t('create.mainCharacter')}
              </label>
              <textarea
                rows={2}
                value={draftProject.mainCharacter}
                onChange={(e) => createOrUpdateDraftProject({ mainCharacter: e.target.value })}
                className="studio-input resize-none text-xs leading-relaxed"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-studio-muted mb-2">
                {t('create.keywords')}
              </label>
              <input
                type="text"
                value={draftProject.keywords}
                onChange={(e) => createOrUpdateDraftProject({ keywords: e.target.value })}
                className="studio-input text-xs"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-studio-muted mb-2.5">
                {t('create.advance')}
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

        {activeTab === 'Image to Video' && (
          <div className="studio-card p-5 space-y-5">
            <div>
              <h2 className="text-base font-bold text-studio-text">{t('create.sourceImage')}</h2>
              <p className="text-xs text-studio-muted mt-1">{t('create.sourceImageSub')}</p>
            </div>

            <div className="relative rounded-xl border border-studio-border bg-studio-input overflow-hidden h-[195px] group">
              <img
                src={draftProject.sourceImage || '/images/sakura-bridge.png'}
                alt="Source frame"
                className="w-full h-full object-cover dark:opacity-55 opacity-90 dark:group-hover:opacity-75 group-hover:opacity-100 transition-opacity"
              />
              <span className="absolute top-2.5 left-2.5 font-mono text-[10px] font-semibold tracking-wider uppercase px-2 py-1 rounded bg-[#05091A]/85 border border-white/15 text-white">
                {t('create.sampleImage')}
              </span>
            </div>

            <div>
              <input
                ref={fileInputRef}
                type="file"
                accept="image/png,image/jpeg,image/webp"
                onChange={handleImageUpload}
                className="hidden"
              />
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="studio-btn-secondary w-full py-2.5 text-xs"
              >
                <Upload className="w-3.5 h-3.5" />
                {t('create.uploadReplace')}
              </button>
              <p className="text-center text-[11px] text-studio-subtle mt-2">
                {t('create.uploadHint')}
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
                <button type="button" onClick={handleGenerate}disabled={isGenerating} className="studio-btn-primary px-5">
                  {isGenerating ? 'Generating...' : 'Generate'}
                  <ArrowRight className="w-4 h-4" />
                </button>
                {generationError && (
                  <p className="text-xs text-red-400 mt-2">
                    {generationError}
                  </p>
                )}
              </div>

              <div className="studio-card p-5">
                <div className="flex items-center justify-between mb-4">
                  <h3 className="text-sm font-bold text-studio-text">
                    {t('create.yourCreations')}
                  </h3>
                  <button
                    type="button"
                    onClick={() =>
                      setSortBy((prev) => (prev === 'Latest' ? 'Oldest' : 'Latest'))
                    }
                    className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border border-studio-border bg-studio-input text-[11px] text-studio-muted hover:text-studio-text"
                  >
                    {t('create.sortBy')} ·{' '}
                    {sortBy === 'Latest' ? t('create.latest') : t('create.oldest')}
                    <ChevronDown className="w-3 h-3" />
                  </button>
                </div>

                <div className="rounded-xl border border-dashed border-studio-borderStrong bg-studio-input/60 p-5 flex flex-col sm:flex-row items-center gap-5">
                  <div className="w-[165px] h-[94px] rounded-xl border border-studio-border bg-studio-card flex flex-col items-center justify-center shrink-0">
                    <span className="font-mono text-base font-bold text-studio-text">16:9</span>
                    <span className="font-mono text-[9px] tracking-widest text-studio-subtle mt-1">
                      {t('create.videoPreview')}
                    </span>
                  </div>
                  <div>
                    <div className="text-sm font-semibold text-studio-text">
                      {t('create.nextStoryTitle')}
                    </div>
                    <p className="text-xs text-studio-muted mt-1">{t('create.nextStoryDesc')}</p>
                    <p className="text-[11px] text-studio-subtle mt-2">
                      {t('create.noVideosSession')}
                    </p>
                  </div>
                </div>
              </div>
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
                <button type="button" onClick={handleGenerate}disabled={isGenerating} className="studio-btn-primary px-5">
                  {isGenerating ? 'Generating...' : 'Generate'}
                  <ArrowRight className="w-4 h-4" />
                </button>
                {generationError && (
                  <p className="text-xs text-red-400 mt-2">
                    {generationError}
                  </p>
                )}
              </div>

              <div className="studio-card p-5">
                <div className="flex items-center justify-between mb-4">
                  <h3 className="text-sm font-bold text-studio-text">
                    {t('create.yourCreations')}
                  </h3>
                  <button
                    type="button"
                    onClick={() =>
                      setSortBy((prev) => (prev === 'Latest' ? 'Oldest' : 'Latest'))
                    }
                    className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border border-studio-border bg-studio-input text-[11px] text-studio-muted hover:text-studio-text"
                  >
                    {t('create.sortBy')} ·{' '}
                    {sortBy === 'Latest' ? t('create.latest') : t('create.oldest')}
                    <ChevronDown className="w-3 h-3" />
                  </button>
                </div>

                <div className="rounded-xl border border-dashed border-studio-borderStrong bg-studio-input/60 p-5 flex flex-col sm:flex-row items-center gap-5">
                  <div className="w-[165px] h-[94px] rounded-xl border border-studio-border bg-studio-card flex flex-col items-center justify-center shrink-0">
                    <span className="font-mono text-base font-bold text-studio-text">16:9</span>
                    <span className="font-mono text-[9px] tracking-widest text-studio-subtle mt-1">
                      {t('create.motionPreview')}
                    </span>
                  </div>
                  <div>
                    <div className="text-sm font-semibold text-studio-text">
                      {t('create.imageReadyTitle')}
                    </div>
                    <p className="text-xs text-studio-muted mt-1">{t('create.imageReadyDesc')}</p>
                    <p className="text-[11px] text-studio-subtle mt-2">
                      {t('create.noVideosYet')}
                    </p>
                  </div>
                </div>
              </div>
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
                <button type="button" onClick={handleGenerate}disabled={isGenerating} className="studio-btn-primary px-5">
                  <Zap className="w-4 h-4 fill-current" />
                  {isGenerating ? 'Generating...' : 'Generate'}
                </button>
                {generationError && (
                  <p className="text-xs text-red-400 mt-2">
                    {generationError}
                  </p>
                )}
              </div>

              <div className="studio-card p-5">
                <h3 className="text-sm font-bold text-studio-text mb-4">
                  {t('create.recentInspirations')}
                </h3>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                  <button
                    type="button"
                    onClick={() => navigate('/player/clockwork-lantern')}
                    className="rounded-xl border border-studio-border bg-studio-input/70 hover:border-studio-borderStrong p-5 text-center transition-all group"
                  >
                    <div className="text-xs font-semibold text-studio-text group-hover:text-studio-orange transition-colors">
                      Clockwork Lantern
                    </div>
                    <div className="text-[11px] text-studio-muted mt-1">
                      {t('create.options.3D Cartoon')} · 10 {t('common.minutes')}
                    </div>
                  </button>

                  <button
                    type="button"
                    onClick={() => navigate('/player/skyline-whiskers')}
                    className="rounded-xl border border-studio-border bg-studio-input/70 hover:border-studio-borderStrong p-5 text-center transition-all group"
                  >
                    <div className="text-xs font-semibold text-studio-text group-hover:text-studio-orange transition-colors">
                      Skyline Whiskers
                    </div>
                    <div className="text-[11px] text-studio-muted mt-1">
                      {t('create.options.2D Cartoon')} · 10 {t('common.minutes')}
                    </div>
                  </button>
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
