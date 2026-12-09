import { describe, expect, it, beforeEach, vi } from 'vitest'
import { publicPage, trackSuccess, pageView } from './analytics'
describe('analytics privacy boundary',()=>{
 beforeEach(()=>{localStorage.clear();vi.restoreAllMocks()})
 it('excludes sensitive routes and unknown public paths',()=>{for(const p of ['/admin','/recruiter/positions','/candidate/profile','/auth/google','/someone@example.com'])expect(publicPage(p)).toBeNull();expect(publicPage('/opportunities/senior-engineer')).toBe('/opportunities/job')})
 it('does not load Google before consent',()=>{pageView();trackSuccess('resume_submission');expect(document.getElementById('enter-ga')).toBeNull()})
})
it('deduplicates navigation and strips query strings and private values',async()=>{
 vi.resetModules();localStorage.setItem('enter.analytics.v1','granted');history.replaceState({},'', '/opportunities/engineer?email=private@example.com');
 const a=await import('./analytics');a.pageView();a.pageView();
 const queue=(window as unknown as Window & {dataLayer:unknown[]}).dataLayer;
 expect(queue.filter(x=>Array.from(x as ArrayLike<unknown>)[1]==='page_view')).toHaveLength(1);
 expect(JSON.stringify(queue)).not.toContain('private@example.com');expect(JSON.stringify(queue)).not.toContain('/engineer');
 history.replaceState({},'', '/admin');a.trackSuccess('resume_submission');
 expect(JSON.stringify(queue)).not.toContain('resume_submission');
 localStorage.clear();document.getElementById('enter-ga')?.remove();history.replaceState({},'', '/');
})
