import {useEffect,useId,useRef,type ReactNode} from 'react'
import {X} from 'lucide-react'
export function CompanyDialog({title,close,children,trackChanges=true,variant='modal'}:{title:string;close:()=>void;children:ReactNode;trackChanges?:boolean;variant?:'modal'|'drawer'}){
 const root=useRef<HTMLDivElement>(null),dirty=useRef(false),id=useId(),closeRef=useRef(close)
 useEffect(()=>{closeRef.current=close},[close])
 function dismiss(){if(root.current?.querySelector('fieldset:disabled'))return;if(!dirty.current||window.confirm('Discard the unsaved changes?')){dirty.current=false;closeRef.current()}}
 const dismissRef=useRef(dismiss)
 useEffect(()=>{dismissRef.current=dismiss})
 useEffect(()=>{
  const previous=document.activeElement as HTMLElement|null,overflow=document.body.style.overflow
  document.body.style.overflow='hidden';root.current?.focus()
  const key=(e:KeyboardEvent)=>{if(Array.from(document.querySelectorAll('[role=dialog][aria-modal=true]')).at(-1)!==root.current)return;if(e.key==='Escape'){e.preventDefault();e.stopPropagation();dismissRef.current()}if(e.key==='Tab'){const nodes=Array.from(root.current?.querySelectorAll<HTMLElement>('button:not(:disabled),input:not(:disabled),textarea:not(:disabled),select:not(:disabled),a[href]')||[]).filter(n=>n.getClientRects().length);const first=nodes[0],last=nodes.at(-1);if(e.shiftKey&&(document.activeElement===first||document.activeElement===root.current)){e.preventDefault();last?.focus()}else if(!e.shiftKey&&(document.activeElement===last||document.activeElement===root.current)){e.preventDefault();first?.focus()}}}
  const unload=(e:BeforeUnloadEvent)=>{if(dirty.current){e.preventDefault();e.returnValue=''}}
  const navigate=(e:Event)=>{if(root.current?.querySelector('fieldset:disabled')||(dirty.current&&!window.confirm('Discard the unsaved changes?')))e.preventDefault()}
  document.addEventListener('keydown',key);window.addEventListener('beforeunload',unload);window.addEventListener('enter-recruiter-before-navigate',navigate)
  return()=>{document.body.style.overflow=overflow;document.removeEventListener('keydown',key);window.removeEventListener('beforeunload',unload);window.removeEventListener('enter-recruiter-before-navigate',navigate);previous?.focus({preventScroll:true})}
 },[])
 return <div className={`company-dialog-backdrop ${variant==='drawer'?'company-drawer-backdrop':''}`}><div className="company-dialog" role="dialog" aria-modal="true" aria-labelledby={id} tabIndex={-1} ref={root} onChangeCapture={()=>{if(trackChanges)dirty.current=true}}><header><h2 id={id}>{title}</h2><button type="button" aria-label={`Close ${title.toLowerCase()}`} onClick={dismiss}><X size={18}/></button></header><div className="company-dialog-content">{children}</div></div></div>
}
