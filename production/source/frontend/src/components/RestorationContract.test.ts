import {expect,it} from 'vitest'
import {roles} from './opportunityRoles'
import expected from '../../catalog/restoration-contract.json'
import {matchesOpportunityTrack,matchesOpportunitySpecialty} from './opportunityTracks'
it('preserves every approved job field, stable ID and the confirmed Remote options',()=>{
 expect(roles).toEqual(expected)
 expect(new Set(roles.map(r=>r.id)).size).toBe(48)
 for(const id of ['founding-backend-engineer','founding-full-stack-engineer','ai-ml-engineer-speech-models']) expect(roles.find(r=>r.id===id)?.mode).toBe('Work from office / Remote')
})
it('keeps renamed roles correctly browsable while preserving newer multi-track filters',()=>{
 const founding=roles.find(r=>r.id==='product-manager-ai-powered-experiences')!
 expect(matchesOpportunityTrack(founding,'Founding & 0→1')).toBe(true)
 const mobile=roles.find(r=>r.id==='mobile-platform-engineer-react-native-ios')!
 expect(matchesOpportunitySpecialty(mobile,'Engineering','Mobile Engineer')).toBe(true)
 const architect=roles.find(r=>r.id==='ai-full-stack-architect')!
 expect(matchesOpportunityTrack(architect,'Engineering')).toBe(true)
 expect(matchesOpportunityTrack(architect,'AI & ML')).toBe(true)
})
