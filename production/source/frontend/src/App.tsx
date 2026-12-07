import { isOpportunitiesPath } from './opportunityRoutes'
import { listenForCandidateDeletion } from './candidateNavigation'
import { lazy, Suspense, startTransition, useEffect, useMemo, useState } from 'react'
import { CheckCircle2 } from 'lucide-react'
import { api, auth } from './api'
import { candidateAuthDestination, finishCandidateLogin, clearCandidateLanding, clearCandidateIntent } from './candidateNavigation'
import type { User } from './types'
import Landing from './components/Landing'
import { PUBLIC_HOME, isPublicHome } from './components/smoothPageNavigation'
import { loadCareers, loadOpportunities } from './publicPageLoader'
import { afterHomepageIntro } from './homepageHydration'

const GoogleLoginScreen = lazy(() => import('./components/GoogleLogin').then(module => ({ default: module.GoogleLoginScreen })))
const PlatformBackground = lazy(() => import('./components/PlatformBackground'))
const Careers = lazy(loadCareers)
const Opportunities = lazy(loadOpportunities)
const AuthScreen = lazy(() => import('./PlatformScreens').then(module => ({ default: module.AuthScreen })))
const EmailVerificationScreen = lazy(() => import('./PlatformScreens').then(module => ({ default: module.EmailVerificationScreen })))
const PasswordResetScreen = lazy(() => import('./PlatformScreens').then(module => ({ default: module.PasswordResetScreen })))
const LegalPlaceholder = lazy(() => import('./PlatformScreens').then(module => ({ default: module.LegalPlaceholder })))
const CandidatePortal = lazy(() => import('./PlatformScreens').then(module => ({ default: module.CandidatePortal })))
const RoleJDViewer = lazy(() => import('./recruiter/RoleJDViewer'))
const RecruiterPortal = lazy(() => import('./PlatformScreens').then(module => ({ default: module.RecruiterPortal })))

function ScreenBoundary({ children }: { children: React.ReactNode }) {
  return <Suspense fallback={<main className="auth-page"><div className="candidate-profile-loading" role="status" aria-label="Loading ENTER" /></main>}>{children}</Suspense>
}

function Brand({ compact = false }: { compact?: boolean }) {
  return <div className={`brand ${compact ? 'brand-compact' : ''}`}>
    <img src="/enter-logo.jpeg" alt="enter" />
    <span>Talent Platform</span>
  </div>
}


