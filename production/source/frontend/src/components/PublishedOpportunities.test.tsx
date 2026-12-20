import '@testing-library/jest-dom/vitest'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { api } from '../api'
import { safeCandidateDestination } from '../candidateNavigation'
import { opportunityIdFromPath } from '../opportunityRoutes'
import { readPublishedJobs } from '../publishedOpportunities'
import { roles } from './opportunityRoles'
import Opportunities from './Opportunities'

const reference = 'job-consumer-product-manager-aaaaaaaaaaaa'
const job = {...roles[roles.length - 1], id: reference, title: 'New consumer growth role', industry: 'Gaming'}
beforeEach(() => {
 sessionStorage.clear()
 window.history.replaceState({}, '', '/opportunities')
 vi.spyOn(api, 'publishedOpportunities').mockResolvedValue({jobs:[job]})
})
afterEach(() => {cleanup();vi.restoreAllMocks();window.history.replaceState({}, '', '/opportunities')})
it('uses the existing card and full popup for a newly published job', async () => {
 render(<Opportunities loggedIn={false} onLogin={vi.fn()} />)
 fireEvent.change(screen.getByRole('searchbox', {name:'Search opportunities'}), {target:{value:job.title}})
 const title = await screen.findByRole('button', {name:job.title})
 const card = title.closest('article')!
 expect(card).toHaveClass('opp-row')
 expect(within(card).getByText(job.salary)).toBeVisible()
 fireEvent.click(within(card).getByRole('button', {name:'View job'}))
 const dialog = screen.getByRole('dialog', {name:'Job description'})
 expect(within(dialog).getByRole('heading', {name:job.title})).toBeVisible()
 expect(within(dialog).getByText(job.description)).toBeVisible()
 expect(within(dialog).getByRole('button', {name:'Apply now'})).toBeEnabled()
 expect(window.location.pathname).toBe(`/opportunities/${reference}`)
})
it('keeps dynamic job intent through login without accepting arbitrary destinations', () => {
 expect(opportunityIdFromPath(`/opportunities/${reference}`)).toBe(reference)
 expect(safeCandidateDestination(`/opportunities/${reference}?apply=1`)).toBe(`/opportunities/${reference}?apply=1`)
 expect(safeCandidateDestination(`/opportunities?role=${reference}&apply=1`)).toContain(reference)
 expect(safeCandidateDestination('https://evil.example/opportunities')).toBe('/')
 expect(safeCandidateDestination('/opportunities/job-unknown?apply=1')).toBe('/')
})
it('opens private draft preview with applications disabled and no publication', async () => {
 window.history.replaceState({}, '', `/opportunities/${reference}?preview-job=${reference}&apply=1`)
 vi.spyOn(api, 'previewOpportunity').mockResolvedValue({job,preview:true})
 const apply = vi.spyOn(api, 'applyOpportunity')
 render(<Opportunities loggedIn={false} onLogin={vi.fn()} />)
 expect(await screen.findByRole('heading', {name:job.title})).toBeVisible()
 expect(screen.getByText('Private draft preview')).toBeVisible()
 const button = screen.getByRole('button', {name:'Apply now'})
 expect(button).toBeDisabled()
 fireEvent.click(button)
 expect(apply).not.toHaveBeenCalled()
 expect(api.publishedOpportunities).not.toHaveBeenCalled()
})
it('does not expose private drafts when the server refuses preview access', async () => {
 window.history.replaceState({}, '', `/opportunities/${reference}?preview-job=${reference}`)
 vi.spyOn(api, 'previewOpportunity').mockRejectedValue(new Error('Forbidden'))
 render(<Opportunities loggedIn={false} onLogin={vi.fn()} />)
 expect(await screen.findByRole('alert')).toHaveTextContent('private preview is unavailable')
 expect(screen.queryByRole('heading', {name:job.title})).not.toBeInTheDocument()
 expect(screen.queryByRole('button', {name:'Apply now'})).not.toBeInTheDocument()
})
it('keeps the 54 original listings if the additions endpoint fails', async () => {
 vi.mocked(api.publishedOpportunities).mockRejectedValue(new Error('Offline'))
 render(<Opportunities loggedIn={false} onLogin={vi.fn()} />)
 expect(await screen.findByRole('alert')).toHaveTextContent('Existing listings are still available')
 fireEvent.change(screen.getByRole('searchbox', {name:'Search opportunities'}),{target:{value:'Senior Product Manager'}})
 expect(screen.getByRole('button', {name:'Senior Product Manager'})).toBeVisible()
})
it('rejects malformed or duplicate additions without overwriting source jobs', () => {
 expect(() => readPublishedJobs({jobs:[{...job,id:roles[0].id}]})).toThrow()
 expect(() => readPublishedJobs({jobs:[job,job]})).toThrow()
 expect(() => readPublishedJobs({jobs:[{...job,skills:null}]})).toThrow()
})
