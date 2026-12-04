import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowRight, FileText, Image as ImageIcon, Zap } from 'lucide-react'
import { REMIX_PROMPTS } from '../data/airectorData'
import { useStudio } from '../context/StudioContext'

export default function HomePage() {
  const navigate = useNavigate()
  const { draftProject, createOrUpdateDraftProject, t } = useStudio()
  const [promptIndex, setPromptIndex] = useState(0)
  const [promptText, setPromptText] = useState(REMIX_PROMPTS[0])

  const handleRemix = () => {
    const nextIdx = (promptIndex + 1) % REMIX_PROMPTS.length
    setPromptIndex(nextIdx)
    setPromptText(REMIX_PROMPTS[nextIdx])
  }

  const goToTextToVideo = () => {
    createOrUpdateDraftProject({
      mode: 'Text to Video',
      story: promptText || draftProject.story,
    })
    navigate('/create/text-to-video')
  }

  const storySteps = [
    {
      num: '01',
      title: t('home.step1Title'),
      desc: t('home.step1Desc'),
      to: '/create/text-to-video',
    },
    {
      num: '02',
      title: t('home.step2Title'),
      desc: t('home.step2Desc'),
      to: '/create/image-to-video',
    },
    {
      num: '03',
      title: t('home.step3Title'),
      desc: t('home.step3Desc'),
      to: '/create/flash',
    },
  ]

  return (
    <div className="max-w-[1320px] mx-auto px-4 sm:px-8 pt-10 pb-16">
      {/* Hero Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-[1.22fr_0.98fr] gap-8 items-start">
        {/* Left Hero & Prompt Composer */}
        <div>
          <div className="text-[11px] font-bold tracking-[0.14em] uppercase text-studio-orange">
            {t('home.eyebrow')}
          </div>
          <h1 className="mt-3 text-4xl sm:text-[42px] font-extrabold tracking-tight leading-[1.12] text-studio-text max-w-[560px]">
            {t('home.headline')}
          </h1>
          <p className="mt-3 text-sm text-studio-muted">{t('home.subtitle')}</p>

          {/* Composer Card */}
          <div className="mt-7 studio-card p-4 sm:p-5">
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  onClick={goToTextToVideo}
                  className="inline-flex items-center gap-2 bg-studio-orange hover:bg-studio-orangeHover text-[#090C14] font-semibold text-xs px-3.5 py-2 rounded-lg transition-colors"
                >
                  <FileText className="w-3.5 h-3.5 stroke-[2.3]" />
                  {t('home.textToVideo')}
                </button>
                <span className="text-xs text-studio-muted">{t('home.startWithStory')}</span>
              </div>
              <span className="font-mono text-[11px] text-studio-subtle hidden sm:inline">
                {t('home.aspectDirector')}
              </span>
            </div>

            <div className="border-t border-studio-border my-3.5" />

            <textarea
              rows={3}
              value={promptText}
              onChange={(e) => setPromptText(e.target.value)}
              placeholder={t('home.promptPlaceholder')}
              className="w-full bg-transparent text-sm text-studio-text placeholder:text-studio-subtle resize-none focus:outline-none leading-relaxed"
            />

            <div className="border-t border-studio-border my-3.5" />

            <div className="flex items-center justify-between gap-3">
              <span className="text-xs text-studio-subtle">{t('home.ideaPerspective')}</span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={handleRemix}
                  className="inline-flex items-center gap-2 bg-studio-orange hover:bg-studio-orangeHover text-[#090C14] font-semibold text-xs px-4 py-2 rounded-lg transition-colors"
                >
                  {t('home.remix')}
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          </div>

          {/* Alternative Starting Points */}
          <div className="mt-5 flex flex-wrap items-center gap-3">
            <span className="text-xs text-studio-subtle">{t('home.tryAnother')}</span>
            <button
              type="button"
              onClick={() => navigate('/create/image-to-video')}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-studio-card border border-studio-border hover:border-studio-borderStrong text-xs font-medium text-studio-text transition-colors"
            >
              <ImageIcon className="w-3.5 h-3.5 text-studio-orange" />
              {t('home.imageToVideo')}
            </button>
            <button
              type="button"
              onClick={() => navigate('/create/flash')}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-studio-card border border-studio-border hover:border-studio-borderStrong text-xs font-medium text-studio-text transition-colors"
            >
              <Zap className="w-3.5 h-3.5 text-studio-orange" />
              {t('home.flashGenerate')}
            </button>
          </div>
        </div>

        {/* Right Bento Visual Showcase */}
        <div className="grid grid-cols-2 gap-4">
          <div className="space-y-4">
            <button
              type="button"
              onClick={() => navigate('/player/neon-rain-detective')}
              className="group relative w-full h-[270px] rounded-2xl bg-studio-card border border-studio-border overflow-hidden text-left hover:border-studio-borderStrong transition-all"
            >
              <img
                src="/images/neon-rain-detective.png"
                alt="Neon Rain Detective"
                className="w-full h-full object-cover dark:opacity-30 opacity-85 group-hover:opacity-100 dark:group-hover:opacity-55 group-hover:scale-105 transition-all duration-500"
              />
              <div className="absolute inset-0 bg-gradient-to-t dark:from-studio-card from-black/25 via-transparent to-transparent" />
            </button>

            <div className="rounded-2xl bg-studio-card border border-studio-border p-5 min-h-[150px] flex flex-col justify-center">
              <h3 className="text-lg font-bold leading-snug text-studio-text">
                {t('home.greatFilmTitle')}
              </h3>
              <p className="mt-2 text-xs text-studio-subtle">{t('home.madeOfImagination')}</p>
            </div>
          </div>

          <div className="space-y-4">
            <button
              type="button"
              onClick={() => navigate('/player/sakura-bridge-chronicles')}
              className="group relative w-full h-[205px] rounded-2xl bg-studio-card border border-studio-border overflow-hidden text-left hover:border-studio-borderStrong transition-all"
            >
              <img
                src="/images/sakura-bridge.png"
                alt="Sakura Bridge Chronicles"
                className="w-full h-full object-cover dark:opacity-30 opacity-85 group-hover:opacity-100 dark:group-hover:opacity-55 group-hover:scale-105 transition-all duration-500"
              />
              <div className="absolute inset-0 bg-gradient-to-t dark:from-studio-card from-black/25 via-transparent to-transparent" />
            </button>

            <button
              type="button"
              onClick={() => navigate('/player/clockwork-lantern')}
              className="group relative w-full h-[215px] rounded-2xl bg-studio-card border border-studio-border overflow-hidden text-left hover:border-studio-borderStrong transition-all"
            >
              <img
                src="/images/clockwork-lantern.png"
                alt="Clockwork Lantern"
                className="w-full h-full object-cover dark:opacity-30 opacity-85 group-hover:opacity-100 dark:group-hover:opacity-55 group-hover:scale-105 transition-all duration-500"
              />
              <div className="absolute inset-0 bg-gradient-to-t dark:from-studio-card from-black/25 via-transparent to-transparent" />
            </button>
          </div>
        </div>
      </div>

      {/* Make it your story */}
      <section className="mt-12 pt-8 border-t border-studio-border">
        <h2 className="text-lg font-bold text-studio-text tracking-tight">
          {t('home.makeItYourStory')}
        </h2>

        <div className="mt-5 grid grid-cols-1 md:grid-cols-3 gap-4">
          {storySteps.map((step) => (
            <button
              key={step.num}
              type="button"
              onClick={() => navigate(step.to)}
              className="studio-card p-5 text-left hover:border-studio-borderStrong hover:bg-studio-elevated/40 transition-all group"
            >
              <div className="flex items-start gap-4">
                <span className="font-mono text-sm font-bold text-studio-orange pt-0.5">
                  {step.num}
                </span>
                <div>
                  <h3 className="text-sm font-semibold text-studio-text group-hover:text-studio-orange transition-colors">
                    {step.title}
                  </h3>
                  <p className="mt-1 text-xs text-studio-muted leading-relaxed">{step.desc}</p>
                </div>
              </div>
            </button>
          ))}
        </div>
      </section>
    </div>
  )
}
