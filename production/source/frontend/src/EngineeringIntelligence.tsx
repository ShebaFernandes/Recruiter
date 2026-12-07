import './engineering-summary.css'
import RecruiterHistory from './RecruiterHistory'
import VerificationWorkbench, { EvidencePicker, type EvidenceSource } from './VerificationWorkbench'
import { useEffect, useState } from 'react'
import { intelligenceRequest } from './api'

type Assertion = {
  id: number; finding: string; origin: string; status: string; revision: number;
  details?: Record<string, { value: string; quote: string }>; attribution?: string; date_precision?: string;
  demonstrated_on: string | null; last_established_at: string; needs_verification: string;
  project_context?: {name:string;employer:string|null}|null;
  measurements?: {value:string;unit:string;period:string;context:string}[];
  evidence: { id: number; quote: string; kind: string; source_id?:number; title?:string }[];
  history: { revision: number; reason: string; created_at: string; actor: string; actor_id: number | null; snapshot: {status?: string} }[];
}
type Profile = {
  historical_withheld?: { assertion_id: number; reason: string; finding: { signal_key: string; quote: string } }[];
  extraction_jobs?: { engineering_jobs__id: number; review_history?: {index:number;decision:string;reason:string}[]; review_findings?: { reason: string | string[]; signal_key?: string; quote?: string; finding?: { signal_key: string; quote: string } }[] }[];
  sources: EvidenceSource[]; name: string; headline: string; experience: string | null; location: string;
  projects: { id: number; name: string; description: string }[];
  signals: { key: string; label: string; domain: string; assertions: Assertion[] }[];
}
const label = (value: string) => value.replaceAll('_', ' ')

