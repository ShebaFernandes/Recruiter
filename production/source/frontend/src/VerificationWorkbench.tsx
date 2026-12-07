import { useState } from 'react'
import { intelligenceRequest } from './api'
import './evidenceSearch.css'

export type EvidenceSource = { id: number; title: string; kind: string; url: string;
  reviewed_at: string | null; assessment_method: string; review_notes: string;
  excerpts: { id: number; quote: string }[] }
type Signal = { key: string; label: string; domain: string }
const readable = (value: string) => value.replaceAll('_',' ')
export default function VerificationWorkbench({ candidateId, sources, projects, catalog, changed }: {
  candidateId: number; sources: EvidenceSource[]; projects: {id:number;name:string}[];
  catalog: Signal[]; changed: () => void;
}) {
  const [kind,setKind] = useState('assessment_result')
  const [title,setTitle] = useState('')
  const [text,setText] = useState('')
  const [quote,setQuote] = useState('')
  const [url,setUrl] = useState('')
  const [method,setMethod] = useState('')
  const [reviewNotes,setReviewNotes] = useState('')
  const [reviewed,setReviewed] = useState(false)
  const [observed,setObserved] = useState('')
  const [signal,setSignal] = useState('')
  const [finding,setFinding] = useState('')
  const [facts,setFacts] = useState<Record<string,string>>({})
  const [origin,setOrigin] = useState('recruiter_claim')
  const [project,setProject] = useState('')
  const [attribution,setAttribution] = useState('unknown')
  const [reason,setReason] = useState('')
  const [followUp,setFollowUp] = useState('')
  const [evidence,setEvidence] = useState<number[]>([])
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  const [message,setMessage] = useState('')
  const [originals,setOriginals] = useState<Record<number,string>>({})
  async function saveSource() {
    setBusy(true);setError('');setMessage('')
    try {
      const result = await intelligenceRequest<EvidenceSource>(`/intelligence/candidates/${candidateId}/sources/`, {
        method:'POST',body:JSON.stringify({kind,title,original_text:text,quote:quote || text,url,
          assessment_method:method,review_notes:reviewNotes,reviewed,observed_on:observed || null}),
      })
      setEvidence(result.excerpts.map(e => e.id));setText('');setQuote('');setTitle('');setUrl('')
      setReviewNotes('');setMethod('');setReviewed(false);setObserved('')
      setMessage('Evidence source saved. Select it for a finding or capability assessment.');changed()
    } catch(e) {setError(e instanceof Error ? e.message : 'Could not save evidence')}
    finally {setBusy(false)}
  }
  async function saveFinding() {
    setBusy(true);setError('');setMessage('')
    try {
      const selectedExcerpts = sources.flatMap(s => s.excerpts).filter(e => evidence.includes(e.id))
      const details: Record<string,{value:string;quote:string}> = {}
      for (const [key,value] of Object.entries(facts)) {
        if (!value.trim()) continue
        const excerpt = selectedExcerpts.find(e => e.quote.includes(value))
        if (!excerpt) throw new Error(`The ${readable(key)} value must appear exactly in a selected excerpt.`)
        details[key] = {value,quote:excerpt.quote}
      }
      await intelligenceRequest(`/intelligence/candidates/${candidateId}/findings/`, {
        method:'POST',body:JSON.stringify({signal,finding,origin,evidence_ids:evidence,
          project_id:project ? Number(project):null,reason,needs_verification:followUp,details,attribution}),
      })
      setFinding('');setReason('');setFollowUp('');setEvidence([]);setFacts({})
      setMessage('Finding added as unverified. Its source and history are preserved.');changed()
    } catch(e) {setError(e instanceof Error ? e.message : 'Could not add finding')}
    finally {setBusy(false)}
  }
  async function readSource(id:number) {
    try {
      const source = await intelligenceRequest<{original_text:string}>(`/intelligence/sources/${id}/`)
      setOriginals(previous => ({...previous,[id]:source.original_text}))
    } catch(e) {setError(e instanceof Error ? e.message : 'Could not open original source')}
  }
  return <section className="verification-workbench">
    <h3>Recruiter verification workspace</h3>
    <p>Add original assessment text or an external artifact link with an excerpt, then connect that evidence to a finding. Verification is a separate assessment action.</p>
    {error && <p role="alert">{error}</p>}{message && <p role="status">{message}</p>}
    <details><summary>Add assessment or external evidence</summary>
      <form onSubmit={e => {e.preventDefault();void saveSource()}}>
        <div className="evidence-fields">
          <label>Source type<select aria-label="Source type" value={kind} onChange={e => {setKind(e.target.value);setReviewed(false)}}>
            <option value="assessment_result">Assessment result</option><option value="external_evidence">External artifact</option>
            <option value="candidate_claim">Candidate statement</option><option value="recruiter_claim">Recruiter note</option>
          </select></label>
          <label>Evidence title<input required maxLength={240} value={title} onChange={e => setTitle(e.target.value)} /></label>
          <label>Original artifact URL<input type="url" required={kind === 'external_evidence'} value={url} onChange={e => setUrl(e.target.value)} placeholder="https://…" /></label>
          <label>Observed on<input type="date" value={observed} onChange={e => setObserved(e.target.value)} /></label>
        </div>
        <label>Original source text<textarea required maxLength={50000} rows={5} value={text} onChange={e => setText(e.target.value)} /></label>
        <label>Exact supporting excerpt (blank uses the full text)<textarea maxLength={10000} rows={3} value={quote} onChange={e => setQuote(e.target.value)} /></label>
        {['assessment_result','external_evidence'].includes(kind) && <>
          <label>Evaluation method<input value={method} onChange={e => setMethod(e.target.value)} placeholder="For example: live coding exercise or repository review" required={reviewed} minLength={reviewed ? 5 : undefined} /></label>
          <label>Observed results and limitations<textarea rows={3} value={reviewNotes} onChange={e => setReviewNotes(e.target.value)} required={reviewed} minLength={reviewed ? 10 : undefined} /></label>
          <label><input type="checkbox" checked={reviewed} onChange={e => setReviewed(e.target.checked)} /> I evaluated this assessment or artifact and recorded the method, results and limitations.</label>
        </>}
        <button className="primary" disabled={busy}>Save evidence source</button>
      </form>
    </details>
    <details><summary>Add engineering finding</summary>
      <form onSubmit={e => {e.preventDefault();void saveFinding()}}>
        <div className="evidence-fields">
          <label>Capability<select aria-label="Capability" required value={signal} onChange={e => setSignal(e.target.value)}><option value="">Choose capability</option>
            {catalog.map(s => <option key={s.key} value={s.key}>{s.label} ({readable(s.domain)})</option>)}</select></label>
          <label>Information origin<select aria-label="Information origin" value={origin} onChange={e => setOrigin(e.target.value)}>
            <option value="recruiter_claim">Recruiter conclusion</option><option value="candidate_claim">Candidate statement</option>
            <option value="assessment_result">Assessment result</option><option value="external_evidence">External evidence</option>
          </select></label>
          <label>Engineering project<select aria-label="Engineering project" value={project} onChange={e => setProject(e.target.value)}><option value="">Project context unknown</option>
            {projects.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
        </div>
        <label>Finding<textarea required maxLength={4000} rows={3} value={finding} onChange={e => setFinding(e.target.value)} /></label>
        <label>Reason for recording this finding<textarea required maxLength={4000} rows={2} value={reason} onChange={e => setReason(e.target.value)} /></label>
        <EvidencePicker sources={sources} selected={evidence} setSelected={setEvidence} />
        <label>Candidate contribution attribution<select aria-label="Candidate contribution attribution" value={attribution} onChange={e => setAttribution(e.target.value)}><option value="unknown">Unknown</option><option value="individual">Individual contribution</option><option value="team">Team contribution</option></select></label>
        <details><summary>Structured achievement details (optional)</summary><p>Copy exact wording from a selected source excerpt. Leave unknown facts blank. Dates must appear as YYYY, YYYY-MM or YYYY-MM-DD in the source.</p>
          <div className="evidence-fields">{['personal_contribution','ownership','problem','constraint','tradeoff','architecture_decision','production_depth','outcome','demonstrated_date','joined_stage','leadership_scope','domain_context','career_progression','tenure_context'].map(key =>
            <label key={key}>{readable(key)}<input value={facts[key] || ''} onChange={e => setFacts({...facts,[key]:e.target.value})} /></label>)}</div>
        </details>
        <label>Needs verification<textarea rows={2} value={followUp} onChange={e => setFollowUp(e.target.value)} /></label>
        <button className="primary" disabled={busy || evidence.length === 0}>Add finding</button>
      </form>
    </details>
    <details><summary>Candidate evidence library ({sources.length} sources)</summary>
      {sources.map(source => <article key={source.id}><h4>{source.title}</h4><p>{readable(source.kind)} · {source.reviewed_at ? 'Evaluated by recruiter' : 'Not evaluated'}</p>
        {source.url && <a href={source.url} target="_blank" rel="noopener noreferrer">Open original artifact</a>}
        <button type="button" onClick={() => void readSource(source.id)}>Read original source: {source.title}</button>
        {originals[source.id] && <pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere',font:'inherit'}}>{originals[source.id]}</pre>}
        {source.excerpts.map(excerpt => <blockquote key={excerpt.id}>{excerpt.quote}</blockquote>)}
        {source.reviewed_at && <p>{source.assessment_method}: {source.review_notes}</p>}
      </article>)}
    </details>
  </section>
}

export function EvidencePicker({sources,selected,setSelected}:{sources:EvidenceSource[];selected:number[];setSelected:(value:number[])=>void}) {
  return <fieldset className="evidence-picker"><legend>Linked supporting evidence</legend>
    {!sources.length && <p>Add a source first.</p>}
    {sources.map(source => <div key={source.id}><strong>{source.title}</strong> · {readable(source.kind)}{source.reviewed_at && ' · evaluated'}
      {source.excerpts.map(e => <label key={e.id}><input type="checkbox" checked={selected.includes(e.id)}
        onChange={event => setSelected(event.target.checked ? [...selected,e.id] : selected.filter(id => id !== e.id))} />
        <span>{e.quote.slice(0,240)}{e.quote.length>240 ? '…' : ''}</span></label>)}
    </div>)}
  </fieldset>
}
