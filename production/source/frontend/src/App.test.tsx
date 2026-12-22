import type {Search} from './types'
import * as apiClient from './api'
import '@testing-library/jest-dom/vitest'
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { api } from './api'

beforeEach(() => {
  vi.stubEnv('VITE_CANDIDATE_ONLY', 'false')
  window.history.replaceState({}, '', '/')
})

afterEach(() => {
  cleanup()
  window.history.replaceState({}, '', '/')
  vi.restoreAllMocks()
  vi.unstubAllEnvs()
})

describe('Enter Talent landing', () => {
  it('keeps ordered text navigation and hero entry buttons', async () => {
    render(<App />)
    await screen.findByTestId('for-companies')
    const nav = screen.getByRole('navigation', { name: 'Main navigation' })
    expect(Array.from(nav.children).map(item => item.matches('details')
      ? item.querySelector('summary')?.textContent
      : item.textContent)).toEqual([
      'For Companies',
      'For Candidates',
    ])
    for (const name of ['For Companies']) {
      expect(screen.getAllByRole('button', { name })).toHaveLength(4)
      expect(within(nav).getByRole('button', { name })).toBeVisible()
    }
    const hero = within(document.querySelector('.ce-intro') as HTMLElement)
    expect(hero.getByRole('button', { name: 'For Companies' })).toBeVisible()
    expect(hero.getByRole('button', { name: 'For Candidates' })).toBeVisible()
    expect(document.querySelector('.ce-hero-actions')).toBeNull()
    expect(document.querySelector('.ce-preview-interface')).toBeNull()
    expect(document.querySelector('.enter-intro-shell')).toBeNull()
    expect(screen.queryByRole('button', { name: /Skip intro/ })).not.toBeInTheDocument()
  })

  it('opens the hiring section from both company controls', async () => {
    render(<App />)
    const headerCompany = await screen.findByTestId('for-companies')
    const heroCompany = within(document.querySelector('.ce-intro') as HTMLElement).getByRole('button', { name: 'For Companies' })

    const target = document.getElementById('what-building-title') as HTMLElement
    target.scrollIntoView = vi.fn()
    for (const companyControl of [headerCompany, heroCompany]) {
      window.history.replaceState({}, '', '/')
      fireEvent.click(companyControl)
      expect(window.location.hash).toBe('#what-building-title')
      expect(target.scrollIntoView).toHaveBeenCalled()
      expect(screen.getByRole('tab', { name: 'Hire Talent' })).toHaveAttribute('aria-selected', 'true')
      expect(window.location.pathname).toBe('/')
      expect(screen.queryByRole('heading', { name: 'Welcome back' })).not.toBeInTheDocument()
    }
  })
  it('opens the existing candidate signup from the For Talent section', async () => {
    vi.spyOn(api, 'me').mockRejectedValue(new Error('Signed out'))
    vi.spyOn(api, 'googleConfig').mockResolvedValue({enabled:true})
    render(<App />)
    const forTalent = (await screen.findByRole('heading', { name: 'Join ambitious AI and engineering teams.' })).closest('section') as HTMLElement
    fireEvent.click(within(forTalent).getByRole('button', { name: 'Join enter’s Talent network' }))
    expect(await screen.findByRole('heading', { name: 'Continue to ENTER' }, {timeout:10000})).toBeVisible()
    expect(window.location.pathname).toBe('/candidate')
  })
  it('opens the workspace directly for a valid recruiter session', async () => {
    vi.spyOn(api, 'me').mockResolvedValue({ id: 9, role: 'recruiter', email: 'test@example.com', full_name: 'Approved Recruiter' })
    vi.spyOn(api, 'searches').mockResolvedValue([])
    vi.spyOn(api, 'projects').mockResolvedValue([])
    vi.spyOn(api, 'notifications').mockResolvedValue([])
    window.history.replaceState({}, '', '/recruiter')
    render(<App />)
    expect(await screen.findByRole('heading', { name: 'Who are we hiring today?' })).toBeVisible()
    expect(screen.queryByLabelText('Password')).not.toBeInTheDocument()
  })

  it('omits recruiter access from the public landing page', async () => {
    render(<App />)
    await screen.findByTestId('for-companies')
    expect(screen.queryByTestId('for-recruiters')).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'For Recruiters' })).not.toBeInTheDocument()
  })

  it('offers connected company and candidate entry points', async () => {
    render(<App />)
    expect(await screen.findByTestId('for-companies')).toBeVisible()
    expect(screen.queryByRole('heading', { name: /Two perspectives/ })).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /The impact we create extends across entire organizations/i })).toBeVisible()
    expect(screen.queryByRole('link', { name: /Back to top/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Enter recruiter workspace/ })).not.toBeInTheDocument()
    expect(await screen.findByTestId('for-candidates')).toBeVisible()
    fireEvent.click(screen.getAllByRole('button', { name: /Join enter.s Talent network/ })[0])
    expect(await screen.findByRole('heading', { name: 'Continue to ENTER' })).toBeVisible()
    expect(screen.queryByText('CANDIDATE PLATFORM')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Country')).not.toBeInTheDocument()
    expect(document.querySelector('input[name="country_code"]')).not.toBeInTheDocument()
  })

  it('does not show an independent policy copy when legal publication is unavailable', async () => {
    window.history.replaceState({}, '', '/privacy')
    render(<App />)
    expect(await screen.findByRole('heading', { name: 'Privacy Policy' })).toBeVisible()
    expect(screen.getByRole('status')).toHaveTextContent('The approved Privacy Policy is temporarily unavailable.')
    expect(screen.queryByText(/takes the privacy/i)).not.toBeInTheDocument()
  })

  it('uses the existing transparent headline mark and direct candidate entry', async () => {
    render(<App />)
    const heading = await screen.findByRole('heading', { name: 'The best teams are built by enter.' })
    expect(heading.querySelector('image')).toHaveAttribute('href', '/enter-wordmark.svg')
    const nav = screen.getByRole('navigation', { name: 'Main navigation' })
    expect(within(nav).getByText('For Candidates')).toBeVisible()
    expect(within(nav).getByRole('link', { name: 'Opportunities', hidden: true })).toHaveAttribute('href', '/opportunities')
    fireEvent.click(screen.getAllByRole('button', { name: /Join enter.s Talent network/ })[0])
    expect(await screen.findByRole('heading', { name: 'Continue to ENTER' })).toBeVisible()
    expect(window.location.hash).toBe('')
  })
})