export default function EngineeringIntelligence({ initialCandidateId, onEvidenceChanged, embedded = false }: { initialCandidateId?: number; onEvidenceChanged?: () => void; embedded?: boolean }) {
  const [candidates, setCandidates] = useState<{ id: number; name: string }[]>([])
  const [selected, setSelected] = useState(initialCandidateId ? String(initialCandidateId) : '')
  const [profile, setProfile] = useState<Profile | null>(null)
  const [error, setError] = useState('')
  const [showMissing, setShowMissing] = useState(false)
  const [busy, setBusy] = useState(false)
  const [refreshToken,setRefreshToken] = useState(0)
  const [catalog,setCatalog] = useState<{key:string;label:string;domain:string}[]>([])
  useEffect(() => {
    intelligenceRequest<{key:string;label:string;domain:string}[]>('/intelligence/catalog/').then(setCatalog).catch(e => setError(e.message))
    if (!embedded) intelligenceRequest<{ id: number; name: string }[]>('/intelligence/candidates/')
      .then(setCandidates).catch(e => setError(String(e.message)))
  }, [embedded])
  useEffect(() => {
    if (!selected) return
    let active = true
    intelligenceRequest<Profile>(`/intelligence/candidates/${selected}/`)
      .then(value => { if (active) { setProfile(value); setError('') } })
      .catch(e => { if (active) setError(String(e.message)) })
    return () => { active = false }
  }, [selected,refreshToken])
  async function assess(assertion: Assertion, status: string, reason: string, evidenceIds: number[]) {
    if (!reason.trim()) { setError('Add your assessment reason.'); return }
    setBusy(true)
    try {
      await intelligenceRequest(`/intelligence/assertions/${assertion.id}/verify/`, {
        method: 'POST', body: JSON.stringify({ revision: assertion.revision, status, reason, corroboration_ids:evidenceIds }),
      })
      setRefreshToken(value => value+1)
      onEvidenceChanged?.()
      setError('')
    } catch (e) { setError(e instanceof Error ? e.message : 'Assessment failed') }
    finally { setBusy(false) }
  }
  return <section className={embedded ? 'embedded-engineering-profile' : 'engineering-profile'} style={embedded ? undefined : { maxWidth: 1100, margin: '40px auto', padding: 24 }}>
    {!embedded && <a href="/recruiter">← Recruiter workspace</a>}
    <h2>Engineering highlights</h2>
    <p>Review what the CV supports. AI interpretations remain unverified until assessed.</p>
    {error && <p role="alert">{error}</p>}
    {!embedded && <label>Candidate <select value={selected} onChange={e => {
      setProfile(null); setSelected(e.target.value)
    }}><option value="">Choose a candidate</option>{candidates.map(c =>
      <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>}
    {!embedded && !candidates.length && !error && <p>No visible candidates are available yet.</p>}
    {profile && <>
      <button type="button" onClick={() => setRefreshToken(value => value+1)}>Refresh evidence</button>
      {!embedded && <><h2>{profile.name}</h2><p>{profile.headline} · {profile.experience === null ? 'Experience not established' : `${profile.experience} years`} · {profile.location}</p></>}
      {!profile.signals.some(s => s.domain !== 'universal' && s.assertions.length > 0) && <p role="status">Engineering domain not established. Review available universal evidence or show missing evidence; this does not mean the candidate lacks engineering ability.</p>}
      <label><input type="checkbox" checked={showMissing}
        onChange={e => setShowMissing(e.target.checked)} /> Show missing evidence</label>
      {profile.signals.filter(s => showMissing || s.assertions.length).map(signal =>
        <section className="engineering-signal-group" key={signal.key} style={{ borderTop: '1px solid #bbb', padding: '18px 0' }}>
          <small>{label(signal.domain)}</small><h3>{signal.label}</h3>
          {!signal.assertions.length && <p>Not Established — no evidence recorded. This does not mean the candidate lacks this capability. Follow up: ask for a specific example of {signal.label}, their personal contribution and when it happened.</p>}
          {signal.assertions.filter((a, i, rows) => rows.findIndex(b => b.finding === a.finding && b.origin === a.origin && b.status === a.status) === i).map(a => {
            const records = signal.assertions.filter(b => b.finding === a.finding && b.origin === a.origin && b.status === a.status)
            return <div key={a.id}><Finding key={`${a.id}-${a.revision}`} assertion={a} busy={busy} assess={assess} sources={profile.sources || []} />
              {records.length > 1 && <details className="engineering-tools"><summary>{records.length - 1} additional source record(s)</summary><p>Separate stored assertions are preserved. Assess each record independently.</p>{records.slice(1).map(other => <Finding key={`${other.id}-${other.revision}`} assertion={other} busy={busy} assess={assess} sources={profile.sources || []} />)}</details>}</div>
          })}
        </section>)}
      <details className="engineering-advanced"><summary>More tools and source records</summary>      <details className="engineering-tools"><summary>Add evidence or a recruiter finding</summary><VerificationWorkbench key={selected} candidateId={Number(selected)} sources={profile.sources || []}
        projects={profile.projects} catalog={catalog} changed={() => { setRefreshToken(value => value+1); onEvidenceChanged?.() }} /></details>
      {profile.extraction_jobs?.some(job => job.review_findings?.length) && <details><summary>Withheld findings requiring review</summary><p>These interpretations were withheld and establish no capability. Inspect the original context before recording a new finding.</p>{profile.extraction_jobs.map(job => (job.review_findings || []).map((item, index) => <article key={`${job.engineering_jobs__id}-${index}`}><p>{item.finding?.signal_key || item.signal_key || "Unknown signal"} · {label(Array.isArray(item.reason) ? item.reason.join("; ") : item.reason)}</p><blockquote>{item.finding?.quote || item.quote || "Source quote unavailable"}</blockquote>{item.finding && <ExtractionReview jobId={job.engineering_jobs__id} index={index} changed={() => setRefreshToken(value => value + 1)} />}{job.review_history?.filter(event => event.index === index).map((event, i) => <p key={i}>{label(event.decision)}: {event.reason}</p>)}</article>))}</details>}
      {!!profile.historical_withheld?.length && <details className="engineering-tools"><summary>Earlier AI findings requiring review ({profile.historical_withheld.length})</summary><p>These earlier interpretations no longer satisfy current evidence checks. They do not support search or ranking. Original records are preserved; this does not mean the candidate lacks the capability.</p>{profile.historical_withheld.map(item => <article key={item.assertion_id}><strong>{catalog.find(signal => signal.key === item.finding.signal_key)?.label || item.finding.signal_key}</strong><p>{label(item.reason)}</p><blockquote>{item.finding.quote}</blockquote></article>)}</details>}
      <details className="engineering-tools"><summary>Contact and feedback history</summary><RecruiterHistory key={`history-${selected}`} candidateId={Number(selected)} /></details>
      <details className="engineering-tools"><summary>Projects ({new Set(profile.projects.map(p => p.name)).size})</summary>
      {Array.from(new Set(profile.projects.map(p => p.name))).map(name => <article key={name}><strong>{name}</strong><p>{profile.projects.filter(p => p.name === name).length} stored project record(s)</p></article>)}</details>
</details>
    </>}
  </section>
}

function Finding({ assertion: a, busy, assess, sources }: {
  assertion: Assertion; busy: boolean; sources: EvidenceSource[];
  assess: (a: Assertion, status: string, reason: string, evidenceIds:number[]) => Promise<void>;
}) {
  const [reason, setReason] = useState('')
  const [status, setStatus] = useState(a.status)
  const [evidenceIds,setEvidenceIds] = useState(a.evidence.map(e => e.id))
  return <details className="engineering-finding">
    <summary><strong>{a.finding}</strong><span>{label(a.origin)} · {label(a.status)}</span><span>Last established: {a.last_established_at ? new Date(a.last_established_at).toLocaleDateString() : "Unknown"} · Sources: {a.evidence.map(e=>e.title || `Source ${e.source_id ?? "unknown"}`).join(", ") || "Unknown"}</span><span className="engineering-open">View source and assess</span></summary>
    <p>Work demonstrated: {a.demonstrated_on || 'Unknown'} · Last established: {new Date(a.last_established_at).toLocaleDateString()}</p>
    <p>Project: {a.project_context?.name || 'Not established'} · Employer: {a.project_context?.employer || 'Not established'}</p>
    {a.measurements?.map((m,i)=><p key={i}>{m.value} {m.unit}{m.period ? `/${m.period}` : ''} · Context: {m.context || 'Not established'}</p>)}
    <details className="engineering-tools"><summary>AI interpretation details — review for accuracy</summary><p>Exact source wording does not guarantee a correct classification.</p>{a.details && <dl>{Object.entries(a.details).filter(([,fact]) => fact.value).map(([key,fact]) =>
      <div key={key}><dt><strong>{label(key)}</strong></dt><dd>{fact.value}<details><summary>Source for {label(key)}</summary><blockquote>{fact.quote}</blockquote></details></dd></div>)}</dl>}
    </details>
    {a.attribution && <p>Contribution attribution: {label(a.attribution)} · Date precision: {a.date_precision || 'unknown'}</p>}
    <details><summary>Original evidence and assessment history</summary>
      {a.evidence.map(e => <blockquote key={e.id}><p>{e.quote}</p><small>{e.title || label(e.kind)} · Source {e.source_id ?? "unknown"} · excerpt #{e.id}</small></blockquote>)}
      {a.history.map(h => <p key={h.revision}>Revision {h.revision} · {h.actor || (h.actor_id ? `Recruiter #${h.actor_id}` : 'System')} · {new Date(h.created_at).toLocaleString()}: {h.reason} ({label(h.snapshot.status || 'unverified')})</p>)}
    </details>
    {a.needs_verification && <p>Needs verification: {a.needs_verification}</p>}
    <details className="engineering-tools"><summary>Assess this finding</summary><label>Assessment <select aria-label="Assessment" value={status} onChange={e => setStatus(e.target.value)}>
      <option value="not_established">Not Established</option><option value="supported">Supported</option>
      <option value="recruiter_assessed">Recruiter assessed</option><option value="verified">Verified</option>
      <option value="disputed">Disputed</option><option value="unverified">Unverified</option>
    </select></label>
    <details><summary>Attach or select corroborating evidence</summary><EvidencePicker sources={sources} selected={evidenceIds} setSelected={setEvidenceIds} /></details>
    <p>Verified requires a selected assessment or external artifact that has been evaluated with recorded method and results. Use Recruiter Assessed when you have evaluated a candidate’s explanation.</p>
    <label> Reason <input value={reason} onChange={e => setReason(e.target.value)} /></label>
    <button disabled={busy} onClick={() => void assess(a, status, reason, evidenceIds)}>Save assessment</button></details>
  </details>
}


function ExtractionReview({ jobId, index, changed }: {jobId:number;index:number;changed:()=>void}) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  return <form onSubmit={e => {
    e.preventDefault()
    const data = new FormData(e.currentTarget)
    setBusy(true); setError('')
    void intelligenceRequest(`/intelligence/extraction-jobs/${jobId}/review/`, {method:'POST', body:JSON.stringify({ index, decision:data.get('decision'), reason:data.get('reason') })}).then(changed).catch(e => setError(e.message)).finally(() => setBusy(false))
  }}><label>Review decision<select name="decision"><option value="follow_up_required">Follow-up required</option><option value="dismissed">Dismiss interpretation</option></select></label><label>Review reason<textarea name="reason" required minLength={10} maxLength={4000} /></label><button disabled={busy}>Record review decision</button>{error && <p role="alert">{error}</p>}</form>
}
