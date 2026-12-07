import {useEffect,useId,useRef,useState} from 'react'
import {ChevronDown,Check} from 'lucide-react'

type Choice={value:string;label:string}
/** Compact anchored menu, retaining a native select for form values and constraints. */
export default function ApplicationSelect({name,label,value,options,required=true,controlId}:{controlId?:string;name:string;label:string;value:string;options:Choice[];required?:boolean}){
 const id=useId(),root=useRef<HTMLSpanElement>(null),trigger=useRef<HTMLButtonElement>(null),native=useRef<HTMLSelectElement>(null)
 const menu=useRef<HTMLUListElement>(null)
 const [selected,setSelected]=useState(value),[open,setOpen]=useState(false),[active,setActive]=useState(Math.max(0,options.findIndex(item=>item.value===value)))
 useEffect(()=>{
  if(!open)return
  const close=(event:PointerEvent)=>{if(!root.current?.contains(event.target as Node))setOpen(false)}
  document.addEventListener('pointerdown',close)
  return()=>document.removeEventListener('pointerdown',close)
 },[open])
 useEffect(()=>{
  const list=menu.current,item=list?.children[active] as HTMLElement|undefined
  if(!open||!list||!item)return
  if(item.offsetTop<list.scrollTop)list.scrollTop=item.offsetTop
  else if(item.offsetTop+item.offsetHeight>list.scrollTop+list.clientHeight)list.scrollTop=item.offsetTop+item.offsetHeight-list.clientHeight
 },[open,active])

 function choose(index:number){
  const option=options[index];if(!option)return
  setSelected(option.value);setActive(index);setOpen(false)
  if(native.current){native.current.value=option.value;native.current.dispatchEvent(new Event('change',{bubbles:true}))}
  trigger.current?.focus()
 }
 return <span ref={root} className="application-select" onBlur={event=>{if(!event.currentTarget.contains(event.relatedTarget)&&!menu.current?.contains(event.relatedTarget))setOpen(false)}}>
  <select ref={native} name={name} required={required} value={selected} aria-hidden="true" tabIndex={-1} className="application-select-native" onChange={event=>setSelected(event.target.value)} onInvalid={()=>trigger.current?.focus({preventScroll:true})}>
   <option value="" disabled hidden></option>{options.map(option=><option key={option.value} value={option.value}>{option.label}</option>)}
  </select>
  <button id={controlId||id} ref={trigger} type="button" role="combobox" aria-label={label} aria-required={required} aria-haspopup="listbox" aria-expanded={open} aria-controls={`${id}-options`} aria-activedescendant={open?`${id}-${active}`:undefined} className="application-select-trigger" onClick={()=>setOpen(current=>!current)} onKeyDown={event=>{
   if(event.key==='Escape'){event.preventDefault();event.stopPropagation();setOpen(false)}
   else if(event.key==='ArrowDown'||event.key==='ArrowUp'){event.preventDefault();setActive(index=>open?(index+(event.key==='ArrowDown'?1:-1)+options.length)%options.length:Math.max(0,options.findIndex(option=>option.value===selected)));setOpen(true)}
   else if(event.key==='Home'||event.key==='End'){event.preventDefault();setActive(event.key==='Home'?0:options.length-1);setOpen(true)}
   else if(event.key==='Enter'||event.key===' '){event.preventDefault();if(open)choose(active);else setOpen(true)}
   else if(event.key.length===1){const index=options.findIndex(option=>option.label.toLowerCase().startsWith(event.key.toLowerCase()));if(index>=0){event.preventDefault();setActive(index);setOpen(true)}}
  }}><span>{options.find(option=>option.value===selected)?.label||'Choose'}</span><ChevronDown size={12} aria-hidden="true"/></button>
  {open&&<ul ref={menu} id={`${id}-options`} role="listbox" aria-label={`${label} options`} className="application-select-menu">{options.map((option,index)=><li id={`${id}-${index}`} role="option" aria-selected={selected===option.value} className={index===active?'is-active':''} key={option.value} onMouseDown={event=>event.preventDefault()} onMouseEnter={()=>setActive(index)} onClick={()=>choose(index)}><span>{option.label}</span>{selected===option.value&&<Check size={12} aria-hidden="true"/>}</li>)}</ul>}
 </span>
}
