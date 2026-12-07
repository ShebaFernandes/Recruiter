import {useEffect,useState} from 'react'
import {Download,FileText} from 'lucide-react'
import {intelligenceRequest} from '../api'
import {download,type Row} from './client'
import {useResource} from './resources'
import './roleJDViewer.css'

export default function RoleJDViewer(){
 const params=new URLSearchParams(window.location.search)
 const position=Number(params.get('position')),documentId=Number(params.get('document'))
 const valid=Number.isSafeInteger(position)&&position>0&&Number.isSafeInteger(documentId)&&documentId>0
 const files=useResource<Row[]>(valid?`/positions/${position}/documents/`:null,true)
 const file=files.data?.find(item=>item.id===documentId)
 const [url,setUrl]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false)
 const path=`/positions/${position}/documents/${documentId}/file/`
 useEffect(()=>{
  if(!file||file.content_type!=='application/pdf')return
  const controller=new AbortController();let object=''
  intelligenceRequest<Blob>(`${path}?preview=true`,{signal:controller.signal,cache:'no-store'},true).then(blob=>{
   if(controller.signal.aborted)return
   if(blob.type!=='application/pdf')throw new Error('PDF preview is unavailable.')
   object=URL.createObjectURL(blob);setUrl(object)
  }).catch(e=>{if(!controller.signal.aborted)setError(e instanceof Error?e.message:'Could not open JD.')})
  return()=>{controller.abort();if(object)URL.revokeObjectURL(object)}
 },[file,path])
 useEffect(()=>{if(file)document.title=`${String(file.original_filename)} | ENTER`},[file])
 return <main className="role-jd-viewer"><header><div><FileText size={21}/><h1>{file?String(file.original_filename):'Job description'}</h1></div>{file&&<button disabled={busy} onClick={async()=>{setBusy(true);setError('');try{await download(path,String(file.original_filename))}catch(e){setError(e instanceof Error?e.message:'Could not download JD.')}finally{setBusy(false)}}}><Download size={16}/>{busy?'Downloading…':'Download JD'}</button>}</header>
 {(!valid||files.error||(!files.loading&&!file))?<p role="alert">{files.error||'This JD is unavailable or you no longer have access.'}</p>:error?<p role="alert">{error}</p>:!file?<p role="status">Loading job description…</p>:file.content_type==='application/pdf'?(url?<iframe title={`JD: ${String(file.original_filename)}`} src={url}/>:<p role="status">Opening PDF…</p>):<section><FileText size={32}/><h2>{String(file.original_filename)}</h2><p>This attachment is a Word document. Download it to view the original file.</p></section>}
 </main>
}
