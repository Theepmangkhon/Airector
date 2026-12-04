import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ArrowLeft, Captions, Lock, Pause, Play, RefreshCw } from 'lucide-react'
import { useStudio } from '../context/StudioContext'

export default function VideoPlayerPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { films, openUnlockModal, openFeedback, t } = useStudio()

  const film = films.find((f) => f.id === id) || films[0]
  const [ccEnabled, setCcEnabled] = useState(true)
  const [selectedScene, setSelectedScene] = useState(1)
  const [isPlaying, setIsPlaying] = useState(false)
  const [progress, setProgress] = useState(37)
  const [revisionPrompt, setRevisionPrompt] = useState('')

  useEffect(() => {
    if (!isPlaying) return
    const timer = setInterval(() => {
      setProgress((p) => (p >= 100 ? 0 : p + 1))
    }, 600)
    return () => clearInterval(timer)
  }, [isPlaying])

  const scenes = film.scenes || [
    { id: 1, label: 'Scene 1', caption: 'Opening establishing shot.' },
    { id: 2, label: 'Scene 2', caption: 'Character introduction.' },
    { id: 3, label: 'Scene 3', caption: 'Rising action.' },
    { id: 4, label: 'Scene 4', caption: 'Turning point.' },
    { id: 5, label: 'Scene 5', caption: 'Climax sequence.' },
    { id: 6, label: 'Scene 6', caption: 'Final resolution.' },
  ]

  const currentSceneObj = scenes.find((s) => s.id === selectedScene) || scenes[0]

  const handleRegenerateScene = () => {
    if (!revisionPrompt.trim()) {
      openFeedback(
        t('player.revisionQueuedTitle'),
        t('player.revisionQueuedMsg', { scene: selectedScene, title: film.title }),
        t('player.revisionKicker')
      )
      return
    }
    openFeedback(
      t('player.revisionApplyingTitle', { scene: selectedScene }),
      t('player.revisionApplyingMsg', { note: revisionPrompt }),
      t('player.revisionQueuedKicker')
    )
    setRevisionPrompt('')
  }

  return (
    <div className="max-w-[1320px] mx-auto px-4 sm:px-8 pt-7 pb-14">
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
        <span className="text-studio-text">{film.title}</span>
      </div>

      {/* Header Row */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-3xl font-extrabold tracking-tight text-studio-text">
            {film.title}
          </h1>
          {film.status === 'Unlocked' ? (
            <span className="px-3 py-1 rounded-full text-xs font-semibold dark:bg-emerald-500/10 bg-emerald-50 dark:border-emerald-500/40 border-emerald-300 dark:text-emerald-400 text-emerald-700 border">
              {t('player.permanentAccess')}
            </span>
          ) : (
            <button
              type="button"
              onClick={() => openUnlockModal(film)}
              className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-studio-orange/15 border border-studio-orange/60 text-studio-orange hover:bg-studio-orange/25 transition-colors"
            >
              <Lock className="w-3 h-3" />
              {t('player.unlockCost', { cost: film.unlockCost || 120 })}
            </button>
          )}
        </div>

        <div className="flex items-center gap-2.5">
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

      {/* Main Content */}
      <div className="mt-6 grid grid-cols-1 lg:grid-cols-[1.55fr_0.75fr] gap-5 items-start">
        {/* Left Player & Scene Controls */}
        <div className="space-y-4">
          {/* 16:9 Viewport */}
          <div className="studio-card overflow-hidden">
            <div className="relative aspect-video bg-[#040714] flex items-center justify-center group">
              <img
                src={film.thumbnail}
                alt={film.title}
                className={`w-full h-full object-cover transition-all duration-700 ${
                  isPlaying ? 'opacity-75 scale-[1.02]' : 'opacity-40'
                }`}
              />
              <div className="absolute inset-0 bg-gradient-to-t from-[#05091A] via-transparent to-[#05091A]/30" />

              {/* Play / Pause Button */}
              <button
                type="button"
                onClick={() => setIsPlaying((p) => !p)}
                aria-label={isPlaying ? 'Pause video' : 'Play video'}
                className="relative z-10 w-16 h-16 rounded-full bg-studio-orange hover:bg-studio-orangeHover text-[#090C14] flex items-center justify-center shadow-orangeGlow transition-transform active:scale-95"
              >
                {isPlaying ? (
                  <Pause className="w-6 h-6 fill-current" />
                ) : (
                  <Play className="w-6 h-6 fill-current ml-0.5" />
                )}
              </button>

              {/* Subtitles Overlay */}
              {ccEnabled && (
                <div className="absolute bottom-5 left-1/2 -translate-x-1/2 px-4 py-1.5 rounded-lg bg-black/75 border border-white/10 text-xs text-white text-center max-w-[85%]">
                  [{t('player.scenePrefix')} {currentSceneObj.id}] {currentSceneObj.caption}
                </div>
              )}
            </div>

            {/* Scrubber Bar */}
            <div className="px-5 py-3.5 border-t border-studio-border bg-studio-card flex items-center gap-4">
              <span className="font-mono text-xs text-studio-muted shrink-0">
                03:42 / {film.duration}
              </span>
              <input
                type="range"
                min={0}
                max={100}
                value={progress}
                onChange={(e) => setProgress(Number(e.target.value))}
                className="w-full h-1.5 rounded-full accent-studio-orange cursor-pointer bg-studio-track"
              />
              <span className="font-mono text-xs text-studio-muted shrink-0">1080p HD</span>
            </div>
          </div>

          {/* Scene Selector */}
          <div className="studio-card p-5">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3.5">
              <h2 className="text-sm font-bold text-studio-text">{t('player.selectScene')}</h2>
              <span className="font-mono text-[11px] text-studio-muted">
                {t('player.continuityVerified')}
              </span>
            </div>

            <div className="grid grid-cols-3 sm:grid-cols-6 gap-2.5">
              {scenes.map((scene) => {
                const active = selectedScene === scene.id
                return (
                  <button
                    key={scene.id}
                    type="button"
                    onClick={() => {
                      setSelectedScene(scene.id)
                      setProgress(Math.round((scene.id / scenes.length) * 85))
                    }}
                    className={`py-2.5 rounded-xl font-mono text-xs border transition-all ${
                      active
                        ? 'border-studio-orange bg-studio-orange/15 text-studio-orange font-semibold'
                        : 'border-studio-border bg-studio-input text-studio-muted hover:text-studio-text hover:border-studio-borderStrong'
                    }`}
                  >
                    {t('player.scenePrefix')} {scene.id}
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
                className="studio-btn-primary text-xs px-5 py-3 shrink-0"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                {t('player.regenerateScene')}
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
                <span className="text-studio-text font-medium">{film.mode}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-studio-muted">{t('player.visualStyle')}</span>
                <span className="text-studio-text font-medium">
                  {t(`collection.styles.${film.style}`)}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-studio-muted">{t('player.duration')}</span>
                <span className="font-mono text-studio-text">{film.duration}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-studio-muted">{t('player.subtitles')}</span>
                <span className="font-mono text-studio-text">{film.subtitles || 'EN / TH'}</span>
              </div>
            </div>
          </div>

          <div className="studio-card p-5">
            <h2 className="text-sm font-bold text-studio-text mb-3">
              {t('player.storyNegative')}
            </h2>
            <p className="text-xs text-studio-muted leading-relaxed">{film.story}</p>
            <div className="border-t border-studio-border my-4" />
            <div className="text-[11px] text-studio-subtle mb-1">{t('player.negativePrompt')}</div>
            <p className="text-xs text-studio-muted">{film.negativePrompt}</p>
          </div>

          <div className="studio-card p-5">
            <h2 className="text-sm font-bold text-studio-text mb-4">
              {t('player.approvedCast')}
            </h2>
            <div className="space-y-3.5">
              {(film.cast || []).map((member, idx) => (
                <div key={member.name} className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-full border border-studio-border bg-studio-input overflow-hidden shrink-0">
                    <img
                      src={idx === 0 ? film.thumbnail : '/images/emerald-sky.png'}
                      alt={member.name}
                      className="w-full h-full object-cover opacity-80"
                    />
                  </div>
                  <div>
                    <div className="text-xs font-semibold text-studio-text">{member.name}</div>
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
