import CompactFormValidation from './CompactFormValidation'
import { phoneInputProps } from '../phoneInput'
import JDUploadFeedback from './JDUploadFeedback'
import { useJDValidation } from './useJDValidation'
import { validWorkEmail, validateWorkEmailInput } from '../workEmail'
import { useEffect, useId, useRef, useState, type FormEvent } from 'react'
import { createPortal } from 'react-dom'
import { Plus, X } from 'lucide-react'
import { api } from '../api'
import './hiring-enquiry-drawer.css'
import ResponsiveArtwork from './ResponsiveArtwork'
import { artwork } from '../assets/landing/artwork'

export type HiringEnquiry = {
  kind: 'hire' | 'team' | 'drive'
  role?: string
  teamFocus?: string
  location?: string
  headcount: number
  deadline?: string
  workEmail?: string
  showStats?: boolean
  holiday?: boolean
}

const config = {
  hire: { title: "Let's find your next great hire.", description: "Tell us who you're looking for. We'll help you find the right people.", action: 'Find Talent', department: 'Role departments' },
  team: { title: "Let's build your team.", description: "Tell us about the team you're creating and the people you need.", action: 'Build My Team', department: 'Team departments' },
  drive: { title: "Let's plan your hiring drive.", description: 'Tell us about your hiring targets and timeline.', action: 'Plan My Drive', department: 'Hiring departments' },
} as const


