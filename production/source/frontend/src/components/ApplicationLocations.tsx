import {useEffect, useRef, useState} from 'react'
import {createPortal} from 'react-dom'
import {ChevronDown} from 'lucide-react'

const cities = ['Bengaluru', 'Delhi/NCR', 'Mumbai']
const normalize = (value:string) => value.trim().replace(/^(bangalore|bangaluru|bengaluru)$/i, 'Bengaluru').replace(/^(delhi|new delhi|gurgaon|gurugram|noida|ncr)$/i, 'Delhi/NCR')
const unique = (values:string[]) => values.filter((value,index) => values.findIndex(other=>other.toLowerCase()===value.toLowerCase())===index)

export default function ApplicationLocations({initial,onChange}:{initial:string[];onChange:(values:string[],valid:boolean)=>void}) {
 const initialValues=initial.map(normalize)
 const [selected,setSelected]=useState(initialValues.filter(value=>cities.includes(value)))
 const [other,setOther]=useState(initialValues.filter(value=>!cities.includes(value)).join(', '))
 const [hasOther,setHasOther]=useState(initialValues.some(value=>!cities.includes(value)))
 const [open,setOpen]=useState(false)
 const root=useRef<HTMLDivElement>(null),trigger=useRef<HTMLButtonElement>(null),menu=useRef<HTMLDivElement>(null)
 function openMenu(){setOpen(true)}
 const custom=hasOther?other.split(',').map(normalize).filter(Boolean):[]
 const values=unique([...selected,...custom])
 const valid=values.length>0&&(!hasOther||custom.length>0)&&custom.every(value=>value.length<=240)&&values.length<=100
 useEffect(()=>{
  if(!open)return
  const previousOverflow=document.body.style.overflow
  document.body.style.overflow='hidden'
  menu.current?.querySelector<HTMLInputElement>('input')?.focus()
  const keydown=(event:KeyboardEvent)=>{
   if(event.key==='Escape'){event.preventDefault();setOpen(false);trigger.current?.focus()}
   if(event.key==='Tab'){
    const controls=menu.current?.querySelectorAll<HTMLElement>('input,button')
    if(!controls?.length)return
    const first=controls[0],last=controls[controls.length-1]
    if(event.shiftKey&&document.activeElement===first){event.preventDefault();last.focus()}
    else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus()}
   }
  }
  document.addEventListener('keydown',keydown)
  return()=>{document.body.style.overflow=previousOverflow;document.removeEventListener('keydown',keydown)}
 },[open])
 function change(next:string[],enabled:boolean,text:string){
  const customValues=enabled?text.split(',').map(normalize).filter(Boolean):[]
  const all=unique([...next,...customValues])
  onChange(all,all.length>0&&(!enabled||customValues.length>0)&&customValues.every(value=>value.length<=240)&&all.length<=100)
 }
 return <div ref={root} className="application-select application-select-field application-locations" onKeyDown={event=>{if(event.key==='Escape'){setOpen(false);trigger.current?.focus()}}}>
  <label id="application-locations-label">Location *</label>
  <input className="application-select-native" aria-hidden="true" tabIndex={-1} required value={valid?'selected':''} onChange={()=>{}} onInvalid={()=>{openMenu();trigger.current?.focus()}}/>
  <button ref={trigger} type="button" className="application-select-trigger" aria-labelledby="application-locations-label" aria-expanded={open} aria-controls="application-location-choices" onClick={()=>{if(open)setOpen(false);else openMenu()}}><span>{values.length?values.join(', '):'Choose locations'}</span><ChevronDown size={12}/></button>
  {open&&createPortal(<div className="application-location-overlay" onClick={event=>{if(event.target===event.currentTarget){setOpen(false);trigger.current?.focus()}}}><div ref={menu} id="application-location-choices" className="application-location-choices" role="dialog" aria-modal="true" aria-label="Choose locations">
   <strong className="application-location-title">Choose locations</strong><small>Select all that apply</small>
   {cities.map(city=><label key={city}><input type="checkbox" checked={selected.includes(city)} onChange={event=>{const next=event.target.checked?[...selected,city]:selected.filter(item=>item!==city);setSelected(next);change(next,hasOther,other)}}/>{city}</label>)}
   <label><input type="checkbox" checked={hasOther} onChange={event=>{setHasOther(event.target.checked);change(selected,event.target.checked,other)}}/>Other</label>
   {hasOther&&<input className="application-other-inline" aria-label="Other locations" type="text" maxLength={1000} value={other} placeholder="Type a city, e.g. Pune" autoComplete="off" onChange={event=>{setOther(event.target.value);change(selected,true,event.target.value)}}/>}
   <button type="button" className="application-locations-done" onClick={()=>{setOpen(false);trigger.current?.focus()}}>Done</button>
  </div></div>,document.body)}

 </div>
}
