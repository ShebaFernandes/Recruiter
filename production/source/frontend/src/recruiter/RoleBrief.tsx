import {type Row} from './client'
import {useResource} from './resources'
import {State} from './ui'
import {ExternalLink,FileText} from 'lucide-react'
import {roleWorkModel} from './roleFormat'
import {initials,type Role,type RoleTeamMember} from './roleTypes'
export function RecruiterAvatars({team}:{team:RoleTeamMember[]}) {
 return <div className="role-team-avatars" aria-label="Assigned recruiters">{team.slice(0,4).map(member=><span key={member.id} title={`${member.name} · ${member.role}`}>{initials(member.name)}</span>)}{team.length>4&&<span>+{team.length-4}</span>}</div>
}
export function BriefField({name,value}:{name:string;value:unknown}) {
 const text=Array.isArray(value)?value.join(' · '):value==null?'':String(value)
 return <div className="role-brief-field"><dt>{name}</dt><dd>{text||'Not specified'}</dd></div>
}
export function SafeLink({value,label}:{value:string;label:string}) {
 let href='';try {const url=new URL(value);if(['http:','https:'].includes(url.protocol)&&!url.username&&!url.password)href=url.href}catch{return null}
 return href?<a href={href} target="_blank" rel="noopener noreferrer">{label}<ExternalLink size={12}/></a>:null
}
export function RoleBrief({row}:{row:Role}) {
 const c=row.workspace.company,d=row.hiring_details||{}
 const about=d.company_overview||c.description
 const skills=[...new Set(row.technology_stack)]
 const compensation=(value:unknown)=>value==null||value===''?'Unconfirmed':`₹${Number(value).toLocaleString('en-IN')} LPA`
 return <article className="role-hiring-note" aria-label="Approved hiring overview">
 <section><h3>About the company</h3><p className="role-prose">{about||'Company overview is unconfirmed.'}</p><div className="role-inline-links"><SafeLink value={d.company_website||c.website} label="Website"/><SafeLink value={d.company_linkedin||c.linkedin} label="LinkedIn"/></div></section>
 <section aria-labelledby="role-position-overview"><h3 id="role-position-overview">About the position</h3>
 <dl className="role-overview-facts"><BriefField name="Position" value={row.title}/><BriefField name="Openings" value={row.openings}/><BriefField name="Location" value={row.location||'Unconfirmed'}/><BriefField name="Work mode" value={roleWorkModel(row.work_model||c.work_model||'')||'Unconfirmed'}/></dl>
 <h4>Compensation</h4><dl className="role-overview-facts"><BriefField name="Minimum · ₹ LPA" value={compensation(row.compensation_min_lpa)}/><BriefField name="Maximum · ₹ LPA" value={compensation(row.compensation_max_lpa)}/></dl>
 <h4>Must-have tech stack</h4>{skills.length?<div className="role-skill-tags">{skills.map(skill=><span key={skill}>{skill}</span>)}</div>:<p>Unconfirmed</p>}
 <h4>Deal breakers</h4>{row.exclusions?.length?<ul>{(row.exclusions||[]).map(value=><li key={value}>{value}</li>)}</ul>:<p>No deal breakers provided.</p>}</section>
 <section><h3>Interview process</h3>{row.interview_process.length?<ol>{row.interview_process.map((name,index)=><li key={`${index}-${name}`}>{name}</li>)}</ol>:<p>Interview rounds are unconfirmed.</p>}</section>
 <RoleJDAttachment row={row}/>
 <section aria-label="Additional details"><h3>Additional details</h3><p className="role-prose">{typeof row.hiring_preferences==='string'&&row.hiring_preferences.trim()?row.hiring_preferences:'No additional details provided.'}</p></section>
 </article>
}

function RoleJDAttachment({row}:{row:Role}) {
 const resource=useResource<Row[]>(`/positions/${row.id}/documents/`,true)
 return <section className="role-jd-files" aria-label="Attached job description"><h3>Attached JD</h3><State {...resource}/>{resource.error&&<button onClick={resource.reload}>Retry JD attachment</button>}{resource.data?.length===0&&<p>No approved JD attached.</p>}{resource.data?.slice(0,1).map(doc=><div key={doc.id}>{row.workspace.can_download_jd?<a className="role-jd-filename" href={`/recruiter/jd?position=${row.id}&document=${doc.id}`} target="_blank" rel="noopener noreferrer" aria-label={`View ${String(doc.original_filename)} in a new tab`}><FileText size={18} aria-hidden="true"/>{String(doc.original_filename)}<ExternalLink size={13} aria-hidden="true"/></a>:<><span>{String(doc.original_filename)}</span><small>JD viewing and downloading require file-access permission.</small></>}</div>)}</section>
}

export function RoleScreeningReference({row}:{row:Role}) {
 return <div className="role-screening-guide">{row.screening_questions.length?<ol>{row.screening_questions.map((question,index)=><li key={`${index}-${question}`}>{question}</li>)}</ol>:<p>No role-specific questions have been approved yet. Your manager can add them in the mandate’s Admin Hiring Overview.</p>}</div>
}