export default function HiringEnquiryDrawer({ enquiry, minimumDate, opener, onClose }: {
  enquiry: HiringEnquiry; minimumDate: string; opener: HTMLButtonElement | null; onClose: () => void
}) {
  const jdCheck = useJDValidation()
  const panelRef = useRef<HTMLDivElement>(null)
  const closeRef = useRef<HTMLButtonElement>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const titleId = useId()
  const [closing, setClosing] = useState(false)
  const [name, setName] = useState('')
  const [company, setCompany] = useState('')
  const [phone, setPhone] = useState('')
  const [missingJDAttempt, setMissingJDAttempt] = useState(0)
  const [email, setEmail] = useState(enquiry.workEmail ?? '')
  const [role, setRole] = useState(enquiry.role ?? '')
  const [teamFocus, setTeamFocus] = useState(enquiry.teamFocus ?? '')
  const [location, setLocation] = useState(enquiry.location ?? '')
  const [deadline] = useState(enquiry.deadline ?? '')
  const [headcount, setHeadcount] = useState(enquiry.headcount ? String(enquiry.headcount) : '')
  const [file, setFile] = useState<File | null>(null)
  const [howSoon, setHowSoon] = useState('')
  const [driveMode, setDriveMode] = useState('In person')
  const [expectedCandidates, setExpectedCandidates] = useState('')
  const [teamStage, setTeamStage] = useState('A brand-new team')
  const [otherTiming, setOtherTiming] = useState('')
  const [dragging, setDragging] = useState(false)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [submitState, setSubmitState] = useState<'idle' | 'sending'>('idle')
  const [submitError, setSubmitError] = useState('')
  const details = config[enquiry.kind]
  const close = () => setClosing(true)

  useEffect(() => {
    const main = opener?.closest('main')
    const oldInert = main?.inert
    const oldOverflow = document.body.style.overflow
    if (main) main.inert = true
    document.body.style.overflow = 'hidden'
    closeRef.current?.focus()
    return () => {
      if (main) main.inert = oldInert ?? false
      document.body.style.overflow = oldOverflow
      opener?.focus({ preventScroll: true })
    }
  }, [opener])

  useEffect(() => {
    if (!closing) return
    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    const timer = window.setTimeout(onClose, reduced ? 0 : 300)
    return () => window.clearTimeout(timer)
  }, [closing, onClose])

  useEffect(() => {
    const keydown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') { event.preventDefault(); close(); return }
      if (event.key !== 'Tab' || !panelRef.current) return
      const items = Array.from(panelRef.current.querySelectorAll<HTMLElement>('button:not(:disabled), input:not(:disabled):not([type="hidden"]), textarea:not(:disabled), [href]'))
      const first = items[0]; const last = items[items.length - 1]
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus() }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus() }
    }
    document.addEventListener('keydown', keydown)
    return () => document.removeEventListener('keydown', keydown)
  }, [])

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    if (submitState !== 'idle') return
    const next: Record<string, string> = {}
    if (!file) next.file = "Please upload a Job Description (PDF or DOCX) before sending."
    if (!name.trim()) next.name = 'Please enter your full name.'
    if (!/^[0-9]{10}$/.test(phone.trim())) next.phone = 'Enter a valid 10-digit phone number.'
    if (!company.trim()) next.company = 'Please enter your company name.'
    if (!validWorkEmail(email)) next.email = 'Please use your work email address.'
    if (enquiry.kind !== 'team' && !role.trim()) next.role = 'Please enter a role or job title.'
    if (enquiry.kind === 'team' && !teamFocus.trim()) next.teamFocus = 'Please enter your team focus.'
    if (enquiry.kind === 'drive' && !expectedCandidates.trim()) next.expectedCandidates = 'Please enter the expected number of candidates.'
    if (enquiry.kind === 'hire' && !howSoon) next.otherTiming = 'Please select a timeline or enter your own.'
    if (enquiry.kind === 'drive' && expectedCandidates) {
      const counts = expectedCandidates.trim().split(/\s*-\s*/).map(Number)
      if (!/^\d+(?:\s*-\s*\d+)?$/.test(expectedCandidates.trim()) || counts.some(count => !Number.isInteger(count) || count < 1 || count > 100000) || (counts.length === 2 && counts[0] > counts[1])) next.expectedCandidates = 'Enter a count or range, e.g. 10-20 (1 to 100,000).'
    }
    if (howSoon === 'Other' && !otherTiming.trim()) next.otherTiming = 'Please describe your timeline.'
    if (!Number.isInteger(Number(headcount)) || Number(headcount) < 1 || Number(headcount) > 10000) next.headcount = 'Enter a whole number between 1 and 10,000.'
    if (enquiry.kind !== 'team' && !location.trim()) next.location = 'Please enter a hiring location.'
    if (enquiry.kind === 'drive' && (!deadline || deadline < minimumDate)) next.deadline = 'Choose today or a future date.'
    setErrors(next)
    if (Object.keys(next).length) {
      const form = event.currentTarget as HTMLFormElement
      const key = Object.keys(next)[0]
      const target = form.querySelector<HTMLInputElement>(`[data-validation-key="${key}"]`)
      if (target) { target.setCustomValidity(next[key]); target.reportValidity() }
      return
    }
    setSubmitError('')
    const body = new FormData()
    body.set('kind', enquiry.kind)
    body.set('full_name', name.trim())
    body.set('company', company.trim())
    body.set('work_email', email.trim())
    body.set('phone', phone.trim())
    if (enquiry.kind === 'team') body.set('team_focus', teamFocus.trim())
    else body.set('role', role.trim())
    body.set('location', location.trim())
    if (enquiry.kind === 'drive') body.set('deadline', deadline)
    body.set('headcount', String(headcount))
    body.set('notes', enquiry.kind === 'team' ? [teamStage, ''].filter(Boolean).join('\n') : enquiry.kind === 'drive' ? [`Drive format: ${driveMode}`, expectedCandidates ? `Expected candidates for the drive: ${expectedCandidates}` : '', ''].filter(Boolean).join('\n') : '')
    if (howSoon) body.set('how_soon', howSoon)
    if (howSoon === 'Other') body.set('how_soon_details', otherTiming.trim())
    if (file) body.set('jd', file)
    setSubmitState('sending')
    setSubmitError('')
    try {
      await api.submitHiringEnquiry(body)
      onClose()
    } catch (error) {
      setSubmitState('idle')
      setSubmitError(error instanceof Error ? error.message : 'Your request could not be sent. Please try again.')
    }
  }

  const field = (key: string, label: string, value: string, change: (value: string) => void, type = 'text') => <label className={`enquiry-field${key === 'selfDescription' ? ' enquiry-field--description' : ''}`}>
    <span className={['name', 'company', 'email', 'phone', 'role', 'location', 'selfDescription'].includes(key) ? 'enquiry-field__visually-hidden' : undefined}>{label}</span><input {...(key === 'phone' ? phoneInputProps : {})} type={type} value={value} placeholder={key === 'phone' ? '10-digit phone number' : label} maxLength={key === 'phone' ? 10 : key === 'selfDescription' ? 240 : undefined} data-validation-key={key} required onChange={event => { event.currentTarget.setCustomValidity(''); if (key === 'email') validateWorkEmailInput(event.currentTarget); change(key === 'phone' ? event.target.value.replace(/[^0-9]/g, '').slice(0, 10) : event.target.value) }} aria-invalid={!!errors[key]} />

  </label>

  const headcountField = <div className="enquiry-headcount">
    <div className="enquiry-headcount__heading"><label htmlFor={`${titleId}-count`}>{enquiry.kind === 'drive' ? 'Number of openings' : 'Headcount'}</label><span>{headcount || '0'} openings</span></div>
    <input aria-label="Headcount slider" type="range" min="1" max="10" value={Math.min(10, Math.max(1, Number(headcount) || 1))} onChange={event => setHeadcount(event.target.value)} />
    <div className="enquiry-headcount__scale"><span>1</span><span>10</span></div>
    <label className="enquiry-count-input">Exact openings <input data-validation-key="headcount" id={`${titleId}-count`} type="number" min="1" max="10000" step="1" value={headcount} onChange={event => setHeadcount(event.target.value)} aria-invalid={!!errors.headcount} /></label>

  </div>

  const chooseFile = async (chosen: File | null) => {
    setFile(null)
    const valid = await jdCheck.validate(chosen)
    if (valid === null) return
    if (!valid) { if (chosen && fileRef.current) { fileRef.current.value = ''; fileRef.current.setCustomValidity('') } return }
    fileRef.current?.setCustomValidity('')
    if (chosen && !/\.(pdf|docx)$/i.test(chosen.name)) {
      setErrors(current => ({ ...current, file: 'Choose a PDF or DOCX file.' }))
      setFile(null)
      return
    }
    setErrors(current => { const next = { ...current }; delete next.file; return next })
    setFile(chosen)
  }

  const uploadField = <div className={`enquiry-upload jd-upload-control${dragging ? ' is-dragging' : ''}`}
    onDragOver={event => { event.preventDefault(); setDragging(true) }}
    onDragLeave={() => setDragging(false)}
    onDrop={event => { event.preventDefault(); setDragging(false); chooseFile(event.dataTransfer.files[0] ?? null) }}>
    <input ref={fileRef} id={`${titleId}-file`} aria-label={file ? "Replace JD's" : "Upload JD's"} data-validation-key="file" required={!file} onInvalid={event => { if (event.currentTarget.form?.querySelector(':invalid') !== event.currentTarget) return; event.preventDefault(); setMissingJDAttempt(value => value + 1); const message = 'Please upload a JD (PDF or DOCX).'; event.currentTarget.setCustomValidity(message); setErrors(current => ({ ...current, file: message })) }} type="file" accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document" onChange={event => { chooseFile(event.target.files?.[0] ?? null) }} />
    <label htmlFor={`${titleId}-file`}><Plus size={16} aria-hidden="true" /><span>Upload JD(s)</span><small>PDF or DOCX</small></label>
    <JDUploadFeedback key={`${jdCheck.validationId}-${jdCheck.message}-${errors.file}-${missingJDAttempt}`} message={jdCheck.message || errors.file || ''} failed={jdCheck.failed || !!errors.file} />
    {file && <div className="enquiry-upload__file"><span>{file.name}</span><button type="button" onClick={() => { setFile(null); if (fileRef.current) fileRef.current.value = '' }}>Remove</button></div>}

  </div>

  return createPortal(<div className={`enquiry-backdrop${enquiry.holiday ? ' enquiry-backdrop--christmas' : ''}${closing ? ' is-closing' : ''}`} onMouseDown={event => { if (event.target === event.currentTarget) close() }}>
    <div className={`enquiry-scene${enquiry.showStats ? ' enquiry-scene--stats' : ''}`} onMouseDown={event => { if (event.target === event.currentTarget) close() }}>
    {enquiry.showStats && <aside className="enquiry-stats" aria-label="Hiring with enter"><ResponsiveArtwork className="enquiry-stats__landscape" artwork={artwork.closing} sizes="(max-width: 700px) 100vw, 50vw" eager fetchPriority="high" alt="" aria-hidden="true" /><div className="enquiry-stats__items"><div><strong>24 Hours</strong><span>High-signal profiles, delivered.</span></div><div><strong>3 Candidates</strong><span>Curated for quality, not quantity.</span></div><div><strong>10 Days</strong><span>Average time to hire</span></div></div></aside>}
    <div ref={panelRef} className={`enquiry-drawer enquiry-drawer--${enquiry.kind}`} role="dialog" aria-modal="true" aria-labelledby={titleId}>
      <header className="enquiry-header"><div><h2 id={titleId}>{details.title}</h2><p>{details.description}</p></div><button ref={closeRef} className="enquiry-close" type="button" onClick={close} aria-label="Close hiring enquiry"><X size={14} aria-hidden="true" /></button></header>
      <form className="enquiry-form" onInputCapture={event => { if (event.target instanceof HTMLInputElement) { event.target.setCustomValidity(''); if (event.target.dataset.validationKey === 'email') validateWorkEmailInput(event.target) } }} onSubmit={submit}><CompactFormValidation documentFeedback closing={closing} />
        {field('name', 'Your name', name, setName)}
        {field('company', 'Company name', company, setCompany)}
        {field('email', 'Work email', email, setEmail, 'email')}
        {field('phone', 'Phone number', phone, setPhone, 'tel')}
        {enquiry.kind === 'hire' && <>{!enquiry.role && field('role', 'Role or job title', role, setRole)}{!enquiry.location && field('location', 'Hiring location', location, setLocation)}{!enquiry.headcount && headcountField}</>}
        {enquiry.kind === 'team' && <>{!enquiry.teamFocus && field('teamFocus', 'Team or department focus', teamFocus, setTeamFocus)}{!enquiry.headcount && headcountField}</>}
        {enquiry.kind === 'drive' && <>{!enquiry.role && field('role', 'Role or job title', role, setRole)}{!enquiry.headcount && headcountField}{!enquiry.location && field('location', 'Hiring location', location, setLocation)}</>}
        {enquiry.kind === 'team' ? <fieldset className="enquiry-timing"><legend>Where is this team?</legend><div className="enquiry-pills">{['A brand-new team', 'Scaling an existing team', 'Rebuilding a team'].map(option => <button key={option} type="button" aria-pressed={teamStage === option} onClick={() => setTeamStage(option)}>{option}</button>)}</div></fieldset> : enquiry.kind === 'drive' ? <div className="enquiry-drive-details"><fieldset className="enquiry-timing"><legend>How will the drive run?</legend><div className="enquiry-pills">{['In person', 'Online'].map(option => <button key={option} type="button" aria-pressed={driveMode === option} onClick={() => setDriveMode(option)}>{option}</button>)}</div></fieldset><label className="enquiry-field"><span>Expected candidates for the drive</span><input data-validation-key="expectedCandidates" required type="text" inputMode="text" maxLength={20} placeholder="eg. 10-20" value={expectedCandidates} onChange={event => setExpectedCandidates(event.target.value)} aria-invalid={!!errors.expectedCandidates} /></label></div> : <fieldset className="enquiry-timing"><legend>How soon do you wish to close this position?</legend><div className="enquiry-pills">{['2 weeks', '30 days'].map(option => <button key={option} type="button" aria-pressed={howSoon === option} onClick={() => { setHowSoon(option); setOtherTiming(''); panelRef.current?.querySelector<HTMLInputElement>('[data-validation-key=otherTiming]')?.setCustomValidity('') }}>{option}</button>)}<input className="enquiry-other-input" data-validation-key="otherTiming" aria-label="Your timeline" placeholder="Your timeline" maxLength={120} value={otherTiming} onChange={event => { setOtherTiming(event.target.value); setHowSoon(event.target.value.trim() ? 'Other' : '') }} /></div></fieldset>}
        {uploadField}
        {submitError && <p className="enquiry-notice enquiry-notice--error" role="alert">{submitError}{submitError.includes("This looks like a resume") && <> <a href="/opportunities">Browse Opportunities</a></>}</p>}
        <div className="enquiry-actions"><button type="submit" className="enquiry-submit" disabled={submitState !== 'idle' || jdCheck.checking}>{submitState === 'sending' ? 'Sending…' : details.action} </button><small>We’ll be in touch within 24 hours<br />Your details remain confidential.</small></div>
      </form>
    </div>
    </div>
  </div>, document.body)
}
