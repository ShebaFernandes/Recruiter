import '@testing-library/jest-dom/vitest'
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import Opportunities from './Opportunities'
import { api } from '../api'
import type { Candidate } from '../types'

beforeEach(()=>{
 vi.spyOn(api, 'publishedOpportunities').mockResolvedValue({jobs:[]})
 window.history.replaceState({}, '', '/opportunities')
 vi.spyOn(window,'scrollTo').mockImplementation(()=>{})
 vi.spyOn(api,'candidateRoleWatch').mockResolvedValue({enabled:false,channel:'email',alerts:[]})
 vi.spyOn(api,'opportunityRecommendations').mockResolvedValue({matches:[]})
 vi.spyOn(api,'candidateResumeFeedback').mockResolvedValue({ready:true,suggestions:[]})
 vi.spyOn(api,'talentNetwork').mockResolvedValue({joined:false,preferred_role:'',preferred_location:'',work_preference:'',notice_period_days:null,availability:'open'})
})
afterEach(() => { cleanup(); vi.restoreAllMocks(); sessionStorage.clear(); window.history.replaceState({}, '', '/opportunities') })
it('opens the profile without applying when Apply now is clicked', async () => {
  sessionStorage.setItem('enter-opportunity-intent', 'backend-engineer')
  vi.spyOn(api, 'candidateProfile').mockResolvedValue({ full_name: 'Test Candidate', headline: 'Engineer', total_experience: '5', meaningful_work: '', skills: [], education: [], work_experiences: [], work_preferences: [], career_preferences: {}, submission_missing_fields: [], can_submit: true, profile_status: 'submitted', latest_resume: { id: 1, processing_status: 'completed', scan_status: 'clean' } } as unknown as Candidate)
  vi.spyOn(api, 'opportunityApplications').mockResolvedValue([])
  const submit = vi.spyOn(api, 'applyOpportunity')
  render(<Opportunities loggedIn onLogin={vi.fn()} />)
  fireEvent.click(await screen.findByRole('button', { name: 'Apply now' }))
  expect(await screen.findByRole('heading', { name: "Confirm your details" })).toBeVisible()
  expect(submit).not.toHaveBeenCalled()
  expect(screen.queryByText('Already applied')).not.toBeInTheDocument()
})

it('notifies the originating screen when application details close', async () => {
  sessionStorage.setItem('enter-opportunity-intent', 'backend-engineer')
  const close = vi.fn()
  render(<Opportunities loggedIn onLogin={vi.fn()} onDetailClose={close} />)
  fireEvent.click(await screen.findByRole('button', { name: 'Close job description' }))
  expect(close).toHaveBeenCalledOnce()
})

it('shows submitted status without an Apply button in application details', async () => {
  sessionStorage.setItem('enter-opportunity-intent', 'backend-engineer')
  render(<Opportunities loggedIn applicationDetails onLogin={vi.fn()} />)
  expect(await screen.findByText('Application submitted')).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Apply now' })).not.toBeInTheDocument()
})

it('loads already-applied status from saved applications', async () => {
  sessionStorage.setItem('enter-opportunity-intent', 'backend-engineer')
  vi.spyOn(api, 'opportunityApplications').mockResolvedValue([{id:1, opportunity_id:'backend-engineer', created_at:'2026-11-04T00:00:00Z'}])
  const submit = vi.spyOn(api, 'applyOpportunity')
  render(<Opportunities loggedIn onLogin={vi.fn()} />)
  expect(await screen.findByRole('button', { name:'Already applied' })).toBeDisabled()
  expect(submit).not.toHaveBeenCalled()
})


it('opens the chosen JD with its description and role facts, then closes it', async () => {
  render(<Opportunities loggedIn={false} onLogin={vi.fn()} />)
  fireEvent.change(screen.getByLabelText('Search opportunities'), {target:{value:'Lead Product Manager — Consumer'}})
  const listing = screen.getByRole('button', { name: 'Lead Product Manager — Consumer' })
    .closest('article')!
  fireEvent.click(within(listing).getByRole('button', { name: 'View job' }))
  const dialog = screen.getByRole('dialog', { name: 'Job description' })
  expect(within(dialog).getByRole('heading', { name: 'Lead Product Manager — Consumer' })).toBeVisible()
  expect(within(dialog).getByRole('heading', {name:'Non-negotiables'})).toBeVisible()
  expect(within(dialog).queryByRole('complementary', { name: 'Opportunity summary' })).not.toBeInTheDocument()
  expect(within(listing).getByText('₹80 LPA')).toBeVisible()
  expect(within(listing).getByText('Delhi NCR')).toBeVisible()
  expect(within(listing).getByText('8+ years')).toBeVisible()
  fireEvent.click(within(dialog).getByRole('button', { name: 'Close job description' }))
  expect(screen.queryByRole('dialog', { name: 'Job description' })).not.toBeInTheDocument()
})

