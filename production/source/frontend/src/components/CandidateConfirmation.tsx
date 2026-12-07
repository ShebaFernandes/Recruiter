import { useEffect, useRef, useState } from 'react'
import { CircleCheck, MessageCircle, Search } from 'lucide-react'
import { AnimatedTicket } from './ui/ticket-confirmation-card'
import './candidate-confirmation.css'
import { legalPublished } from '../legalReview'

export default function CandidateConfirmation({ onViewProfile, desiredRole = '', onSaveInterests }: {
  onViewProfile: () => void
  desiredRole?: string
  onSaveInterests?: (value: string) => Promise<boolean>
}) {
  const [interests, setInterests] = useState(desiredRole)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState(false)
  async function saveInterests() {
    if (!onSaveInterests || saving) return
    setSaving(true); setSaved(false); setError(false)
    try {
      const accepted = await onSaveInterests(interests.trim())
      setSaved(accepted); setError(!accepted)
    } catch { setError(true) }
    finally { setSaving(false) }
  }
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    heading.current?.focus({ preventScroll: true })
    window.scrollTo({ top: 0, behavior: 'instant' })
  }, [])

  return <section className="cp-success cp-confirmation" aria-labelledby="confirmation-title">
    <AnimatedTicket>
    <p className="cp-confirmation-eyebrow">PROFILE SUBMITTED</p>
    <div className="cp-ticket-check"><CircleCheck aria-hidden="true" /></div>
    <h2 id="confirmation-title" ref={heading} tabIndex={-1}>You're in.</h2>
    <div className="cp-confirmation-content">
      <h3>We'll take it from here.</h3>
      <p className="cp-confirmation-message">{legalPublished ? 'Your profile has been submitted. Recruiter access remains disabled; submission is not permission to share.' : 'Your profile has been submitted successfully. When a relevant opportunity comes along, ENTER can help connect you with the right people.'}</p>
      {onSaveInterests && <section className="cp-confirmation-interests" aria-labelledby="career-interests-label">
        <label id="career-interests-label" htmlFor="career-interests">What kind of opportunity are you looking for? <span>(optional)</span></label>
        <p id="career-interests-help">Tell us about the roles, teams or problems you’d like to work on. You can edit this later in your profile.</p>
        <textarea id="career-interests" aria-describedby="career-interests-help" rows={4} maxLength={1000} value={interests} disabled={saving} onChange={event => { setInterests(event.target.value); setSaved(false); setError(false) }} />
        {error && <p role="alert">Your interests couldn’t be saved. Your text is kept here. Please try again.</p>}
        {saved && <p role="status">Career interests saved.</p>}
        <div className="cp-actions"><button type="button" className="primary" disabled={saving} onClick={() => void saveInterests()}>{saving ? 'Saving…' : 'Save interests'}</button><button type="button" disabled={saving} onClick={onViewProfile}>Skip for now</button></div>
      </section>}
      <section className="cp-confirmation-next" aria-labelledby="confirmation-next-title">
        <h4 id="confirmation-next-title">What happens next?</h4>
        <ul>
          <li><CircleCheck aria-hidden="true" /><div><h5>Your profile is saved</h5><p>Your experience and career preferences are securely recorded.</p></div></li>
          <li><Search aria-hidden="true" /><div><h5>{legalPublished ? 'Recruiter sharing is disabled' : 'Relevant recruiters can discover you'}</h5><p>{legalPublished ? 'ENTER will request a separate explicit opt-in before future recruiter access.' : 'When your profile matches their search and your availability settings permit discovery.'}</p></div></li>
          <li><MessageCircle aria-hidden="true" /><div><h5>We'll be in touch</h5><p>If there's a relevant opportunity, you'll be contacted according to your saved preferences.</p></div></li>
        </ul>
      </section>
      <button type="button" className="cp-confirmation-profile" disabled={saving} onClick={onViewProfile}>View my profile </button>
    </div>
    </AnimatedTicket>
  </section>
}
