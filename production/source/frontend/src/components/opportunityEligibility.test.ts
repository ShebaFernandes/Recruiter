import {expect,it} from 'vitest'
import {isPublicActiveRole,matchesCareerDirection} from './opportunityEligibility'
it('excludes confidential, closed, expired and unpublished public jobs',()=>{
 for(const item of [{confidential:true},{closed:true},{active:false},{published:false},{expires_at:'2020-01-01'},{expires_at:'invalid'}])expect(isPublicActiveRole({id:'synthetic',...item})).toBe(false)
 expect(isPublicActiveRole({id:'synthetic'})).toBe(true)
})
it('requires specific direction evidence, not generic engineering or product categories',()=>{
 const role={title:'Product Manager',description:'Build internal tools and APIs.'}
 expect(matchesCareerDirection(role,'scale')).toBe(false)
 expect(matchesCareerDirection(role,'lead')).toBe(false)
 expect(matchesCareerDirection({...role,title:'Engineering Manager'},'lead')).toBe(true)
 expect(matchesCareerDirection({...role,title:'Founding Engineer'},'zero')).toBe(true)
 expect(matchesCareerDirection({...role,career_directions:['scale']},'scale')).toBe(true)
})