it('uses the latest close callback without resetting dialog focus', async () => {
  sessionStorage.setItem('enter-opportunity-intent', 'backend-engineer')
  vi.spyOn(api, 'opportunityApplications').mockResolvedValue([])
  const previous = vi.fn(), current = vi.fn(), login = vi.fn()
  const view = render(<Opportunities loggedIn onLogin={login} onDetailClose={previous} />)
  const apply = await screen.findByRole('button', { name: 'Apply now' })
  apply.focus()
  view.rerender(<Opportunities loggedIn onLogin={login} onDetailClose={current} />)
  expect(apply).toHaveFocus()
  fireEvent.keyDown(document, { key: 'Escape' })
  expect(previous).not.toHaveBeenCalled()
  expect(current).toHaveBeenCalledOnce()
})

it('returns an authenticated Apply intent to the application flow without submitting', async () => {
  window.history.replaceState({}, '', '/opportunities?role=backend-engineer&apply=1')
  vi.spyOn(api, 'candidateProfile').mockResolvedValue({
    id: 1, headline: 'Engineer', summary: '', total_experience: '5', skills: [], education: [], work_experiences: [], work_preferences: [], career_preferences: {}, meaningful_work: '', full_name: 'Synthetic Candidate', latest_resume: { id: 9, processing_status: 'completed', scan_status: 'clean' },
  } as unknown as Candidate)
  vi.spyOn(api, 'opportunityApplications').mockResolvedValue([])
  const submit = vi.spyOn(api, 'applyOpportunity')
  render(<Opportunities loggedIn onLogin={vi.fn()} />)
  expect(await screen.findByRole('heading', { name: "Confirm your details" })).toBeVisible()
  expect(screen.queryByRole('heading', { name: 'Review your application' })).not.toBeInTheDocument()
  expect(submit).not.toHaveBeenCalled()
  window.history.replaceState({}, '', '/')
})

it('stores the selected role and Apply action before requesting authentication', async () => {
  sessionStorage.setItem('enter-opportunity-intent', 'backend-engineer')
  const login = vi.fn()
  const submit = vi.spyOn(api, 'applyOpportunity')
  render(<Opportunities loggedIn={false} onLogin={login} />)
  fireEvent.click(await screen.findByRole('button', { name: 'Apply now' }))
  expect(login).toHaveBeenCalledOnce()
  expect(sessionStorage.getItem('enter-opportunity-intent')).toBe('backend-engineer')
  expect(sessionStorage.getItem('enter-opportunity-action')).toBe('apply')
  expect(window.location.search).toContain('apply=1')
  expect(submit).not.toHaveBeenCalled()
  window.history.replaceState({}, '', '/')
})

it('combines industry, category and exact experience without applying to a job', () => {
  const apply = vi.spyOn(api, 'applyOpportunity')
  render(<Opportunities loggedIn={false} onLogin={vi.fn()} />)
  fireEvent.click(screen.getByRole('checkbox', { name: 'Healthcare & Healthtech' }))
  fireEvent.click(within(screen.getByRole('group', {name: 'Browse job categories'})).getByRole('button', {name: 'Product & Design'}))
  expect(screen.getByRole('button', { name: 'Lead Product Manager — Consumer Healthtech' })).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Data Scientist' })).not.toBeInTheDocument()
  fireEvent.change(screen.getByRole('slider', { name: 'Experience level' }), { target: { value: '0' } })
  expect(screen.getByText('Nothing quite matches your experience right now.')).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: 'Reset all' }))
  expect(document.querySelectorAll('.opp-row')).toHaveLength(10)
  expect(apply).not.toHaveBeenCalled()
})