it('refreshes recruiter login when another tab establishes a session', async () => {
  const me = vi.spyOn(api, 'me').mockRejectedValue(new Error('Not signed in'))
  vi.spyOn(api, 'searches').mockResolvedValue([])
  vi.spyOn(api, 'projects').mockResolvedValue([])
  vi.spyOn(api, 'notifications').mockResolvedValue([])
  window.history.replaceState({}, '', '/recruiter')
  render(<App />)
  expect(await screen.findByRole('heading', { name: 'Welcome back' })).toBeVisible()
  me.mockResolvedValue({id:9,role:'recruiter',email:'test@example.com',full_name:'Recruiter'})
  fireEvent(window, new Event('focus'))
  expect(await screen.findByRole('heading', { name: 'Who are we hiring today?' })).toBeVisible()
})

it('keeps unauthenticated evidence URLs on recruiter login', async () => {
  vi.spyOn(api, 'me').mockRejectedValue(new Error('Not signed in'))
  window.history.replaceState({}, '', '/recruiter/intelligence')
  render(<App />)
  expect(await screen.findByRole('heading', { name: 'Welcome back' })).toBeVisible()
})


it('shows recruiter sign-in at recruiter URLs even with a candidate session', async () => {
  vi.spyOn(api, 'me').mockResolvedValue({id:12,role:'candidate',email:'candidate@example.test',full_name:'Candidate'})
  window.history.replaceState({}, '', '/recruiter')
  render(<App />)
  expect(await screen.findByRole('heading', {name:'Welcome back'})).toBeVisible()
  expect(screen.getByText('RECRUITER WORKSPACE')).toBeVisible()
  expect(screen.queryByText('Find something worth building next.')).not.toBeInTheDocument()
  expect(window.location.pathname).toBe('/recruiter')
})


it('omits recruiter access in mobile navigation', async () => {
  render(<App />)
  const mobile = await screen.findByRole('navigation', {name:'Mobile navigation',hidden:true})
  expect(within(mobile).queryByRole('button', {name:'For Recruiters', hidden:true})).not.toBeInTheDocument()
  expect(within(mobile).getByRole('button', {name:'For Companies', hidden:true})).toBeInTheDocument()
  expect(within(mobile).getByText('For Candidates')).toBeInTheDocument()
})

