import {useState} from 'react'
import {type Row, label} from './client'
import {useResource} from './resources'
import {State} from './ui'
import {PipelineBoard} from './PipelineBoard'
import {ProjectInterviews} from './ProjectSections'
import {ProjectAssignments} from './ProjectAssignments'
import {CompanyDialog} from './CompanyDialog'

export function PositionHiring({position,company,view}:{position:number;company:number;view:'Pipeline'|'Interviews'|'Feedback'|'Team'}) {
  const projects=useResource<Row[]>('/projects/?scope=all',true)
  const [selected,setSelected]=useState('')
  const linked=projects.data?.filter(p=>p.position===position&&p.company===company)||[]
  const current=linked.find(p=>String(p.id)===selected)||linked[0]
  return <section aria-label={`Role ${view.toLowerCase()}`}><State {...projects}/>{projects.error&&<button onClick={projects.reload}>Retry hiring projects</button>}{projects.data&&!linked.length&&<p>No accessible hiring projects are linked to this role. Create a recruitment project from the role overview to start its pipeline.</p>}{current&&<><label>Hiring project<select aria-label="Role hiring project" value={current.id} onChange={e=>setSelected(e.target.value)}>{linked.map(p=><option key={p.id} value={p.id}>{label(p.name)} · {label(p.status)}</option>)}</select></label><HiringProject key={`${current.id}-${view}`} row={current} view={view}/></>}</section>
}
function HiringProject({row,view}:{row:Row;view:string}) {
  const detail=useResource<{project:Row;candidates:Row[]}>(`/projects/${row.id}/`)
  const assignments=useResource<Row[]>(view==='Team'?`/projects/${row.id}/assignments/`:null,true)
  const owned=useResource<Row[]>(view==='Team'?'/projects/?scope=owned':null,true)
  const [manage,setManage]=useState(false)
  const eligible=useResource<Row[]>(manage?`/projects/${row.id}/assignments/?eligible=true`:null,true)
  return <><State {...detail}/>{detail.error&&<button onClick={detail.reload}>Retry role hiring workspace</button>}{detail.data&&(view==='Pipeline'?<><p>Candidate stages for this role’s selected hiring project.</p>{detail.data.candidates.length?<PipelineBoard project={row.id} rows={detail.data.candidates} changed={detail.reload}/>:<p>No visible candidates yet. Save candidates from Search to this hiring project.</p>}</>:view==='Team'?<><h3>Assigned recruiters</h3><State {...assignments}/>{assignments.error&&<button onClick={assignments.reload}>Retry role recruiters</button>}<p>{owned.data?.some(p=>p.id===row.id)?'You own this hiring project.':'The project owner is responsible for this mandate.'}</p><ul>{assignments.data?.map(a=><li key={a.id}>{label(a.recruiter_name)} · {label(a.role)}</li>)}</ul>{assignments.data?.length===0&&<p>No additional recruiters assigned.</p>}<button onClick={()=>setManage(true)}>Manage role recruiters</button>{manage&&<CompanyDialog title="Role recruiters" close={()=>setManage(false)}><State {...eligible}/>{eligible.error&&<p>Only this project’s owner or manager can manage assignments.</p>}{eligible.data&&<ProjectAssignments id={row.id} owner={Boolean(owned.data?.some(p=>p.id===row.id))} status={String(row.status)} eligible={eligible.data} updated={assignments.reload}/>}</CompanyDialog>}</>:<><p>{view==='Feedback'?'Review recorded interviewer feedback and client comments for candidates in this role.':'Schedule rounds and track the interview process for candidates in this role.'}</p><ProjectInterviews id={row.id} candidates={detail.data.candidates}/></>)}</>
}
