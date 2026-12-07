import {useEffect,useState,useSyncExternalStore} from 'react'
import {get,label,type Row} from './client'
import {useResource} from './resources'
import {recentCandidateIds,subscribeRecentCandidates} from './recentCandidates'
import {compensationDisplay} from '../components/compensationDisplay'
import {State} from './ui'
export function CandidateDirectory({selected,choose,unavailableId,userId}:{selected:number;choose:(id:number)=>void;unavailableId?:number;userId?:number}){
 const [accessRevision,setAccessRevision]=useState(0)
 const [blocked,setBlocked]=useState<number[]>([])
 if(unavailableId&&!blocked.includes(unavailableId))setBlocked([...blocked,unavailableId])
 const [view,setView]=useState('recent'),[project,setProject]=useState(''),[query,setQuery]=useState(''),[page,setPage]=useState(0)
 const ids=useSyncExternalStore(subscribeRecentCandidates,()=>recentCandidateIds(userId))
 const projects=useResource<Row[]>(view==='projects'?'/projects/':null,true)
 const detail=useResource<{candidates:{candidate:Row}[]}>(view==='projects'&&project?`/projects/${project}/`:null)
 const [recent,setRecent]=useState<{user:number|undefined;ids:number[];rows:Row[]}>({user:userId,ids,rows:[]})
 useEffect(()=>{const changed=()=>{setRecent({user:undefined,ids:[],rows:[]});setAccessRevision(v=>v+1)};window.addEventListener('enter-recruiter-access-changed',changed);return()=>window.removeEventListener('enter-recruiter-access-changed',changed)},[])
 useEffect(()=>{if(view!=='recent'||!userId)return;const controller=new AbortController();let live=true
 // At most eight previously opened identifiers; every profile is authorised afresh by the server.
 Promise.all(ids.map(id=>get<Row>(`/candidates/${id}/360/`,controller.signal).then(data=>data.candidate as Row).catch(()=>null))).then(rows=>{if(live)setRecent({user:userId,ids,rows:rows.filter((r):r is Row=>Boolean(r))})})
 return()=>{live=false;controller.abort()}
 },[ids,userId,view,accessRevision])
 const same=recent.user===userId&&recent.ids===ids
 const rows=view==='recent'?(same?recent.rows:[]):detail.data?.candidates.map(m=>m.candidate)||[]
 const filtered=rows.filter(r=>r.id!==unavailableId&&!blocked.includes(r.id)).filter(r=>String(r.full_name||'').toLowerCase().includes(query.trim().toLowerCase()))
 const totalPages=Math.max(1,Math.ceil(filtered.length/8)),current=Math.min(page,totalPages-1)
 const loading=view==='recent'?Boolean(userId&&ids.length&&!same):Boolean(project?detail.loading:projects.loading)
 const error=view==='projects'?(projects.error||detail.error):''
 return <aside className="candidate-directory" aria-label="Candidate directory"><label>Candidate list<select aria-label="Candidate list" value={view} onChange={e=>{setView(e.target.value);setQuery('');setPage(0)}}><option value="recent">Recently Viewed · this session</option><option value="owned" disabled>My Candidates · unavailable</option><option value="projects">Candidates in My Projects</option></select></label>{view==='recent'?<p className="candidate-count">Profiles opened in this workspace session. Earlier viewing history is not available here.</p>:<label>Project<select aria-label="Candidate list project" value={project} onChange={e=>{setProject(e.target.value);setPage(0)}}><option value="">Choose an accessible project…</option>{projects.data?.map(p=><option key={p.id} value={p.id}>{label(p.name)}</option>)}</select></label>}<label>Find by name<input aria-label="Find candidates" value={query} placeholder="Candidate name" onChange={e=>{setQuery(e.target.value);setPage(0)}}/></label><State loading={loading} error={error}/>{error&&<button onClick={()=>{projects.reload();detail.reload()}}>Retry candidate list</button>}{!loading&&!error&&<><ul>{filtered.slice(current*8,(current+1)*8).map(r=><li key={r.id}><button aria-pressed={r.id===selected} onClick={()=>choose(r.id)}><strong>{label(r.full_name)}</strong>{Boolean(r.headline)&&<span>{label(r.headline)}</span>}<small>{[r.current_company,r.location].filter(Boolean).join(' · ')}</small></button></li>)}</ul>{!filtered.length&&<p>{query?'No names match this list.':view==='recent'?'Open a candidate from Search or a project to see them here.':project?'No accessible candidates in this project.':'Choose a project to view its candidates.'}</p>}{totalPages>1&&<div className="company-pagination"><button disabled={current===0} onClick={()=>setPage(v=>v-1)}>Previous candidates</button><span>{current+1} / {totalPages}</span><button disabled={current===totalPages-1} onClick={()=>setPage(v=>v+1)}>Next candidates</button></div>}</>}<p className="candidate-count">Use Search for discovery. My Candidates is not available yet.</p><button type="button" onClick={()=>{if(window.dispatchEvent(new Event('enter-recruiter-before-navigate',{cancelable:true}))){window.history.pushState({},'', '/recruiter');window.dispatchEvent(new PopStateEvent('popstate'))}}}>Open Search</button></aside>
}
export function CandidateFacts({row}:{row:Row}){
 const fields=[['Location',row.location],['Experience',row.experience_provenance==='unknown'?null:row.total_experience!=null?`${row.total_experience} years`:null],['Notice period',row.notice_period_days!=null?`${row.notice_period_days} days`:null],['Current compensation',row.current_salary_lpa!=null?`${compensationDisplay(String(row.current_salary_lpa))} LPA`:null],['Expected compensation',row.expected_salary_lpa!=null?`${compensationDisplay(String(row.expected_salary_lpa))} LPA`:null],['Email',row.email],['Phone',row.phone],['Work preferences',row.work_preferences]]
 return <><dl className="candidate-360-facts">{fields.filter(([,v])=>v!=null&&v!=='').map(([k,v])=><div key={String(k)}><dt>{String(k)}</dt><dd>{label(v)}</dd></div>)}</dl>{Array.isArray(row.skills)&&<div className="candidate-360-skills">{row.skills.map((s,i)=><span key={i}>{String(s)}</span>)}</div>}</>
}
