import {useState} from 'react'
import {ProfileText} from './ProfilePages'
import {useResource} from '../recruiter/resources'
import {State} from '../recruiter/ui'

type ProjectMembership={id:number;name:string;stage_label:string}
type CandidateContext={projects:ProjectMembership[]}
type Evidence={signals:{key:string;assertions:{id:number;finding:string;origin:string;status:string}[]}[]}
export function ProfileProjects({candidateId,onInterview}:{candidateId:number;onInterview?:(project:number)=>void}){
 const [page,setPage]=useState(0)
 const context=useResource<CandidateContext>(`/candidates/${candidateId}/360/`)
 return <section className="profile-summary-section" aria-label="Project status"><h4>Project status</h4><State {...context}/>{context.data&&(context.data.projects?.length?<ul className="profile-project-status">{context.data.projects.slice(page*2,page*2+2).map(project=><li key={project.id}><div><ProfileText text={project.name}/><strong>{project.stage_label||'Stage not recorded'}</strong></div>{onInterview&&<button type="button" onClick={()=>onInterview(project.id)}>Interviews and submissions</button>}</li>)}</ul>:<p>No accessible project memberships.</p>)}{(context.data?.projects?.length||0)>2&&<div className="profile-page-controls"><button type="button" disabled={!page} onClick={()=>setPage(page-1)}>Previous projects</button><span>{page+1}</span><button type="button" disabled={(page+1)*2>=(context.data?.projects?.length||0)} onClick={()=>setPage(page+1)}>Next projects</button></div>}</section>
}
export function ProfileEvidence({candidateId}:{candidateId:number}){
 const [page,setPage]=useState(0)
 const evidence=useResource<Evidence>(`/intelligence/candidates/${candidateId}/`)
 const findings=evidence.data?.signals?.flatMap(signal=>signal.assertions)||[]
 return <section className="profile-summary-section" aria-label="Technical evidence"><h4>Technical evidence</h4><State {...evidence}/>{evidence.data&&<div className="profile-evidence-box">{findings.length?<ul>{findings.slice(page,page+1).map(item=><li key={item.id}><span className={`profile-evidence-dot ${item.status==='verified'?'verified':'reported'}`} aria-hidden="true"/><div><ProfileText text={item.finding}/><small>{item.status.replaceAll('_',' ')} · {item.origin.replaceAll('_',' ')}</small></div></li>)}</ul>:<p>No engineering evidence recorded. Unrecorded details remain unknown.</p>}</div>}{findings.length>1&&<div className="profile-page-controls"><button type="button" disabled={!page} onClick={()=>setPage(page-1)}>Previous finding</button><span>{page+1} / {findings.length}</span><button type="button" disabled={page>=findings.length-1} onClick={()=>setPage(page+1)}>Next finding</button></div>}</section>
}
