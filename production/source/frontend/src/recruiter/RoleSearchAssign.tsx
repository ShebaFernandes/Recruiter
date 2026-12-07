import {useState} from 'react'
import {send} from './client'

/** Associate the existing profile with the existing mandate pipeline. */
export function RoleSearchAssign({roleId,candidateId,added,canAdd,onAdded}:{roleId:number;candidateId:number;added:boolean;canAdd:boolean;onAdded:()=>void}){
 const [busy,setBusy]=useState(false),[saved,setSaved]=useState(false),[error,setError]=useState('')
 return <div className="role-search-assign">{added||saved?<span role="status">Added to this role</span>:<button type="button" className="primary small" disabled={busy||!canAdd} onClick={async()=>{setBusy(true);setError('');try{await send(`/positions/${roleId}/pipeline/`,{candidate:candidateId});setSaved(true);onAdded();window.dispatchEvent(new Event('enter-recruiter-saved'))}catch(cause){setError(cause instanceof Error?cause.message:'Could not add candidate.')}finally{setBusy(false)}}}>{busy?'Adding…':'Add to Role'}</button>}{error&&<p role="alert">{error}</p>}</div>
}
