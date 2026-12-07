// Session-memory identifiers only. Never cache candidate facts or infer access from a prior view.
const recent=new Map<number,number[]>()
const listeners=new Set<()=>void>()
const empty:number[]=[]
export function recentCandidateIds(user:number|undefined){return user?recent.get(user)||empty:empty}
export function rememberCandidate(user:number,id:number){
 const previous=recent.get(user)||empty
 if(previous[0]===id)return
 recent.set(user,[id,...previous.filter(v=>v!==id)].slice(0,8))
 listeners.forEach(fn=>fn())
}
export function subscribeRecentCandidates(fn:()=>void){listeners.add(fn);return()=>{listeners.delete(fn)}}
