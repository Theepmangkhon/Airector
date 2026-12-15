import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  ArrowLeft,
  Captions,
  Loader2,
  Maximize2,
  Minimize2,
  Pause,
  Play,
  RefreshCw,
  Volume2,
  VolumeX,
} from 'lucide-react'
import { INITIAL_FILMS } from '../data/airectorData'
import { useStudio } from '../context/StudioContext'
import WorkflowStepper from '../components/WorkflowStepper'
import {
  getGenerationJob,
  getProjectBundle,
  regenerateScene,
  resolveMediaUrl,
} from '../services/storyApi'

const ASPECT_OPTIONS = [
  { id: 'Auto', label: 'Auto' },
  { id: '16:9', label: '16:9' },
  { id: '9:16', label: '9:16' },
  { id: '1:1', label: '1:1' },
]

function formatSeconds(sec) {
  const s = Math.max(0, Math.floor(sec))
  const m = Math.floor(s / 60)
  const r = s % 60
  return `${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`
}

export default function VideoPlayerPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { films, openFeedback, t } = useStudio()

  const playerContainerRef = useRef(null)
  const videoElRef = useRef(null)
  const audioElRef = useRef(null)

  const [bundle, setBundle] = useState(null)
  const [manifest, setManifest] = useState(null)
  const [loading, setLoading] = useState(true)

  // Persistent display preferences (never modifies stored video resolution)
  const [displayAspect, setDisplayAspect] = useState(() => {
    try {
      return localStorage.getItem('airector-player-aspect') || 'Auto'
    } catch {
      return 'Auto'
    }
  })
  const [fitMode, setFitMode] = useState(() => {
    try {
      return localStorage.getItem('airector-player-fit') || 'contain'
    } catch {
      return 'contain'
    }
  })

  const [ccEnabled, setCcEnabled] = useState(true)
  const [selectedSceneIdx, setSelectedSceneIdx] = useState(0)
  const [isPlaying, setIsPlaying] = useState(false)
  const [currentTime, setCurrentTime] = useState(0)
  const [volume, setVolume] = useState(0.75)
  const [muted, setMuted] = useState(false)
  const [isFullscreen, setIsFullscreen] = useState(false)
  const [revisionPrompt, setRevisionPrompt] = useState('')
  const [regenBusy, setRegenBusy] = useState(false)

  useEffect(() => {
    try {
      localStorage.setItem('airector-player-aspect', displayAspect)
      localStorage.setItem('airector-player-fit', fitMode)
    } catch {
      // ignore
    }
  }, [displayAspect, fitMode])

  const loadProject = useCallback(async () => {
    setLoading(true)
    try {
      const data = await getProjectBundle(id)
      setBundle(data)
      const manifestAsset = (data.media_assets || []).find(
        (a) => a.media_type === 'ASSEMBLY_MANIFEST' || (a.media_type === 'FINAL_VIDEO' && a.mime_type === 'application/json')
      )
      if (manifestAsset?.metadata) {
        setManifest(manifestAsset.metadata)
      }
    } catch {
      setBundle(null)
    } finally {
      setLoading(false)
    }
  }, [id])

  useEffect(() => {
    loadProject()
  }, [loadProject])

  // Fallback only if viewing a legacy static demo ID not in DB
  const legacyFilm = useMemo(() => films.find((f) => f.id === id) || null, [films, id])

  const project = bundle?.project
  const scenes = useMemo(() => {
    if (bundle?.scenes?.length) return bundle.scenes
    if (manifest?.scenes?.length) return manifest.scenes
    return (legacyFilm?.scenes || INITIAL_FILMS[0].scenes).map((s, idx) => ({
      scene_id: `legacy-${idx}`,
      scene_number: s.id || idx + 1,
      title: s.label || `Scene ${idx + 1}`,
      scene_description: s.caption || '',
      duration_seconds: 100,
      start_time_seconds: idx * 100,
      image_url: legacyFilm?.thumbnail || '/images/neon-rain-detective.png',
      dialogues: [],
    }))
  }, [bundle, manifest, legacyFilm])

  const totalDuration = useMemo(() => {
    if (manifest?.total_duration_seconds) return manifest.total_duration_seconds
    return scenes.reduce((sum, s) => sum + Number(s.duration_seconds || 60), 0) || 600
  }, [manifest, scenes])

  const mp4Asset = useMemo(
    () => (bundle?.media_assets || []).find((a) => a.media_type === 'FINAL_VIDEO' && a.mime_type === 'video/mp4'),
    [bundle]
  )
  const audioAsset = useMemo(
    () => (bundle?.media_assets || []).find((a) => a.media_type === 'AUDIO'),
    [bundle]
  )

  const videoUrl = resolveMediaUrl(mp4Asset?.file_url || manifest?.video_url)
  const audioUrl = resolveMediaUrl(audioAsset?.file_url || manifest?.audio_url)

  // Determine current active scene based on playback time
  useEffect(() => {
    if (scenes.length === 0) return
    let acc = 0
    for (let i = 0; i < scenes.length; i += 1) {
      const dur = Number(scenes[i].duration_seconds || 60)
      if (currentTime < acc + dur || i === scenes.length - 1) {
        setSelectedSceneIdx(i)
        break
      }
      acc += dur
    }
  }, [currentTime, scenes])

  // Synchronized playback timer when playing manifest/storyboard video (no mp4)
  useEffect(() => {
    if (!isPlaying || videoUrl) return
    const timer = setInterval(() => {
      setCurrentTime((prev) => {
        if (prev + 1 >= totalDuration) {
          setIsPlaying(false)
          return 0
        }
        return prev + 1
      })
    }, 1000)
    return () => clearInterval(timer)
  }, [isPlaying, videoUrl, totalDuration])

  // Sync audio & video element play/pause/volume
  useEffect(() => {
    const v = videoElRef.current
    if (v) {
      v.volume = muted ? 0 : volume
      if (isPlaying) v.play().catch(() => {})
      else v.pause()
    }
    const a = audioElRef.current
    if (a) {
      a.volume = muted ? 0 : volume
      if (isPlaying) a.play().catch(() => {})
      else a.pause()
    }
  }, [isPlaying, volume, muted])

  useEffect(() => {
    const onFsChange = () => setIsFullscreen(Boolean(document.fullscreenElement))
    document.addEventListener('fullscreenchange', onFsChange)
    return () => document.removeEventListener('fullscreenchange', onFsChange)
  }, [])

  const toggleFullscreen = async () => {
    if (!playerContainerRef.current) return
    if (document.fullscreenElement) {
      await document.exitFullscreen()
    } else {
      await playerContainerRef.current.requestFullscreen()
    }
  }

  const jumpToScene = (idx) => {
    setSelectedSceneIdx(idx)
    let start = 0
    for (let i = 0; i < idx; i += 1) {
      start += Number(scenes[i]?.duration_seconds || 60)
    }
    setCurrentTime(start)
    if (videoElRef.current) {
      videoElRef.current.currentTime = start
    }
  }

  const handleRegenerateScene = async () => {
    const currentScene = scenes[selectedSceneIdx]
    if (!bundle?.project || !currentScene?.scene_id || currentScene.scene_id.startsWith('legacy-')) {
      openFeedback(
        t('player.revisionQueuedTitle'),
        t('player.revisionQueuedMsg', { scene: selectedSceneIdx + 1, title: title }),
        t('player.revisionKicker')
      )
      return
    }
    setRegenBusy(true)
    try {
      const res = await regenerateScene(bundle.project.project_id, currentScene.scene_id, revisionPrompt)
      setRevisionPrompt('')
      const jobId = res.job?.job_id
      if (jobId) {
        for (let i = 0; i < 20; i += 1) {
          await new Promise((r) => setTimeout(r, 1500))
          const jr = await getGenerationJob(jobId)
          if (jr.job.job_status === 'COMPLETED') {
            await loadProject()
            openFeedback('Scene Regenerated', `Scene ${currentScene.scene_number} updated.`, 'SCENE REVISION')
            break
          }
          if (jr.job.job_status === 'FAILED') {
            openFeedback('Scene Revision Failed', jr.job.error_message, 'ERROR')
            break
          }
        }
      }
    } catch (err) {
      openFeedback('Revision Error', err.message, 'ERROR')
    } finally {
      setRegenBusy(false)
    }
  }

  if (loading) {
    return (
      <div className="max-w-[1320px] mx-auto px-4 sm:px-8 py-16 flex items-center justify-center gap-3 text-studio-muted">
        <Loader2 className="w-5 h-5 animate-spin text-studio-orange" />
        Loading video player...
      </div>
    )
  }

  const title = project?.project_name || legacyFilm?.title || 'AI Short Film'
  const visualStyle = project?.visual_style || legacyFilm?.style || 'Cinematic'
  const mode = project?.generation_mode || legacyFilm?.mode || 'Text to Video'
  const storyText = bundle?.story?.synopsis || project?.user_prompt || legacyFilm?.story || ''
  const negativeText = project?.negative_prompt || legacyFilm?.negativePrompt || ''
  const castList = bundle?.characters || legacyFilm?.cast || []
  const subtitlesAllowed = project ? Boolean(project.subtitle_enabled) : true

  const effectiveAspect =
    displayAspect === 'Auto' ? project?.aspect_ratio || '16:9' : displayAspect

  const aspectContainerClass =
    effectiveAspect === '9:16'
      ? 'aspect-[9/16] max-w-[400px] mx-auto'
      : effectiveAspect === '1:1'
      ? 'aspect-square max-w-[560px] mx-auto'
      : 'aspect-video w-full'

  const currentScene = scenes[selectedSceneIdx] || scenes[0]
  const currentPoster =
    resolveMediaUrl(currentScene?.image_url) ||
    resolveMediaUrl(project?.thumbnail_url) ||
    legacyFilm?.thumbnail ||
    '/images/neon-rain-detective.png'

  const currentCaption =
    currentScene?.dialogues?.length > 0
      ? `${currentScene.dialogues[0].character_name}: ${currentScene.dialogues[0].dialogue_text}`
      : currentScene?.scene_description || currentScene?.title || ''

  return (
    <div className="max-w-[1340px] mx-auto px-4 sm:px-8 pt-7 pb-14">
      {/* Breadcrumb */}
      <div className="flex flex-wrap items-center gap-2 text-xs text-studio-muted mb-3">
        <Link to="/" className="hover:text-studio-text transition-colors">
          {t('common.home')}
        </Link>
        <span>/</span>
        <Link to="/collection" className="hover:text-studio-text transition-colors">
          {t('nav.collection')}
        </Link>
        <span>/</span>
        <span className="text-studio-text">{title}</span>
      </div>

      {/* Header Row */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-3xl font-extrabold tracking-tight text-studio-text">{title}</h1>
          <span className="px-3 py-1 rounded-full text-xs font-semibold dark:bg-emerald-500/10 bg-emerald-50 dark:border-emerald-500/40 border-emerald-300 dark:text-emerald-400 text-emerald-700 border">
            {project?.project_status || t('player.permanentAccess')}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {subtitlesAllowed && (
            <button
              type="button"
              onClick={() => setCcEnabled((p) => !p)}
              className={`studio-btn-secondary text-xs px-3.5 py-2 ${
                ccEnabled ? 'border-studio-borderStrong text-studio-text' : 'text-studio-muted'
              }`}
            >
              <Captions className="w-4 h-4" />
              {ccEnabled ? t('player.ccOn') : t('player.ccOff')}
            </button>
          )}

          <button
            type="button"
            onClick={() => navigate('/collection')}
            className="studio-btn-secondary text-xs px-4 py-2"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            {t('player.backToCollection')}
          </button>
        </div>
      </div>

      {project && (
        <WorkflowStepper
          projectId={project.project_id}
          activeStage="player"
          projectStatus={project.project_status}
          storyApproved={bundle?.story?.approval_status === 'APPROVED'}
          charsApproved={bundle?.characters?.every((c) => c.approval_status === 'APPROVED')}
          hasScenes={scenes.length > 0}
        />
      )}

      {/* Main Content */}
      <div className="mt-6 grid grid-cols-1 lg:grid-cols-[1.55fr_0.75fr] gap-5 items-start">
        <div className="space-y-4">
          {/* Responsive Multi-Aspect Player */}
          <div ref={playerContainerRef} className="studio-card overflow-hidden">
            {/* Aspect & Fit Display Toolbar */}
            <div className="px-4 py-2.5 border-b border-studio-border flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-1.5">
                <span className="text-studio-muted mr-1">Display Ratio:</span>
                {ASPECT_OPTIONS.map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => setDisplayAspect(opt.id)}
                    className={`px-2.5 py-1 rounded-lg font-mono text-[11px] border transition-colors ${
                      displayAspect === opt.id
                        ? 'border-studio-orange bg-studio-orange/15 text-studio-orange font-semibold'
                        : 'border-studio-border bg-studio-input text-studio-muted hover:text-studio-text'
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>

              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => setFitMode((f) => (f === 'contain' ? 'cover' : 'contain'))}
                  className="px-2.5 py-1 rounded-lg border border-studio-border bg-studio-input text-[11px] text-studio-muted hover:text-studio-text"
                  title="Switch between Contain (no crop) and Cover"
                >
                  Fit: {fitMode === 'contain' ? 'Contain' : 'Cover'}
                </button>
                <button
                  type="button"
                  onClick={toggleFullscreen}
                  aria-label="Fullscreen"
                  className="p-1.5 rounded-lg border border-studio-border bg-studio-input text-studio-muted hover:text-studio-text"
                >
                  {isFullscreen ? <Minimize2 className="w-3.5 h-3.5" /> : <Maximize2 className="w-3.5 h-3.5" />}
                </button>
              </div>
            </div>

            {/* Viewport preserving aspect ratio without stretching */}
            <div className="bg-[#040714] p-2 sm:p-3 flex items-center justify-center">
              <div
                className={`relative overflow-hidden rounded-xl bg-black flex items-center justify-center max-h-[70vh] ${aspectContainerClass}`}
              >
                {videoUrl ? (
                  <video
                    ref={videoElRef}
                    src={videoUrl}
                    poster={currentPoster}
                    onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
                    onEnded={() => setIsPlaying(false)}
                    className={`w-full h-full ${
                      fitMode === 'contain' ? 'object-contain' : 'object-cover'
                    }`}
                  />
                ) : (
                  <img
                    src={currentPoster}
                    alt={currentScene?.title || title}
                    className={`w-full h-full transition-all duration-700 ${
                      fitMode === 'contain' ? 'object-contain' : 'object-cover'
                    } ${isPlaying ? 'opacity-90' : 'opacity-70'}`}
                  />
                )}

                {audioUrl && <audio ref={audioElRef} src={audioUrl} loop />}

                <button
                  type="button"
                  onClick={() => setIsPlaying((p) => !p)}
                  aria-label={isPlaying ? 'Pause video' : 'Play video'}
                  className="absolute z-10 w-16 h-16 rounded-full bg-studio-orange/95 hover:bg-studio-orange text-[#090C14] flex items-center justify-center shadow-orangeGlow transition-transform active:scale-95"
                >
                  {isPlaying ? (
                    <Pause className="w-6 h-6 fill-current" />
                  ) : (
                    <Play className="w-6 h-6 fill-current ml-0.5" />
                  )}
                </button>

                {subtitlesAllowed && ccEnabled && currentCaption && (
                  <div className="absolute bottom-4 left-1/2 -translate-x-1/2 px-4 py-1.5 rounded-lg bg-black/80 border border-white/10 text-xs text-white text-center max-w-[90%]">
                    [{t('player.scenePrefix')} {currentScene?.scene_number || selectedSceneIdx + 1}] {currentCaption}
                  </div>
                )}
              </div>
            </div>

            {/* Playback Controls Bar */}
            <div className="px-4 sm:px-5 py-3.5 border-t border-studio-border bg-studio-card flex flex-wrap items-center gap-3 sm:gap-4">
              <button
                type="button"
                onClick={() => setIsPlaying((p) => !p)}
                className="text-studio-text hover:text-studio-orange"
              >
                {isPlaying ? <Pause className="w-4 h-4" /> : <Play className="w-4 h-4" />}
              </button>

              <span className="font-mono text-xs text-studio-muted shrink-0">
                {formatSeconds(currentTime)} / {formatSeconds(totalDuration)}
              </span>

              <input
                type="range"
                min={0}
                max={totalDuration}
                value={Math.min(currentTime, totalDuration)}
                onChange={(e) => {
                  const next = Number(e.target.value)
                  setCurrentTime(next)
                  if (videoElRef.current) videoElRef.current.currentTime = next
                }}
                className="flex-1 min-w-[120px] h-1.5 rounded-full accent-studio-orange cursor-pointer bg-studio-track"
              />

              <div className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  onClick={() => setMuted((m) => !m)}
                  className="text-studio-muted hover:text-studio-text"
                >
                  {muted || volume === 0 ? (
                    <VolumeX className="w-4 h-4" />
                  ) : (
                    <Volume2 className="w-4 h-4" />
                  )}
                </button>
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.05}
                  value={muted ? 0 : volume}
                  onChange={(e) => {
                    setMuted(false)
                    setVolume(Number(e.target.value))
                  }}
                  className="w-16 h-1 rounded-full accent-studio-orange cursor-pointer bg-studio-track"
                />
              </div>

              <span className="font-mono text-xs text-studio-muted shrink-0">
                {effectiveAspect} · 1080p
              </span>
            </div>
          </div>

          {/* Scene Selector */}
          <div className="studio-card p-5">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3.5">
              <h2 className="text-sm font-bold text-studio-text">{t('player.selectScene')}</h2>
              <span className="font-mono text-[11px] text-studio-muted">
                {scenes.length} Scenes · {formatSeconds(totalDuration)}
              </span>
            </div>

            <div className="grid grid-cols-3 sm:grid-cols-6 gap-2.5">
              {scenes.map((scene, idx) => {
                const active = selectedSceneIdx === idx
                return (
                  <button
                    key={scene.scene_id || idx}
                    type="button"
                    onClick={() => jumpToScene(idx)}
                    className={`py-2.5 rounded-xl font-mono text-xs border transition-all ${
                      active
                        ? 'border-studio-orange bg-studio-orange/15 text-studio-orange font-semibold'
                        : 'border-studio-border bg-studio-input text-studio-muted hover:text-studio-text hover:border-studio-borderStrong'
                    }`}
                  >
                    {t('player.scenePrefix')} {scene.scene_number || idx + 1}
                  </button>
                )
              })}
            </div>
          </div>

          {/* Request Revision */}
          <div className="studio-card p-5">
            <h2 className="text-sm font-bold text-studio-text mb-3.5">
              {t('player.requestRevision')}
            </h2>
            <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3">
              <input
                type="text"
                value={revisionPrompt}
                onChange={(e) => setRevisionPrompt(e.target.value)}
                placeholder={t('player.revisionPlaceholder')}
                className="studio-input text-xs flex-1"
              />
              <button
                type="button"
                onClick={handleRegenerateScene}
                disabled={regenBusy}
                className="studio-btn-primary text-xs px-5 py-3 shrink-0"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${regenBusy ? 'animate-spin' : ''}`} />
                {regenBusy ? 'Regenerating...' : t('player.regenerateScene')}
              </button>
            </div>
          </div>
        </div>

        {/* Right Column Metadata */}
        <div className="space-y-4">
          <div className="studio-card p-5">
            <h2 className="text-sm font-bold text-studio-text mb-4">
              {t('player.projectMetadata')}
            </h2>
            <div className="space-y-3 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-studio-muted">{t('player.mode')}</span>
                <span className="text-studio-text font-medium">{mode}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-studio-muted">{t('player.visualStyle')}</span>
                <span className="text-studio-text font-medium">{visualStyle}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-studio-muted">{t('player.duration')}</span>
                <span className="font-mono text-studio-text">{formatSeconds(totalDuration)}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-studio-muted">{t('player.subtitles')}</span>
                <span className="font-mono text-studio-text">
                  {subtitlesAllowed ? 'Enabled (VTT)' : 'Disabled'}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-studio-muted">Music</span>
                <span className="font-mono text-studio-text">
                  {project ? (project.music_enabled ? 'Enabled' : 'Disabled') : 'Enabled'}
                </span>
              </div>
            </div>
          </div>

          <div className="studio-card p-5">
            <h2 className="text-sm font-bold text-studio-text mb-3">
              {t('player.storyNegative')}
            </h2>
            <p className="text-xs text-studio-muted leading-relaxed">{storyText}</p>
            {negativeText && (
              <>
                <div className="border-t border-studio-border my-4" />
                <div className="text-[11px] text-studio-subtle mb-1">
                  {t('player.negativePrompt')}
                </div>
                <p className="text-xs text-studio-muted">{negativeText}</p>
              </>
            )}
          </div>

          <div className="studio-card p-5">
            <h2 className="text-sm font-bold text-studio-text mb-4">
              {t('player.approvedCast')}
            </h2>
            <div className="space-y-3.5">
              {castList.map((member, idx) => (
                <div key={member.character_id || member.name || idx} className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-full border border-studio-border bg-studio-input overflow-hidden shrink-0">
                    <img
                      src={resolveMediaUrl(member.reference_image_url) || currentPoster}
                      alt={member.character_name || member.name}
                      className="w-full h-full object-cover opacity-85"
                    />
                  </div>
                  <div>
                    <div className="text-xs font-semibold text-studio-text">
                      {member.character_name || member.name}
                    </div>
                    <div className="text-[11px] text-studio-muted">
                      {member.roleSubtitle || member.role}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
