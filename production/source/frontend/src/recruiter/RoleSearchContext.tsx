import {useState} from 'react'
import {send} from './client'
import {useResource} from './resources'
import {State} from './ui'
import type {Role,RolePipeline} from './roleTypes'
import './role-search-context.css'

/** Reuses the mandate's existing shared candidate association. */
export function RoleSearchContext({roleId,candidateId}:{roleId:number;candidateId?:number}){
 const role=useResource<Role>(`/positions/${roleId}/`,false,true)
 const pipeline=useResource<RolePipeline>(candidateId?`/positions/${roleId}/pipeline/`:null,false,true)
 const [busy,setBusy]=useState(false),[error,setError]=useState(''),[added,setAdded]=useState(false)
 const member=pipeline.data?.candidates.find(person=>person.candidate_id===candidateId)
 const existing=added||Boolean(member)
 const links=useResource<{roles:{role:number|null;company_name:string;title:string;stage_label:string;recruiter:string;shortlisted:boolean}[]}>(candidateId?`/candidates/${candidateId}/roles/`:null,false,true)
 const screening=`/recruiter/positions?position=${roleId}&tab=Screening`
 return <section className={`role-search-context${candidateId ? '' : ' role-search-context-banner'}`} aria-label="Primary Role search context"><State {...role}/>{role.error&&<button onClick={role.reload}>Retry role</button>}{role.data&&<><div><small>Primary Role</small><strong>{role.data.title}</strong><span>{role.data.workspace.company.name}</span></div>{candidateId?<><State {...pipeline}/>{pipeline.error&&<button onClick={pipeline.reload}>Retry assignment</button>}{existing?<div className="role-search-context-actions"><span>Added to this role</span><span role="status">This role: {member?.stage==='screened'?'Qualified':pipeline.data?.stages?.find(stage=>stage.key===member?.step)?.label||'Sourced'} · {member?.recruiter||'Assigned team'}</span><button disabled={busy||role.data.status!=='open'} onClick={async()=>{setBusy(true);try{await send('/recruiter/my-candidates/bulk/',{key:crypto.randomUUID(),action:'shortlist',role:roleId,candidates:[candidateId]});links.reload()}catch(e){setError(e instanceof Error?e.message:'Could not shortlist')}finally{setBusy(false)}}}>{links.data?.roles?.find(r=>r.role===roleId)?.shortlisted?'Role shortlisted':'Shortlist for this role'}</button><a href={screening}>Open Screening</a></div>:<button className="primary small" disabled={busy||pipeline.loading||!!pipeline.error||role.data.status!=='open'||!pipeline.data?.can_move} onClick={async()=>{setBusy(true);setError('');try{await send(`/positions/${roleId}/pipeline/`,{candidate:candidateId});setAdded(true);pipeline.reload();links.reload();window.dispatchEvent(new Event('enter-recruiter-saved'))}catch(cause){setError(cause instanceof Error?cause.message:'Could not add candidate.')}finally{setBusy(false)}}}>{busy?'Adding…':'Add to this Primary Role'}</button>}</>:<a href={screening}>Back to Screening</a>}</>}{candidateId&&links.data?.roles?.length? <details><summary>Existing role associations</summary>{links.data.roles.map((r,i)=><p key={i}>{r.company_name} — {r.title}: {r.stage_label} · {r.recruiter}</p>)}</details>:null}{error&&<p role="alert">{error}</p>}</section>
}
