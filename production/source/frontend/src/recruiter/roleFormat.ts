import type {Role} from './roleTypes'
export const roleWorkModel=(value:string)=>({remote:'Remote',hybrid:'Hybrid',office:'Work from Office',onsite:'Work from Office'}[value]||value.replaceAll('_',' ').replace(/^./,c=>c.toUpperCase()))
export const roleExperience=(row:Role)=>row.experience_min!=null?(row.experience_max!=null?`${Number(row.experience_min)}–${Number(row.experience_max)} years`:`${Number(row.experience_min)}+ years`):row.experience_max!=null?`Up to ${Number(row.experience_max)} years`:'Unconfirmed'
export const roleBudget=(row:Role)=>row.compensation_max_lpa!=null?`${row.compensation_min_lpa!=null?`₹${Number(row.compensation_min_lpa)}–`:'Up to ₹'}${Number(row.compensation_max_lpa)} LPA`:row.compensation_min_lpa!=null?`From ₹${Number(row.compensation_min_lpa)} LPA`:'Unconfirmed'

export function roleSearchPrompt(row:Role){
 const details=[`Find candidates for ${row.title}`]
 const experience=roleExperience(row)
 if(experience!=='Unconfirmed')details.push(`${experience} of experience`)
 if(row.location)details.push(`in ${row.location}`)
 if(row.work_model)details.push(roleWorkModel(row.work_model))
 return details.join(' · ')
}
