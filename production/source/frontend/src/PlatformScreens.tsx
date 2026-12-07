import {MessageNavButton} from './recruiter/MessageConnections'
import './recruiter/dropdowns.css'
import {useResource,useRefreshOnFocus} from './recruiter/resources'
import type {RolePipeline as RolePipelineData} from './recruiter/roleTypes'
import './components/recruiter-recents.css'
import {RoleSearchAssign} from './recruiter/RoleSearchAssign'
import {RoleSearchContext} from './recruiter/RoleSearchContext'
import {SearchTools} from './recruiter/SearchTools'
import './components/recruiter-candidate-workspace.css'
import {KeyboardShortcuts} from './recruiter/KeyboardShortcuts'
import { RecruiterOperations } from './recruiter/Workspace'
import { recruiterModules, type RecruiterModule } from './recruiter/navigation'
import EnterLogo from './components/EnterLogo'
import { PUBLIC_HOME, navigateSmoothly } from './components/smoothPageNavigation'
import { experienceDisplay } from './candidateIdentity'
import EvidenceSearch, {type EngineeringSaved} from './EvidenceSearch'
import FrameworkSearch, { type FrameworkCriteria } from './components/FrameworkSearch'
import './platform-styles.css'
import './components/legal-review.css'
import Opportunities from './components/Opportunities'
import { FormEvent, Suspense, lazy, useCallback, useEffect, useRef, useState } from 'react'
import {
  Bell, BriefcaseBusiness, CalendarDays, Check,
  GraduationCap, PanelLeft,
  History, IndianRupee, LogOut, Mail, MapPin, MessageCircle,
  Search as SearchIcon, ShieldCheck, SlidersHorizontal, X, ChevronDown,
} from 'lucide-react'
import { api, ApiError, auth } from './api'
import { savedCandidateTab, clearCandidateLanding, notifyCandidateDeletion } from './candidateNavigation'
import type { AuthPayload } from './api'
import type { Candidate, Notification, Project, ProjectDetail, Search, SearchResult, User } from './types'
import { Badge, Button, Card, FormField } from './components/ui'
import { GithubMark, LinkedInMark } from './components/ProfileMarks'
import { ProjectWorkspace, WorkspacePanel } from './components/RecruiterWorkspace'
import './components/auth.css'
import EnterBrandText from './components/EnterBrandText'
import './components/onboarding.css'
import { LegalPage, LegalChecks, LegalRetry } from './components/LegalReview'
import { GoogleButton } from './components/GoogleLogin'
import { legalPublished, simpleSignup, useLegalDocumentState } from './legalReview'

import './components/recruiter-results.css'
import './components/recruiter-reference-results.css'
import './components/recruiter-reference-exact.css'
import './components/recruiter-screenshot-results.css'
import './components/recruiter-workspace.css'
import './components/candidate-platform.css'
import './components/candidate-theme.css'
import './components/platform-glass.css'
import './components/profile-drawer-summary.css'
import './recruiter/flat-workspace.css'

const RecruiterSearch = lazy(() => import('./components/RecruiterSearch'))
const ResumeAccess = lazy(() => import('./components/ResumeAccess'))
const loadCandidateExperience = () => import('./components/CandidateExperience')
const CandidateExperience = lazy(loadCandidateExperience)
const OpportunityApplication = lazy(() => import('./components/OpportunityApplication'))
const CareerJourney = lazy(() => import('./components/CareerJourney'))

type SpeechRecognitionLike = {
  lang: string
  interimResults: boolean
  start: () => void
  onresult: ((event: { results: { 0: { 0: { transcript: string } } } }) => void) | null
  onerror: (() => void) | null
  onend: (() => void) | null
}
type SpeechRecognitionConstructor = new () => SpeechRecognitionLike

const interactionStages = [['sourced','Sourced'],['shortlisted','Shortlisted'],['contacted','Contacted'],['non_relevant','Not Relevant']]

const recruiterStages = [
  ['sourced', 'Sourced'],
  ['shortlisted', 'General shortlist'],
  ['contacted', 'Contacted'],
  ['screening', 'Screening'],
  ['interviewing', 'Interviewing'],
  ['offered', 'Offered'],
  ['rejected', 'Rejected'],
  ['non_relevant', 'Not relevant'],
  ['hired', 'Hired'],
] as const

const nonRelevantOptions = [
  'Wrong depth',
  'Wrong company context',
  'Skill not deep enough',
  'Wrong seniority',
  'Wrong location',
  'Not enough evidence',
] as const

function recruiterStageLabel(value: string) {
  return recruiterStages.find(([key]) => key === value)?.[1] || 'Recruiting stage'
}

function Brand({ compact = false, goHome, transparent = false }: { compact?: boolean; goHome?: () => void; transparent?: boolean }) {
  const content = <>{transparent ? <EnterLogo alt="enter" /> : <img src="/enter-logo.jpeg" alt="enter" />}<span>Talent Platform</span></>
  if (!goHome) return <div className={`brand ${compact ? 'brand-compact' : ''}`}>{content}</div>
  return <button type="button" className={`brand brand-link ${compact ? 'brand-compact' : ''}`} onClick={goHome} aria-label="Back to the enter website">{content}</button>
}

function InlineError({ value }: { value: string }) {
  return value ? <div className="error" role="alert">{value}</div> : null
}

function useDialogFocus(onClose: () => void) {
  const dialogRef = useRef<HTMLElement | null>(null)
  const closeRef = useRef(onClose)
  useEffect(() => {
    closeRef.current = onClose
  }, [onClose])
  useEffect(() => {
    const dialog = dialogRef.current
    const previous = document.activeElement as HTMLElement | null
    const oldOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const focusable = () => Array.from(dialog?.querySelectorAll<HTMLElement>('button:not(:disabled), a[href], input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])') || [])
    ;(focusable()[0] || dialog)?.focus()
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') { event.preventDefault(); closeRef.current(); return }
      if (event.key !== 'Tab') return
      const items = focusable()
      if (!items.length) { event.preventDefault(); dialog?.focus(); return }
      const first = items[0]
      const last = items[items.length - 1]
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus() }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus() }
    }
    document.addEventListener('keydown', handleKey)
    return () => {
      document.removeEventListener('keydown', handleKey)
      document.body.style.overflow = oldOverflow
      previous?.focus({ preventScroll: true })
    }
  }, [])
  return dialogRef
}


function AuthLayout({ role, back, children, onboardingMode }: {
  onboardingMode?: 'signup' | 'login'
  role?: 'candidate' | 'recruiter'
  back?: () => void
  children: React.ReactNode
}) {
  const candidate = role === 'candidate'
  return <main className={`auth-page auth-editorial ${candidate ? 'candidate-theme' : ''} ${candidate && onboardingMode ? 'candidate-onboarding-auth' : ''}`}>
    <header className="auth-masthead">
      <Brand />
      {back ? <Button variant="ghost" size="small" onClick={back}>{candidate && onboardingMode ? <EnterBrandText text="← Back to ENTER" /> : '← Back to Enter'}</Button> : <a href={PUBLIC_HOME} onClick={navigateSmoothly}>← Back to Enter</a>}
    </header>
    <div className="auth-layout">
      <aside className="auth-story">
        <div className="auth-story__copy">
          <span className="auth-context-label">{role ? candidate ? 'FOR CANDIDATES' : 'FOR RECRUITERS' : 'YOUR ENTER ACCOUNT'}</span>
          <h2>{candidate && onboardingMode ? <EnterBrandText text="Join Leading Startups Building Their Teams with ENTER" /> : role ? candidate ? 'Your work. Your story.' : 'Good hiring starts with understanding.' : 'A simple way back to what’s next.'}</h2>
          <p>{!role ? 'Manage access to your Enter account and pick up where you left off.' : candidate
            ? onboardingMode === 'signup' ? <EnterBrandText text="Your experience deserves to be understood. Create your profile and let ENTER find opportunities that fit." /> : onboardingMode === 'login' ? 'Welcome back. Your next opportunity could be closer than you think.' : 'Turn your resume into a profile you control, then decide how the right recruiters can find you.'
            : 'Describe the work, clarify what matters, and build a shortlist from real candidate evidence.'}</p>
        </div>
      </aside>
      <section className="auth-content">{children}</section>
    </div>
  </main>
}

