import {options, useResource} from './resources'
import {State} from './ui'
import type {Row} from './client'

/** Existing project assignment authority determines whether delegation is available. */
export function RecruiterSelect({project,candidate,name='assignee',title='Assign recruiter',empty='Assign to me'}:{project?:number|null;candidate?:number|null;name?:string;title?:string;empty?:string}){
 const path=project?`/projects/${project}/assignments/?eligible=true&purpose=tasks${candidate?`&candidate=${candidate}`:''}`:null
 const rows=useResource<Row[]>(path,true)
 return <div key={path}><label>{title}<select aria-label={title} name={name} defaultValue=""><option value="">{empty}</option>{options(rows.data||[]).map(([id,label])=><option key={id} value={id}>{label}</option>)}</select></label>{path&&<State loading={rows.loading} error={rows.error}/>}<p>{project?'Delegation requires project management authority and current candidate access.':'Without a project, tasks stay assigned to you.'}</p></div>
}