export default function App() {
  const [path, setPath] = useState(window.location.pathname)
  useEffect(() => {
    if (!isOpportunitiesPath(path)) return
    void import('./PlatformScreens').catch(() => {})
    void import('./components/PlatformBackground').catch(() => {})
    void import('./components/CandidateExperience').catch(() => {})
  }, [path])
  const [user, setUser] = useState<User | null | undefined>(undefined)
  const [choice, setChoice] = useState<'candidate' | 'recruiter' | null>(null)
  const [authMode, setAuthMode] = useState<'signup' | 'login'>('signup')
  const [accountRemoved, setAccountRemoved] = useState(false)
  useEffect(() => {
    if (user?.role !== 'candidate') return
    return listenForCandidateDeletion(user.id, () => { setUser(null); setChoice(null); setAccountRemoved(true) })
  }, [user])
  // Lets a signed-in user preview the public marketing site from their
  // dashboard header without ending their session.
  const [viewingHome, setViewingHome] = useState(isPublicHome)
  const screen = useMemo(() => user?.role || choice || (path === '/recruiter' || path.startsWith('/recruiter/') ? 'recruiter' : (path === '/candidate' || path.startsWith('/candidate/')) ? 'candidate' : null), [user, choice, path])
  function navigate(next: string) {
    window.history.pushState({}, '', next)
    setPath(window.location.pathname); setChoice(null); setViewingHome(isPublicHome())
    window.scrollTo(0, 0)
  }
  function choosePlatform(role: 'recruiter' | 'candidate', mode: 'signup' | 'login' = 'signup') {
    if (role === 'recruiter') { navigate('/recruiter'); return }
    clearCandidateIntent()
    clearCandidateLanding()
    if (user?.role === 'candidate') {
      navigate('/candidate/profile')
      setChoice('candidate')
    } else if (mode === 'login' || user?.role === 'recruiter') {
      navigate('/candidate/login')
    } else {
      navigate('/candidate')
      setAuthMode(mode)
      setChoice('candidate')
    }
  }
  function goHome() {
    navigate(PUBLIC_HOME)
    setViewingHome(true)
  }
  useEffect(() => {
    const onBack = () => { setPath(window.location.pathname); setChoice(null); setViewingHome(isPublicHome()) }
    window.addEventListener('popstate', onBack)
    return () => window.removeEventListener('popstate', onBack)
  }, [])
  useEffect(() => {
    let active = true
    const loadAccount = () => {
      if (!active) return
      void api.me().then(value => { if (active) setUser(value) })
        .catch(() => { if (active) setUser(null) })
    }
    const landing = document.querySelector<HTMLElement>('.simple-landing')
    const query = new URLSearchParams(window.location.search)
    if (window.location.pathname === '/' && landing && !query.has('verify-email') && !query.has('reset-password')) {
      // The public intro does not depend on account data. Input releases this wait immediately.
      void afterHomepageIntro(landing).then(loadAccount)
    } else loadAccount()
    const refreshOnFocus = () => {
      if (window.location.pathname.startsWith('/recruiter')) loadAccount()
    }
    window.addEventListener('focus', refreshOnFocus)
    return () => { active = false; window.removeEventListener('focus', refreshOnFocus) }
  }, [])
  useEffect(() => {
    const expireSession = () => {
      auth.clear()
      setUser(null)
      setChoice(null)
    }
    window.addEventListener('enter-auth-expired', expireSession)
    return () => window.removeEventListener('enter-auth-expired', expireSession)
  }, [])
  async function logout() { try { await api.logout() } catch { /* local logout still applies */ } auth.clear(); clearCandidateLanding(); setUser(null); navigate('/') }
  const query = new URLSearchParams(window.location.search)
  if (import.meta.env.VITE_CANDIDATE_ONLY === 'true' && (path.startsWith('/recruiter') || (screen === 'recruiter' && !viewingHome))) return <ScreenBoundary><PlatformBackground><ScreenBoundary><main className="auth-page"><section className="auth-card"><h1>This platform is not available</h1><button onClick={goHome}>Return to Enter</button></section></main></ScreenBoundary></PlatformBackground></ScreenBoundary>
  if (path === '/candidate/login' || ((path === '/candidate' || path.startsWith('/candidate/')) && user?.role === 'recruiter')) return <ScreenBoundary><PlatformBackground><AuthScreen role="candidate" initialMode="login" back={goHome} onDone={async payload => { const next = await finishCandidateLogin(payload.user, candidateAuthDestination()); setUser(payload.user); navigate(next) }} /></PlatformBackground></ScreenBoundary>
  if (path === '/auth/google') return <ScreenBoundary><PlatformBackground><GoogleLoginScreen /></PlatformBackground></ScreenBoundary>
  if ((path === '/recruiter' || path.startsWith('/recruiter/')) && user?.role === 'candidate') return <ScreenBoundary><PlatformBackground><AuthScreen role="recruiter" initialMode="login" back={goHome} onDone={async payload => { setUser(payload.user); navigate('/recruiter') }} /></PlatformBackground></ScreenBoundary>
  if (isOpportunitiesPath(path) && !choice && user?.role !== 'candidate') return <ScreenBoundary><Opportunities key={user?.role || 'public'} loggedIn={false} onLogin={() => startTransition(() => { setAuthMode('login'); navigate('/candidate') })} /></ScreenBoundary>
  if (path === '/careers') return <ScreenBoundary><Careers onHome={goHome} /></ScreenBoundary>
  if (path === '/privacy') return <ScreenBoundary><LegalPlaceholder kind="privacy" /></ScreenBoundary>
  if (path === '/terms') return <ScreenBoundary><LegalPlaceholder kind="terms" /></ScreenBoundary>
  const verificationToken = query.get('verify-email')
  if (verificationToken) return <ScreenBoundary><PlatformBackground><ScreenBoundary>{<EmailVerificationScreen token={verificationToken} onDone={async payload => { if (payload.user.role === 'candidate') { const next = await finishCandidateLogin(payload.user, candidateAuthDestination()); setUser(payload.user); navigate(next) } else { setUser(payload.user); navigate('/recruiter') } }} />}</ScreenBoundary></PlatformBackground></ScreenBoundary>
  const resetToken = query.get('reset-password')
  if (resetToken) return <ScreenBoundary><PlatformBackground><ScreenBoundary>{<PasswordResetScreen token={resetToken} done={role => { setAuthMode('login'); if (role === 'recruiter') navigate('/recruiter'); else setChoice('candidate'); setUser(null) }} />}</ScreenBoundary></PlatformBackground></ScreenBoundary>
  if (user === undefined && screen) return <ScreenBoundary><PlatformBackground playVideo={false}><ScreenBoundary>{<main className="auth-page"><div className="candidate-profile-loading" role="status" aria-label="Loading ENTER" /></main>}</ScreenBoundary></PlatformBackground></ScreenBoundary>
  if (accountRemoved) return <ScreenBoundary><PlatformBackground><ScreenBoundary>{<main className="auth-page"><section className="auth-card auth-state-card"><Brand /><div className="auth-state-icon"><CheckCircle2 /></div><h1>Your account has been deleted</h1><p>Your profile is no longer accessible. Private file cleanup has been scheduled securely.</p><button className="primary" onClick={() => { setAccountRemoved(false); goHome() }}>Return to Enter</button></section></main>}</ScreenBoundary></PlatformBackground></ScreenBoundary>
  if (!screen) return <Landing choose={choosePlatform} />
  if (!user) return <ScreenBoundary><PlatformBackground><ScreenBoundary>{<AuthScreen role={screen} initialMode={authMode} back={() => { clearCandidateIntent(); goHome() }} onDone={async payload => { if (payload.user.role === 'candidate') { const next = await finishCandidateLogin(payload.user, candidateAuthDestination()); setUser(payload.user); navigate(next) } else { setUser(payload.user); navigate('/recruiter') } }} />}</ScreenBoundary></PlatformBackground></ScreenBoundary>
  if (path === '/recruiter/jd' && user.role !== 'candidate') return <ScreenBoundary><RoleJDViewer /></ScreenBoundary>
  if (viewingHome && choice !== 'candidate') return <Landing choose={choosePlatform} />
  return <ScreenBoundary><PlatformBackground><ScreenBoundary>{user.role === 'candidate' ? <CandidatePortal initialTab={choice === 'candidate' || path === '/candidate/profile' ? 'profile' : undefined} user={user} logout={logout} goHome={goHome} accountDeleted={() => { setUser(null); setChoice(null); setAccountRemoved(true) }} /> : <RecruiterPortal user={user} logout={logout} goHome={goHome} />}</ScreenBoundary></PlatformBackground></ScreenBoundary>
}