function AuthScreen({ role, onDone, back, initialMode = 'signup' }: {
  role: 'candidate' | 'recruiter'; onDone: (payload: AuthPayload) => void | Promise<void>; back: () => void
  initialMode?: 'signup' | 'login'
}) {
  const { documents: legalDocuments, error: legalError } = useLegalDocumentState()
  const [mode, setMode] = useState<'signup' | 'login' | 'forgot'>(role === 'recruiter' ? 'login' : initialMode)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [pendingEmail, setPendingEmail] = useState('')
  const [localVerificationUrl, setLocalVerificationUrl] = useState('')
  const [signupAttempt, setSignupAttempt] = useState(0)
  const [signupConfiguration, setSignupConfiguration] = useState<Awaited<ReturnType<typeof api.googleConfig>> | null>(null)
  const receiveSignupConfiguration = useCallback((value: Awaited<ReturnType<typeof api.googleConfig>>) => setSignupConfiguration(value), [])
  useEffect(() => {
    document.documentElement.scrollTop = 0
    document.body.scrollTop = 0
  }, [])
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(''); setMessage('')
    const data = Object.fromEntries(new FormData(event.currentTarget).entries()) as Record<string, string>
    try {
      if (mode === 'forgot') {
        const response = await api.requestPasswordReset(data.email)
        setMessage(response.detail)
        return
      }
      if (mode === 'signup' && legalPublished && !simpleSignup && (!legalDocuments || data.terms_accepted !== 'on')) {
        throw new Error('Review and accept the current Terms before creating your account.')
      }
      const payload = mode === 'signup'
        ? await api.signup({ ...data, role, ...(simpleSignup ? { notice_challenge: signupConfiguration?.signup_notice?.challenge, notice_version: signupConfiguration?.signup_notice?.version } : {}), ...(!simpleSignup && legalPublished ? { age_accepted: data.terms_accepted === 'on', terms_accepted: data.terms_accepted === 'on' } : {}) })
        : await api.login({ email: data.email, password: data.password })
      if ('requires_email_verification' in payload) {
        setPendingEmail(data.email)
        setLocalVerificationUrl(payload.local_verification_url || '')
        setMessage(payload.detail)
        return
      }
      if (payload.user.role !== role) throw new ApiError(`This account belongs to the ${payload.user.role} platform.`, 400)
      auth.save(payload); await onDone(payload)
    } catch (err) {
      if (mode === 'signup' && simpleSignup) setSignupAttempt(value => value + 1)
      if (role === 'candidate' && mode === 'login' && err instanceof ApiError && err.code === 'email_not_verified') {
        setPendingEmail(data.email)
      }
      setError(err instanceof Error ? err.message : 'Could not continue.')
    }
    finally { setBusy(false) }
  }
  async function resend() {
    setBusy(true); setError('')
    try { setMessage((await api.resendVerification(pendingEmail)).detail) }
    catch (err) { setError(err instanceof Error ? err.message : 'Could not resend verification.') }
    finally { setBusy(false) }
  }
  if (pendingEmail) return <AuthLayout role={role} back={back}>
    <Card className="auth-card auth-state-card">
      <div className="auth-state-icon"><Mail aria-hidden="true" /></div>
      <h1>Check your email</h1>
      <p>We sent a secure verification link to <b>{pendingEmail}</b>. Verify your email before signing in and building your profile.</p>
      {message && <div className="success" role="status"><Check size={17} aria-hidden="true" />{message}</div>}
      {localVerificationUrl && <div className="local-email-preview"><b>Local development</b><span>Inbox delivery is not configured on this computer. Use this secure one-time link to continue testing.</span><a className="ui-button ui-button--primary ui-button--medium ui-button--full ui-button-link" href={localVerificationUrl}>Verify this local account</a></div>}
      <InlineError value={error} />
      <Button fullWidth onClick={resend} disabled={busy}>{busy ? 'Sending…' : 'Resend verification email'}</Button>
      <Button variant="ghost" fullWidth onClick={() => { setPendingEmail(''); setLocalVerificationUrl(''); setMode('login'); setMessage(''); setError('') }}>Back to login</Button>
    </Card>
  </AuthLayout>
  const emailFields = <div className="auth-email-fields">
        <div className="auth-fields">
          {mode === 'signup' && <FormField label="Full name" name="full_name" required autoComplete="name" />}
          {mode === 'signup' && !simpleSignup && <input type="hidden" name="country_code" value="IN" />}
          <FormField label="Email" name="email" type="email" required autoComplete="email" />
          {mode !== 'forgot' && <FormField label="Password" name="password" type="password" minLength={8} required autoComplete={mode === 'signup' ? 'new-password' : 'current-password'} hint={mode === 'signup' ? 'Use at least 8 characters.' : undefined} />}
        </div>
        <InlineError value={error} />
        {message && <div className="success" role="status"><Check size={17} aria-hidden="true" />{message}</div>}
        {mode === 'signup' && legalPublished && (simpleSignup ? null : legalDocuments ? <LegalChecks documents={legalDocuments} /> : <p role="status">{legalError || 'Loading required legal documents…'}<LegalRetry /></p>)}
        <Button variant={role === 'candidate' && mode !== 'forgot' ? 'secondary' : 'primary'} size="large" fullWidth disabled={busy || (mode === 'signup' && legalPublished && (simpleSignup ? !signupConfiguration?.simple_signup || !signupConfiguration.signup_notice : !legalDocuments))}>{busy ? 'Please wait…' : mode === 'signup' ? 'Create account' : mode === 'forgot' ? 'Send reset link' : 'Log in'}</Button>
        {mode === 'login' && <Button type="button" variant="ghost" fullWidth onClick={() => { setMode('forgot'); setError(''); setMessage('') }}>Forgot password?</Button>}
  </div>
  return <AuthLayout role={role} back={back} onboardingMode={mode === 'forgot' ? undefined : role === 'candidate' ? 'signup' : mode}>
    <Card className="auth-card">
      <form className="auth-form" onSubmit={submit}>
        {role === 'recruiter' && <Badge tone="neutral">RECRUITER WORKSPACE</Badge>}
        <h1>{role === 'candidate' && mode !== 'forgot' ? 'Continue to ENTER' : mode === 'signup' ? 'Create your account' : mode === 'forgot' ? 'Forgot your password?' : 'Welcome back'}</h1>
        {(role === 'recruiter' || mode === 'forgot') && <p>{mode === 'forgot' ? 'Enter your email. If an account exists, we’ll send a secure reset link.' : 'Search real candidate profiles and build a thoughtful shortlist.'}</p>}
        {role === 'candidate' && mode !== 'forgot' && <GoogleButton key={signupAttempt} onConfiguration={receiveSignupConfiguration} />}
        {role !== 'candidate' || mode === 'forgot' ? emailFields : null}
        {mode === 'forgot' && <Button type="button" variant="ghost" fullWidth onClick={() => { setMode('login'); setError(''); setMessage('') }}>
          Back to login
        </Button>}
      </form>
    </Card>
  </AuthLayout>
}

function EmailVerificationScreen({ token, onDone }: { token: string; onDone: (payload: AuthPayload) => void | Promise<void> }) {
  const started = useRef(false)
  const [error, setError] = useState('')
  useEffect(() => {
    if (started.current) return
    started.current = true
    api.verifyEmail(token).then(async payload => {
      auth.save(payload)
      window.history.replaceState({}, '', '/')
      await onDone(payload)
    }).catch(cause => setError(cause instanceof Error ? cause.message : 'This verification link could not be used.'))
  }, [token, onDone])
  return <AuthLayout role="candidate"><Card className="auth-card auth-state-card">
    <div className="auth-state-icon"><ShieldCheck aria-hidden="true" /></div>
    <h1>{error ? 'Verification link unavailable' : 'Verifying your email…'}</h1>
    <p role={error ? 'alert' : 'status'}>{error || 'One moment while we securely activate your candidate account.'}</p>
    {error && <a className="ui-button ui-button--primary ui-button--medium ui-button--full ui-button-link" href={PUBLIC_HOME} onClick={navigateSmoothly}>Return to Enter</a>}
  </Card></AuthLayout>
}

function PasswordResetScreen({ token, done }: { token: string; done: (role: 'candidate' | 'recruiter') => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [complete, setComplete] = useState(false)
  const [accountRole, setAccountRole] = useState<'candidate' | 'recruiter'>('candidate')
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError('')
    const data = Object.fromEntries(new FormData(event.currentTarget).entries()) as Record<string, string>
    if (data.password !== data.confirm_password) { setError('Passwords do not match.'); setBusy(false); return }
    try { const response = await api.confirmPasswordReset(token, data.password); setAccountRole(response.role === 'recruiter' ? 'recruiter' : 'candidate'); setComplete(true); window.history.replaceState({}, '', '/') }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'This reset link could not be used.') }
    finally { setBusy(false) }
  }
  return <AuthLayout><Card className="auth-card auth-state-card">
    <div className="auth-state-icon"><ShieldCheck aria-hidden="true" /></div>
    <h1>{complete ? 'Password updated' : 'Choose a new password'}</h1>
    {complete ? <><p role="status">Your password has been changed and existing sessions have been signed out.</p><Button fullWidth onClick={() => done(accountRole)}>Continue to login</Button></>
      : <form className="nested-auth-form" onSubmit={submit}><p>Use a strong password you don’t use elsewhere.</p><FormField label="New password" name="password" type="password" minLength={8} required autoComplete="new-password" /><FormField label="Confirm password" name="confirm_password" type="password" minLength={8} required autoComplete="new-password" /><InlineError value={error} /><Button fullWidth disabled={busy}>{busy ? 'Updating…' : 'Reset password'}</Button></form>}
  </Card></AuthLayout>
}

function LegalPlaceholder({ kind }: { kind: 'privacy' | 'terms' }) {
  if (legalPublished) return <LegalPage kind={kind} />
  const isPrivacy = kind === 'privacy'
  const title = isPrivacy ? 'Privacy Policy' : 'Terms of Use'
  return <main className="legal-page"><nav><Brand /><a href={PUBLIC_HOME} onClick={navigateSmoothly}>Back to Enter</a></nav><article>
    <h1>{title}</h1>
    {isPrivacy ? <>
      <p>ENTER Recruitment (&quot;we&quot;, &quot;our&quot;, &quot;ENTER&quot;) takes the privacy of candidates and clients seriously. This page describes how we collect and use your information.</p>
      <h2>Information we collect</h2>
      <p>We collect information you provide directly — such as your name, email address, phone number, LinkedIn profile, CV/resume, and work history — when you create a profile, apply for a role, or contact us.</p>
      <h2>How we use your information</h2>
      <p>We use your information to match candidates with relevant opportunities, communicate with you about your application, and improve our platform. We do not sell your personal data to third parties.</p>
      <h2>Data retention</h2>
      <p>Candidate profiles and application data are retained for the duration your account is active. You may request deletion at any time by contacting us.</p>
      <h2>Contact</h2>
      <p>For privacy inquiries, email <a href="mailto:joel@enterrecruitment.com">joel@enterrecruitment.com</a>.</p>
    </> : <>
      <p>By accessing or using the ENTER platform you agree to these terms.</p>
      <h2>Use of the platform</h2>
      <p>ENTER is a recruitment platform connecting candidates with companies. You agree to provide accurate information and not to misuse the platform.</p>
      <h2>Intellectual property</h2>
      <p>All content on this platform, including job descriptions and company materials, is the property of ENTER or its clients. You may not reproduce or distribute it without permission.</p>
      <h2>Limitation of liability</h2>
      <p>ENTER acts as an intermediary between candidates and employers. We are not responsible for employment decisions made by client companies.</p>
      <h2>Contact</h2>
      <p>For questions about these terms, email <a href="mailto:joel@enterrecruitment.com">joel@enterrecruitment.com</a>.</p>
    </>}
  </article></main>
}