it.each(['/candidate/login', '/candidate', '/candidate/profile'])('keeps %s independent of an existing recruiter session', async path => {
  window.history.replaceState({}, '', path)
  vi.spyOn(api, 'me').mockResolvedValue({ role: 'recruiter' } as Awaited<ReturnType<typeof api.me>>)
  render(<App />)
  expect(await screen.findByRole('heading', { name: 'Continue to ENTER' })).toBeVisible()
  expect(screen.queryByText('Continue with email', { exact: true })).not.toBeInTheDocument()
  expect(screen.queryByLabelText('Password')).not.toBeInTheDocument()
  expect(screen.queryByText('RECRUITER WORKSPACE')).not.toBeInTheDocument()
})

it('centres the whole talent section from top navigation and keeps tall mobile sections readable', async () => {
  vi.spyOn(api, 'me').mockRejectedValue(new Error('Signed out'))
  render(<App />)
  const heading = await screen.findByRole('heading', { name: 'Join ambitious AI and engineering teams.' })
  const section = heading.closest('section')!
  section.scrollIntoView = vi.fn()
  const bounds = vi.spyOn(section, 'getBoundingClientRect')
  bounds.mockReturnValue({ height: 500 } as DOMRect)
  expect(screen.getByTestId('for-candidates').closest('details')).not.toBeNull()
  fireEvent.click(within(document.querySelector('.ce-intro') as HTMLElement).getByRole('button', {name:'For Candidates'}))
  expect(section.scrollIntoView).toHaveBeenLastCalledWith({ behavior: 'smooth', block: 'center' })
  bounds.mockReturnValue({ height: window.innerHeight + 200 } as DOMRect)
  fireEvent.click(within(document.querySelector('.ce-intro') as HTMLElement).getByRole('button', {name:'For Candidates'}))
  expect(section.scrollIntoView).toHaveBeenLastCalledWith({ behavior: 'smooth', block: 'start' })
})

it.each(['candidate', 'recruiter'] as const)('returns from Careers to the public landing page for a signed-in %s', async role => {
  vi.spyOn(api, 'me').mockResolvedValue({ id: 777, role, full_name: 'Synthetic Account', email: 'synthetic@example.test' })
  window.history.replaceState({}, '', '/careers')
  render(<App />)
  fireEvent.click(await screen.findByRole('link', { name: 'Back to enter' }))
  expect(await screen.findByRole('heading', { name: 'Join ambitious AI and engineering teams.' })).toBeVisible()
  expect(window.location.pathname).toBe('/')
  expect(document.querySelector('.app-shell')).toBeNull()
})

for (const role of ['anonymous', 'candidate', 'recruiter'] as const) {
  it.each(['/careers', '/opportunities', '/privacy', '/terms', '/auth/google?result=cancelled&next=%2Fopportunities', '/candidate/login'])(`returns %s to the public homepage without logout for ${role}`, async route => {
    if (role === 'anonymous') vi.spyOn(api, 'me').mockRejectedValue(new Error('Signed out'))
    else vi.spyOn(api, 'me').mockResolvedValue({ id: 777, role, full_name: 'Synthetic Account', email: 'synthetic@example.test' })
    vi.spyOn(api, 'opportunityApplications').mockResolvedValue([])
    const logout = vi.spyOn(api, 'logout')
    window.history.replaceState({}, '', route)
    await act(async () => { render(<App />) })
    const back = await screen.findByRole(route === '/candidate/login' ? 'button' : 'link', { name: /(?:back|return) to enter/i })
    fireEvent.click(back)
    expect(await screen.findByRole('heading', { name: 'Join ambitious AI and engineering teams.' })).toBeVisible()
    expect(window.location.pathname).toBe('/')
    expect(window.location.hash).toBe('#enter-home')
    expect(logout).not.toHaveBeenCalled()
    expect(document.querySelector('.app-shell')).toBeNull()
  })
}

it.each(['candidate', 'recruiter'] as const)('keeps an explicit public-home link on the landing page after reload for %s', async role => {
  vi.spyOn(api, 'me').mockResolvedValue({ id: 777, role, full_name: 'Synthetic Account', email: 'synthetic@example.test' })
  window.history.replaceState({}, '', '/#enter-home')
  render(<App />)
  expect(await screen.findByRole('heading', { name: 'Join ambitious AI and engineering teams.' })).toBeVisible()
  expect(document.querySelector('.app-shell')).toBeNull()
})

