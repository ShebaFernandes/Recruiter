import {useEffect,useRef,useState} from 'react'
import {all,get,type Row} from './client'
export function useResource<T>(path: string | null, many = false, retainDuringReload = false) {
  const [revision, setRevision] = useState(0)
  const [state, setState] = useState<{ path: string | null; data: T | null; error: string; loading: boolean }>({ path, data: null, error: '', loading: true })
  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    let live = true
    const work = many ? all(path, controller.signal) : get(path, controller.signal)
    work.then(data => { if (live) setState({ path, data: data as T, error: '', loading: false }) }).catch((e: Error) => { if (live && e.name !== 'AbortError') setState({ path, data: null, error: e.message, loading: false }) })
    return () => { live = false; controller.abort() }
  }, [path, revision, many])
  function reload() { setState(previous => ({ path, data: retainDuringReload && previous.path === path ? previous.data : null, error: '', loading: true })); setRevision(v => v + 1) }
  useEffect(() => { const clear = () => { setState({ path, data: null, error: '', loading: true }); setRevision(v => v + 1) }; window.addEventListener('enter-recruiter-access-changed', clear); return () => window.removeEventListener('enter-recruiter-access-changed', clear) }, [path])
  const current = state.path === path ? state : { path, data: null, error: '', loading: true }
  return { ...current, reload }
}
export const options = (rows: Row[], key = 'name'): [string, string][] => rows.map(row => [String(row.id), String(row[key] || row.title || row.id)])
export const localDate = (value: unknown) => { if (!value) return ''; const d = new Date(String(value)); return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16) }
export const dateValue = (data: FormData, key: string) => data.get(key) ? new Date(String(data.get(key))).toISOString() : null

export function useRefreshOnFocus(reload:()=>void){
 const latest=useRef(reload)
 useEffect(()=>{latest.current=reload},[reload])
 useEffect(()=>{const refresh=()=>{if(document.visibilityState==='visible')latest.current()};window.addEventListener('focus',refresh);return()=>window.removeEventListener('focus',refresh)},[])
}
