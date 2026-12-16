import type { Candidate } from '../types'
import { matchesOpportunityExperience, opportunityLocations } from './opportunityFilters'

type MatchRole = { title:string; skills:string[]; experience:string; location:string; mode:string }
const aliases:Record<string,string> = {
 'reactjs':'react', 'react.js':'react', 'nodejs':'node.js', 'node js':'node.js',
 'postgres':'postgresql', 'k8s':'kubernetes', 'golang':'go', 'amazon web services':'aws',
 'ml':'machine learning', 'ai':'artificial intelligence', 'bangalore':'bengaluru',
 'work from office':'on-site', 'wfo':'on-site', 'onsite':'on-site', 'work from home':'remote',
}
function normalize(value:string) {
 const clean=value.toLowerCase().trim().replace(/\s+/g,' ')
 return aliases[clean] || clean
}
function contains(text:string, term:string) {
 return ` ${normalize(text).replace(/[^a-z0-9+#.]+/g,' ')} `.includes(` ${normalize(term).replace(/[^a-z0-9+#.]+/g,' ')} `)
}
export function opportunityMatch(role:MatchRole, profile:Candidate | null) {
 if(!profile) return {score:0,reasons:[] as string[],cautions:[] as string[],relevant:false}
 const preferences=profile.career_preferences || {}
 const skills=[...new Set([...(profile.skills || []),...(preferences.strongest_skills || [])].map(normalize))].filter(Boolean)
 const matched=skills.filter(skill => role.skills.some(required => normalize(required) === skill || contains(required,skill)))
 const reasons:string[]=[],cautions:string[]=[]
 let score=Math.min(60,matched.length*15)
 if(matched.length) reasons.push(`Relevant skills: ${matched.slice(0,4).join(' · ')}`)
 const desired=preferences.desired_role?.trim()
 const titleMatch=Boolean(desired && (contains(role.title,desired) || contains(desired,role.title)))
 if(titleMatch) {score+=25;reasons.push(`Matches your preferred role: ${desired}`)}
 const relevant=matched.length>0 || titleMatch
 const years=/^\d+(?:\.\d+)?$/.test(profile.total_experience?.trim() || '') ? Number(profile.total_experience) : null
 if(years !== null && /\d/.test(role.experience)) {
  if(matchesOpportunityExperience(role.experience,years)) {score+=10;reasons.push(`Your ${years} years fit the published experience requirement`)}
  else cautions.push(`Experience to review: role asks for ${role.experience}; your profile lists ${years} years`)
 }
 const locations=preferences.preferred_locations || []
 if(locations.length) {
  if(opportunityLocations(role.location).some(location => locations.some(preferred => normalize(location) === normalize(preferred)))) {score+=5;reasons.push('Matches a preferred location')}
  else cautions.push(`Location to review: ${role.location}`)
 }
 const modes=(profile.work_preferences || []).map(normalize).filter(value => ['remote','hybrid','on-site'].includes(value))
 if(modes.length && role.mode) {
  if(modes.includes(normalize(role.mode))) {score+=5;reasons.push(`Matches your work preference: ${role.mode}`)}
  else cautions.push(`Work mode to review: ${role.mode}`)
 }
 return {score,reasons,cautions,relevant}
}