it('returns a blocked recruiter to public home without clearing their account', async () => {
  vi.stubEnv('VITE_CANDIDATE_ONLY', 'true')
  vi.spyOn(api, 'me').mockResolvedValue({ id: 777, role: 'recruiter', full_name: 'Synthetic Recruiter', email: 'synthetic@example.test' })
  const logout = vi.spyOn(api, 'logout')
  window.history.replaceState({}, '', '/recruiter')
  await act(async () => { render(<App />) })
  fireEvent.click(await screen.findByRole('button', { name: 'Return to Enter' }))
  expect(await screen.findByRole('heading', { name: 'Join ambitious AI and engineering teams.' })).toBeVisible()
  expect(logout).not.toHaveBeenCalled()
})

it('returns from email-verification errors to the public landing page', async () => {
  vi.spyOn(api, 'me').mockResolvedValue({ id: 777, role: 'candidate', full_name: 'Synthetic Candidate', email: 'synthetic@example.test' })
  vi.spyOn(api, 'verifyEmail').mockRejectedValue(new Error('Synthetic expired link'))
  window.history.replaceState({}, '', '/?verify-email=synthetic-invalid')
  await act(async () => { render(<App />) })
  fireEvent.click(await screen.findByRole('link', { name: 'Return to Enter' }))
  expect(await screen.findByRole('heading', { name: 'Join ambitious AI and engineering teams.' })).toBeVisible()
})


it('keeps the root homepage public after a candidate session loads with a saved Opportunities tab', async () => {
  vi.spyOn(api, 'me').mockResolvedValue({ id: 777, role: 'candidate', full_name: 'Synthetic Candidate', email: 'synthetic@example.test' })
  sessionStorage.setItem('enter-candidate-landing', JSON.stringify({ userId: 777, tab: 'opportunities' }))
  const logout = vi.spyOn(api, 'logout')
  window.history.replaceState({}, '', '/')
  await act(async () => { render(<App />) })
  fireEvent.pointerDown(document.body)
  expect(await screen.findByRole('heading', { name: 'Join ambitious AI and engineering teams.' })).toBeVisible()
  expect(screen.queryByRole('heading', { name: 'Find something worth building next.' })).not.toBeInTheDocument()
  expect(document.querySelector('.app-shell')).toBeNull()
  expect(logout).not.toHaveBeenCalled()
  sessionStorage.removeItem('enter-candidate-landing')
})

