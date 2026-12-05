import { createContext, useContext, useEffect, useMemo, useState } from 'react'
import { INITIAL_CARDS, INITIAL_FILMS, INITIAL_TRANSACTIONS } from '../data/airectorData'
import { createTranslator } from '../i18n/translations'

const StudioContext = createContext(null)

export function StudioProvider({ children }) {
  const [theme, setTheme] = useState(() => {
    try {
      return localStorage.getItem('airector-theme') || 'dark'
    } catch {
      return 'dark'
    }
  })

  useEffect(() => {
    const root = document.documentElement
    if (theme === 'light') {
      root.classList.add('light')
      root.classList.remove('dark')
    } else {
      root.classList.add('dark')
      root.classList.remove('light')
    }
    try {
      localStorage.setItem('airector-theme', theme)
    } catch {
      // ignore storage errors
    }
  }, [theme])

  const toggleTheme = () => setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'))

  const [lang, setLang] = useState(() => {
    try {
      return localStorage.getItem('airector-lang') || 'EN'
    } catch {
      return 'EN'
    }
  })

  useEffect(() => {
    document.documentElement.lang = lang === 'TH' ? 'th' : 'en'
    try {
      localStorage.setItem('airector-lang', lang)
    } catch {
      // ignore storage errors
    }
  }, [lang])

  const t = useMemo(() => createTranslator(lang), [lang])
  const [user, setUser] = useState({
    name: 'Narin K.',
    quickMenuName: 'Somchai Jaidee',
    email: 'narin.k@airector.studio',
    quickMenuEmail: 'creator@airector.studio',
    initials: 'NK',
    plan: 'Plus',
    tokens: 1450,
    quotaRemaining: '12 : 35 : 42',
    quotaProgress: 68,
    isAuthenticated: true,
  })

  const [films, setFilms] = useState(INITIAL_FILMS)
  const [transactions, setTransactions] = useState(INITIAL_TRANSACTIONS)
  const [cards, setCards] = useState(INITIAL_CARDS)
  const [promptPayEnabled, setPromptPayEnabled] = useState(false)

  const [preferences, setPreferences] = useState({
    notifyOnRender: true,
    requireApproval: true,
    bilingualSubtitles: false,
  })

  const [connectedAccounts, setConnectedAccounts] = useState({
    google: true,
    facebook: false,
  })

  const [draftProject, setDraftProject] = useState({
    id: 'neon-rain-detective',
    title: 'Neon Rain Detective',
    mode: 'Text to Video',
    style: 'Cinematic Style',
    length: '10 Minute',
    mainCharacter: 'Aria, sharp-eyed investigator in a dark navy trench coat',
    keywords: 'neon rain, noir, midnight Tokyo',
    subtitle: true,
    music: true,
    plotTwist: false,
    story:
      'In a rain-slicked neon district, Detective Aria tracks a rogue data courier across glowing rooftops before uncovering a conspiracy inside the central tower.',
    negativePrompt: 'blurry faces, flickering lights, distorted hands',
    cameraMotion: 'Auto',
    motionStrength: 'Balanced',
    sourceImage: '/images/sakura-bridge.png',
    flashGenre: 'Sci-Fi Adventure',
    flashSeed:
      'A tiny brass clockwork robot discovers a forgotten star-map inside an attic workshop and builds a paper-wing glider to reach the floating lighthouse.',
  })
  const [generatedStory, setGeneratedStory] = useState(null)
  const [unlockModal, setUnlockModal] = useState({ open: false, film: null })
  const [feedbackModal, setFeedbackModal] = useState({
    open: false,
    kicker: '',
    title: '',
    message: '',
  })

  const openFeedback = (
    title = t('modals.previewSavedTitle'),
    message = t('modals.previewSavedMsg'),
    kicker = t('modals.prototypeKicker')
  ) => {
    setFeedbackModal({ open: true, kicker, title, message })
  }

  const closeFeedback = () => setFeedbackModal((prev) => ({ ...prev, open: false }))

  const openUnlockModal = (film) => setUnlockModal({ open: true, film })
  const closeUnlockModal = () => setUnlockModal({ open: false, film: null })

  const confirmUnlockFilm = (filmId) => {
    const target = films.find((f) => f.id === filmId)
    if (!target || target.status === 'Unlocked') {
      closeUnlockModal()
      return
    }
    const cost = target.unlockCost || 120
    if (user.tokens < cost) {
      closeUnlockModal()
      openFeedback(
        t('modals.insufficientTitle'),
        t('modals.insufficientMsg', { cost, title: target.title }),
        t('popover.tokenWallet')
      )
      return
    }
    setUser((prev) => ({ ...prev, tokens: prev.tokens - cost }))
    setFilms((prev) =>
      prev.map((f) => (f.id === filmId ? { ...f, status: 'Unlocked' } : f))
    )
    const txnId = `TXN-${Math.floor(98500 + Math.random() * 400)}`
    setTransactions((prev) => [
      {
        date: '2026-12-04',
        id: txnId,
        description: `Permanent Film Unlock — ${target.title}`,
        method: 'Token Wallet',
        amount: `-${cost} Tokens`,
        amountTone: 'negative',
        type: 'usage',
        status: 'Completed',
      },
      ...prev,
    ])
    closeUnlockModal()
    openFeedback(
      t('modals.filmUnlockedTitle'),
      t('modals.filmUnlockedMsg', { title: target.title }),
      t('modals.unlockConfirmedKicker')
    )
  }

  const topUpTokens = (pkg) => {
    setUser((prev) => ({ ...prev, tokens: prev.tokens + pkg.tokens }))
    const txnId = `TXN-${Math.floor(98500 + Math.random() * 400)}`
    setTransactions((prev) => [
      {
        date: '2026-12-04',
        id: txnId,
        description: `Token Package Top-Up (${pkg.tokens.toLocaleString()} Tokens)`,
        method: promptPayEnabled ? 'PromptPay QR' : 'Visa •••• 4242',
        amount: pkg.price,
        amountTone: 'neutral',
        type: 'payment',
        status: 'Paid',
      },
      ...prev,
    ])
    openFeedback(
      t('modals.tokensAddedTitle', { tokens: pkg.tokens.toLocaleString() }),
      t('modals.tokensAddedMsg', { tokens: pkg.tokens.toLocaleString(), price: pkg.price }),
      t('modals.topUpKicker')
    )
  }

  const switchPlan = (planId) => {
    setUser((prev) => ({ ...prev, plan: planId }))
    openFeedback(
      t('modals.planActiveTitle', { plan: planId }),
      t('modals.planActiveMsg', { plan: planId }),
      t('modals.planUpdatedKicker')
    )
  }

  const addCard = ({ holder, number, expiry, setDefault }) => {
    const cleanDigits = number.replace(/\D/g, '')
    const last4 = cleanDigits.slice(-4) || '4242'
    const brand = cleanDigits.startsWith('5') ? 'MC' : cleanDigits.startsWith('35') ? 'JCB' : 'VISA'
    const newCard = {
      id: `card-${Date.now()}`,
      brand,
      last4,
      expiry: expiry || '08/28',
      holder: holder || user.name,
      isDefault: Boolean(setDefault),
    }
    setCards((prev) => {
      const base = setDefault ? prev.map((c) => ({ ...c, isDefault: false })) : prev
      return [newCard, ...base]
    })
  }

  const setDefaultCard = (cardId) => {
    setCards((prev) => prev.map((c) => ({ ...c, isDefault: c.id === cardId })))
  }

  const removeCard = (cardId) => {
    setCards((prev) => prev.filter((c) => c.id !== cardId))
  }

  const login = (email) => {
    setUser((prev) => ({
      ...prev,
      email: email || prev.email,
      isAuthenticated: true,
    }))
  }

  const register = (name, email) => {
    const trimmed = (name || 'Director').trim()
    const initials = trimmed
      .split(/\s+/)
      .map((s) => s[0])
      .join('')
      .slice(0, 2)
      .toUpperCase()
    setUser((prev) => ({
      ...prev,
      name: trimmed,
      quickMenuName: trimmed,
      email: email || prev.email,
      quickMenuEmail: email || prev.quickMenuEmail,
      initials: initials || 'DR',
      isAuthenticated: true,
    }))
  }

  const logout = () => {
    setUser((prev) => ({ ...prev, isAuthenticated: false }))
  }

  const createOrUpdateDraftProject = (overrides = {}) => {
    setDraftProject((prev) => ({ ...prev, ...overrides }))
  }

  const launchProductionFromDraft = () => {
    const cleanTitle =
      draftProject.title && draftProject.title.trim()
        ? draftProject.title.trim()
        : draftProject.mode === 'Flash Generate'
        ? 'Clockwork Star-Map'
        : 'Neon Rain Detective'

    const newFilmId = `project-${Date.now()}`
    const styleClean = draftProject.style.replace(' Style', '')
    const durationClean = draftProject.length.includes('60')
      ? '60:00'
      : draftProject.length.includes('30')
      ? '30:00'
      : '10:00'

    const newFilm = {
      id: newFilmId,
      title: cleanTitle,
      style: styleClean,
      mode: draftProject.mode,
      duration: durationClean,
      status: 'Rendering',
      progress: 66,
      eta: '~2m 15s left',
      date: 'Rendering',
      thumbnail:
        draftProject.mode === 'Image to Video'
          ? draftProject.sourceImage || '/images/sakura-bridge.png'
          : draftProject.mode === 'Flash Generate'
          ? '/images/clockwork-lantern.png'
          : '/images/neon-rain-detective.png',
      subtitles: 'EN / TH',
      story: draftProject.mode === 'Flash Generate' ? draftProject.flashSeed : draftProject.story,
      negativePrompt: draftProject.negativePrompt,
      acts: INITIAL_FILMS[0].acts,
      cast: INITIAL_FILMS[0].cast,
      scenes: INITIAL_FILMS[0].scenes,
    }

    setFilms((prev) => [newFilm, ...prev])
    return newFilm
  }

  const approveFilm = (filmId) => {
    setFilms((prev) =>
      prev.map((f) =>
        f.id === filmId ? { ...f, status: 'Rendering', progress: 66, eta: '~2m 15s left', date: 'Rendering' } : f
      )
    )
  }

  return (
    <StudioContext.Provider
      value={{
        theme,
        setTheme,
        toggleTheme,
        lang,
        setLang,
        t,
        user,
        setUser,
        films,
        setFilms,
        transactions,
        cards,
        promptPayEnabled,
        setPromptPayEnabled,
        preferences,
        setPreferences,
        connectedAccounts,
        setConnectedAccounts,
        draftProject,
        createOrUpdateDraftProject,
        generatedStory,
        setGeneratedStory,
        launchProductionFromDraft,
        approveFilm,
        unlockModal,
        openUnlockModal,
        closeUnlockModal,
        confirmUnlockFilm,
        feedbackModal,
        openFeedback,
        closeFeedback,
        topUpTokens,
        switchPlan,
        addCard,
        setDefaultCard,
        removeCard,
        login,
        register,
        logout,
      }}
    >
      {children}
    </StudioContext.Provider>
  )
}

export function useStudio() {
  const ctx = useContext(StudioContext)
  if (!ctx) throw new Error('useStudio must be used inside StudioProvider')
  return ctx
}
