import {useCallback, useEffect, useLayoutEffect, useRef, useState} from 'react'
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
 const [position,setPosition]=useState({left:0,top:0,width:240,maxHeight:178})
 const placeMenu=useCallback(()=>{
  const rect=trigger.current?.getBoundingClientRect();if(!rect)return
  const card=root.current?.closest('.application-details-card')?.getBoundingClientRect()
  const topBound=Math.max(8,(card?.top??0)+12)
  const bottomBound=Math.min(window.innerHeight-8,(card?.bottom??window.innerHeight)-12)
  const leftBound=Math.max(12,(card?.left??0)+12)
  const rightBound=Math.min(window.innerWidth-12,(card?.right??window.innerWidth)-12)
  const width=Math.min(rect.width,rightBound-leftBound)
  const height=(menu.current?menu.current.scrollHeight+2:0)||(hasOther?178:144)
  const below=bottomBound-rect.bottom-4,above=rect.top-topBound-4
  const opensAbove=below<height&&above>below
  const maxHeight=Math.max(40,opensAbove?above:below)
  const visibleHeight=Math.min(height,maxHeight)
  setPosition({left:Math.max(leftBound,Math.min(rect.left,rightBound-width)),top:opensAbove?rect.top-visibleHeight-4:rect.bottom+4,width,maxHeight})
 },[hasOther])
 useLayoutEffect(()=>{if(open)placeMenu()},[open,hasOther,placeMenu])
 function openMenu(){placeMenu();setOpen(true)}
 const custom=hasOther?other.split(',').map(normalize).filter(Boolean):[]
 const values=unique([...selected,...custom])
 const valid=values.length>0&&(!hasOther||custom.length>0)&&custom.every(value=>value.length<=240)&&values.length<=100
 useEffect(()=>{
  if(!open)return
  const close=(event:PointerEvent)=>{if(!root.current?.contains(event.target as Node)&&!menu.current?.contains(event.target as Node))setOpen(false)}
  document.addEventListener('pointerdown',close)
  window.addEventListener('resize',placeMenu);window.addEventListener('scroll',placeMenu,true)
  return()=>{document.removeEventListener('pointerdown',close);window.removeEventListener('resize',placeMenu);window.removeEventListener('scroll',placeMenu,true)}
 },[open,placeMenu])
 function change(next:string[],enabled:boolean,text:string){
  const customValues=enabled?text.split(',').map(normalize).filter(Boolean):[]
  const all=unique([...next,...customValues])
  onChange(all,all.length>0&&(!enabled||customValues.length>0)&&customValues.every(value=>value.length<=240)&&all.length<=100)
 }
 return <div ref={root} className="application-select application-select-field application-locations" onKeyDown={event=>{if(event.key==='Escape'){setOpen(false);trigger.current?.focus()}}}>
  <label id="application-locations-label">Location *</label>
  <input className="application-select-native" aria-hidden="true" tabIndex={-1} required value={valid?'selected':''} onChange={()=>{}} onInvalid={()=>{openMenu();trigger.current?.focus()}}/>
  <button ref={trigger} type="button" className="application-select-trigger" aria-labelledby="application-locations-label" aria-expanded={open} aria-controls="application-location-choices" onClick={()=>{if(open)setOpen(false);else openMenu()}}><span>{values.length?values.join(', '):'Choose locations'}</span><ChevronDown size={12}/></button>
  {open&&createPortal(<div ref={menu} style={position} id="application-location-choices" className="application-location-choices" role="group" aria-label="Choose locations">
   <small>Select all that apply</small>
   {cities.map(city=><label key={city}><input type="checkbox" checked={selected.includes(city)} onChange={event=>{const next=event.target.checked?[...selected,city]:selected.filter(item=>item!==city);setSelected(next);change(next,hasOther,other)}}/>{city}</label>)}
   <label><input type="checkbox" checked={hasOther} onChange={event=>{setHasOther(event.target.checked);change(selected,event.target.checked,other)}}/>Other</label>
   {hasOther&&<input className="application-other-inline" aria-label="Other locations" type="text" maxLength={1000} value={other} placeholder="Type a city, e.g. Pune" autoComplete="off" onChange={event=>{setOther(event.target.value);change(selected,true,event.target.value)}}/>}
   <button type="button" className="application-locations-done" onClick={()=>{setOpen(false);trigger.current?.focus()}}>Done</button>
  </div>,document.body)}

 </div>
}
