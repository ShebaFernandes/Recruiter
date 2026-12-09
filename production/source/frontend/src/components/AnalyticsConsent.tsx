import { useEffect, useState } from 'react'
import { consented, pageView, publicPage, setConsent } from '../analytics'
export default function AnalyticsConsent() {
 const [path,setPath]=useState(location.pathname)
 const [open,setOpen]=useState(()=>{try{return localStorage.getItem('enter.analytics.v1')===null}catch{return false}})
 useEffect(()=>{pageView();const changed=()=>{setPath(location.pathname);pageView()};window.addEventListener('popstate',changed);const push=history.pushState;const replace=history.replaceState;history.pushState=function(...args){push.apply(this,args);changed()};history.replaceState=function(...args){replace.apply(this,args);changed()};return()=>{history.pushState=push;history.replaceState=replace;window.removeEventListener('popstate',changed)}},[])
 if (!publicPage(path) && !path.startsWith('/candidate')) return null
 return <aside aria-label="Analytics preferences" style={{position:'fixed',bottom:12,left:12,zIndex:10000,maxWidth:360,padding:12,background:'#fff',color:'#173c30',borderRadius:10,boxShadow:'0 2px 16px #0002',fontSize:12}}>{open?<><p>Allow optional analytics to help improve ENTER? We collect page activity and conversion events only after you agree. Your candidate details are never sent.</p><button onClick={()=>{setConsent(true);setOpen(false)}}>Allow analytics</button> <button onClick={()=>{setConsent(false);setOpen(false)}}>Decline</button></>:<button onClick={()=>setOpen(true)}>Analytics preferences{consented()?' · On':' · Off'}</button>}</aside>
}
