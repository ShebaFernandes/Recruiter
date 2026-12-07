import {it,expect} from 'vitest'
import {opportunityIdFromPath,opportunityPath} from './opportunityRoutes'
it('uses the short Head of AI URL while retaining its stable application id and old links',()=>{
 expect(opportunityPath('head-of-ai-document-legal-ai')).toBe('/opportunities/head-of-ai')
 expect(opportunityIdFromPath('/opportunities/head-of-ai')).toBe('head-of-ai-document-legal-ai')
 expect(opportunityIdFromPath('/opportunities/head-of-ai/')).toBe('head-of-ai-document-legal-ai')
 expect(opportunityIdFromPath('/opportunities/head-of-ai-document-legal-ai')).toBe('head-of-ai-document-legal-ai')
 expect(opportunityIdFromPath('/opportunities/devops-architect')).toBe('devops-architect')
})
