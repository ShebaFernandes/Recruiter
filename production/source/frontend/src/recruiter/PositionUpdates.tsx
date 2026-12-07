import {useState} from 'react'
import {send,str,label,type Row} from './client'
import {ActionForm,Field,ResourceList} from './ui'
export function PositionUpdates({id}:{id:number}) {
 const [revision,setRevision]=useState(0)
 return <section aria-label="Hiring updates"><h3>Hiring updates</h3><ActionForm title="Post hiring update" submit="Post update" reset save={d=>send(`/positions/${id}/updates/`,{text:str(d,'text')})} done={()=>setRevision(v=>v+1)}><Field name="text" title="Hiring update" required multiline/></ActionForm><ResourceList key={`${id}-${revision}`} path={`/positions/${id}/updates/`} title="Latest hiring updates" render={(r:Row)=><><p>{label(r.text)}</p><small>{label(r.author_name)} · {new Date(String(r.created_at)).toLocaleString()}</small></>}/></section>
}
