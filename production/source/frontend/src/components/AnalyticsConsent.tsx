import { useEffect } from 'react'
import { pageView } from '../analytics'
export default function AnalyticsConsent() {
 useEffect(()=>{pageView();const changed=()=>{pageView()};window.addEventListener('popstate',changed);const push=history.pushState;const replace=history.replaceState;history.pushState=function(...args){push.apply(this,args);changed()};history.replaceState=function(...args){replace.apply(this,args);changed()};return()=>{history.pushState=push;history.replaceState=replace;window.removeEventListener('popstate',changed)}},[])
 return null
}