it('matches alternative locations without the removed business sector filter', () => {
  render(<Opportunities loggedIn={false} onLogin={vi.fn()} />)
  expect(screen.queryByRole('checkbox', { name: 'Remote' })).not.toBeInTheDocument()
  expect(screen.queryByRole('checkbox', { name: 'Gurugram' })).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('checkbox', { name: 'Delhi/NCR' }))
  expect(screen.getByRole('button', { name: 'Product Manager — AI Products' })).toBeVisible()
  expect(screen.queryByRole('group', { name: 'Business sector' })).not.toBeInTheDocument()
})

it('keeps the directory inert while the job description is open', () => {
  render(<Opportunities loggedIn={false} onLogin={vi.fn()} />)
  fireEvent.click(screen.getAllByRole('button', { name: 'View job' })[0])
  expect(document.querySelector('.opp-background')).toHaveAttribute('inert')
  fireEvent.click(screen.getByRole('button', { name: 'Close job description' }))
  expect(document.querySelector('.opp-background')).not.toHaveAttribute('inert')
})

it('pages the real listings and resets to page one when filters change', () => {
  Element.prototype.scrollIntoView = vi.fn()
  render(<Opportunities loggedIn={false} onLogin={vi.fn()} />)
  expect(document.querySelectorAll('.opp-row')).toHaveLength(10)
  fireEvent.click(screen.getByRole('button', { name: 'Page 3' }))
  expect(screen.getByRole('button', { name: 'Page 3' })).toHaveAttribute('aria-current', 'page')
  expect(document.querySelectorAll('.opp-row')).toHaveLength(10)
  fireEvent.change(screen.getByRole('searchbox', { name: 'Search opportunities' }), { target: { value: 'Voice AI Engineer' } })
  expect(screen.getByRole('button', { name: 'Page 1' })).toHaveAttribute('aria-current', 'page')
  expect(screen.getByRole('button', { name: 'Voice AI Engineer' })).toBeVisible()
})

it('uses centered category browsing instead of a sidebar Job Function filter', () => {
 render(<Opportunities loggedIn={false} onLogin={vi.fn()} />)
 expect(screen.queryByText('Job Function')).not.toBeInTheDocument()
 const categories = screen.getByRole('group', { name: 'Browse job categories' })
 fireEvent.click(within(categories).getByRole('button', { name: 'Engineering' }))
 expect(screen.getByRole('group', { name: 'Engineering specialties' })).toBeVisible()
 expect(screen.getAllByRole('heading', { name: 'Backend Engineer' })[0]).toBeVisible()
 expect(screen.queryByRole('heading', { name: 'Lead Product Manager — Consumer' })).not.toBeInTheDocument()
})

it('selects and resets work mode through the ivory filter menu', () => {
  render(<Opportunities loggedIn={false} onLogin={vi.fn()} />)
  const trigger = screen.getByText('Select work mode')
  fireEvent.click(trigger)
  const option = screen.getByRole('button', { name: 'Remote', hidden: true })
  fireEvent.click(option)
  expect(screen.getByLabelText('Work mode: Remote')).toBeInTheDocument()
  expect(document.querySelector('.opp-work-mode')).not.toHaveAttribute('open')
  fireEvent.click(screen.getByRole('button', { name: 'Reset all' }))
  expect(screen.getByLabelText('Work mode: All')).toBeInTheDocument()
})

it('shows Engineering specialties and filters roles without losing direct job links', () => {
  window.history.replaceState({}, '', '/opportunities')
  render(<Opportunities loggedIn={false} onLogin={vi.fn()} />)
  fireEvent.click(within(screen.getByRole('group', {name: 'Browse job categories'})).getByRole('button', {name: 'Engineering'}))
  const specialties = screen.getByRole('group', {name: 'Engineering specialties'})
  expect(within(specialties).getByRole('button', {name: 'SDET/QA'})).toBeVisible()
  expect(within(specialties).getByRole('button', {name: 'Data'})).toBeVisible()
  fireEvent.click(within(specialties).getByRole('button', {name: 'Backend'}))
  expect(screen.getByRole('button', {name: 'Backend', pressed: true})).toBeVisible()
  expect(screen.queryByRole('button', {name: 'Mobile Engineer — Flutter'})).not.toBeInTheDocument()
  const listing = screen.getAllByRole('heading', {name: 'Backend Engineer'})[0].closest('article')!
  fireEvent.click(within(listing).getByRole('button', {name: 'View job'}))
  expect(window.location.pathname).toMatch(/^\/opportunities\/[a-z0-9-]+$/)
  fireEvent.click(screen.getByRole('button', {name:'Close job description'}))
  fireEvent.click(screen.getByRole('button', {name:'Reset all'}))
  expect(screen.queryByRole('group', {name:'Engineering specialties'})).not.toBeInTheDocument()
})

