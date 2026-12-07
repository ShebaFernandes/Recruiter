import { useState, type FormEvent } from 'react'
import type { Candidate } from '../types'
import { api } from '../api'
import { FileUp, Check, BriefcaseBusiness, Building2, MapPin } from 'lucide-react'
import ApplicationSelect from './ApplicationSelect'
import CompactFormValidation from './CompactFormValidation'
import { legalPublished, useLegalDocuments } from '../legalReview'

const cleanNumber = (value: string | null | undefined) => value == null || value === '' ? '' : String(Number(value))
const cityName = (value: string) => value.trim().replace(/\b(?:bangalore|bangaluru|bengaluru)\b/gi, 'Bengaluru')

export default function ApplicationDetails({ profile, busy, submit, replace, talentNetwork = false }: { networkMember?:boolean; talentNetwork?: boolean; profile: Candidate; busy: boolean; submit: (p: Candidate) => void; replace: () => void }) {
  const legal = useLegalDocuments()
  const submissionText = legal?.submission.text.replace('Recruiter access is currently disabled. ENTER will ask for my separate, explicit permission before sharing my profile or resume with approved recruiters.', '').trim()
  const [error,setError] = useState('')
  const [saving,setSaving] = useState(false)
  const draftKey = `enter:candidate:${profile.id}:answer-draft`
  const [meaningfulWork,setMeaningfulWork] = useState(() => {
    try { return sessionStorage.getItem(draftKey) ?? profile.meaningful_work ?? '' }
    catch { return profile.meaningful_work || '' }
  })
  const experience = cleanNumber(profile.total_experience)
  const preferences = profile.career_preferences?.preferred_locations || []
  const rawLocation = cityName(preferences[0] || profile.location || '').split(',')[0].trim()
  const normalizedLocation = /^(delhi(?:\/ncr)?|new delhi|gurugram|gurgaon|noida|ncr)$/i.test(rawLocation) ? 'Delhi/NCR' : rawLocation
  const locations = [{value:'Bengaluru',label:'Bengaluru'},{value:'Delhi/NCR',label:'Delhi/NCR'},{value:'Mumbai',label:'Mumbai'}]
  const location = locations.some(city=>city.value===normalizedLocation) ? normalizedLocation : ''


  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();setSaving(true);setError('')
    const data = new FormData(event.currentTarget)
    const selectedLocation = cityName(String(data.get('location') || ''))
    try {
      await api.updateCandidate({
        full_name:String(data.get('name')), email:String(data.get('email')), phone:String(data.get('phone')),
        total_experience:String(data.get('experience')), notice_period_days:Number(data.get('notice')),
        ...(talentNetwork ? {work_preferences:[String(data.get('work_setup'))].filter(Boolean)} : {}),
        ...(selectedLocation ? {career_preferences:{availability:profile.career_preferences?.availability || (profile.visibility === 'not_looking' ? 'Not looking right now' : 'Actively looking'),preferred_locations:[selectedLocation,...preferences.slice(1).map(cityName).filter(city => city !== selectedLocation)]}} : {}),
        current_salary_lpa:String(data.get('current')), expected_salary_lpa:String(data.get('expected')),
        meaningful_work:meaningfulWork,
      })
      const saved = await api.submitCandidate(true,legal?.submission.version,talentNetwork ? String(data.get('desired_role')).trim() : undefined)
      try { sessionStorage.removeItem(draftKey) } catch { /* Tab storage can be unavailable. */ }
      submit(saved)
    } catch(cause) { setError(cause instanceof Error ? cause.message : 'Could not save your details.') }
    finally { setSaving(false) }
  }

  const moneyInput = (name: string, value: string | null) => <input name={name} type="number" inputMode="decimal" min="0" step="0.01" defaultValue={cleanNumber(value)} required onBlur={event => {if(event.currentTarget.value)event.currentTarget.value=cleanNumber(event.currentTarget.value)}}/>


  return <div className="application-details">
    <ol className="application-steps"><li>✓ Upload Resume</li><li aria-current="step">2 Confirm Details</li><li>3 Submit</li></ol>
    <div className="application-details-grid">
      <section className="application-details-card">
        <h1>Confirm your details</h1><p>We’ve read your resume and pre-filled some details. Please review and update if needed.</p>
        <form id="candidate-application-details" onSubmit={save}><CompactFormValidation/><fieldset disabled={busy||saving}>
          <div className="application-fields application-reference-fields">
            {talentNetwork && <label className="application-wide">What role are you looking for? *<input name="desired_role" required maxLength={1000} defaultValue={profile.career_preferences?.desired_role || ''} placeholder="e.g. Backend Engineer or Product Designer" /></label>}
            <label>Full name *<input name="name" defaultValue={profile.full_name} required autoComplete="name" /></label>
            <label>Email *<input name="email" type="email" defaultValue={profile.email} required autoComplete="email" /></label>
            <label className="application-wide">Phone number *<div className="application-phone-input"><span aria-hidden="true">+91</span><input name="phone" type="tel" inputMode="numeric" pattern="[0-9]{10}" minLength={10} maxLength={10} title="Enter exactly 10 digits" onInput={event => {event.currentTarget.value=event.currentTarget.value.replace(/[^0-9]/g,'').slice(0,10)}} defaultValue={(profile.phone || '').replace(/[^0-9]/g,'').replace(/^91(?=\d{10}$)/,'')} required autoComplete="tel-national" /></div></label>
            {talentNetwork && <fieldset className="application-work-preferences application-wide"><legend>Work preferences *</legend><select required name="work_setup" aria-label="Work setup" defaultValue={['On-site','Remote','Hybrid'].includes(profile.work_preferences?.[0]) ? profile.work_preferences[0] : ''}><option value="" disabled hidden></option>{['On-site','Remote','Hybrid'].map(value=><option key={value}>{value}</option>)}</select></fieldset>}
            <label className="application-third">Total experience (years) *<input name="experience" type="number" inputMode="decimal" min="0" max="70" step="0.1" defaultValue={experience} required onBlur={event => {if(event.currentTarget.value)event.currentTarget.value=cleanNumber(event.currentTarget.value)}}/></label>
            <label className="application-third">Current CTC (₹ LPA) *{moneyInput('current',profile.current_salary_lpa)}</label>
            <label className="application-third">Expected CTC (₹ LPA) *{moneyInput('expected',profile.expected_salary_lpa)}</label>
            <div className="application-select-field"><label htmlFor="application-notice">Notice period *</label><ApplicationSelect controlId="application-notice" name="notice" label="Notice period *" value={profile.notice_period_days==null?'':String(profile.notice_period_days)} options={[0,15,30,45,60,90].map(days=>({value:String(days),label:days===0?'Immediately available':`${days} days`}))}/></div>
            <div className="application-select-field"><label htmlFor="application-location">Location preference *</label><ApplicationSelect controlId="application-location" name="location" label="Location preference *" value={location} options={locations}/></div>
          </div>
          <label className="application-check application-consent"><input type="checkbox" required/><span>{legalPublished ? submissionText || 'Loading application consent…' : talentNetwork ? 'I confirm that my information is accurate and consent to ENTER considering my profile for relevant future opportunities.' : 'I confirm that my information is accurate and consent to ENTER using it to process this application.'}</span></label>
          {error&&<p role="alert" className="error">{error}</p>}
          <button className="primary application-submit" disabled={legalPublished&&!legal}>{busy||saving?'Submitting…':talentNetwork?'Join talent network':'Submit application'}</button>
        </fieldset></form>
      </section>
      <aside><section className="application-details-card application-resume-summary">
        <div className="application-resume"><FileUp className="application-file-icon" aria-hidden="true"/><div><strong>Resume uploaded <Check size={16} aria-hidden="true"/></strong><p>{profile.latest_resume?.original_name}</p></div><button type="button" onClick={replace}>Replace</button></div>
        <h2>From your resume</h2><div className="application-resume-facts"><p><BriefcaseBusiness aria-hidden="true"/>{profile.headline}</p><p><Building2 aria-hidden="true"/>{cleanNumber(profile.total_experience)} years experience</p><p><MapPin aria-hidden="true"/>{cityName(profile.location || '')}</p></div>
        <div className="application-skills">{(profile.skills || []).slice(0,5).map(skill=><span key={skill}>{skill}</span>)}</div>
      </section>
      <section className="application-details-card application-meaningful-card">
        <label htmlFor="application-meaningful-work">What is the most meaningful thing you've built? <span>(optional)</span></label>
        <textarea id="application-meaningful-work" name="meaningful_work" form="candidate-application-details" rows={2} maxLength={200} aria-describedby="application-meaningful-limit" disabled={busy||saving} placeholder="Share what you built, your contribution and the impact." value={meaningfulWork} onChange={event => {const value=event.currentTarget.value;setMeaningfulWork(value);try {sessionStorage.setItem(draftKey,value)} catch { /* Retain the text in state if storage is unavailable. */ }}} />
        <small id="application-meaningful-limit" className="application-character-limit">Max 200 characters</small>
      </section></aside>
    </div>
  </div>
}
