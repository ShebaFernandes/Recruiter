import type {Framework} from '../components/FrameworkSearch'
import {label,type Row} from './client'
import {useResource} from './resources'
import {State} from './ui'

const present=(v:unknown)=>v!==null&&v!==undefined&&v!==''&&(!Array.isArray(v)||v.length>0)
function range(min:unknown,max:unknown,unit:string){if(present(min)&&present(max))return `${min} – ${max} ${unit}`;if(present(min))return unit==='years'?`${Number(min)}+ years`:`From ${min} ${unit}`;return present(max)?`Up to ${max} ${unit}`:'Not recorded'}
export function RoleSummary({row,manager,hideMissing=false}:{row:Row;manager:string;hideMissing?:boolean}){
 const facts=[['Experience',range(row.experience_min,row.experience_max,'years')],['Seniority',label(row.seniority)],['Compensation',range(row.compensation_min_lpa,row.compensation_max_lpa,'LPA')],['Location',label(row.location)],['Work model',label(row.work_model)],['Openings',label(row.openings)],['Department',label(row.department)],['Hiring manager',manager],['ESOPs',label(row.esops)]]
 return <dl className="position-facts position-role-summary">{facts.filter(([,v])=>!hideMissing||!['Not recorded','Not specified'].includes(v)).map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
}
export function DraftChecklist({row,go}:{row:Row;go:(tab:'Overview'|'Requirements'|'Interviews')=>void}){
 if(row.status!=='draft')return null
 const items=[['Role details',present(row.seniority)&&present(row.experience_min)&&present(row.experience_max)&&present(row.location)&&present(row.work_model),'Overview'],['Compensation / ESOP information',present(row.compensation_min_lpa)&&present(row.compensation_max_lpa)&&present(row.esops),'Overview'],['Must-have skills and screening questions',present(row.must_have_skills)&&present(row.screening_questions),'Requirements'],['Technical evidence criteria',Object.keys((row.technical_evidence_requirements||{}) as object).length>0,'Requirements'],['Interview plan and hiring manager',present(row.interview_process)&&present(row.hiring_manager),'Interviews']] as const
 const missing=items.filter(([,ready])=>!ready)
 if(!missing.length)return null
 return <section className="position-checklist" aria-label="Draft checklist"><strong>Complete this draft</strong><p>Still to record before the hiring brief is complete:</p><ul>{missing.map(([name,,tab])=><li key={name}><button onClick={()=>go(tab)}>{name}</button></li>)}</ul><button onClick={()=>go(missing[0][2])}>Continue with {missing[0][0].toLowerCase()}</button></section>
}
export function RequirementGroups({row}:{row:Row}){
 const groups=[['Skills & technology',['must_have_skills','preferred_skills','technology_stack']],['Background & fit',['domain_requirements','target_companies','target_backgrounds','exclusions','hiring_preferences']],['Screening questions',['screening_questions']]] as const
 const names:Record<string,string>={must_have_skills:'Must-have',preferred_skills:'Preferred',technology_stack:'Technology stack',domain_requirements:'Domain experience',target_companies:'Target companies',target_backgrounds:'Target backgrounds',exclusions:'Exclude',hiring_preferences:'Hiring preferences',screening_questions:'Questions'}
 return <>{groups.map(([heading,keys])=>{const saved=keys.filter(k=>present(row[k]));return saved.length?<section className="position-requirement-group" key={heading}><h4>{heading}</h4>{saved.map(k=><div key={k}><span className="position-field-label">{names[k]}</span>{['must_have_skills','preferred_skills','technology_stack'].includes(k)?<div className="position-skill-chips">{(row[k] as string[]).map((v,i)=><span key={i}>{v}</span>)}</div>:Array.isArray(row[k])?<ul>{(row[k] as string[]).map((v,i)=><li key={i}>{v}</li>)}</ul>:<p>{label(row[k])}</p>}</div>)}</section>:null})}</>
}
export function EvidenceSummary({value}:{value:unknown}){
 const evidence=(value||{}) as {domains?:string[];filter_ids?:string[];preferred_filter_ids?:string[];leadership?:boolean;framework_version?:string}
 const resource=useResource<Framework>(Object.keys(evidence).length?'/intelligence/framework/v1/':null)
 if(!Object.keys(evidence).length)return <p>Technical evidence criteria have not been specified.</p>
 const f=resource.data,filters=f?[f.universal,...f.domains,f.leadership].flatMap(g=>g.filters):[]
 const name=(id:string)=>filters.find(v=>v.id===id)?.label||'Saved criterion (label unavailable)'
 return <section className="position-requirement-group"><h4>Technical evidence</h4><State loading={resource.loading} error={resource.error}/>{resource.error&&<button onClick={resource.reload}>Retry evidence labels</button>}{f&&<><p>{evidence.domains?.map(id=>f.domains.find(g=>g.id===id)?.label||'Saved domain (label unavailable)').join(' · ')}{evidence.leadership?' · Leadership':''}</p>{[['Required',evidence.filter_ids],['Preferred',evidence.preferred_filter_ids]].map(([heading,ids])=>(ids as string[]|undefined)?.length?<div key={heading as string}><span className="position-field-label">{heading as string}</span><ul>{(ids as string[]).map(id=><li key={id}>{name(id)}</li>)}</ul></div>:null)}{!evidence.filter_ids?.length&&!evidence.preferred_filter_ids?.length&&<p>No individual evidence criteria selected.</p>}<small>Engineering Framework {evidence.framework_version}</small></>}</section>
}
