import {useEffect,useRef} from 'react'
export function useMessageRefresh(enabled:boolean,reload:()=>void){const latest=useRef(reload);useEffect(()=>{latest.current=reload},[reload]);useEffect(()=>{if(!enabled)return;const id=window.setInterval(()=>latest.current(),5000);return()=>clearInterval(id)},[enabled])}