it('mixes categories with stable ordering and keeps quick filters connected', () => {
  window.history.replaceState({}, '', '/opportunities')
  render(<Opportunities loggedIn={false} onLogin={vi.fn()} />)
  const titles = Array.from(document.querySelectorAll('.opp-role-list article h2')).map(node => node.textContent)
  expect(new Set(titles).size).toBe(titles.length)
  fireEvent.change(screen.getByLabelText('Search opportunities'), {target:{value:'Lead Product Manager — Consumer Healthtech'}})
  expect(document.querySelectorAll('.opp-role-list article')).toHaveLength(1)
  fireEvent.click(screen.getByRole('button', {name:'Reset all'}))
  expect(Array.from(document.querySelectorAll('.opp-role-list article h2')).map(node => node.textContent)).toEqual(titles)
})


it('searches locations and shows plain role facts without the removed dropdown row', () => {
 window.history.replaceState({}, '', '/opportunities')
 render(<Opportunities loggedIn={false} onLogin={vi.fn()} />)
 expect(screen.queryByLabelText('Quick location')).not.toBeInTheDocument()
 fireEvent.change(screen.getByPlaceholderText('Search by role, skills or location'), {target:{value:'Mumbai'}})
 const cards = Array.from(document.querySelectorAll('.opp-role-list article'))
 expect(cards.length).toBeGreaterThan(0)
 for (const card of cards) {
  expect(card.querySelector('.opp-inline-facts')).toHaveTextContent('Mumbai')
  expect(card.querySelector('.opp-facts')).toBeNull()
 }
})


it('shows direction choices only under For you and filters relevant jobs', () => {
 window.history.replaceState({}, '', '/opportunities')
 render(<Opportunities loggedIn={false} onLogin={vi.fn()} />)
 expect(screen.queryByText('What do you want to build next?')).not.toBeInTheDocument()
 fireEvent.click(screen.getByRole('tab', {name:'For you'}))
 fireEvent.click(screen.getByRole('button', {name:/Build from zero/}))
 expect(screen.getByRole('heading',{name:'Founding Backend Engineer'})).toBeVisible()
 expect(screen.queryByRole('heading',{name:'Lead Product Manager — Consumer'})).not.toBeInTheDocument()
 expect(screen.queryByText(/Aligned with your choice:/)).not.toBeInTheDocument()
 fireEvent.click(screen.getByRole('button',{name:/Lead a team/}))
 expect(screen.getByRole('heading',{name:'Senior Engineering Manager — AI / ML'})).toBeVisible()
 fireEvent.click(screen.getByRole('tab',{name:'All opportunities'}))
 expect(document.querySelectorAll('.opp-role-list article')).toHaveLength(10)
 expect(screen.getByRole('tab',{name:'All opportunities'})).toHaveAttribute('aria-selected','true')
})
it('preserves guest feature intent without enabling alerts or applying', () => {
 localStorage.clear()
 render(<Opportunities loggedIn={false} onLogin={vi.fn()} />)
 fireEvent.click(screen.getByRole('switch',{name:'Email me new matching jobs'}))
 expect(localStorage.getItem('enter-role-watch')).toBeNull()
 expect(sessionStorage.getItem('enter-feature-intent')).toBe('notify')
 expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
 expect(screen.getByText('Continue securely with Google. Alerts stay off until you confirm.')).toBeVisible()
 expect(screen.queryByRole('button',{name:'Review my resume'})).not.toBeInTheDocument()
 expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
})

