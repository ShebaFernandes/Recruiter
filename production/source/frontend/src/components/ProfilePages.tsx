import {useState,type ReactNode} from 'react'
import {useResource} from '../recruiter/resources'
import {State} from '../recruiter/ui'
import {localPath,type Page,type Row} from '../recruiter/client'
export function ProfilePages({pages,label}:{pages:{title:string;content:ReactNode}[];label:string}){
 const [index,setIndex]=useState(0)
 const current=Math.min(index,pages.length-1)
 return <section className="profile-pages" aria-label={label}><nav aria-label={`${label} pages`}>{pages.length>6?<label>Page<select aria-label={`${label} page`} value={current} onChange={event=>{if(window.dispatchEvent(new Event('enter-recruiter-before-navigate',{cancelable:true})))setIndex(Number(event.target.value))}}>{pages.map((page,i)=><option key={i} value={i}>{page.title}</option>)}</select></label>:pages.map((page,i)=><button type="button" key={page.title} aria-current={i===current?'page':undefined} onClick={()=>{if(window.dispatchEvent(new Event('enter-recruiter-before-navigate',{cancelable:true})))setIndex(i)}}>{page.title}</button>)}</nav><div className="profile-page-content" key={current}>{pages[current]?.content}</div></section>
}
export function ProfileText({text,limit=280}:{text:string;limit?:number}){
 const [index,setIndex]=useState(0)
 const chunks=Array.from({length:Math.max(1,Math.ceil(text.length/limit))},(_,i)=>text.slice(i*limit,(i+1)*limit))
 const current=Math.min(index,chunks.length-1)
 return <div className="profile-paged-text"><p>{chunks[current]}</p>{chunks.length>1&&<div className="profile-page-controls"><button type="button" disabled={!current} onClick={()=>setIndex(current-1)}>Previous text</button><span>{current+1} / {chunks.length}</span><button type="button" disabled={current===chunks.length-1} onClick={()=>setIndex(current+1)}>Next text</button></div>}</div>
}
export function ProfileNotes({candidateId}:{candidateId:number}){
 const [path,setPath]=useState(`/candidates/${candidateId}/notes/`),[index,setIndex]=useState(0)
 const resource=useResource<Page<Row>>(path),rows=resource.data?.results||[],current=rows[Math.min(index,Math.max(0,rows.length-1))]
 return <section aria-label="Permitted recruiter notes"><State {...resource} empty={Boolean(resource.data&&!rows.length)}/>{current&&<><h4>{String(current.category||'general').replaceAll('_',' ')} · {String(current.visibility||'')}</h4><ProfileText key={current.id} text={String(current.text||'')}/><p>Updated: {String(current.updated_at||'Not recorded')}</p></>}<div className="profile-page-controls"><button type="button" disabled={!index&&!resource.data?.previous} onClick={()=>{if(index)setIndex(index-1);else if(resource.data?.previous){setPath(localPath(resource.data.previous));setIndex(0)}}}>Previous note</button><span>{rows.length?index+1:0} / {rows.length}</span><button type="button" disabled={index>=rows.length-1&&!resource.data?.next} onClick={()=>{if(index<rows.length-1)setIndex(index+1);else if(resource.data?.next){setPath(localPath(resource.data.next));setIndex(0)}}}>Next note</button></div></section>
}
