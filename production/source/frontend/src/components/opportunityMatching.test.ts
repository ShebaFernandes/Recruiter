import { expect, it } from 'vitest'
import type { Candidate } from '../types'
import { opportunityMatch } from './opportunityMatching'
const role={title:'Backend Engineer',skills:['Golang','PostgreSQL','AWS'],experience:'4–6 years',location:'Bengaluru',mode:'Work from office'}
function profile(values:Partial<Candidate>={}) {return {skills:[],total_experience:'',work_preferences:[],career_preferences:{},...values} as Candidate}
it('matches aliases and explains experience and preferences',()=>{
 const result=opportunityMatch(role,profile({skills:['Go','Postgres'],total_experience:'5',work_preferences:['On-site'],career_preferences:{desired_role:'Backend Engineer',preferred_locations:['Bangalore']}}))
 expect(result.relevant).toBe(true)
 expect(result.reasons.join(' ')).toContain('Relevant skills: go · postgresql')
 expect(result.reasons.join(' ')).toContain('5 years')
 expect(result.cautions).toEqual([])
})
it('does not recommend a role only for location or experience',()=>{
 expect(opportunityMatch(role,profile({total_experience:'5',career_preferences:{preferred_locations:['Bengaluru']}})).relevant).toBe(false)
})
it('flags conflicting experience and work preferences',()=>{
 const result=opportunityMatch(role,profile({skills:['AWS'],total_experience:'1',work_preferences:['Remote'],career_preferences:{preferred_locations:['Mumbai']}}))
 expect(result.cautions).toHaveLength(3)
 expect(result.reasons.join(' ')).not.toContain('experience requirement')
})
it('does not guess absent experience or match partial skill names',()=>{
 const result=opportunityMatch({...role,skills:['JavaScript']},profile({skills:['Java'],total_experience:''}))
 expect(result.relevant).toBe(false)
 expect(result.cautions).toEqual([])
 expect(opportunityMatch(role,null).relevant).toBe(false)
})
it('accepts skills inside explicit composite requirements',()=>{
 expect(opportunityMatch({...role,skills:['Python / Golang']},profile({skills:['Python']})).relevant).toBe(true)
})

it('keeps WFO equivalent to the existing on-site work preference',()=>{
 const candidate=profile({skills:['AWS'],total_experience:'5',work_preferences:['On-site']})
 const result=opportunityMatch({...role,mode:'WFO'},candidate)
 expect(result.score).toBe(opportunityMatch(role,candidate).score)
 expect(result.cautions).toEqual([])
 expect(result.reasons.join(' ')).toContain('WFO')
})
