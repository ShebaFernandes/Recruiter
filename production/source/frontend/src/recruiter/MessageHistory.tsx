import {useResource} from './resources'
import {State} from './ui'
type Entry={id:number;kind:string;recipient:number;direction:string;channel:string;subject:string;body:string;created_at:string;position:number|null}
export function MessageHistory({candidateId}:{candidateId:number}){
 const history=useResource<{messages:Entry[]}>('/recruiter/messages/')
 const rows=(history.data?.messages||[]).filter(m=>m.kind==='candidate'&&m.recipient===candidateId)
 return <section><h3>Communication journal</h3><State loading={history.loading} error={history.error}/>{rows.map(m=><article key={m.id}><strong>{m.subject||m.channel}</strong><p>{m.body}</p><small>{m.direction==='draft'?'Draft — not sent':m.direction==='sent'?'Manually sent':'Received (recorded)'} · {new Date(m.created_at).toLocaleString()}</small>{m.position&&<a href={`/recruiter/positions?position=${m.position}`}>Open linked mandate</a>}</article>)}{!history.loading&&!rows.length&&<p>No Messages records for this candidate.</p>}</section>
}