it('keeps exactly one framework control through repeated recruiter searches without duplicate React keys',async()=>{
 vi.spyOn(api,'me').mockResolvedValue({id:9,role:'recruiter',email:'synthetic@example.test',full_name:'Synthetic Recruiter'})
 vi.spyOn(api,'searches').mockResolvedValue([]);vi.spyOn(api,'projects').mockResolvedValue([]);vi.spyOn(api,'notifications').mockResolvedValue([])
 let historyId=0
 const create=vi.spyOn(api,'createSearch').mockImplementation(async(query,project,engineering)=>({id:++historyId,query,project:project||null,engineering,created_at:new Date().toISOString()} as Search))
 const errors=vi.spyOn(console,'error').mockImplementation(()=>{})
 vi.spyOn(apiClient,'intelligenceRequest').mockImplementation(async(path)=>path.includes('catalog')?[] as never:path.includes('execute')?{results:[],requires_verification:[]} as never:{intent_id:1,revision:1,ready:true,questions:[],criteria:{domain:'backend',signals:[],location:'',min_experience:null,max_experience:null,min_events_per_day:null,recent_months:null,preferred:'',alternative:''}} as never)
 window.history.replaceState({},'','/recruiter');render(<App/>);await screen.findByRole('heading',{name:'Who are we hiring today?'})
 for(let i=0;i<4;i++){
  fireEvent.change(screen.getByLabelText('Candidate search',{exact:true}),{target:{value:`Backend engineer ${i}`}});expect(screen.queryByRole('button',{name:'Save search'})).toBeNull();fireEvent.submit(screen.getByRole('form',{name:'Search for candidates'}));await screen.findByLabelText('Quick result filter');await waitFor(()=>expect(create).toHaveBeenCalledTimes(i+1));expect(screen.queryByRole('button',{name:'Save search'})).toBeNull();expect(document.querySelectorAll('.framework-search')).toHaveLength(1)
 }
 expect(errors.mock.calls.filter(args=>args.some(value=>String(value).includes('same key')))).toHaveLength(0)
})
it('keeps successful results available when automatic recent-history persistence fails, without retrying blindly',async()=>{
 vi.spyOn(api,'me').mockResolvedValue({id:9,role:'recruiter',email:'synthetic@example.test',full_name:'Synthetic Recruiter'});vi.spyOn(api,'searches').mockResolvedValue([]);vi.spyOn(api,'projects').mockResolvedValue([]);vi.spyOn(api,'notifications').mockResolvedValue([])
 const create=vi.spyOn(api,'createSearch').mockRejectedValue(new Error('History unavailable'))
 vi.spyOn(apiClient,'intelligenceRequest').mockImplementation(async path=>path.includes('catalog')?[] as never:path.includes('execute')?{results:[],requires_verification:[]} as never:{intent_id:1,revision:1,ready:true,questions:[],criteria:{domain:'backend',signals:[],location:'',min_experience:null,max_experience:null,min_events_per_day:null,recent_months:null,preferred:'',alternative:''}} as never)
 window.history.replaceState({},'','/recruiter');render(<App/>);await screen.findByRole('heading',{name:'Who are we hiring today?'});fireEvent.change(screen.getByLabelText('Candidate search'),{target:{value:'Backend engineer'}});fireEvent.submit(screen.getByRole('form',{name:'Search for candidates'}));await screen.findByText('Recent Searches could not be updated. Your search results are still available.');expect(screen.getByLabelText('Quick result filter')).toBeVisible();expect(screen.queryByRole('button',{name:'Save search'})).toBeNull();expect(create).toHaveBeenCalledTimes(1)
})
it('retries a rejected rate-limited history write once after the server delay',async()=>{
 vi.spyOn(api,'me').mockResolvedValue({id:9,role:'recruiter',email:'synthetic@example.test',full_name:'Synthetic Recruiter'});vi.spyOn(api,'searches').mockResolvedValue([]);vi.spyOn(api,'projects').mockResolvedValue([]);vi.spyOn(api,'notifications').mockRejectedValue(new Error('Updates unavailable'))
 const engineering={criteria:{domain:'backend'},keyword_mode:'all',stage_filter:''}
 const create=vi.spyOn(api,'createSearch').mockRejectedValueOnce(new apiClient.ApiError('Wait',429,'',10)).mockResolvedValue({id:23,query:'Backend engineer',engineering,created_at:new Date().toISOString()} as Search)
 vi.spyOn(apiClient,'intelligenceRequest').mockImplementation(async path=>path.includes('catalog')?[] as never:path.includes('execute')?{results:[],requires_verification:[]} as never:{intent_id:1,revision:1,ready:true,questions:[],criteria:{domain:'backend',signals:[],location:'',min_experience:null,max_experience:null,min_events_per_day:null,recent_months:null,preferred:'',alternative:''}} as never)
 window.history.replaceState({},'','/recruiter');render(<App/>);await screen.findByRole('heading',{name:'Who are we hiring today?'});fireEvent.change(screen.getByLabelText('Candidate search'),{target:{value:'Backend engineer'}});fireEvent.submit(screen.getByRole('form',{name:'Search for candidates'}));await screen.findByText('Recent Searches is temporarily busy. Updating automatically shortly…');expect(create).toHaveBeenCalledTimes(1)
 await waitFor(()=>expect(create).toHaveBeenCalledTimes(2));await waitFor(()=>expect(screen.queryByText(/Updating automatically shortly/)).toBeNull());fireEvent.click(screen.getByRole('button',{name:'Saved Searches'}));expect(await screen.findByRole('button',{name:/^Backend engineer/})).toBeVisible();expect(screen.queryByText('Recent projects unavailable.')).toBeNull()
})


it('hides recruiter navigation in production candidate-only mode on desktop and mobile', async () => {
  vi.stubEnv('VITE_CANDIDATE_ONLY', 'true')
  vi.spyOn(api, 'me').mockRejectedValue(new Error('Not signed in'))
  render(<App />)
  await screen.findByTestId('for-companies')
  expect(screen.queryByText('For Recruiters')).not.toBeInTheDocument()
  expect(screen.getByTestId('for-candidates')).toBeVisible()
  const mobile=screen.getByRole('navigation',{name:'Mobile navigation',hidden:true})
  expect(within(mobile).queryByRole('button',{name:'For Recruiters',hidden:true})).toBeNull()
  expect(within(mobile).getByRole('button',{name:'For Companies',hidden:true})).toBeInTheDocument()
  expect(within(mobile).getByText('For Candidates')).toBeInTheDocument()
})

