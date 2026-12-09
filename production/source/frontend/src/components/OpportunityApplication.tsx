import { applicationCvReady, applicationProfileReady } from '../opportunityApplication'
import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import type { Candidate } from '../types'
import ApplicationDetails from './ApplicationDetails'
import { LogOut, FileText, LockKeyhole, UploadCloud } from 'lucide-react'
import CandidateFooter from './CandidateFooter'
import { AnimatedTicket } from './ui/ticket-confirmation-card'

import SiteFooter from './SiteFooter'
import PlatformBackground from './PlatformBackground'
import { CandidateProcessing } from './CandidatePresentation'
import './opportunity-application.css'


export default function OpportunityApplication({ role, onBack, embedded = false, talentNetwork = false }: {
  role: { id: string; title: string }; onBack: () => void; embedded?: boolean; talentNetwork?: boolean
}) {
  useEffect(() => { sessionStorage.setItem('enter-application-return-role', role.id) }, [role.id])
  const [step, setStep] = useState<'cv' | 'profile' | 'success'>('cv')
  const [waitingForCv, setWaitingForCv] = useState(false)
  const freshResume = new URLSearchParams(window.location.search).get('fresh_resume') === '1'
  const [profile, setProfile] = useState<Candidate | null>(null)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const [busy, setBusy] = useState(false)
  const [dragging, setDragging] = useState(false)
  const [message, setMessage] = useState('')
  const beforeLeave = useRef<(() => Promise<boolean>) | null>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const workspace = useRef<HTMLDivElement>(null)
  useEffect(() => {
    let active = true
    api.candidateProfile().then(async value => {
      if (active) {
        setProfile(value)
        setError('')
        // Skip CV selection if candidate already has a usable CV
        if (applicationCvReady(value) && !freshResume) {
          setStep('profile')
        } else if (['uploaded', 'queued', 'processing'].includes(value.latest_resume?.processing_status || '')) {
          setWaitingForCv(true)
        }
      }
    })
      .catch(cause => { if (active) setError(cause instanceof Error ? cause.message : 'Could not open your profile.') })
    return () => { active = false }
  }, [attempt, freshResume, talentNetwork])
  useEffect(() => {
    if (!waitingForCv) return
    let active = true
    const timer = window.setInterval(() => {
      api.candidateProfile().then(value => {
        if (!active) return
        setProfile(value); setError('')
        if (applicationCvReady(value)) { setWaitingForCv(false); setStep('profile') }
        else if (value.latest_resume?.processing_status === 'failed') { setWaitingForCv(false); setError('Your CV could not be processed. Please try another file.'); setStep('cv') }
      }).catch(() => { if (active) setError('We could not check resume processing. Your upload is saved. Use Check status again to retry.') })
    }, 2000)
    return () => { active = false; window.clearInterval(timer) }
  }, [waitingForCv])
  useEffect(() => { workspace.current?.scrollTo?.(0, 0); (step === 'profile' ? workspace.current : heading.current)?.focus(); window.scrollTo(0, 0) }, [step])
  async function back() {
    if (busy || (beforeLeave.current && !await beforeLeave.current())) return
    onBack()
  }
  async function upload(file?: File) {
    if (!file || busy) return
    if (!/\.(pdf|docx)$/i.test(file.name) || file.size > 5 * 1024 * 1024) {
      setError('Choose a PDF or DOCX, up to 5 MB.'); return
    }
    setBusy(true); setError('')
    try { const uploaded = await api.uploadResume(file); setProfile(uploaded); const url = new URL(window.location.href); url.searchParams.delete('fresh_resume'); window.history.replaceState({}, '', url.pathname + url.search); setWaitingForCv(!applicationCvReady(uploaded)); setStep(applicationCvReady(uploaded) ? 'profile' : 'cv') }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not upload your CV. Please try again.') }
    finally { setBusy(false) }
  }
  async function retry() {
    if (!profile?.latest_resume || busy) return
    setBusy(true); setError('')
    try { setProfile(await api.retryResume(profile.latest_resume.id)); setWaitingForCv(true) }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not retry processing. Please try again.') }
    finally { setBusy(false) }
  }
  async function submit(reviewedProfile: Candidate) {
    if (busy || !applicationProfileReady(reviewedProfile)) return
    setBusy(true); setError('')
    try {
      const current = await api.candidateProfile()
      if (!applicationProfileReady(current) || current.latest_resume?.id !== reviewedProfile.latest_resume?.id || current.profile_updated_at !== reviewedProfile.profile_updated_at) {
        setProfile(current); setStep('profile')
        setError('Your CV or profile has changed. Please review it again before applying.')
        return
      }
      const result = talentNetwork ? { detail: 'You have joined ENTER’s talent network.' } : await api.applyOpportunity(role.id, '')
      if(talentNetwork)sessionStorage.removeItem('enter-feature-intent')
      setMessage(result.detail); setStep('success'); sessionStorage.removeItem('enter-application-return-role'); sessionStorage.removeItem('enter-talent-network-entry')
      sessionStorage.removeItem('enter-opportunity-intent'); sessionStorage.removeItem('enter-opportunity-action')
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not submit. Please try again.') }
    finally { setBusy(false) }
  }
  return <PlatformBackground><div className={`opportunity-application-page is-${step}`}>
    {embedded ? <nav className="opp-embedded-back" aria-label="Application navigation">{step !== 'success' && <strong className="opp-applying-role">{talentNetwork ? 'Join ENTER’s Talent Network' : `Applying for ${role.title}`}</strong>}<button type="button" disabled={busy} onClick={() => void back()}><LogOut size={16} aria-hidden="true" />Back to opportunities</button></nav> : <header className="opp-header"><div className="opp-application-brand"><a href="/" aria-label="Enter home"><div className="brand brand-compact"><img src="/enter-logo.jpeg" alt="enter" /><span>Talent Platform</span></div></a></div><div className="opp-application-navigation"><button type="button" disabled={busy} onClick={() => void back()}><LogOut size={16} aria-hidden="true" />Back to opportunities</button></div></header>}
    <div ref={workspace} tabIndex={-1} className="opportunity-application-workspace">
    <section className="opp-application-shell" style={step === 'profile' && !error ? { display: 'none' } : undefined}>
      {step === 'cv' && <>
      <h1 ref={heading} tabIndex={-1}>{step === 'cv' ? 'ENTER what’s next?' : role.title}</h1></>}
      {step === 'cv' && <><p className="opp-application-intro">Somewhere, there’s something worth building.</p><p className="opp-selected-role">{talentNetwork ? 'Share your experience for relevant future opportunities.' : <>Applying for <strong>{role.title}</strong></>}</p></>}
      {error && <p role="alert" className="error">{error}</p>}
      {step === 'cv' && (!profile ? <><p role="status">{error ? 'Your profile could not be loaded.' : 'Opening your profile…'}</p>{error && <button onClick={() => { setError(''); setAttempt(value => value + 1) }}>Try again</button>}</> : profile.latest_resume && ['uploaded', 'queued', 'processing', 'failed'].includes(profile.latest_resume.processing_status) ? <CandidateProcessing resume={profile.latest_resume} uploading={busy} retry={() => void retry()} upload={file => void upload(file)} error="" refresh={() => setAttempt(value => value + 1)} /> : <>
        {<section className="opp-cv-panel" aria-labelledby="opp-cv-title">
          <header><FileText aria-hidden="true" /><div><h2 id="opp-cv-title">{profile.latest_resume && !freshResume ? 'Choose your CV' : 'Start with your CV'}</h2><p>Your experience deserves to be understood.</p></div></header>
          {profile.latest_resume && !freshResume && <div className="opp-current-cv"><div><span>YOUR CURRENT CV</span><p>{profile.latest_resume.original_name}</p>{profile.latest_resume.processing_status === 'completed' && profile.latest_resume.scan_status !== 'clean' && <p role="alert">This file didn’t pass our security scan. Please upload a different CV.</p>}{profile.latest_resume.processing_status === 'completed' && profile.latest_resume.scan_status === 'clean' && profile.resume_identity_warning && <p role="alert">We couldn’t confirm this CV belongs to you. Please review it in your profile, or upload a different one.</p>}</div>{applicationCvReady(profile) && <button className="primary" disabled={busy} onClick={() => setStep('profile')}>Use current CV</button>}</div>}
          <div className={`opp-cv-dropzone${dragging ? ' is-dragging' : ''}`} onDragOver={event => { event.preventDefault(); if (!busy) setDragging(true) }} onDragLeave={event => { if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragging(false) }} onDrop={event => { event.preventDefault(); setDragging(false); if (!busy) void upload(event.dataTransfer.files[0]) }} aria-busy={busy}>
            <UploadCloud aria-hidden="true" />
            <p>{busy ? 'Uploading your CV…' : profile.latest_resume && !freshResume ? 'Drop your updated CV here' : 'Drop your CV here'}</p>
            <label className="opp-cv-upload"><span>{busy ? 'Uploading…' : profile.latest_resume && !freshResume ? 'Choose updated CV' : 'Choose your CV'}</span><input aria-label={profile.latest_resume ? 'Upload updated CV' : 'Upload your CV'} type="file" accept=".pdf,.docx" disabled={busy} onChange={event => { const input = event.currentTarget; void upload(input.files?.[0]).finally(() => { input.value = '' }) }} /></label>
            <small>PDF or DOCX · Max 5 MB</small>
          </div>
          <p className="opp-cv-privacy"><LockKeyhole size={16} aria-hidden="true" />Private upload · Review your profile before submitting</p>
        </section>}
      </>)}
      {step === 'success' && <><h1 className="application-success-heading">{talentNetwork ? 'You’re in the talent network' : 'Application submitted'}</h1><AnimatedTicket className="application-success" role="status"><span className="application-success-icon">✓</span><h2>You're all set!</h2><p>{talentNetwork ? 'Your profile has been added to ENTER’s talent network. We’ll consider you for relevant future opportunities.' : <>Your application for <strong>{role.title}</strong> has been successfully submitted.</>}</p><p>We'll reach out if your experience aligns with the opportunity.</p><hr/><h3>There's more to you than your resume.</h3><p>Personalise your profile so we can find better opportunities for you in the future.</p><a className="primary" href="/candidate/profile">Personalise my profile</a><button onClick={onBack}>Explore other opportunities</button><span className="sr-only">{message}</span></AnimatedTicket></>}
    </section>
    {step === 'profile' && profile && <ApplicationDetails talentNetwork={talentNetwork} key={profile.latest_resume?.id} profile={profile} busy={busy} submit={value => void submit(value)} replace={() => setStep('cv')} />}
    {step === 'profile' && <div className="candidate-experience application-help-footer"><CandidateFooter /></div>}
    </div>
    
    {step === 'success' && <div className="application-success-footer"><SiteFooter compact /></div>}
    {step === 'cv' && <div className="application-site-footer"><SiteFooter compact /></div>}
  </div></PlatformBackground>
}
