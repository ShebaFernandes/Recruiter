import { useCallback, useEffect, useState } from 'react'
import { intelligenceRequest } from '../api'

type Finding = { signal_label?: string; demonstrated_on?: string | null; last_established_at?: string; id: number; revision: number; finding: string; status: string; origin: string; evidence: { id: number; quote: string }[] }
type SkillClaim = {id:number;name:string;stack_role:string;years:string|null;last_used:string|null;date_precision:string;source_id:number;status:string}
type Review = { skills?:SkillClaim[]; assertions: Finding[]; employments?: {id:number;company:string;role:string}[]; projects: { id: number; name: string; description: string; employment_id?:number|null;started_on?:string|null;ended_on?:string|null }[]; jobs: { id: number; state: string; error_code: string; sections_completed: number; sections_total: number | null; can_retry: boolean }[] }
export default function CandidateEngineeringReview({ simple = false }: { simple?: boolean } = {}) {
  const [review, setReview] = useState<Review | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const load = useCallback(async () => {
    try { setReview(await intelligenceRequest<Review>('/candidate/engineering/')); setError('') }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not load evidence') }
  }, [])
  useEffect(() => {
    if (!simple) return
    let cancelled = false
    void intelligenceRequest<Review>('/candidate/engineering/').then(data => {
      if (!cancelled) { setReview(data); setError('') }
    }).catch(e => {
      if (!cancelled) setError(e instanceof Error ? e.message : 'Could not load evidence')
    })
    return () => { cancelled = true }
  }, [simple])
  const active = review?.jobs.some(job => ['queued', 'processing', 'retry'].includes(job.state))
  useEffect(() => {
    if (!active) return
    const timer = window.setInterval(() => {
      if (document.visibilityState === 'visible') void load()
    }, 3000)
    return () => window.clearInterval(timer)
  }, [active, load])
  async function correct(finding: Finding, form: HTMLFormElement) {
    setBusy(true)
    try {
      await intelligenceRequest('/candidate/engineering/', { method: 'POST', body: JSON.stringify({ assertion_id: finding.id, revision: finding.revision, correction: new FormData(form).get('correction') }) })
      await load(); form.reset()
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not save correction') }
    finally { setBusy(false) }
  }
  async function editProject(project: Review['projects'][number], form: HTMLFormElement) {
    setBusy(true)
    try {
      const data = new FormData(form)
      await intelligenceRequest(`/candidate/engineering/projects/${project.id}/`, { method: 'PATCH', body: JSON.stringify({ name: data.get('name'), description: data.get('description'), expected_name: project.name, expected_description: project.description, employment_id: data.get('employment_id') ? Number(data.get('employment_id')) : null, started_on: data.get('started_on') || null, ended_on: data.get('ended_on') || null, expected_context: { employment_id:project.employment_id ?? null, started_on:project.started_on ?? null, ended_on:project.ended_on ?? null } }) })
      await load()
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not save project') }
    finally { setBusy(false) }
  }
  async function saveSkill(form: HTMLFormElement) {
    setBusy(true)
    const data = new FormData(form)
    try {
      await intelligenceRequest('/candidate/engineering/skills/', {method:'POST',body:JSON.stringify({name:data.get('name'),stack_role:data.get('stack_role'),years:data.get('years') || null,last_used:data.get('last_used') || ''})})
      await load(); form.reset()
    } catch(e) {setError(e instanceof Error ? e.message : 'Could not save skill evidence')}
    finally {setBusy(false)}
  }
  const retryJob = review?.jobs.find(job => job.can_retry)
  if (simple) return <section className="cp-extracted-experience" aria-label="Extracted experience review">
    <p>Check the experience found in your resume. Add a clarification if something is inaccurate. Your original resume is kept, and a recruiter will review your changes.</p>
    {error && <p role="alert">{error}</p>}
    {!review && !error && <p role="status">Loading your experience…</p>}
    {active && <p role="status">Your experience is still being prepared. You can continue and return later.</p>}
    {review && !active && !review.assertions.length && <p>No extracted experience is available yet. You can still continue with your profile.</p>}
    {!active && retryJob && <p role="status">Some experience could not be prepared. <button type="button" disabled={busy} onClick={() => { setBusy(true); void intelligenceRequest(`/candidate/engineering/jobs/${retryJob.id}/retry/`, { method: 'POST' }).then(load).catch(e => setError(e.message)).finally(() => setBusy(false)) }}>Retry preparation</button></p>}
    {review?.assertions.map(finding => <details key={finding.id} className="cp-experience-finding"><summary>{finding.signal_label || 'Experience'}: {finding.finding}</summary>
      <p>{finding.origin.replaceAll('_', ' ')} · {finding.status.replaceAll('_', ' ')}</p>
      <p>From your source:</p>{finding.evidence.map(e => <blockquote key={e.id}>{e.quote}</blockquote>)}
      <form onSubmit={e => { e.preventDefault(); void correct(finding, e.currentTarget) }}><label>Correction or clarification<textarea name="correction" required maxLength={6000} /></label><button type="submit" disabled={busy}>Save clarification</button></form>
    </details>)}
    <button type="button" disabled={busy} onClick={() => void load()}>Refresh extracted experience</button>
  </section>
  return <section className="cp-section"><h3>Engineering evidence</h3><p>Review what your sources establish. Corrections are saved as your claims alongside the original evidence and require recruiter review.</p><button type="button" onClick={() => void load()}>Review engineering evidence</button>{error && <p role="alert">{error}</p>}{review && <>
    {review.jobs.map((job, i) => <p key={i}>Extraction: {job.state} {job.sections_total ? `${job.sections_completed}/${job.sections_total} sections` : ''} {job.error_code || ''}{job.can_retry && <button disabled={busy} type="button" onClick={() => { setBusy(true); void intelligenceRequest(`/candidate/engineering/jobs/${job.id}/retry/`, { method: 'POST' }).then(load).catch(e => setError(e.message)).finally(() => setBusy(false)) }}>Retry extraction</button>}</p>)}
    <details><summary>Skill experience claims</summary><p>Optional claims about duration and last use. These remain unverified and do not establish engineering competence.</p>{review.skills?.map(skill => <p key={skill.id}>{skill.name} · {skill.stack_role || 'Stack role unknown'} · {skill.years === null ? 'Years unknown' : `${skill.years} years`} · Last used {skill.last_used || 'Unknown'} ({skill.date_precision}) · Candidate claim · Unverified · Source {skill.source_id}</p>)}<form onSubmit={e => {e.preventDefault();void saveSkill(e.currentTarget)}}><label>Technology<input name="name" required maxLength={100} /></label><label>Stack role<select name="stack_role"><option value="">Unknown</option><option value="primary">Primary</option><option value="secondary">Secondary</option></select></label><label>Years using technology<input name="years" type="number" min={0} max={99.9} step="0.1" /></label><label>Last used month<input name="last_used" type="month" /></label><button disabled={busy}>Save skill claim</button></form></details>
    {!review.assertions.length && <p>Not Established — no engineering findings are available yet.</p>}
    {review.projects.map(project => <details key={project.id}><summary>Project: {project.name}</summary><form onSubmit={e => { e.preventDefault(); void editProject(project, e.currentTarget) }}><label>Project name<input name="name" defaultValue={project.name} required maxLength={240} /></label><label>Project description<textarea name="description" defaultValue={project.description} maxLength={6000} /></label><label>Employment<select name="employment_id" defaultValue={project.employment_id || ''}><option value="">Not established</option>{review.employments?.map(item => <option key={item.id} value={item.id}>{item.role} at {item.company}</option>)}</select></label><label>Project start<input type="date" name="started_on" defaultValue={project.started_on || ''} /></label><label>Project end<input type="date" name="ended_on" defaultValue={project.ended_on || ''} /></label><button disabled={busy}>Save project</button></form></details>)}
    {review.assertions.map(finding => <article key={finding.id}><h4>{finding.signal_label || 'Engineering finding'}</h4><p>{finding.finding}</p><small>{finding.origin.replaceAll('_', ' ')} · {finding.status.replaceAll('_', ' ')}</small><p>Demonstrated: {finding.demonstrated_on || 'Unknown'} · Last established: {finding.last_established_at || 'Unknown'}</p>{finding.evidence.map(e => <blockquote key={e.id}>{e.quote}</blockquote>)}<form onSubmit={e => { e.preventDefault(); void correct(finding, e.currentTarget) }}><label>Correction or clarification<textarea name="correction" required maxLength={6000} /></label><button disabled={busy}>Save clarification</button></form></article>)}
  </>}</section>
}
