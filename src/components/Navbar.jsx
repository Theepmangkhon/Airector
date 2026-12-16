import { useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Clapperboard, User } from 'lucide-react'
import { useStudio } from '../context/StudioContext'
import AccountPopover from './AccountPopover'
import HelpTooltip from './HelpTooltip'

export default function Navbar() {
  const { user, lang, setLang, t } = useStudio()
  const location = useLocation()
  const navigate = useNavigate()
  const [menuOpen, setMenuOpen] = useState(false)
  const menuRef = useRef(null)

  const isAuthPage = location.pathname === '/login' || location.pathname === '/register'
  const showAuthButtons = !user.isAuthenticated || isAuthPage

  useEffect(() => {
    setMenuOpen(false)
  }, [location.pathname])

  useEffect(() => {
    const handleClickOutside = (e) => {
      if (menuRef.current && !menuRef.current.contains(e.target)) {
        setMenuOpen(false)
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [])

  const isHome = location.pathname === '/'
  const isCollection =
    location.pathname.startsWith('/collection') || location.pathname.startsWith('/player')

  return (
    <header className="sticky top-0 z-40 h-[68px] bg-studio-nav/95 backdrop-blur-md border-b border-studio-border">
      <div className="max-w-[1380px] mx-auto h-full px-4 sm:px-8 flex items-center justify-between gap-4">
        {/* Left: Brand + Primary Nav */}
        <div className="flex items-center gap-6 sm:gap-8">
          <Link to="/" className="flex items-center gap-2.5 group shrink-0">
            <span className="w-8 h-8 rounded-lg bg-studio-orange flex items-center justify-center text-[#090C14] shadow-sm group-hover:bg-studio-orangeHover transition-colors">
              <Clapperboard className="w-[18px] h-[18px] stroke-[2.2]" />
            </span>
            <span className="text-[17px] font-bold tracking-tight text-studio-text">Airector</span>
          </Link>

          <nav className="flex items-center gap-5 sm:gap-6 text-[13px] font-medium">
            <Link
              to="/"
              data-tour="nav-home"
              className={`relative py-1.5 transition-colors ${
                isHome ? 'text-studio-text' : 'text-studio-muted hover:text-studio-text'
              }`}
            >
              {t('nav.home')}
              {isHome && (
                <span className="absolute left-0 right-0 -bottom-[1px] h-[2px] rounded-full bg-studio-orange" />
              )}
            </Link>

            <Link
              to="/collection"
              data-tour="nav-collection"
              className={`relative py-1.5 transition-colors ${
                isCollection ? 'text-studio-text' : 'text-studio-muted hover:text-studio-text'
              }`}
            >
              {t('nav.collection')}
              {isCollection && (
                <span className="absolute left-0 right-0 -bottom-[1px] h-[2px] rounded-full bg-studio-orange" />
              )}
            </Link>

            <div className="hidden sm:inline-flex items-center gap-1.5">
              <Link
                to="/create/text-to-video"
                data-tour="nav-create"
                className="inline-flex items-center gap-2 bg-studio-orange hover:bg-studio-orangeHover text-[#090C14] font-semibold text-[13px] px-4 py-2 rounded-lg transition-all active:scale-[0.99]"
              >
                <Clapperboard className="w-4 h-4 stroke-[2.2]" />
                {t('nav.createProject')}
              </Link>
              <HelpTooltip
                title="Create Project"
                content="Start a new AI short film project: choose generation mode, visual style, duration, main character, and keywords."
              />
            </div>
          </nav>
        </div>

        {/* Right: Quota + Language Toggle + User / Auth */}
        <div className="flex items-center gap-3 sm:gap-5">
          {!showAuthButtons && (
            <button
              type="button"
              onClick={() => navigate('/billing/history')}
              className="hidden md:flex flex-col items-start gap-1.5 text-left group"
              title="View Quota & Billing History"
            >
              <span className="font-mono text-[11px] tracking-wide text-studio-muted group-hover:text-studio-text transition-colors">
                {t('nav.remaining')} <span className="text-studio-text">{user.quotaRemaining}</span>
              </span>
              <span className="w-[168px] h-[3px] rounded-full bg-studio-track overflow-hidden">
                <span
                  className="block h-full rounded-full bg-studio-orange transition-all"
                  style={{ width: `${user.quotaProgress}%` }}
                />
              </span>
            </button>
          )}

          {/* TH / EN Toggle */}
          <div className="inline-flex items-center rounded-full bg-studio-bg border border-studio-border p-0.5 text-[11px] font-semibold">
            <button
              type="button"
              onClick={() => setLang('TH')}
              className={`px-2.5 py-1 rounded-full transition-colors ${
                lang === 'TH' ? 'bg-studio-elevated text-studio-text' : 'text-studio-subtle hover:text-studio-muted'
              }`}
            >
              TH
            </button>
            <button
              type="button"
              onClick={() => setLang('EN')}
              className={`px-2.5 py-1 rounded-full transition-colors ${
                lang === 'EN' ? 'bg-studio-elevated text-studio-text' : 'text-studio-subtle hover:text-studio-muted'
              }`}
            >
              EN
            </button>
          </div>

          {showAuthButtons ? (
            <div className="flex items-center gap-2 sm:gap-3">
              <Link
                to="/login"
                className={`px-4 py-1.5 rounded-full text-xs font-semibold transition-all ${
                  location.pathname === '/login'
                    ? 'border border-studio-orange bg-studio-orange/15 text-studio-orange'
                    : 'text-studio-text hover:opacity-80'
                }`}
              >
                {t('nav.signIn')}
              </Link>
              <Link
                to="/register"
                className={`px-4 py-1.5 rounded-full text-xs font-semibold transition-all ${
                  location.pathname === '/register'
                    ? 'border border-studio-orange bg-studio-orange/15 text-studio-orange'
                    : 'text-studio-muted hover:text-studio-text'
                }`}
              >
                {t('nav.register')}
              </Link>
            </div>
          ) : (
            <div className="relative" ref={menuRef} data-tour="nav-account">
              <button
                type="button"
                aria-label={t('nav.openAccountMenu')}
                onClick={() => setMenuOpen((prev) => !prev)}
                className={`w-9 h-9 rounded-full border flex items-center justify-center transition-colors ${
                  menuOpen
                    ? 'border-studio-orange bg-studio-orange/15 text-studio-orange'
                    : 'border-studio-border bg-studio-card text-studio-muted hover:text-studio-text hover:border-studio-borderStrong'
                }`}
              >
                <User className="w-4 h-4" />
              </button>

              {menuOpen && <AccountPopover onClose={() => setMenuOpen(false)} />}
            </div>
          )}
        </div>
      </div>
    </header>
  )
}