function Shell({ user, logout, children, noticeCount = 0, accountMenu, navigation, goHome, hideHeader = false }: {
  user: User; logout: () => void; children: React.ReactNode; noticeCount?: number; accountMenu?: React.ReactNode; navigation?: React.ReactNode; goHome?: () => void; hideHeader?: boolean
}) {
  return <div className={`app-shell ${hideHeader ? 'recruiter-headerless' : ''}`}>
    {!hideHeader&&<header><Brand compact goHome={goHome} transparent={user.role === 'candidate'} />{navigation}<div className="header-user">
      {user.role === 'recruiter' && <span className="notification-pill"><Bell size={15} /> {noticeCount}</span>}
      {accountMenu || <span>{user.full_name}</span>}{user.role !== 'candidate' && <button onClick={logout} aria-label="Log out"><LogOut size={17} /></button>}
    </div></header>}
    {children}
  </div>
}

export function CandidateAccountMenu({ user, accountDeleted, viewProfile, updateResume, logout }: { user: User; accountDeleted: () => void; viewProfile: () => void; updateResume: () => void; logout: () => void }) {
  const returningFromDeletion = sessionStorage.getItem('enter-account-deletion-return') === String(user.id)
  const [open, setOpen] = useState(returningFromDeletion)
  const [avatar, setAvatar] = useState('')
  const profileId = useRef<number | undefined>(undefined)
  useEffect(() => {
    let active = true
    let objectUrl = ''
    api.candidateProfile().then(async profile => {
      profileId.current = profile.id
      if (!profile.profile_photo_url) { if (active) setAvatar(''); return }
      const blob = await api.candidatePhoto()
      if (!active) return
      objectUrl = URL.createObjectURL(blob)
      setAvatar(objectUrl)
    }).catch(() => { if (active) setAvatar('') })
    return () => { active = false; if (objectUrl) URL.revokeObjectURL(objectUrl) }
  }, [user.id, open])

  const [settings, setSettings] = useState(returningFromDeletion)
  const [deleting, setDeleting] = useState(returningFromDeletion)
  useEffect(() => {
    if (sessionStorage.getItem('enter-account-deletion-return') === String(user.id)) {
      sessionStorage.removeItem('enter-account-deletion-return')
    }
  }, [user.id])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  return <div className="candidate-account-menu"><button type="button" className="candidate-account-trigger" aria-expanded={open} aria-controls="candidate-account-popover" onClick={() => setOpen(value => !value)}><span className="candidate-menu-avatar" aria-hidden="true">{avatar ? <img src={avatar} alt="" onError={() => setAvatar('')} /> : (user.full_name || user.email).split(/\s+/).filter(Boolean).slice(0,2).map(part => part[0]).join('').toUpperCase()}</span><span className="candidate-account-name">{user.full_name}</span><ChevronDown size={15} aria-hidden="true" /></button>{open && <section id="candidate-account-popover" className="candidate-account-popover" aria-label="Account menu"><div className="candidate-menu-links"><button onClick={() => { setOpen(false); viewProfile() }}><GraduationCap size={18} aria-hidden="true" />View My Profile</button><button onClick={() => { setOpen(false); updateResume() }}><History size={18} aria-hidden="true" />Update Resume</button><button onClick={() => setSettings(value => !value)} aria-expanded={settings}><SlidersHorizontal size={18} aria-hidden="true" />Account Settings</button><button className="candidate-menu-logout" onClick={() => { setOpen(false); logout() }}><LogOut size={18} aria-hidden="true" />Log Out</button></div>{settings && <><strong>Account Settings</strong><p>Manage your ENTER account.</p></>}{error && <p role="alert" className="error">{error}</p>}{settings && (!deleting ? <button type="button" className="cp-danger" onClick={() => setDeleting(true)}>Delete my account</button> : <form onSubmit={async event => { event.preventDefault(); const data = new FormData(event.currentTarget); setBusy(true); setError(''); try { await api.deleteCandidateAccount(String(data.get('password') || ''), String(data.get('confirmation'))); notifyCandidateDeletion(user.id, profileId.current); accountDeleted() } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not delete account.') } finally { setBusy(false) } }}>{user.has_google || user.has_password === false ? <><p>Confirm your identity with Google, then return here and type DELETE.</p><button type="button" disabled={busy} onClick={async () => { setBusy(true); setError(''); try { const result = await api.googleReauth('delete_account'); sessionStorage.setItem('enter-account-deletion-return', String(user.id)); window.location.assign(result.url) } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not verify identity.'); setBusy(false) } }}>Verify with Google</button></> : <label>Current password<input type="password" name="password" autoComplete="current-password" required /></label>}<label>Type DELETE to confirm<input name="confirmation" required pattern="DELETE" /></label><div><button disabled={busy} className="cp-danger">Permanently delete my account</button><button type="button" disabled={busy} onClick={() => { setDeleting(false); setError('') }}>Cancel</button></div></form>)}</section>}</div>
}

