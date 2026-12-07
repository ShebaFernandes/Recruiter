import { useState } from 'react'
import {MessageHistory} from './recruiter/MessageHistory'
import { intelligenceRequest } from './api'
type Interaction = {id:number;kind:string;happened_on:string;note:string;interest:string}
export default function RecruiterHistory({candidateId}:{candidateId:number}) {
  const [items,setItems] = useState<Interaction[]|null>(null)
  const [kind,setKind] = useState('contact')
  const [error,setError] = useState('')
  const [busy,setBusy] = useState(false)
  async function load() {
    try {setItems((await intelligenceRequest<{interactions:Interaction[]}>(`/intelligence/candidates/${candidateId}/interactions/`)).interactions);setError('')}
    catch(e) {setError(e instanceof Error?e.message:'Could not load history')}
  }
  return <section><MessageHistory candidateId={candidateId}/><h3>ENTER contact and feedback</h3><p>Visible to your recruiter account. These records do not establish engineering competence.</p><button type="button" onClick={()=>void load()}>Review ENTER history</button>{error && <p role="alert">{error}</p>}{items && <><ul>{items.map(item=><li key={item.id}>{item.happened_on} · {item.kind.replaceAll('_',' ')} {item.interest.replaceAll('_',' ')} · Recruiter claim, unverified<p>{item.note}</p></li>)}</ul><form onSubmit={e=>{
    e.preventDefault();const form=e.currentTarget;const data=new FormData(form);setBusy(true)
    void intelligenceRequest<{interactions:Interaction[]}>(`/intelligence/candidates/${candidateId}/interactions/`,{method:'POST',body:JSON.stringify({kind,happened_on:data.get('happened_on'),note:data.get('note'),interest:kind==='candidate_interest'?data.get('interest'):''})}).then(value=>{setItems(value.interactions);setError('');form.reset()}).catch(e=>setError(e.message)).finally(()=>setBusy(false))
  }}><label>Interaction type<select value={kind} onChange={e=>setKind(e.target.value)}><option value="contact">Contact</option><option value="interview_feedback">Interview feedback</option><option value="candidate_interest">Candidate interest</option></select></label><label>Interaction date<input name="happened_on" type="date" defaultValue={new Date().toISOString().slice(0,10)} required /></label>{kind==='candidate_interest' && <label>Stated interest<select name="interest"><option value="unknown">Unknown</option><option value="interested">Interested</option><option value="not_interested">Not interested</option></select></label>}<label>Original note<textarea name="note" minLength={10} maxLength={6000} required /></label><button disabled={busy}>Record interaction</button></form></>}</section>
}
