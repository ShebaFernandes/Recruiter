import {num,str,type Page,type Row} from './client'
import {dateValue} from './resources'
export type TaskPage=Page<Row>&{workflow?:{ready:boolean;migration:string}}
export const taskStates=['open','in_progress','completed'] as const
export function taskStatusLabel(state:unknown){return state==='open'?'Pending':state==='in_progress'?'In Progress':state==='completed'?'Completed':String(state||'Unknown')}
export function taskDate(value:unknown){const d=new Date(String(value||''));return Number.isNaN(d.getTime())?'No date':d.toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'})}
export function todayTaskBounds(){const now=new Date(),start=new Date(now.getFullYear(),now.getMonth(),now.getDate()),end=new Date(now.getFullYear(),now.getMonth(),now.getDate()+1);return {due_from:start.toISOString(),due_before:end.toISOString()}}
export function taskWritable(row:Row,self:number|undefined,manager:boolean,project?:Row){
 const personal=Boolean(self&&(row.owner_id===self||row.assignee_id===self))
 return (!row.project_id||Boolean(project&&['active','on_hold'].includes(String(project.status))))&&(personal||row.visibility==='team'&&manager)
}
export function taskActionForTarget(row:Row,target:string){if(row.status===target)return '';return target==='completed'?'complete':target==='in_progress'?(row.status==='completed'?'resume':'start'):target==='open'?(row.status==='completed'?'reopen':'pending'):''}
export function taskMoveAllowed(row:Row,action:string,ready=true){if(['start','pending','resume'].includes(action)&&!ready)return false;return action==='complete'?['open','in_progress'].includes(String(row.status)):action==='start'?row.status==='open':action==='pending'?row.status==='in_progress':['reopen','resume'].includes(action)?row.status==='completed'&&!row.next_task:action==='acknowledge-reminder'?['open','in_progress'].includes(String(row.status))&&row.reminder_due===true:false}
export function taskFields(d:FormData){return {title:str(d,'title'),description:str(d,'description'),kind:str(d,'kind'),priority:str(d,'priority'),due_at:dateValue(d,'due_at'),remind_at:dateValue(d,'remind_at'),repeat_every_days:num(d,'repeat_every_days'),repeat_remaining:num(d,'repeat_remaining')||0}}