function CandidatePortal({ user, logout, accountDeleted, goHome, initialTab }: { user: User; logout: () => void; accountDeleted: () => void; goHome: () => void; initialTab?: 'profile' }) {
  const beforeLeave = useRef<(() => Promise<boolean>) | null>(null)
  const [tab, setTab] = useState<'profile' | 'opportunities'>(() => { const params = new URLSearchParams(window.location.search); return window.location.pathname.startsWith('/opportunities/') || (params.get('role') && params.get('apply') === '1') ? 'opportunities' : initialTab || savedCandidateTab(user.id) || 'opportunities' })
  useEffect(() => { clearCandidateLanding() }, [user.id])
  const [opportunitiesVersion, setOpportunitiesVersion] = useState(0)
  const [networkFlow, setNetworkFlow] = useState(sessionStorage.getItem('enter-talent-network-entry') === '1')
  const returnRole = new URLSearchParams(window.location.search).get('return_role') || sessionStorage.getItem('enter-application-return-role')
  const applicationReturn = returnRole && /^[a-z0-9-]+$/.test(returnRole) ? `/opportunities?role=${encodeURIComponent(returnRole)}&apply=1` : null
  async function selectTab(next: typeof tab, resetOpportunities = true) {
    if (beforeLeave.current && !await beforeLeave.current()) return
    beforeLeave.current = null
    if (next === 'opportunities') { sessionStorage.removeItem('enter-talent-network-entry'); setNetworkFlow(false) }
    if (next === 'profile' && sessionStorage.getItem('enter-talent-network-entry') === '1') setNetworkFlow(true)
    if (next === 'opportunities' && resetOpportunities) {
      sessionStorage.removeItem('enter-opportunity-intent'); sessionStorage.removeItem('enter-opportunity-action')
      const url = new URL(window.location.href)
      url.searchParams.delete('role'); url.searchParams.delete('apply')
      window.history.replaceState({}, '', url.pathname + url.search)
      setOpportunitiesVersion(value => value + 1)
    }
    setTab(next)
    window.scrollTo({ top: 0, behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
  }
  useEffect(() => { void loadCandidateExperience().catch(() => {}) }, [])
  const navigation = <div className="candidate-platform-nav" aria-hidden="true">{tab === 'profile' && <span />}</div>
  return <Shell navigation={navigation} user={user} goHome={() => { void (async () => { if (!beforeLeave.current || await beforeLeave.current()) goHome() })() }} accountMenu={<CandidateAccountMenu user={user} accountDeleted={accountDeleted} viewProfile={() => void selectTab('profile')} updateResume={() => { void selectTab('profile'); const observer = new MutationObserver(() => { const input = document.querySelector<HTMLInputElement>('.candidate-experience input[aria-label="Update Resume"], .candidate-experience input[data-testid="resume-input"]'); if (input) { observer.disconnect(); input.closest('label')?.scrollIntoView({behavior:'smooth',block:'center'}); input.click() } }); observer.observe(document.body,{childList:true,subtree:true}); window.setTimeout(() => observer.disconnect(),10000) }} logout={() => { void (async () => { if (!beforeLeave.current || await beforeLeave.current()) logout() })() }} />} logout={() => { void (async () => { if (!beforeLeave.current || await beforeLeave.current()) logout() })() }}>
    <div key={tab} className="candidate-tab-panel"><Suspense fallback={<div className="candidate-tab-loading" role="status" aria-label="Loading candidate profile" />}>
    {tab === 'profile' && networkFlow && <OpportunityApplication talentNetwork embedded role={{id:'talent-network',title:'ENTER Talent Network'}} onBack={() => void selectTab('opportunities')} />}
    {tab === 'profile' && !networkFlow && <CandidateExperience beforeLeaveRef={beforeLeave} backLabel={applicationReturn ? 'Back to application' : 'Back to opportunities'} onBackToOpportunities={() => { if (applicationReturn) { void (async () => { if (!beforeLeave.current || await beforeLeave.current()) window.location.assign(applicationReturn) })() } else void selectTab('opportunities') }} />}
    {tab === 'opportunities' && <div className="candidate-platform-opportunities"><Opportunities key={opportunitiesVersion} embedded loggedIn onLogin={() => void selectTab('profile')} /></div>}
    </Suspense></div>
  </Shell>
}
function CandidateCard({ result, selected, toggle, open, status, roleProgress, roleAction, active = false }: {
  result: SearchResult; roleAction?:React.ReactNode; roleProgress?:string; selected: boolean; active?: boolean; toggle: () => void; open: () => void; status: (value: string) => void
}) {
  const candidate = result.candidate
  const whatsapp = candidate.phone ? `https://wa.me/${candidate.phone.replace(/\D/g, '')}` : ''
  return <article className={`candidate-card ${selected ? 'selected' : ''} ${active ? 'profile-open' : ''}`}>
    <div className="reference-avatar">{candidate.full_name.split(' ').map(v => v[0]).join('').slice(0, 2)}</div>
    <div className="candidate-main">
      <div className="candidate-top">

        <div><div className="name-row"><h3><button type="button" className="candidate-name-link" onClick={open}>{candidate.full_name}</button></h3>{candidate.viewed && <span className="signal viewed">Viewed</span>}{candidate.update_label && <span className="signal updated">{candidate.update_label}</span>}</div>
          <p className="reference-headline">{candidate.headline || 'Role not specified'} {candidate.current_company && `at ${candidate.current_company}`}</p>
          {candidate.education[0] && <p className="candidate-education">{candidate.education[0]}</p>}
        </div>
      </div>
      <div className="candidate-facts">
        <span><MapPin /> <b>Location:</b> {candidate.location || 'Not shared'}</span>
        <span><CalendarDays /> <b>Notice period:</b> {candidate.notice_period_days == null ? '—' : candidate.notice_period_days === 0 ? 'Immediate' : `${candidate.notice_period_days} days`}</span>
        <span><BriefcaseBusiness /> <b>Experience:</b> {experienceDisplay(candidate)}</span>
        <span><IndianRupee /> <b>{candidate.current_salary_lpa ? 'Current salary:' : 'Expected salary:'}</b> {candidate.current_salary_lpa || candidate.expected_salary_lpa ? `${candidate.current_salary_lpa || candidate.expected_salary_lpa} LPA` : 'Not shared'}</span>
      </div>
      <details className="career-row" open={false}><summary>Career journey</summary><Suspense fallback={<span role="status">Loading career journey…</span>}><CareerJourney extraction={candidate.employment_extraction} items={candidate.work_experiences} profilePresentation presentAtEnd candidateMilestones groupCompanies showCompanyLabels /></Suspense></details>
      <div className="card-skills"><b>Skills</b><div className="skill-list">{candidate.skills.slice(0, 7).map(skill => <span key={skill}><Check />{skill}</span>)}</div></div>
    </div>
    <div className="candidate-actions">
      <label className="compare-check"><input type="checkbox" checked={selected} onChange={toggle} aria-label={`Compare ${candidate.full_name}`}/><span className="compare-label">Compare</span></label>
      {roleProgress&&roleProgress!=='Not assigned to this role'&&<p className="role-search-progress"><b>This role:</b> {roleProgress}</p>}<label className="card-stage-label">Recruiter interaction
      <select className={`stage-select ${candidate.stage === 'non_relevant' || candidate.stage === 'rejected' ? 'stage-closed' : candidate.stage ? 'stage-active' : ''}`} aria-label={`Recruiter interaction for ${candidate.full_name}`} title="Your recruiter interaction status; role progress is tracked separately" value={candidate.stage || ''} onChange={e => status(e.target.value)}>
        <option value="">No interaction recorded</option>{candidate.stage && !interactionStages.some(([value])=>value===candidate.stage) && <option value={candidate.stage} disabled>{recruiterStageLabel(candidate.stage)} (previous record)</option>}{interactionStages.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select></label>
      <div className="reference-card-actions">{(candidate.email || whatsapp) && <div className="contact-icon-row">{whatsapp && <a href={whatsapp} target="_blank" rel="noreferrer" aria-label={`WhatsApp ${candidate.full_name}`} title="WhatsApp"><MessageCircle /></a>}{candidate.email && <a href={`mailto:${candidate.email}`} aria-label={`Email ${candidate.full_name}`} title="Email"><Mail /></a>}</div>}
      <button className="primary small" onClick={open}>View profile</button></div>{roleAction}
      {(candidate.work_preferences.length > 0 || candidate.employment_type) && <div className="stage-signals"><b>Preference signals</b><div>{candidate.work_preferences.slice(0, 2).map(preference => <span key={preference}>{preference}</span>)}{candidate.employment_type && <span>{candidate.employment_type}</span>}</div></div>}
    </div>
  </article>
}

function NonRelevantDialog({ candidateName, reasons, note, saving, toggleReason, setNote, cancel, save }: {
  candidateName: string
  reasons: string[]
  note: string
  saving: boolean
  toggleReason: (reason: string) => void
  setNote: (note: string) => void
  cancel: () => void
  save: (event: FormEvent) => void
}) {
  const dialogRef = useDialogFocus(cancel)
  return <div className="overlay non-relevant-overlay recruiter-results-ui" role="presentation">
    <form ref={dialogRef as React.RefObject<HTMLFormElement>} tabIndex={-1} className="non-relevant-modal" role="dialog" aria-modal="true" aria-labelledby="non-relevant-title" onSubmit={save}>
      <h2 id="non-relevant-title">Why is {candidateName} not relevant?</h2>
      <p>This helps improve future result quality for recruiters.</p>
      <fieldset><legend className="sr-only">Select all reasons that apply</legend><div className="non-relevant-reasons">
        {nonRelevantOptions.map(reason => <label key={reason} className={reasons.includes(reason) ? 'selected' : ''}><input type="checkbox" checked={reasons.includes(reason)} onChange={() => toggleReason(reason)} /><span>{reason}</span></label>)}
      </div></fieldset>
      <label className="non-relevant-note"><span className="sr-only">Additional feedback</span><textarea value={note} onChange={event => setNote(event.target.value)} placeholder="Add a short note for the search quality team…" maxLength={1000} /></label>
      <div className="non-relevant-actions"><button type="button" onClick={cancel}>Cancel</button><button className="primary" disabled={saving || (reasons.length === 0 && !note.trim())}>{saving ? 'Saving…' : 'Save feedback'}</button></div>
    </form>
  </div>
}

export function ProfileDrawer({ candidate, close, open360, roleAction }: {
  status:(value:string)=>void; candidate: Candidate; close: () => void; refresh: () => void; projects: Project[]; roleAction?: React.ReactNode
  selectedProject: number | null; addToProject: (projectId: number, candidateId: number) => void; open360: (id: number) => void; openInterviews:(project:number,candidate:number)=>void
}) {
  const guardedClose=()=>{if(window.dispatchEvent(new Event('enter-recruiter-before-navigate',{cancelable:true})))close()}
  const dialogRef = useDialogFocus(guardedClose)
  const facts = [
    ['Location', candidate.location || 'Not shared'],
    ['Experience', experienceDisplay(candidate)],
    ['Notice period', candidate.notice_period_days == null ? 'Not shared' : candidate.notice_period_days === 0 ? 'Immediate' : `${candidate.notice_period_days} days`],
    ['Current salary', candidate.current_salary_lpa ? `${candidate.current_salary_lpa} LPA` : 'Not shared'],
  ]
  return <div ref={dialogRef as React.RefObject<HTMLDivElement>} tabIndex={-1} className="overlay recruiter-results-ui reference-profile-overlay" role="dialog" aria-modal="true" aria-label="Candidate profile"><div className="profile-drawer reference-profile-modal simplified-profile">
    <div className="reference-profile-head">
      <div className="reference-profile-avatar">{candidate.full_name.split(' ').map(v => v[0]).join('').slice(0, 2)}</div>
      <div>
        <div className="reference-profile-title"><h2>{candidate.full_name}</h2><div className="reference-profile-links">
          {candidate.linkedin_url && /^https?:\/\//i.test(candidate.linkedin_url) && <a href={candidate.linkedin_url} target="_blank" rel="noopener noreferrer" aria-label="LinkedIn"><LinkedInMark /></a>}
          {candidate.github_url && /^https?:\/\//i.test(candidate.github_url) && <a href={candidate.github_url} target="_blank" rel="noopener noreferrer" aria-label="GitHub"><GithubMark /></a>}
        </div></div>
        <div className="reference-profile-role">{candidate.headline}{candidate.current_company && ` · ${candidate.current_company}`}</div><p className="profile-header-education">{candidate.education.join(' · ')}</p>
      </div>
      <button className="reference-profile-close" aria-label="Close candidate profile" onClick={guardedClose}><X /></button>
    </div>
    <div className="reference-profile-body">
      <ResumeAccess resume={candidate.latest_resume}/>{!candidate.latest_resume&&<p className="profile-resume-unavailable">No authorised resume available.</p>}
      <div className="skill-list reference-profile-skills">{candidate.skills.map(skill=><span key={skill}>{skill}</span>)}</div>
      <div className="reference-profile-facts">{facts.map(([label,value])=><div key={label}><span>{label}</span><b>{value}</b></div>)}</div>
      {roleAction}
      <section className="reference-profile-panel" aria-label="Candidate overview">
        <h4>Professional summary</h4><p>{candidate.summary||'No summary provided.'}</p>
        <h4>Important details</h4><p>{[candidate.meaningful_work,candidate.work_preferences.join(', '),candidate.employment_type].filter(Boolean).join(' · ')||'Not shared'}</p>
        <p>Expected compensation: {candidate.expected_salary_lpa ? `${candidate.expected_salary_lpa} LPA`:'Not shared'} · Availability: {candidate.notice_period_days == null ? 'Not shared' : candidate.notice_period_days === 0 ? 'Immediate' : `${candidate.notice_period_days} days notice`}</p>

        <div className="reference-profile-outreach">{candidate.email&&<a href={`mailto:${candidate.email}`}>Email candidate</a>}{candidate.phone&&<a href={`https://wa.me/${candidate.phone.replace(/\D/g,'')}`} target="_blank" rel="noreferrer">WhatsApp</a>}</div>
        <button type="button" onClick={()=>open360(candidate.id)}>Open in My Candidates</button>
      </section>
    </div>
  </div></div>
}

function CompareModal({ candidates, close }: { candidates: Candidate[]; close: () => void }) {
  const dialogRef = useDialogFocus(close)
  const rows: Array<[string, (candidate: Candidate) => string]> = [
    ['Experience', c => experienceDisplay(c)], ['Location', c => c.location || 'Not shared'],
    ['Current compensation', c => c.current_salary_lpa ? `₹${c.current_salary_lpa} LPA` : 'Not shared'],
    ['Expected salary', c => c.expected_salary_lpa ? `₹${c.expected_salary_lpa} LPA` : 'Not shared'],
    ['Notice period', c => c.notice_period_days == null ? 'Unknown' : `${c.notice_period_days} days`],
    ['Work preferences', c => c.work_preferences.join(', ') || 'Not added'],
    ['Employment type', c => c.employment_type || 'Not added'],
    ['Skills', c => c.skills.join(', ') || 'Not added'],
    ['Career history', c => c.work_experiences.map(item => `${item.role} · ${item.company}`).join('\n') || 'Not added'],
    ['Education', c => c.education.join('\n') || 'Not added'],
    ['Meaningful work', c => c.meaningful_work || 'Not added'],
  ]
  return <div ref={dialogRef as React.RefObject<HTMLDivElement>} tabIndex={-1} className="overlay recruiter-results-ui" role="dialog" aria-modal="true" aria-labelledby="candidate-comparison-title"><div className="compare-modal"><button className="close" aria-label="Close candidate comparison" onClick={close}><X /></button><div className="eyebrow">SIDE-BY-SIDE</div><h2 id="candidate-comparison-title">Candidate comparison</h2>
    <div className="compare-scroll" role="region" aria-label="Comparison details" tabIndex={0}><div className="compare-table" style={{ gridTemplateColumns: `150px repeat(${candidates.length}, minmax(190px, 1fr))` }}>
      <div /><>{candidates.map(c => <div className="compare-name" key={c.id}><b>{c.full_name}</b><span>{c.headline}</span></div>)}</>
      {rows.map(([label, value]) => <div className="compare-row" key={label} style={{ display: 'contents' }}><b>{label}</b>{candidates.map(c => <div key={c.id}>{value(c).split('\n').map(line => <span key={line}>{line}</span>)}</div>)}</div>)}
    </div></div>
  </div></div>
}

const emptyRecruiterFilters = {
  role: '', skills: '', location: '', min_experience: '', max_experience: '',
  notice_period_days: '', min_salary_lpa: '', max_salary_lpa: '',
  work_preferences: '', employment_type: '', stage: '',
}
const recruiterFilterLabels: Record<keyof typeof emptyRecruiterFilters, string> = {
  role: 'Role', skills: 'Skills', location: 'Location', min_experience: 'Min. years',
  max_experience: 'Max. years', notice_period_days: 'Max. notice (days)',
  min_salary_lpa: 'Min. LPA', max_salary_lpa: 'Max. LPA',
  work_preferences: 'Work mode', employment_type: 'Employment', stage: 'Stage',
}

function RecruiterPortal({ user, logout, goHome }: { user: User; logout: () => void; goHome: () => void }) {


  const initialModule = () => recruiterModules.find(([key]) => window.location.pathname === `/recruiter/${key}`)?.[0] || 'search'
  const [module, setModule] = useState<RecruiterModule>(initialModule)
  const [candidate360, setCandidate360] = useState<number | undefined>(()=>{const id=Number(new URLSearchParams(window.location.search).get('candidate'));return Number.isSafeInteger(id)&&id>0?id:undefined})
  const [interviewScope, setInterviewScope] = useState<[number, number] | undefined>(()=>{const params=new URLSearchParams(window.location.search);const project=Number(params.get('project'));const candidate=Number(params.get('candidate'));return [project,candidate].every(value=>Number.isSafeInteger(value)&&value>0)?[project,candidate]:undefined})
  function navigate(next: RecruiterModule) { if(!window.dispatchEvent(new Event('enter-recruiter-before-navigate',{cancelable:true})))return false; setModule(next); window.history.pushState({}, '', next === 'search' ? (sourceRole?`/recruiter?source_role=${sourceRole}`:'/recruiter') : `/recruiter/${next}`); return true }
  useEffect(() => { const change = () => {if(!window.dispatchEvent(new Event('enter-recruiter-before-navigate',{cancelable:true}))){window.history.pushState({},'',module==='search'?'/recruiter':`/recruiter/${module}`);return}setModule(initialModule())}; window.addEventListener('popstate', change); return () => window.removeEventListener('popstate', change) }, [module])
  const railRef = useRef<HTMLElement>(null)
  useEffect(() => {
    const alignCurrent = () => {
      const rail = railRef.current
      const current = rail?.querySelector<HTMLElement>('[aria-current="page"]')
      if (rail && current && window.innerWidth <= 700) {
        rail.scrollLeft = current.offsetLeft - rail.clientWidth / 2 + current.clientWidth / 2
      }
    }
    alignCurrent()
    window.addEventListener('resize', alignCurrent)
    return () => window.removeEventListener('resize', alignCurrent)
  }, [module])
  const [railExpanded, setRailExpanded] = useState(true)
  const [railTooltip,setRailTooltip]=useState<{label:string;x:number;y:number}|null>(null)
  function showRailTooltip(event:React.SyntheticEvent<HTMLElement>){
    if(railExpanded||window.innerWidth<=700)return
    const button=(event.target as Element).closest('button')
    const label=button?.getAttribute('aria-label')||button?.getAttribute('title')
    if(!button||!label)return
    if(button.classList.contains('rail-toggle')){setRailTooltip(null);return}
    button.removeAttribute('title')
    const rect=button.getBoundingClientRect()
    setRailTooltip({label,x:rect.right+10,y:Math.min(window.innerHeight-20,Math.max(20,rect.top+rect.height/2))})
  }
  const [evidenceStageOverrides,setEvidenceStageOverrides] = useState<Record<number,string>>({})
  const [evidenceResultsVisible,setEvidenceResultsVisible] = useState(false)
  const [evidenceQuery, setEvidenceQuery] = useState<{ query: string; revision: number; criteria?: FrameworkCriteria; saved?: EngineeringSaved; sourceRole?: number } | null>(()=>{const params=new URLSearchParams(window.location.search);const role=Number(params.get('source_role'));const prompt=params.get('q')||'';return initialModule()==='search'&&Number.isSafeInteger(role)&&role>0&&prompt.trim()?{query:prompt,revision:1,sourceRole:role}:null})
  const [sourceRole,setSourceRole] = useState(() => {const value=Number(new URLSearchParams(window.location.search).get('source_role'));return Number.isSafeInteger(value)&&value>0?value:null})
  const [initialRolePrompt] = useState(() => new URLSearchParams(window.location.search).get('q') || '')
  const sourcePipeline=useResource<RolePipelineData>(sourceRole?`/positions/${sourceRole}/pipeline/`:null,false,true)
  useRefreshOnFocus(sourcePipeline.reload)
  useEffect(()=>{const refresh=()=>sourcePipeline.reload();window.addEventListener('enter-recruiter-saved',refresh);return()=>window.removeEventListener('enter-recruiter-saved',refresh)},[sourcePipeline])
  const roleProgress=(candidateId:number)=>{const member=sourcePipeline.data?.candidates?.find(c=>c.candidate_id===candidateId);return sourceRole?(sourcePipeline.loading?'Checking role progress…':sourcePipeline.error?'Role progress unavailable':member?`${member.stage==='screened'?'Qualified':sourcePipeline.data?.stages?.find(s=>s.key===member.step)?.label||member.stage} · ${member.recruiter}`:'Not assigned to this role'):undefined}
  const [query, setQuery] = useState(() => window.location.pathname.replace(/\/$/, '') === '/recruiter' ? new URLSearchParams(window.location.search).get('q') || '' : '')
  const [search, setSearch] = useState<Search | null>(null)
  const [recents, setRecents] = useState<Search[]>([])
  const [projectsStatus,setProjectsStatus]=useState<'loading'|'ready'|'error'>('loading')
  const [recentsStatus,setRecentsStatus]=useState<'loading'|'ready'|'error'>('loading')
  const [filterChipHost,setFilterChipHost]=useState<HTMLDivElement|null>(null)
  const [historyError,setHistoryError]=useState('')
  const recordedExecutions=useRef(new Set<string>())
  const historyQueue=useRef<Promise<void>>(Promise.resolve())
  const [answer, setAnswer] = useState('')
  const [results, setResults] = useState<SearchResult[]>([])
  const [resultsLoaded, setResultsLoaded] = useState(false)
  const [selected, setSelected] = useState<number[]>([])
  const [profile, setProfile] = useState<Candidate | null>(null)
  const [comparison, setComparison] = useState<Candidate[]>([])
  const [notifications, setNotifications] = useState<Notification[]>([])
  const [projects, setProjects] = useState<Project[]>([])
  const [selectedProject, setSelectedProject] = useState<number | null>(null)
  const [projectDetail, setProjectDetail] = useState<ProjectDetail | null>(null)
  const recordRecentSearch=useCallback((executedQuery:string,snapshot:EngineeringSaved,executionId:string)=>{
    if(recordedExecutions.current.has(executionId))return
    recordedExecutions.current.add(executionId)
    const project=sourceRole?undefined:selectedProject||undefined
    historyQueue.current=historyQueue.current.then(async()=>{
      let item:Search
      try { item=await api.createSearch(executedQuery,project,snapshot,sourceRole||undefined) }
      catch(error) {
        // A 429 rejects the write before creation, so a single delayed retry is safe.
        // Never retry ambiguous network/server failures that could duplicate history.
        if(!(error instanceof ApiError)||error.status!==429||!error.retryAfterMs||error.retryAfterMs>300000)throw error
        setHistoryError('Recent Searches is temporarily busy. Updating automatically shortly…')
        await new Promise(resolve=>window.setTimeout(resolve,error.retryAfterMs+250))
        item=await api.createSearch(executedQuery,project,snapshot,sourceRole||undefined)
      }
      if(!item.engineering)throw new Error('Search history did not preserve engineering criteria.')
      setRecents(old=>[item,...old.filter(row=>row.id!==item.id)].sort((a,b)=>(Date.parse(b.created_at)||0)-(Date.parse(a.created_at)||0)))
      setRecentsStatus('ready')
      setHistoryError('')
    }).catch(()=>setHistoryError('Recent Searches could not be updated. Your search results are still available.'))
  },[selectedProject,sourceRole])
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [filters, setFilters] = useState(emptyRecruiterFilters)
  const [appliedFilters, setAppliedFilters] = useState(emptyRecruiterFilters)
  const [filterOpen, setFilterOpen] = useState(false)
  const filterPanelRef = useRef<HTMLElement>(null)
  useEffect(() => {
    const panel = filterPanelRef.current
    if (!filterOpen || !panel) return
    panel.querySelector<HTMLButtonElement>('button')?.focus({ preventScroll: true })
  }, [filterOpen])
  function closeFilters() {
    setFilterOpen(false)
    document.querySelector<HTMLButtonElement>('.results-toolbar .filter-button')?.focus({ preventScroll: true })
  }
  function filterPanelKeys(event: React.KeyboardEvent<HTMLElement>) {
    if (event.key === 'Escape') { event.preventDefault(); closeFilters(); return }
    if (event.key !== 'Tab' || !window.matchMedia('(max-width: 700px)').matches) return
    const controls = Array.from(event.currentTarget.querySelectorAll<HTMLElement>('button:not(:disabled), input, select'))
    const first = controls[0], last = controls[controls.length - 1]
    if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus() }
    else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus() }
  }
  const [workspacePanel, setWorkspacePanel] = useState<'recents' | 'projects' | 'updates' | null>(null)
  const [newProjectName, setNewProjectName] = useState('')
  const [voiceListening, setVoiceListening] = useState(false)
  const [nonRelevantCandidate, setNonRelevantCandidate] = useState<{ id: number; name: string } | null>(null)
  const [nonRelevantReasons, setNonRelevantReasons] = useState<string[]>([])
  const [nonRelevantNote, setNonRelevantNote] = useState('')
  const [savingFeedback, setSavingFeedback] = useState(false)
  useEffect(() => {
    let active=true
    void api.searches().then(s=>{if(active){setRecents(s);setRecentsStatus('ready')}}).catch(()=>{if(active)setRecentsStatus('error')})
    void api.notifications().then(n=>{if(active)setNotifications(n)}).catch(()=>{/* Updates can be retried independently. */})
    void api.projects().then(p=>{if(active){setProjects(p);setProjectsStatus('ready')}}).catch(()=>{if(active)setProjectsStatus('error')})
    return ()=>{active=false}
  }, [])
  const activeProject = projects.find(item => item.id === selectedProject)
  const isSearchView = !projectDetail && !resultsLoaded && !evidenceResultsVisible

  async function refreshProjects(openId?: number) {
    const next = await api.projects()
    setProjects(next)
    if (openId) setProjectDetail(await api.project(openId))
  }
  async function createProject(event: FormEvent) {
    event.preventDefault()
    if (!newProjectName.trim()) return
    setBusy(true); setError('')
    try {
      const project = await api.createProject(newProjectName.trim())
      setNewProjectName(''); setSelectedProject(project.id)
      await refreshProjects()
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not create the project.') }
    finally { setBusy(false) }
  }
  function startVoiceSearch() {
    const speechWindow = window as typeof window & {
      SpeechRecognition?: SpeechRecognitionConstructor
      webkitSpeechRecognition?: SpeechRecognitionConstructor
    }
    const Recognition = speechWindow.SpeechRecognition || speechWindow.webkitSpeechRecognition
    if (!Recognition) {
      setError('Voice search is not supported in this browser. You can type your search instead.')
      return
    }
    const recognition = new Recognition()
    recognition.lang = 'en-IN'
    recognition.interimResults = false
    recognition.onresult = event => { setQuery(event.results[0][0].transcript); setError('') }
    recognition.onerror = () => setError('I could not hear that clearly. Please try again or type your search.')
    recognition.onend = () => setVoiceListening(false)
    setVoiceListening(true)
    recognition.start()
  }
  async function begin(event: FormEvent) {
    event.preventDefault()
    if (!query.trim()) return
    setSearch(null); setResults([]); setResultsLoaded(false); setProjectDetail(null); setEvidenceResultsVisible(false)
    setError(''); setMessage('')
    setEvidenceQuery(previous => ({ query, revision: (previous?.revision || 0) + 1, sourceRole:sourceRole&&query.trim()===initialRolePrompt.trim()?sourceRole:undefined }))
  }
  async function clarifyWith(value: string) {
    if (!search || !value.trim()) return; setBusy(true); setError(''); setMessage('')
    try { const next = await api.answerSearch(search.id, value); setSearch(next); setAnswer(''); setRecents(old => old.map(item => item.id === next.id ? next : item)); if (next.state === 'complete') await loadResults(next.id) }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not continue.') } finally { setBusy(false) }
  }
  async function loadResults(id = search?.id, nextFilters = filters) {
    if (!id) return
    const params = new URLSearchParams(Object.entries(nextFilters).filter(([, value]) => value)).toString()
    try { const payload = await api.results(id, params ? `?${params}` : ''); setSearch(payload.search); setResults(payload.results); setAppliedFilters({ ...nextFilters }); setResultsLoaded(true); setProjectDetail(null) }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not load candidates.') }
  }
  async function openProfile(id: number) { try { const candidate = await api.candidate(id); setProfile(candidate); setResults(old => old.map(row => row.candidate.id === id ? { ...row, candidate: { ...row.candidate, viewed: true } } : row)); } catch (e) { setError(e instanceof Error ? e.message : 'Could not open candidate.'); window.dispatchEvent(new Event('enter-recruiter-access-changed')) } }
  async function persistStatus(id: number, value: string, reason = '', note = '') { try { if (value) await api.setStatus(id, value, reason, note); else await api.clearStatus(id); setEvidenceStageOverrides(old=>({...old,[id]:value})); setResults(old => old.map(row => row.candidate.id === id ? { ...row, candidate: { ...row.candidate, stage: value } } : row)); if (profile?.id === id) setProfile({ ...profile, stage: value }) } catch (e) { setError(e instanceof Error ? e.message : 'Status failed.'); throw e } }
  function setStatus(id: number, name: string, value: string) {
    if (value === 'non_relevant') {
      setNonRelevantCandidate({ id, name }); setNonRelevantReasons([]); setNonRelevantNote(''); return
    }
    void persistStatus(id, value)
  }
  function toggleNonRelevantReason(reason: string) { setNonRelevantReasons(old => old.includes(reason) ? old.filter(item => item !== reason) : [...old, reason]) }
  async function saveNonRelevant(event: FormEvent) {
    event.preventDefault()
    if (!nonRelevantCandidate || (nonRelevantReasons.length === 0 && !nonRelevantNote.trim())) return
    setSavingFeedback(true)
    try {
      await persistStatus(nonRelevantCandidate.id, 'non_relevant', nonRelevantReasons.join(', '), nonRelevantNote.trim())
      setNonRelevantCandidate(null); setNonRelevantReasons([]); setNonRelevantNote('')
    } catch { /* persistStatus presents the error */ } finally { setSavingFeedback(false) }
  }
  async function compare() { try { setComparison(await api.compare(selected)) } catch (e) { setError(e instanceof Error ? e.message : 'Comparison failed.') } }
  function chooseRecent(item: Search) { if(!navigate('search'))return; setError(''); setMessage(''); if (item.engineering) { setSearch(null); setQuery(item.query); setEvidenceQuery({query:item.query,revision:Date.now(),saved:item.engineering}); setEvidenceResultsVisible(false); setResultsLoaded(false); setProjectDetail(null); setSelectedProject(item.project); setWorkspacePanel(null); return } setEvidenceQuery(null); setEvidenceResultsVisible(false); setSearch(item); setQuery(item.query); setAnswer(''); setResults([]); setResultsLoaded(false); setProjectDetail(null); setSelectedProject(item.project); setWorkspacePanel(null); if (item.state === 'complete') loadResults(item.id) }
  async function openProject(id: number) { if(!navigate('search'))return; setError(''); setSelectedProject(id); setWorkspacePanel(null); setResultsLoaded(false); setSearch(null); try { setProjectDetail(await api.project(id)) } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not open project.') } }
  async function addToProject(projectId: number, candidateId: number) { try { await api.addCandidateToProject(projectId, candidateId); await refreshProjects(projectDetail?.project.id === projectId ? projectId : undefined); setMessage(`Candidate saved to ${projects.find(item => item.id === projectId)?.name || 'project'}.`) } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not save candidate.') } }
  async function removeFromProject(candidateId: number) { if (!projectDetail) return; try { await api.removeCandidateFromProject(projectDetail.project.id, candidateId); await refreshProjects(projectDetail.project.id); setMessage('Candidate removed from the project.') } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not remove candidate.') } }
  async function openNotification(item: Notification) { try { if (!item.is_read) { await api.markNotificationRead(item.id); setNotifications(old => old.map(value => value.id === item.id ? { ...value, is_read: true } : value)) } await openProfile(item.candidate); setWorkspacePanel(null) } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not open candidate update.') } }
  function startNewSearch() {
    if(!navigate('search'))return
    setSourceRole(null);window.history.replaceState({},'', '/recruiter')
    setEvidenceResultsVisible(false);setEvidenceQuery(null);setSearch(null);setProjectDetail(null);setQuery('');setResults([]);setResultsLoaded(false);setSelected([]);setWorkspacePanel(null)
  }
  function toggleWorkspacePanel(panel: 'recents' | 'projects' | 'updates') {
    setFilterOpen(false)
    setWorkspacePanel(current => current === panel ? null : panel)
  }
  function applyQuickStage(stage: string) {
    const nextFilters = { ...filters, stage }
    setFilters(nextFilters)
    loadResults(search?.id, nextFilters)
  }

  const sidebarToggle=<button key="sidebar-toggle" className="rail-toggle" aria-label={railExpanded ? 'Collapse sidebar' : 'Expand sidebar'} aria-expanded={railExpanded} onClick={() => setRailExpanded(value => !value)}>{railExpanded?<PanelLeft/>:<EnterLogo decorative className="rail-expand-wordmark"/>}</button>
  return <Shell hideHeader user={user} logout={()=>{if(window.dispatchEvent(new Event('enter-recruiter-before-navigate',{cancelable:true})))logout()}} goHome={()=>{if(window.dispatchEvent(new Event('enter-recruiter-before-navigate',{cancelable:true})))goHome()}} noticeCount={notifications.filter(n => !n.is_read).length}>
    <KeyboardShortcuts/>{railTooltip&&!railExpanded&&<div role="tooltip" className="recruiter-rail-tooltip" style={{left:railTooltip.x,top:railTooltip.y}}>{railTooltip.label}</div>}<main className={`recruiter-page recruiter-integrated ${isSearchView ? 'recruiter-search-mode' : ''} ${projectDetail ? 'project-workspace-mode' : ''} ${workspacePanel ? 'workspace-panel-open' : ''}`}>
      <nav ref={railRef} className={`recruiter-rail ${railExpanded ? 'rail-expanded' : 'rail-collapsed'}`} aria-label="Recruiter workspace" onMouseOver={showRailTooltip} onMouseLeave={()=>setRailTooltip(null)} onFocusCapture={showRailTooltip} onBlurCapture={()=>setRailTooltip(null)} onClickCapture={()=>setRailTooltip(null)}>
        <div className="rail-tools" aria-label="ENTER workspace tools">{!railExpanded&&sidebarToggle}<button type="button" className="rail-brand-link" aria-label="Back to the enter website" onClick={()=>{if(window.dispatchEvent(new Event('enter-recruiter-before-navigate',{cancelable:true})))goHome()}}><EnterLogo className="rail-brand"/></button><button className={workspacePanel === 'updates' ? 'rail-updates active' : 'rail-updates'} title="Candidate updates" aria-label="Candidate updates" aria-expanded={workspacePanel === 'updates'} onClick={() => toggleWorkspacePanel('updates')}><Bell />{notifications.some(item => !item.is_read) && <span>{notifications.filter(item => !item.is_read).length}</span>}</button>{railExpanded&&sidebarToggle}</div>
        <p className="rail-workspace-title">Recruiter workspace</p>
        <button className={module==='search'?'rail-search active':'rail-search'} type="button" aria-label="Search" title="Start a new search" aria-current={module==='search'?'page':undefined} onClick={startNewSearch}><SearchIcon/><small className="rail-label">Search</small></button>
        <p className="rail-section-title">RECRUITMENT</p>
        {recruiterModules.filter(([key])=>['positions','candidates','companies'].includes(key)).sort((a,b)=>['positions','candidates','companies'].indexOf(a[0])-['positions','candidates','companies'].indexOf(b[0])).map(([key, title, Icon]) => <button key={key} className={module === key ? 'active' : ''} aria-label={key==='positions'?'Primary Roles':key==='candidates'?'My Candidates':title} aria-current={module === key ? 'page' : undefined} onClick={() => { navigate(key); setWorkspacePanel(null) }}><Icon /><small className="rail-label">{key==='positions'?'Primary Roles':key==='candidates'?'My Candidates':title}</small></button>)}
        <p className="rail-section-title">MY WORKSPACE</p>
        {recruiterModules.filter(([key])=>key==='reports').map(([key,,Icon])=><button key={key} className={module===key?'active':''} onClick={()=>navigate(key)}><Icon/><small className="rail-label">Performance</small></button>)}
        <div className="rail-footer"><div className="rail-account"><span aria-hidden="true">{user.full_name.slice(0,1)}</span><div>My Account<small>Recruiter</small></div></div></div>
      </nav>
      <section className="recruiter-content">
        <nav className="recruiter-communication-nav" aria-label="Recruiter quick navigation"><button type="button" aria-label="Search candidates" onClick={startNewSearch}><SearchIcon size={17}/></button><MessageNavButton open={()=>{navigate('messages');setWorkspacePanel(null)}}/></nav>
        {module==='search'&&sourceRole&&<RoleSearchContext roleId={sourceRole}/>}
        {module !== 'search' ? <RecruiterOperations key={`${module}-${candidate360 || ''}-${interviewScope?.join('-') || ''}`} module={module} candidateId={candidate360} interviewScope={interviewScope} openCandidate={id => void openProfile(id)} openInterview={(p,c) => { if(navigate('interviews'))setInterviewScope([p,c]) }} /> : <>
        {message && <div className="recruiter-toast"><Check size={16} />{message}<button onClick={() => setMessage('')}><X size={14} /></button></div>}
        {error && evidenceResultsVisible && !projectDetail && <p className="error" role="alert">{error}</p>}
                {projectDetail ? <ProjectWorkspace detail={projectDetail} error={error} stageLabel={recruiterStageLabel} openCandidate={openProfile} removeCandidate={removeFromProject} openSearch={chooseRecent} startSearch={() => { setProjectDetail(null); setQuery(''); setSearch(null) }} /> : !resultsLoaded && !evidenceResultsVisible && <RecruiterSearch
          query={query} setQuery={setQuery} search={search} answer={answer} setAnswer={setAnswer}
          submit={begin} clarify={clarifyWith} busy={busy} error={error}
          projectName={activeProject?.name} clearProject={() => setSelectedProject(null)}
          voiceListening={voiceListening} startVoiceSearch={startVoiceSearch}
        />}
        {evidenceResultsVisible && evidenceQuery && !projectDetail && <form className="evidence-results-composer chat-composer" aria-label="Search for candidates" onSubmit={begin}>
          <input aria-label="Candidate search" value={query} onChange={e => setQuery(e.target.value)} placeholder="Describe the engineers you need" />
          <button className="search-enter-button" aria-label="Search talent" disabled={busy || !query.trim()}><img src="/enter-logo.jpeg" alt=""/></button>
        </form>}
        <div className={`recruiter-search-controls ${evidenceResultsVisible ? 'search-controls-results' : ''}`}>
        {!projectDetail&&<div className="search-quick-actions" aria-label="Recruiter quick actions"><button type="button" onClick={()=>{if(navigate('imports'))window.history.replaceState({},'', '/recruiter/imports?method=manual')}} title="Stage candidate details privately for review; does not publish">+ Add Candidate</button><button type="button" onClick={()=>{if(navigate('imports'))window.history.replaceState({},'', '/recruiter/imports?method=bulk')}}>Bulk Upload Resumes</button><button type="button" data-open-recent-searches onClick={()=>toggleWorkspacePanel('recents')}>Saved Searches</button><SearchTools query={query} ingest={(method,source)=>{if(navigate('imports'))window.history.replaceState({},'', `/recruiter/imports?method=${method}${source?`&source=${encodeURIComponent(source)}`:''}`)}} onRecommend={(query,snapshot)=>{setQuery(query);setEvidenceQuery({query,revision:Date.now(),saved:snapshot});setEvidenceResultsVisible(false);setResultsLoaded(false);setSelected([]);setWorkspacePanel(null)}}/>
        {!projectDetail && <FrameworkSearch selectionTarget={evidenceResultsVisible ? filterChipHost : null} triggerLabel="Advanced Filters" key={`framework-${evidenceQuery?.revision || 'initial'}`} activeCriteria={evidenceQuery?.saved?.criteria || evidenceQuery?.criteria} onSearch={criteria => {
          setEvidenceQuery({query: criteria.engineering_role, revision: Date.now(), criteria})
          setQuery(criteria.engineering_role)
          setResultsLoaded(false); setSelected([]); setWorkspacePanel(null)
        }} />}
        </div>}

        {historyError&&<p className="search-history-status" role="status">{historyError}</p>}
        </div>
        {evidenceQuery && !projectDetail && <EvidenceSearch stageOverrides={evidenceStageOverrides} key={`evidence-${evidenceQuery.revision}`} query={evidenceQuery.query} structuredCriteria={evidenceQuery.criteria} sourceRole={evidenceQuery.sourceRole} contextRole={sourceRole||undefined} savedSearch={evidenceQuery.saved} filterChipRef={setFilterChipHost} onExecuted={recordRecentSearch} onResults={setEvidenceResultsVisible} onOpenProfile={id => void openProfile(id)}
          renderToolbar={(count,refine,stageControl)=><div className="results-head results-toolbar"><h1>Showing {count} of {count} results</h1><div className="results-toolbar-actions"><button className="header-compare" aria-label="Compare" disabled={selected.length<2} onClick={compare}>Compare ({selected.length})</button>{stageControl}<button className="filter-button" aria-label="Refine" onClick={refine}><SlidersHorizontal /></button></div></div>}
          renderCandidate={candidate=><CandidateCard roleAction={sourceRole?<RoleSearchAssign roleId={sourceRole} candidateId={candidate.id} added={Boolean(sourcePipeline.data?.candidates?.some(member=>member.candidate_id===candidate.id))} canAdd={Boolean(sourcePipeline.data?.can_move)&&!sourcePipeline.loading&&!sourcePipeline.error} onAdded={sourcePipeline.reload}/>:undefined} roleProgress={roleProgress(candidate.id)} active={profile?.id===candidate.id} result={{candidate:{...candidate,stage:evidenceStageOverrides[candidate.id] ?? candidate.stage},match_score:0,match_reasons:[]}} selected={selected.includes(candidate.id)} toggle={()=>setSelected(old=>old.includes(candidate.id)?old.filter(id=>id!==candidate.id):old.length<4?[...old,candidate.id]:old)} open={()=>void openProfile(candidate.id)} status={value=>setStatus(candidate.id,candidate.full_name,value)} />} />}
        {resultsLoaded && <div className="results-view recruiter-results-ui">
          <div className="results-head results-toolbar"><div><h1>Showing {results.length} of {results.length} results</h1><p>{search?.query}{search?.project_name && ` · ${search.project_name}`}</p></div><div className="results-toolbar-actions"><button className="header-compare" aria-label="Compare" disabled={selected.length < 2} onClick={compare}>Compare ({selected.length})</button><select aria-label="Quick result filter" value={filters.stage} onChange={event => applyQuickStage(event.target.value)}><option value="">All stages</option><option value="unviewed">Not viewed</option><option value="viewed">Viewed</option>{interactionStages.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select><button className={`filter-button ${filterOpen ? 'active' : ''}`} onClick={() => { setWorkspacePanel(null); setFilterOpen(value => !value) }} aria-expanded={filterOpen} aria-label={filterOpen ? 'Hide filters' : 'Refine'} title={filterOpen ? 'Hide filters' : 'Refine'}><SlidersHorizontal /></button></div></div>
          {Object.values(appliedFilters).some(Boolean) && <div className="applied-result-filters" aria-label="Applied filters"><b>Applied filters</b>{Object.entries(appliedFilters).filter(([, value]) => value).map(([key, value]) => <span key={key}>{recruiterFilterLabels[key as keyof typeof emptyRecruiterFilters]}: {key === 'stage' ? ({ viewed: 'Viewed', unviewed: 'Not viewed' }[value] || recruiterStageLabel(value)) : value}</span>)}</div>}
          <div className={`results-layout ${filterOpen ? 'refine-open' : ''}`}>
          <div className="results-column">
          <InlineError value={error} />
          {results.length === 0 ? <div className="empty-results"><SearchIcon size={28} /><h2>No candidates match these filters</h2><p>Broaden the role, skills, location, experience, notice, compensation, or preference criteria.</p><button className="primary small" onClick={() => { setFilters(emptyRecruiterFilters); loadResults(search?.id, emptyRecruiterFilters) }}>Clear filters</button></div> : <div className="candidate-list">{results.map(result => <CandidateCard roleProgress={roleProgress(result.candidate.id)} key={result.candidate.id} result={result} selected={selected.includes(result.candidate.id)} toggle={() => setSelected(old => old.includes(result.candidate.id) ? old.filter(id => id !== result.candidate.id) : old.length < 4 ? [...old, result.candidate.id] : old)} open={() => openProfile(result.candidate.id)} status={value => setStatus(result.candidate.id, result.candidate.full_name, value)} />)}</div>}
          </div>
          {filterOpen && <aside ref={filterPanelRef} className="results-filter-panel" aria-label="Refine candidate results" onKeyDown={filterPanelKeys}><div className="filter-panel-head"><div><span>REFINE</span><h2>Shape the shortlist</h2></div><button aria-label="Close filters" title="Close filters" onClick={closeFilters}><X /></button></div><form id="recruiter-result-filters" className="filter-bar expanded" onSubmit={e => { e.preventDefault(); loadResults() }}>
            <fieldset><legend>Role &amp; expertise</legend>
            <label>Role<input value={filters.role} onChange={e => setFilters({ ...filters, role: e.target.value })} placeholder="Backend engineer" /></label>
            <label>Skills<input value={filters.skills} onChange={e => setFilters({ ...filters, skills: e.target.value })} placeholder="Python, Django" /></label>
            <div className="filter-pair">
            <label>Min. experience<input type="number" min="0" value={filters.min_experience} onChange={e => setFilters({ ...filters, min_experience: e.target.value })} placeholder="Years" /></label>
            <label>Max. experience<input type="number" min="0" value={filters.max_experience} onChange={e => setFilters({ ...filters, max_experience: e.target.value })} placeholder="Years" /></label>
            </div></fieldset>
            <fieldset><legend>Location &amp; availability</legend>
            <label>Location<input value={filters.location} onChange={e => setFilters({ ...filters, location: e.target.value })} placeholder="Any location" /></label>
            <label>Max. notice<input type="number" min="0" value={filters.notice_period_days} onChange={e => setFilters({ ...filters, notice_period_days: e.target.value })} placeholder="Days" /></label>
            </fieldset><fieldset><legend>Compensation</legend><div className="filter-pair">
            <label>Min. compensation<input type="number" min="0" value={filters.min_salary_lpa} onChange={e => setFilters({ ...filters, min_salary_lpa: e.target.value })} placeholder="LPA" /></label>
            <label>Max. compensation<input type="number" min="0" value={filters.max_salary_lpa} onChange={e => setFilters({ ...filters, max_salary_lpa: e.target.value })} placeholder="LPA" /></label>
            </div></fieldset><fieldset><legend>Opportunity &amp; pipeline</legend>
            <label>Work preference<select value={filters.work_preferences} onChange={e => setFilters({ ...filters, work_preferences: e.target.value })}><option value="">Any setup</option><option>Flexible</option><option>Remote</option><option>Hybrid</option><option>On-site</option></select></label>
            <label>Employment type<select value={filters.employment_type} onChange={e => setFilters({ ...filters, employment_type: e.target.value })}><option value="">Any type</option><option>Full-time</option><option>Contract</option><option>Part-time</option></select></label>
            <label>Recruiting stage<select value={filters.stage} onChange={e => setFilters({ ...filters, stage: e.target.value })}><option value="">Any stage</option><option value="unviewed">Not viewed</option><option value="viewed">Viewed</option>{interactionStages.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
            </fieldset>
          </form><div className="filter-actions"><button type="button" onClick={() => { setFilters(emptyRecruiterFilters); loadResults(search?.id, emptyRecruiterFilters) }}>Clear</button><button className="primary" form="recruiter-result-filters" type="submit">Apply filters</button></div></aside>}
          </div>
        </div>}
        </>}
      </section>
      {workspacePanel && <WorkspacePanel panel={workspacePanel} close={() => setWorkspacePanel(null)} recents={recents} projects={projects} notifications={notifications} selectedProject={selectedProject} newProjectName={newProjectName} setNewProjectName={setNewProjectName} createProject={createProject} busy={busy} chooseRecent={chooseRecent} openProject={openProject} openNotification={openNotification} error={error || (workspacePanel==='recents'&&recentsStatus==='error'?'Saved searches could not be loaded. Refresh to retry.':workspacePanel==='projects'&&projectsStatus==='error'?'Projects could not be loaded. Refresh to retry.':'')} />}
      {profile && <ProfileDrawer status={value=>setStatus(profile.id,profile.full_name,value)} roleAction={sourceRole&&module==='search'?<RoleSearchAssign key={`${sourceRole}-${profile.id}`} roleId={sourceRole} candidateId={profile.id} added={Boolean(sourcePipeline.data?.candidates?.some(member=>member.candidate_id===profile.id))} canAdd={Boolean(sourcePipeline.data?.can_move)&&!sourcePipeline.loading&&!sourcePipeline.error} onAdded={sourcePipeline.reload}/>:undefined} candidate={profile} close={() => setProfile(null)} refresh={() => openProfile(profile.id)} projects={projects} selectedProject={selectedProject} addToProject={addToProject} openInterviews={(p,c)=>{if(navigate('interviews')){setProfile(null);setInterviewScope([p,c])}}} open360={id => { if(!navigate('candidates'))return; setProfile(null); setCandidate360(id) }} />}
      {nonRelevantCandidate && <NonRelevantDialog candidateName={nonRelevantCandidate.name} reasons={nonRelevantReasons} note={nonRelevantNote} saving={savingFeedback} toggleReason={toggleNonRelevantReason} setNote={setNonRelevantNote} cancel={() => setNonRelevantCandidate(null)} save={saveNonRelevant} />}
      {comparison.length > 0 && <CompareModal candidates={comparison} close={() => setComparison([])} />}
    </main>
  </Shell>
}


export { AuthScreen, EmailVerificationScreen, PasswordResetScreen, LegalPlaceholder, CandidatePortal, RecruiterPortal }