it('ranks saved profile evidence and shows experience cautions without claiming a guaranteed fit', async () => {
 window.history.replaceState({}, '', '/opportunities')
 vi.spyOn(api,'candidateProfile').mockResolvedValue({skills:['Golang'],total_experience:'1',work_preferences:['Remote'],career_preferences:{desired_role:'Backend Engineer',preferred_locations:['Bengaluru']}} as Candidate)
 vi.spyOn(api,'opportunityRecommendations').mockResolvedValue({matches:[{opportunity_id:'backend-engineer',score:25,relevant:true,reasons:['Matches preferred role'],cautions:['Experience to review: 4–5 years']}]})
 vi.spyOn(api,'candidateRoleWatch').mockResolvedValue({enabled:false,channel:'in_account',alerts:[]})
 vi.spyOn(api,'opportunityApplications').mockResolvedValue([])
 render(<Opportunities loggedIn onLogin={vi.fn()} />)
 fireEvent.click(screen.getByRole('tab',{name:'For you'}))
 fireEvent.click(screen.getByRole('button',{name:/Scale a product/}))
 expect(await screen.findByText('Recommended for you')).toBeVisible()
 expect((await screen.findAllByText(/Experience to review:/)).length).toBeGreaterThan(0)

 expect(screen.queryByRole('heading',{name:'Lead Product Manager — Consumer'})).not.toBeInTheDocument()
})

it('keeps Talent Network entry available while resume feature cards are hidden', () => {
 const onLogin=vi.fn()
 render(<Opportunities loggedIn={false} onLogin={onLogin} />)
 expect(screen.queryByRole('heading',{name:'Find your fit.'})).not.toBeInTheDocument()
 expect(screen.queryByRole('heading',{name:'Upgrade your resume.'})).not.toBeInTheDocument()
 fireEvent.click(screen.getByRole('button',{name:'Join ENTER’s Talent Network'}))
 expect(sessionStorage.getItem('enter-resume-upload-entry')).toBe('1')
 expect(sessionStorage.getItem('enter-feature-intent')).toBe('network')
 expect(onLogin).not.toHaveBeenCalled()
})

it('persists email toggle state and does not show success when saving fails', async () => {
 vi.spyOn(api,'opportunityApplications').mockResolvedValue([])
 vi.spyOn(api,'candidateProfile').mockResolvedValue({skills:[]} as unknown as Candidate)
 vi.spyOn(api,'opportunityRecommendations').mockResolvedValue({matches:[]})
 vi.spyOn(api,'candidateRoleWatch').mockResolvedValue({enabled:false,channel:'email',alerts:[]})
 const save=vi.spyOn(api,'setCandidateRoleWatch').mockResolvedValueOnce({enabled:true,channel:'email',alerts:[]}).mockRejectedValueOnce(new Error('Could not save alerts'))
 render(<Opportunities loggedIn onLogin={vi.fn()}/>)
 const toggle=screen.getByRole('switch',{name:'Email me new matching jobs'})
 await act(async()=>{})
 await vi.waitFor(() => expect(toggle).toBeEnabled())
 fireEvent.click(toggle)
 expect(await screen.findByText('Email alerts enabled. Turn off anytime.')).toBeVisible()
 expect(toggle).toHaveAttribute('aria-checked','true')
 fireEvent.click(toggle)
 expect(await screen.findByRole('alert')).toHaveTextContent('Could not save alerts')
 expect(toggle).toHaveAttribute('aria-checked','true')
 expect(save).toHaveBeenNthCalledWith(1,true)
 expect(save).toHaveBeenNthCalledWith(2,false)
})

it('explains when email opt-in has no current matching jobs', async () => {
 vi.spyOn(api,'opportunityApplications').mockResolvedValue([])
 vi.spyOn(api,'candidateProfile').mockResolvedValue({skills:[]} as unknown as Candidate)
 vi.spyOn(api,'opportunityRecommendations').mockResolvedValue({matches:[]})
 vi.spyOn(api,'candidateRoleWatch').mockResolvedValue({enabled:false,channel:'email',alerts:[]})
 vi.spyOn(api,'setCandidateRoleWatch').mockResolvedValue({enabled:true,channel:'email',alerts:[],initial_matches:0})
 render(<Opportunities loggedIn onLogin={vi.fn()}/>)
 const toggle=screen.getByRole('switch',{name:'Email me new matching jobs'})
 await act(async()=>{})
 await vi.waitFor(()=>expect(toggle).toBeEnabled())
 fireEvent.click(toggle)
 expect(await screen.findByText('Email alerts enabled. Turn off anytime.')).toBeVisible()
})