it('prefills a role search prompt without automatically running a search',async()=>{
 vi.spyOn(api,'me').mockResolvedValue({id:9,role:'recruiter',email:'test@example.com',full_name:'Recruiter'})
 vi.spyOn(api,'searches').mockResolvedValue([])
 vi.spyOn(api,'projects').mockResolvedValue([])
 vi.spyOn(api,'notifications').mockResolvedValue([])
 const create=vi.spyOn(api,'createSearch')
 const prompt='Find candidates for Backend Engineer · with Python · 4–8 years of experience'
 window.history.replaceState({},'',`/recruiter?q=${encodeURIComponent(prompt)}`)
 render(<App/>);expect(await screen.findByRole('textbox',{name:'Candidate search'})).toHaveValue(prompt)
 expect(create).not.toHaveBeenCalled()
 fireEvent.change(screen.getByRole('textbox',{name:'Candidate search'}),{target:{value:'Edited role search'}})
 expect(screen.getByRole('textbox',{name:'Candidate search'})).toHaveValue('Edited role search')
})
it('uses the approved mandate handoff for its prefilled prompt and keeps edited searches editable',async()=>{
 vi.spyOn(api,'me').mockResolvedValue({id:9,role:'recruiter',email:'synthetic@example.test',full_name:'Synthetic Recruiter'});
 vi.spyOn(api,'searches').mockResolvedValue([]);vi.spyOn(api,'projects').mockResolvedValue([]);vi.spyOn(api,'notifications').mockResolvedValue([]);
 vi.spyOn(api,'createSearch').mockImplementation(async(query,project,engineering)=>({id:23,query,project:project||null,engineering,created_at:new Date().toISOString()} as Search));
 const intelligence=vi.spyOn(apiClient,'intelligenceRequest').mockImplementation(async path=>{
  if(path==='/positions/16/')return {title:'Vice President, Data Engineering',status:'open',workspace:{company:{name:'MPL'}}} as never;
  if(path==='/positions/16/pipeline/')return {candidates:[],stages:[]} as never;
  if(path.includes('catalog'))return [] as never;
  if(path.includes('execute'))return {results:[],requires_verification:[]} as never;
  return {intent_id:1,revision:1,ready:true,questions:[],criteria:{domain:'',signals:[],location:'',min_experience:'12',max_experience:null,min_events_per_day:null,recent_months:null,preferred:'',alternative:''}} as never;
 });
 const prompt='Find candidates for Vice President, Data Engineering — Local verification';
 window.history.replaceState({},'',`/recruiter?source_role=16&q=${encodeURIComponent(prompt)}`);render(<App/>);
 await screen.findByLabelText('Quick result filter');
 const initial=intelligence.mock.calls.find(([path])=>path.includes('interpret'))!;
 expect(JSON.parse(String(initial[1]?.body))).toEqual({query:prompt,source_role:16});
 fireEvent.change(screen.getByLabelText('Candidate search'),{target:{value:'Python with 8 years experience'}});fireEvent.submit(screen.getByRole('form',{name:'Search for candidates'}));
 await waitFor(()=>expect(intelligence.mock.calls.filter(([path])=>path.includes('interpret'))).toHaveLength(2));
 const edited=intelligence.mock.calls.filter(([path])=>path.includes('interpret'))[1];
 expect(JSON.parse(String(edited[1]?.body))).toEqual({query:'Python with 8 years experience'});
 fireEvent.click(screen.getByRole('button',{name:'Search'}));
 await waitFor(()=>expect(screen.queryByRole('region',{name:'Primary Role search context'})).toBeNull());
 expect(window.location.search).toBe('');
})

it('does not render recruiter workspace for a candidate visiting a recruiter URL',async()=>{
 const candidate={id:812,role:'candidate',email:'candidate@example.test',full_name:'Synthetic Candidate'} as const
 vi.spyOn(api,'me').mockResolvedValue(candidate)
 vi.spyOn(api,'googleConfig').mockResolvedValue({enabled:true})
 const searches=vi.spyOn(api,'searches')
 window.history.replaceState({},'','/recruiter')
 render(<App/>)
 expect(await screen.findByRole('heading',{name:'Welcome back'})).toBeVisible()
 expect(screen.queryByRole('heading',{name:'Who are we hiring today?'})).not.toBeInTheDocument()
 expect(searches).not.toHaveBeenCalled()
})
