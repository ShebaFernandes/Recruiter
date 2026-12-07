import {useEffect,useRef} from 'react'
export function KeyboardShortcuts(){
 const dialog=useRef<HTMLDialogElement>(null)
 useEffect(()=>{const key=(event:KeyboardEvent)=>{
 const target=event.target as HTMLElement
 if((event.ctrlKey||event.metaKey)&&event.key==='Enter'){
  const form=target.closest('form');if(form&&!form.querySelector('fieldset:disabled')){event.preventDefault();form.requestSubmit()}return
 }
 if(event.ctrlKey||event.metaKey||event.altKey||target.closest('input,textarea,select,[contenteditable="true"],[role="dialog"],dialog'))return
 if(event.key==='?'){event.preventDefault();dialog.current?.showModal()}
 if(event.key==='/'){event.preventDefault();document.querySelector<HTMLButtonElement>('[aria-label="Recruiter workspace"] button[aria-label="Search"]')?.click();setTimeout(()=>document.querySelector<HTMLInputElement>('[aria-label="Candidate search"],input[type="search"]')?.focus(),0)}
 };window.addEventListener('keydown',key);return()=>window.removeEventListener('keydown',key)},[])
 return <><dialog ref={dialog} aria-labelledby="recruiter-shortcuts-title"><h2 id="recruiter-shortcuts-title">Keyboard shortcuts</h2><dl><dt>/</dt><dd>Open candidate search</dd><dt>Ctrl / Cmd + Enter</dt><dd>Save the focused form, with its normal validation</dd><dt>?</dt><dd>Show this guide</dd><dt>Escape</dt><dd>Close this guide</dd></dl><p>Use Tab and Enter for navigation. Pipeline checkboxes and stage buttons provide a keyboard alternative to dragging.</p><button type="button" onClick={()=>dialog.current?.close()}>Close keyboard shortcuts</button></dialog></>
}