it('keeps the original Stay Discoverable card for existing members and opens the CV-and-interest flow',async()=>{
 window.history.replaceState({},'', '/opportunities')
 vi.spyOn(api,'talentNetwork').mockResolvedValue({joined:true,preferred_role:'Backend Engineer',preferred_location:'Mumbai',work_preference:'remote',notice_period_days:30,availability:'open'})
 vi.spyOn(api,'candidateProfile').mockResolvedValue({id:123,full_name:'Synthetic Example',email:'synthetic@example.invalid',phone:'9876543210',skills:[],career_preferences:{desired_role:'Backend Engineer'},work_preferences:[],total_experience:'5',profile_status:'submitted',can_submit:true,latest_resume:{id:12,original_name:'synthetic.pdf',processing_status:'completed',scan_status:'clean'}} as unknown as Candidate)
 const apply=vi.spyOn(api,'applyOpportunity')
 render(<Opportunities loggedIn onLogin={vi.fn()}/>)
 expect(screen.getByText('STAY DISCOVERABLE')).toBeVisible()
 expect(screen.getByRole('heading',{name:'Nothing here feels quite right?'})).toBeVisible()
 expect(screen.queryByText('TALENT NETWORK MEMBER')).not.toBeInTheDocument()
 fireEvent.click(screen.getByRole('button',{name:'Join ENTER’s Talent Network'}))
 expect(await screen.findByRole('heading',{name:'Confirm your details'})).toBeVisible()
 expect(screen.queryByRole('textbox',{name:/What role are you looking for/})).not.toBeInTheDocument()
 expect(screen.getByText('synthetic.pdf')).toBeVisible()
 expect(screen.queryByRole('checkbox',{name:/authorised ENTER recruiters/})).not.toBeInTheDocument()
 expect(apply).not.toHaveBeenCalled()
})

it('keeps the email card compact even when the API returns notification history',async()=>{
 window.history.replaceState({},'', '/opportunities')
 vi.spyOn(api,'candidateRoleWatch').mockResolvedValue({enabled:true,channel:'email',alerts:[
  {opportunity_id:'senior-backend-engineer',created_at:'2026-12-04T00:00:00Z'},
  {opportunity_id:'ai-ml-engineer',created_at:'2026-12-04T00:00:00Z'},
 ]})
 vi.spyOn(api,'opportunityApplications').mockResolvedValue([])
 render(<Opportunities loggedIn onLogin={vi.fn()}/>)
 const heading=screen.getByRole('heading',{name:'Never miss a relevant role.'})
 const card=heading.closest('section')!
 expect(await within(card).findByText('Email alerts enabled. Turn off anytime.')).toBeVisible()
 expect(within(card).getByRole('switch')).toHaveAttribute('aria-checked','true')
 expect(within(card).queryByRole('link')).not.toBeInTheDocument()
 expect(card.querySelector('.opp-job-alerts')).toBeNull()
 expect(card.textContent).not.toContain('queued')
})


it('keeps short Engineering labels and hides all other track subcategories', () => {
  render(<Opportunities loggedIn={false} onLogin={vi.fn()} />)
  const categories = screen.getByRole('group', {name: 'Browse job categories'})
  fireEvent.click(within(categories).getByRole('button', {name: 'Engineering'}))
  expect(within(screen.getByRole('group', {name: 'Engineering specialties'})).getAllByRole('button').map(button => button.textContent)).toEqual(['Backend', 'Frontend/Mobile', 'Full Stack', 'DevOps/SRE', 'SDET/QA', 'Deployment/Solution', 'Security', 'Data'])
  fireEvent.click(screen.getByRole('button', {name: 'Frontend/Mobile'}))
  expect(screen.getByRole('button', {name: 'Frontend/Mobile', pressed: true})).toBeVisible()
  for (const name of ['AI & ML', 'Product & Design', 'Business & GTM', 'Founding & 0→1', 'Leadership']) {
    fireEvent.click(within(categories).getByRole('button', {name}))
    expect(document.querySelector('.opp-specialties')).toBeNull()
    expect(document.querySelectorAll('.opp-role-list article').length).toBeGreaterThan(0)
  }
})
