import {useEffect, useRef, useState} from 'react'
import {ApiError, intelligenceRequest} from '../api'
import {get, send, type Row} from './client'

export function ResumePreview({path,name}:{path:string;name:string}) {
 const [open,setOpen]=useState(false),[url,setUrl]=useState(''),[error,setError]=useState('')
 useEffect(()=>{if(!open)return;const controller=new AbortController();let object=''
 intelligenceRequest<Blob>(path,{signal:controller.signal,cache:'no-store'},true).then(blob=>{if(controller.signal.aborted)return;if(blob.type!=='application/pdf')throw new Error('Inline preview is available for PDF resumes. Use Download for this file.');object=URL.createObjectURL(blob);setUrl(object)}).catch(e=>{if(!controller.signal.aborted)setError(e instanceof Error?e.message:'Preview unavailable.')})
 const close=()=>setOpen(false);window.addEventListener('enter-recruiter-access-changed',close)
 return()=>{controller.abort();if(object)URL.revokeObjectURL(object);window.removeEventListener('enter-recruiter-access-changed',close)}
 },[open,path])
 return <><button type="button" onClick={()=>{setUrl('');setError('');setOpen(v=>!v)}}>{open?'Close preview':'Preview resume'}</button>{open&&<section aria-label={`Preview ${name}`}><p>{name}</p>{error?<p role="alert">{error}</p>:url?<iframe title={`Resume: ${name}`} src={url} style={{width:'100%',height:'65vh',border:'1px solid #cbd5e1'}}/>:<p role="status">Loading private resume…</p>}</section>}</>
}

export function PrivateNoteEditor({note,path,onSaved}:{note:Row;path:string;onSaved:()=>void}) {
 const [text,setText]=useState(String(note.text)),[status,setStatus]=useState('Saved'),[paused,setPaused]=useState(false),[saving,setSaving]=useState(false)
 const [category,setCategory]=useState(String(note.category));const savedCategory=useRef(String(note.category)),latestCategory=useRef(String(note.category))
 const saved=useRef(String(note.text)),revision=useRef(Number(note.revision)),busy=useRef(false),latest=useRef(text)
 useEffect(()=>{const protect=(e:BeforeUnloadEvent)=>{if((latest.current!==saved.current||latestCategory.current!==savedCategory.current)){e.preventDefault();e.returnValue=''}};const guard=(e:Event)=>{if((latest.current!==saved.current||latestCategory.current!==savedCategory.current)){e.preventDefault();setStatus('Unsaved changes. Keep this editor open until Saved appears.')}};window.addEventListener('enter-recruiter-before-navigate',guard);window.addEventListener('beforeunload',protect);return()=>{window.removeEventListener('beforeunload',protect);window.removeEventListener('enter-recruiter-before-navigate',guard)}},[])
 useEffect(()=>{if(paused||(text===saved.current&&category===savedCategory.current)||!text.trim())return
 const timer=setTimeout(async()=>{if(busy.current)return;busy.current=true;setSaving(true);setStatus('Saving…')
 try{const result=await send<Row>(`${path}${note.id}/`,{text,category,expected_revision:revision.current,reason:'Autosave private recruiter note'},'PATCH');saved.current=text;savedCategory.current=category;revision.current=Number(result.revision);setStatus('Saved');onSaved()}
 catch(e){if(e instanceof ApiError&&[403,404].includes(e.status)){saved.current='';latest.current='';setText('');window.dispatchEvent(new Event('enter-recruiter-access-changed'))}setPaused(true);setStatus(`${e instanceof Error?e.message:'Save failed.'} Autosave paused. Reload the note before retrying; your draft remains here.`)}finally{busy.current=false;setSaving(false);if(latest.current!==text)setStatus('Unsaved changes')}
 },1000);return()=>clearTimeout(timer)
 },[text,category,paused,note.id,path,onSaved])
 return <section aria-label="Private note autosave"><label>Private note<textarea aria-label="Private note" value={text} maxLength={6000} disabled={saving} onChange={e=>{latest.current=e.target.value;setText(e.target.value);setStatus('Unsaved changes')}}/></label><label>Private note category<select aria-label="Private note category" disabled={saving} value={category} onChange={e=>{latestCategory.current=e.target.value;setCategory(e.target.value);setStatus('Unsaved changes')}}>{['screening','technical','concern','client_feedback','follow_up','general'].map(value=><option key={value} value={value}>{value.replaceAll('_',' ')}</option>)}</select></label><p role="status">{status}</p>{(paused||status!=='Saved')&&<button type="button" disabled={saving} onClick={async()=>{if(!window.confirm('Discard this unsaved draft and load the latest permitted note?'))return;try{const current=await get<Row>(`${path}${note.id}/`);saved.current=String(current.text);latest.current=saved.current;revision.current=Number(current.revision);savedCategory.current=String(current.category);latestCategory.current=savedCategory.current;setCategory(savedCategory.current);setText(saved.current);setPaused(false);setStatus('Saved')}catch(e){setStatus(e instanceof Error?e.message:'Could not reload.')}}}>Discard draft and reload latest</button>}<p>Private changes save after a short pause. Shared notes use explicit review and Save. Keep this page open until Saved appears.</p></section>
}
