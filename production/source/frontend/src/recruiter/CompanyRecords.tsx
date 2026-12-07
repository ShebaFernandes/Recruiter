import {useState,type ReactNode} from 'react'
import {useResource,useRefreshOnFocus} from './resources'
import {localPath,type Row,type Page} from './client'
import {State} from './ui'
/** Existing paginated endpoints, refreshed on entry, save and return to the window. */
export function CompanyRecords({path,title,empty,render}:{path:string;title:string;empty:string;render:(row:Row)=>ReactNode}){
 const [page,setPage]=useState(path),resource=useResource<Page<Row>>(page)
 useRefreshOnFocus(resource.reload)
 return <section className="company-records" aria-label={title}><State {...resource}/>{resource.error&&<button type="button" onClick={resource.reload}>Retry {title.toLowerCase()}</button>}{resource.data&&<>{resource.data.results.length?<ul>{resource.data.results.map(row=><li key={row.id??String(row.interview)}>{render(row)}</li>)}</ul>:<p className="company-empty-copy">{empty}</p>}{(resource.data.previous||resource.data.next)&&<div className="company-pagination"><button disabled={!resource.data.previous} onClick={()=>resource.data?.previous&&setPage(localPath(resource.data.previous))}>Previous</button><button disabled={!resource.data.next} onClick={()=>resource.data?.next&&setPage(localPath(resource.data.next))}>Next</button></div>}</>}</section>
}
