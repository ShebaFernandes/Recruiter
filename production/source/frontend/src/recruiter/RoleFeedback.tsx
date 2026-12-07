import {useEffect,useRef,useState} from 'react'
import {send,str,keyFor,type Row} from './client'
import {useRefreshOnFocus,useResource} from './resources'
import {ActionForm,Field,State} from './ui'
import {CompanyDialog} from './CompanyDialog'
import {Rounds} from './Interviews'
import {RolePipeline as CandidateBoard} from './RolePipeline'
import {roleDate,type Role,type RolePipeline} from './roleTypes'
type Interviewer={key:string;name:string;revision:number;can_record:boolean}
type FeedbackItem={id:string;candidate:number;candidate_name:string;round:number|null;round_step?:string;label:string;status:string;decision:string;text:string;date:string|null;actor:string;stage:string;step:string;revision:number;interviewers:Interviewer[];next_action?:string;feedback_event?:number}
type FeedbackEntry={id:string;candidate:number;round:number|null;kind:string;outcome?:string;text:string;actor:string;date:string}
type FeedbackData={items:FeedbackItem[];entries?:FeedbackEntry[]}
export function RoleFeedback({row,initialCandidate='',itemId,initialDecision='',close,changed,submissionOnly=false}:{row:Role;initialCandidate?:string;itemId?:string;initialDecision?:string;close:()=>void;changed:()=>void;submissionOnly?:boolean}) {
 const resource=useResource<FeedbackData>(`/positions/${row.id}/feedback/`,false,true)
 const pipeline=useResource<RolePipeline>(`/positions/${row.id}/pipeline/`,false,true)
 const [interviews,setInterviews]=useState(false)
 useRefreshOnFocus(resource.reload);useRefreshOnFocus(pipeline.reload)
 const candidate=pipeline.data?.candidates.find(person=>String(person.candidate_id)===initialCandidate)
 const items=(resource.data?.items||[]).filter(item=>String(item.candidate)===initialCandidate)
 const selected=itemId?items.find(item=>item.id===itemId):items.find(item=>item.round&&item.round_step===candidate?.step)||items.find(item=>['pending','overdue'].includes(item.status))||items[0]
 const history=(resource.data?.entries||[]).filter(entry=>entry.candidate===selected?.candidate&&entry.round===selected?.round&&(!submissionOnly||entry.kind==='Client feedback'))
 return <><CompanyDialog variant={submissionOnly?'drawer':'modal'} title={`Feedback · ${selected?.candidate_name||candidate?.name||'Candidate'}`} close={close}><State {...resource}/>{resource.error&&<button onClick={resource.reload}>Retry feedback</button>}{!resource.loading&&!resource.error&&!selected&&<p>No submission or interview feedback is available for this candidate yet.</p>}
 {selected&&<><div className="role-candidate-summary"><strong>{selected.candidate_name}</strong><span>{row.title} · {selected.label}</span>{selected.text&&<p className="role-prose">{selected.text}</p>}</div>{row.status==='open'&&(!selected.round||selected.interviewers.some(person=>person.can_record))?<ClientFeedbackForm key={selected.id} row={row} item={selected} initialDecision={initialDecision} pipeline={pipeline.data} done={()=>{changed();close()}}/>:<p>Recorded feedback remains available. Corrections follow existing recorder and manager permissions.</p>}{selected.round&&<button onClick={()=>setInterviews(true)}>Interview details & scheduling</button>}</>}
 {history.length>0&&<details className="role-feedback-history"><summary>Previous decisions · {history.length}</summary>{history.map(entry=><article key={entry.id}><strong>{entry.outcome||entry.kind}</strong><p className="role-prose">{entry.text}</p><small>{entry.actor} · {roleDate(entry.date)}</small></article>)}</details>}
 </CompanyDialog>{interviews&&row.workspace.project&&selected&&<CompanyDialog title="Role interview workspace" close={()=>{setInterviews(false);resource.reload()}}><Rounds compact project={row.workspace.project} candidate={selected.candidate}/></CompanyDialog>}</>
}
function ClientFeedbackForm({row,item,pipeline,initialDecision='',done}:{row:Role;item:FeedbackItem;pipeline:RolePipeline|null;initialDecision?:string;done:()=>void}) {
 const people=item.interviewers.filter(person=>person.can_record)
 const [person,setPerson]=useState(people.length===1?people[0].key:''),[decision,setDecision]=useState(initialDecision)
 const stages=pipeline?.stages||[],current=stages.find(stage=>stage.key===item.step)
 const flow=stages.filter(stage=>!['rejected','on_hold','withdrawn','not_interested'].includes(stage.key))
 const index=flow.findIndex(stage=>stage.key===item.step)
 const aligned=item.round?(item.round_step?current?.key===item.round_step:current?.label===item.label):item.stage==='submitted'
 const canOutcome=['sourced','contacted','screened','submitted','client_review','interview'].includes(item.stage)
 const target=decision==='selected'&&aligned&&index>=0?(item.stage==='client_review'&&!row.interview_process.length?undefined:flow[index+1]):canOutcome?(decision==='on_hold'?stages.find(stage=>stage.key==='on_hold'):['rejected','duplicate'].includes(decision)?stages.find(stage=>stage.key==='rejected'):undefined):undefined
 const chosen=people.find(value=>value.key===person)
 return <ActionForm title="Record client decision" submit="Save Feedback" save={d=>send(`/positions/${row.id}/feedback/`,{key:keyFor(d),...(str(d,'followup_due_at')?{followup_due_at:new Date(str(d,'followup_due_at')).toISOString()}:{}),candidate:item.candidate,round:item.round,decision:str(d,'decision'),text:str(d,'text'),next_action:str(d,'next_action'),rejection_reason:str(d,'rejection_reason'),expected_feedback_event:item.feedback_event||0,expected_revision:item.revision,step:str(d,'move_pipeline')&&target?target.key:'',...(item.round&&chosen?{interviewer_key:chosen.key,feedback_revision:chosen.revision}:{})})} done={done}>
 {item.round&&people.length>1&&<label>Feedback received from<select required aria-label="Feedback received from" value={person} onChange={e=>setPerson(e.target.value)}><option value="">Choose the recorded interviewer…</option>{people.map(value=><option key={value.key} value={value.key}>{value.name}</option>)}</select></label>}
 <label>Client decision<select aria-label="Client decision" name="decision" required value={decision} onChange={e=>setDecision(e.target.value)}><option value="">Choose decision…</option>{[['selected','Selected / advance'],['rejected','Rejected'],['on_hold','On hold'],['duplicate','Duplicate'],['pending','Awaiting decision']].map(([value,name])=><option key={value} value={value}>{name}</option>)}</select></label><Field name="text" title="Feedback comments" required multiline/>{decision==='rejected'&&<Field name="rejection_reason" title="Rejection reason" required options={[['','Choose reason…'],...Object.entries(pipeline?.rejection_reasons||{})]}/>}<Field name="next_action" title="Next action" value={item.next_action}/><details><summary>Create a follow-up</summary><Field name="followup_due_at" title="Follow-up due date (optional)" type="datetime-local"/></details>{target&&<label className="role-inline-check"><input key={target.key} type="checkbox" name="move_pipeline" value="yes"/>Also move from {current?.label||item.stage} to {target.label}</label>}<p className="role-subtle">Decisions are shared with the assigned team; interview wording follows existing permissions. A confirmed stage change is saved with the feedback; failed or outdated changes leave both unchanged.</p></ActionForm>
}
export function RoleActivity({row}:{row:Role}) {
 const resource=useResource<{events:(Row&{label:string;actor:string;date:string;text:string;candidate?:string})[]}>(`/positions/${row.id}/timeline/`)
 const reloadRef=useRef(resource.reload)
 useEffect(()=>{reloadRef.current=resource.reload},[resource.reload])
 useEffect(()=>{const refresh=()=>reloadRef.current();window.addEventListener('enter-recruiter-saved',refresh);return()=>window.removeEventListener('enter-recruiter-saved',refresh)},[])
 useRefreshOnFocus(resource.reload)
 return <section className="role-section"><div className="role-section-toolbar"><div><h2>Hiring Activity</h2><p>Recorded mandate, pipeline, interview and feedback events.</p></div></div><State {...resource}/>{resource.error&&<button onClick={resource.reload}>Retry activity</button>}{resource.data?.events.length===0&&<p className="role-empty">No activity has been recorded for this mandate.</p>}<ol className="role-activity-list">{resource.data?.events.map(event=><li key={event.id}><span className="role-activity-dot"/><div><strong>{event.label}</strong>{event.candidate&&<p>{event.candidate}</p>}{event.text&&<p className="role-prose">{event.text}</p>}<footer>{event.actor}<time dateTime={event.date}>{roleDate(event.date)}</time></footer></div></li>)}</ol></section>
}

export function RoleFeedbackActivity({row,initialCandidate='',changed=()=>{},openCandidate=()=>{},onScreen}:{row:Role;initialCandidate?:string;changed?:()=>void;openCandidate?:(id:number)=>void;onScreen?:(id:number)=>void}) {
 const [view,setView]=useState('board')
 const [candidate,setCandidate]=useState(initialCandidate)
 return <section className="role-feedback-workspace"><div className="role-view-switch" role="tablist" aria-label="Feedback views"><button role="tab" aria-selected={view==='board'} onClick={()=>setView('board')}>Feedback Board</button><button role="tab" aria-selected={view==='activity'} onClick={()=>setView('activity')}>Activity Log</button></div>
 {view==='activity'?<RoleActivity row={row}/>:<CandidateBoard row={row} changed={changed} openCandidate={openCandidate} onScreen={onScreen} onFeedback={id=>setCandidate(String(id))} initialPhase="screening-interviews"/>}
 {candidate&&<RoleFeedback key={candidate} row={row} initialCandidate={candidate} close={()=>setCandidate('')} changed={changed}/>}</section>
}
