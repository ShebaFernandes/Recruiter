import {useState} from 'react'
import type {Criteria, EngineeringSaved} from '../EvidenceSearch'
import {CompanyDialog} from './CompanyDialog'
import {get,label,type Row} from './client'
import {useResource} from './resources'
import {Facts,State} from './ui'

export function SearchTools({query,onRecommend,ingest}:{query:string;onRecommend:(query:string,snapshot:EngineeringSaved)=>void;ingest:(method:'single'|'manual',source?:string)=>void}) {
 const [panel,setPanel]=useState<'recommendations'|'external'|null>(()=>new URLSearchParams(window.location.search).has('role')?'recommendations':null)
 return <><button type="button" onClick={()=>ingest('single')}>Upload Resume</button><button type="button" onClick={()=>setPanel('recommendations')}>Candidate Recommendations</button><button type="button" onClick={()=>setPanel('external')}>External Sourcing</button>{panel&&<CompanyDialog title={panel==='recommendations'?'Candidate recommendations':'External sourcing'} trackChanges={false} close={()=>setPanel(null)}>{panel==='recommendations'?<Recommendations onChoose={(query,snapshot)=>{onRecommend(query,snapshot);setPanel(null)}}/>:<ExternalSourcing initialQuery={query} record={source=>{setPanel(null);ingest('manual',source)}}/>}</CompanyDialog>}</>
}
function Recommendations({onChoose}:{onChoose:(query:string,snapshot:EngineeringSaved)=>void}) {
 const roles=useResource<Row[]>('/positions/',true)
 const [id,setId]=useState(new URLSearchParams(window.location.search).get('role')||'')
 const [error,setError]=useState(''),[busy,setBusy]=useState(false)
 const role=roles.data?.find(r=>String(r.id)===id)
 return <div className="role-search-tools"><p>Find candidates using a saved role’s skills, experience, location, budget and technical evidence. Results explain matches and flag missing evidence.</p><State {...roles}/>{roles.error&&<button onClick={roles.reload}>Retry recommendation roles</button>}<label>Recommend for role<select aria-label="Recommend for role" value={id} onChange={e=>setId(e.target.value)}><option value="">Choose a role…</option>{roles.data?.filter(r=>['open','draft'].includes(String(r.status))).map(r=><option key={r.id} value={r.id}>{label(r.title)}</option>)}</select></label>{roles.data&&!roles.data.some(r=>['open','draft'].includes(String(r.status)))&&<p>Create an open or draft role in Primary Roles to get recommendations.</p>}{role&&<Facts row={role} fields={['must_have_skills','preferred_skills','experience_min','experience_max','location','compensation_max_lpa']}/>}<button className="primary" disabled={!role||busy} onClick={async()=>{setBusy(true);setError('');try{const result=await get<{query:string;criteria:Criteria}>(`/positions/${role!.id}/recommendations/`);onChoose(result.query,{criteria:result.criteria,keyword_mode:'all',stage_filter:''})}catch(e){setError(e instanceof Error?e.message:'Could not load recommendations.')}finally{setBusy(false)}}}>{busy?'Preparing recommendations…':'Find recommended candidates'}</button>{error&&<p role="alert">{error}</p>}</div>
}
export function ExternalSourcing({initialQuery,record}:{initialQuery:string;record:(source:string)=>void}) {
 const [query,setQuery]=useState(initialQuery),[source,setSource]=useState('')
 const searches=[['LinkedIn profiles',`https://www.google.com/search?q=${encodeURIComponent('site:linkedin.com/in/ '+query)}`],['GitHub profiles',`https://github.com/search?type=users&q=${encodeURIComponent(query)}`],['Public web',`https://www.google.com/search?q=${encodeURIComponent(query)}`]]
 return <div className="role-search-tools"><p>Search public profiles in a new tab, then record a sourced candidate for review.</p><label>Sourcing keywords<input aria-label="Sourcing keywords" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Role, skills and location" maxLength={1000}/></label><div className="operation-actions">{query.trim()&&searches.map(([name,url])=><a key={name} href={url} target="_blank" rel="noopener noreferrer">Search {name}</a>)}</div><p>External results stay on the source website. Profiles are added only when you record or upload them.</p><label>Source profile URL or reference<input aria-label="Source profile URL or reference" value={source} onChange={e=>setSource(e.target.value)} placeholder="Paste the profile URL or sourcing reference" maxLength={500}/></label><button className="primary" disabled={!source.trim()} onClick={()=>record(source.trim())}>Record sourced candidate</button></div>
}
