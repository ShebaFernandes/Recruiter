import {useResource} from './resources'
import {label,type Row} from './client'
import {Facts} from './ui'
import {CompanyRecords} from './CompanyRecords'
function actionText(event:Row){
 const keys=Object.keys((event.changes||{}) as object),created=event.action==='created'
 if(keys.includes('contact'))return created?'Contact added':'Contact updated'
 const intelligence=keys.find(key=>key.startsWith('intelligence:'))
 if(intelligence){const category=label(intelligence.split(':')[1]);return `${category[0].toUpperCase()+category.slice(1)} intelligence ${created?'added':'updated'}`}
 if(keys.includes('commercials'))return 'Restricted company records updated'
 return created?'Company created':event.action==='updated'?'Company details updated':label(event.action)
}
function friendlyCompanyDate(value:unknown){
 const date=new Date(String(value||''));if(Number.isNaN(date.getTime()))return 'Date not recorded'
 const now=new Date(),yesterday=new Date(now);yesterday.setDate(now.getDate()-1)
 const time=new Intl.DateTimeFormat(undefined,{hour:'numeric',minute:'2-digit'}).format(date)
 if(date.toDateString()===now.toDateString())return `Today, ${time}`
 if(date.toDateString()===yesterday.toDateString())return `Yesterday, ${time}`
 return new Intl.DateTimeFormat(undefined,{dateStyle:'medium',timeStyle:'short'}).format(date)
}
export function CompanyActivity({id}:{id:number}){
 const viewer=useResource<{id:number;full_name:string}>('/auth/me/')
 return <CompanyRecords path={`/companies/${id}/activity/`} title="Company activity" empty="No company activity recorded yet." render={event=><article className="company-activity-entry"><div className="company-activity-line"><strong>{actionText(event)}</strong><time dateTime={String(event.created_at||'')}>{friendlyCompanyDate(event.created_at)}</time></div>{viewer.data?.id===event.actor&&viewer.data?.full_name&&<p className="company-activity-author">By {viewer.data.full_name}</p>}<details><summary>View change details</summary><Facts row={event} fields={['actor','created_at','changes']}/></details></article>}/>
}
