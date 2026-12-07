import {cleanup,fireEvent,render,screen,waitFor,within} from '@testing-library/react'
import '@testing-library/jest-dom/vitest'
import {afterEach,beforeEach,expect,it,vi} from 'vitest'
import {intelligenceRequest} from '../api'
import {Positions} from './Positions'
import type {Role,RolePipeline} from './roleTypes'
vi.mock('../api',async original=>({...await original<typeof import('../api')>(),intelligenceRequest:vi.fn()}))
const team=[{id:1,name:'Synthetic Recruiter One',role:'Lead recruiter',assigned_at:'2026-11-01T10:00:00Z'},{id:2,name:'Synthetic Recruiter Two',role:'Recruiter',assigned_at:'2026-11-02T10:00:00Z'}]
const role={id:7,title:'Synthetic Backend Engineer',company:1,status:'open',priority:'high',openings:2,location:'Bengaluru',work_model:'hybrid',experience_min:'4',experience_max:'8',compensation_max_lpa:'45',must_have_skills:['Python'],preferred_skills:['Go'],technology_stack:['PostgreSQL'],domain_requirements:['Payments'],screening_questions:['Describe production ownership.'],interview_process:['Assessment','Technical Round','Final Discussion'],hiring_details:{notice_period:'30 days',employment_type:'Full time',responsibilities:'Build reliable services.'},pipeline_counts:{submitted:3,interviews:1,offers:0,joined:0},workspace:{can_manage:false,can_download_jd:false,approved_version:1,project:9,team,company:{id:1,name:'Synthetic Systems',description:'Synthetic product company.',industry:'Software',website:'https://example.test',linkedin:'https://www.linkedin.com/company/synthetic-test',headquarters:'Bengaluru',funding_status:'Series A',office_locations:['Bengaluru'],working_days:'5',products:[],notes:''},poc:{name:'Synthetic POC',designation:'Hiring manager',email:'poc@example.test',phone:'1234567890'}}} as unknown as Role
const empty={count:0,results:[],next:null,previous:null}
const pipeline:RolePipeline={project:9,can_move:true,rejection_reasons:{reason_not_provided:'Reason not provided'},stages:[{key:'sourced',stage:'sourced',label:'Sourced'},{key:'contacted',stage:'contacted',label:'Screening'},{key:'screened',stage:'screened',label:'Qualified'},{key:'submitted',stage:'submitted',label:'Submitted to Client'},{key:'client_review',stage:'client_review',label:'Client Shortlisted'},{key:'round:a',stage:'interview',label:'Assessment'},{key:'round:b',stage:'interview',label:'Technical Round'}],candidates:[{id:1,candidate_id:4,name:'Synthetic Candidate',headline:'Backend engineer',experience:'5',stage:'sourced',step:'sourced',revision:1,recruiter:'Synthetic Recruiter One',updated_at:'2026-11-20T10:00:00Z',next_interview:null,screened:false,profile:{id:4}}]}

let current:RolePipeline
const feedbackItem={id:'submission-4',candidate:4,candidate_name:'Synthetic Candidate',round:null,label:'Profile submission',status:'pending',decision:'',text:'',date:null,actor:'',stage:'submitted',step:'submitted',revision:4,interviewers:[]}
afterEach(()=>{cleanup();vi.restoreAllMocks()})
beforeEach(()=>{
 window.history.replaceState({},'','/recruiter/positions');current=structuredClone(pipeline)
 vi.mocked(intelligenceRequest).mockReset();vi.mocked(intelligenceRequest).mockImplementation(async(path,options)=>{
  if(path==='/positions/')return {...empty,results:[role,{...role,id:8,status:'closed',title:'Closed role'}]} as never
  if(path.startsWith('/positions/7/submission-eligibility/'))return {eligible:true,issues:[],warnings:['Review suitability.']} as never
  if(path==='/positions/7/')return role as never
  if(path==='/positions/7/pipeline/')return structuredClone(current) as never
  if(path==='/positions/7/pipeline/4/'&&options?.method==='PATCH'){
   const body=JSON.parse(String(options.body));current.candidates=current.candidates.map(candidate=>({...candidate,stage:body.step,step:body.step,revision:candidate.revision+1}));return {} as never
  }
  if(path==='/positions/7/feedback/')return {items:[feedbackItem]} as never
  if(path==='/positions/7/timeline/')return {events:[]} as never
  return empty as never
 })
})
const open=async()=>{fireEvent.click(await screen.findByRole('button',{name:/Synthetic Backend Engineer/}));await screen.findByRole('tab',{name:'Feedback & Activity'})}
const sourceBoard=async()=>{fireEvent.click(screen.getByRole('tab',{name:'Pipeline'}));fireEvent.change(await screen.findByLabelText('Filter pipeline stages'),{target:{value:'all'}});await screen.findByText('Synthetic Candidate')}
const startScreen=async(name='Synthetic Candidate')=>{fireEvent.click(await screen.findByRole('button',{name:`Start Screening — ${name}`}));await screen.findByLabelText('Relevant experience')}
it('preserves the approved landing layout and backend filters',async()=>{
 render(<Positions/>);await screen.findByRole('button',{name:/Synthetic Backend Engineer/});expect(screen.queryByRole('button',{name:/Closed role.*Synthetic Systems/})).toBeNull();expect(screen.queryByText('New Position')).toBeNull();expect(screen.queryByText('Manage in Admin')).toBeNull();fireEvent.change(screen.getByLabelText('Filter priority'),{target:{value:'normal'}});expect(screen.queryByRole('button',{name:/Synthetic Backend Engineer/})).toBeNull();expect(screen.getByLabelText('Mandate status').querySelectorAll('button')).toHaveLength(2);expect(screen.queryByRole('button',{name:'On hold'})).toBeNull();fireEvent.click(screen.getByRole('button',{name:'Closed'}));fireEvent.change(screen.getByLabelText('Filter priority'),{target:{value:'all'}});expect(screen.getByRole('button',{name:/Closed role.*Synthetic Systems/})).toBeVisible()
})
it('keeps concise manual overview and the four role sections',async()=>{
 render(<Positions/>);await open();expect(screen.getAllByRole('tab').map(tab=>tab.textContent)).toEqual(['Hiring Overview','Screening','Pipeline','Feedback & Activity']);expect(screen.queryByRole('link',{name:'Search Candidates'})).toBeNull();expect(screen.getByRole('link',{name:'Website'})).toHaveAttribute('href','https://example.test/');expect(screen.queryByText('Company & position contacts')).toBeNull();expect(screen.queryByText('Full job description')).toBeNull();expect(screen.queryByText('Edit hiring priority')).toBeNull()
})
it('keeps the shared board with configured rounds and accessible movement',async()=>{
 render(<Positions/>);await open();fireEvent.click(screen.getByRole('tab',{name:'Pipeline'}));expect(await screen.findByRole('region',{name:'R2 — Technical Round stage'})).toBeVisible();expect(screen.queryByRole('button',{name:'List'})).toBeNull();expect(screen.getByRole('region',{name:'Sourced stage'})).toBeVisible();await sourceBoard();fireEvent.click(screen.getByRole('button',{name:'Actions for Synthetic Candidate'}));fireEvent.click(screen.getByRole('button',{name:'Move candidate / record outcome'}));fireEvent.change(screen.getByLabelText('Destination stage'),{target:{value:'contacted'}});fireEvent.change(screen.getByLabelText('Reason / review notes'),{target:{value:'Started screening the candidate.'}});fireEvent.submit(screen.getByRole('form',{name:'Confirm candidate stage'}));await waitFor(()=>expect(current.candidates[0].step).toBe('contacted'))
})
it('retains candidate state and errors when a move is rejected',async()=>{
 const original=vi.mocked(intelligenceRequest).getMockImplementation()!;vi.mocked(intelligenceRequest).mockImplementation(async(path,options)=>{if(options?.method==='PATCH')throw new Error('Stage changed. Refresh and retry.');return original(path,options)})
 render(<Positions/>);await open();await sourceBoard();fireEvent.click(screen.getByRole('button',{name:'Actions for Synthetic Candidate'}));fireEvent.click(screen.getByRole('button',{name:'Move candidate / record outcome'}));fireEvent.change(screen.getByLabelText('Destination stage'),{target:{value:'contacted'}});fireEvent.change(screen.getByLabelText('Reason / review notes'),{target:{value:'Started screening the candidate.'}});fireEvent.submit(screen.getByRole('form',{name:'Confirm candidate stage'}));expect(await screen.findByRole('alert')).toHaveTextContent('Stage changed');expect(within(screen.getByRole('region',{name:'Sourced stage'})).getByText('Synthetic Candidate')).toBeVisible()
})
it('shows candidate rows instead of empty search and selection inputs',async()=>{
 render(<Positions/>);await open();fireEvent.click(screen.getByRole('tab',{name:'Screening'}));expect(await screen.findByRole('button',{name:'Start Screening — Synthetic Candidate'})).toBeVisible();expect(screen.queryByLabelText('Screening candidate')).toBeNull();expect(screen.queryByLabelText('Search screening candidates')).toBeNull();await startScreen();expect(screen.getByRole('dialog',{name:'Screening · Synthetic Candidate'})).toBeVisible();expect(screen.getByLabelText('Describe production ownership.')).toBeVisible();expect(current.candidates[0].step).toBe('contacted')
})
it('keeps only the header Search Candidates link in Screening',async()=>{
 current.candidates=[];render(<Positions/>);await open();fireEvent.click(screen.getByRole('tab',{name:'Screening'}));expect(await screen.findByText('No candidates to screen yet')).toBeVisible();const searchLink=screen.getByRole('link',{name:'Search Candidates'});const searchUrl=new URL(searchLink.getAttribute('href')!,'http://localhost');expect(searchUrl.pathname).toBe('/recruiter');expect(searchUrl.searchParams.get('source_role')).toBe('7');expect(searchUrl.searchParams.get('q')).toContain('Synthetic Backend Engineer');expect(searchUrl.searchParams.get('q')).not.toContain('Python, PostgreSQL');expect(searchUrl.searchParams.get('q')).toContain('4–8 years');expect(searchUrl.searchParams.get('q')).toContain('Bengaluru');expect(screen.getByRole('link',{name:'Search Candidates'}).closest('header')).toHaveClass('role-workspace-heading');expect(screen.queryByRole('textbox',{name:'Find existing candidate'})).toBeNull();expect(screen.queryByRole('dialog',{name:'Search candidates'})).toBeNull()
})
it('reuses profile data and saved mandate-specific answers',async()=>{
 const original=vi.mocked(intelligenceRequest).getMockImplementation()!;vi.mocked(intelligenceRequest).mockImplementation(async(path,...args)=>path==='/candidates/4/360/'?{candidate:{current_salary_lpa:'25.00',notice_period_days:30,total_experience:'5.0'}} as never:path.startsWith('/projects/9/candidates/4/recruitment-history/')?{results:[{id:1,kind:'screening',happened_at:'2026-11-20T10:00:00Z',payload:{summary:'Saved recruiter notes.',outcome:'advance',answers:[{question:'Expected compensation',answer:'₹35 LPA'},{question:'Describe production ownership.',answer:'Owned payments API.'}]}}]} as never:original(path,...args))
 render(<Positions/>);await open();fireEvent.click(screen.getByRole('tab',{name:'Screening'}));await startScreen();expect(screen.getByLabelText('Current compensation')).toHaveValue('₹25 LPA');expect(screen.getByLabelText('Notice period')).toHaveValue('30 days');expect(screen.getByLabelText('Expected compensation')).toHaveValue('₹35 LPA');expect(screen.getByLabelText('Describe production ownership.')).toHaveValue('Owned payments API.')
})
it('saves a screening decision and qualified stage through the same command',async()=>{
 render(<Positions/>);await open();fireEvent.click(screen.getByRole('tab',{name:'Screening'}));await startScreen();fireEvent.change(screen.getByLabelText('Screening summary'),{target:{value:'Qualified through the approved role requirements.'}});fireEvent.change(screen.getByLabelText('Screening outcome'),{target:{value:'advance'}});fireEvent.submit(screen.getByRole('form',{name:'Record candidate screening'}));await waitFor(()=>expect(vi.mocked(intelligenceRequest).mock.calls.some(([,options])=>options?.method==='PATCH'&&JSON.parse(String(options.body)).history?.kind==='screening'&&JSON.parse(String(options.body)).step==='screened')).toBe(true))
})
it('keeps drafts when the screening panel closes and reopens',async()=>{
 vi.spyOn(window,'confirm').mockReturnValue(true);render(<Positions/>);await open();fireEvent.click(screen.getByRole('tab',{name:'Screening'}));await startScreen();fireEvent.change(screen.getByLabelText('Relevant experience'),{target:{value:'Unsaved candidate-specific response.'}});fireEvent.click(screen.getByRole('button',{name:'Close screening · synthetic candidate'}));fireEvent.click(await screen.findByRole('button',{name:'Continue Screening — Synthetic Candidate'}));expect(await screen.findByLabelText('Relevant experience')).toHaveValue('Unsaved candidate-specific response.')
})
it('retains unfinished screening during a successful focus refresh and removes revoked roles',async()=>{
 render(<Positions/>);await open();fireEvent.click(screen.getByRole('tab',{name:'Screening'}));await startScreen();fireEvent.change(screen.getByLabelText('Relevant experience'),{target:{value:'Keep this unfinished response.'}});fireEvent(window,new Event('focus'));await waitFor(()=>expect(vi.mocked(intelligenceRequest).mock.calls.filter(([path])=>path==='/positions/7/').length).toBeGreaterThan(1));expect(screen.getByLabelText('Relevant experience')).toHaveValue('Keep this unfinished response.');const original=vi.mocked(intelligenceRequest).getMockImplementation()!;vi.mocked(intelligenceRequest).mockImplementation(async(path,...args)=>{if(path==='/positions/7/')throw new Error('No longer assigned.');return original(path,...args)});fireEvent(window,new Event('focus'));expect(await screen.findByRole('heading',{name:'Mandate unavailable'})).toBeVisible()
})
it('defaults to the shared board and filters recruiter ownership',async()=>{
 current.current_recruiter=2;current.candidates[0].assigned_recruiter=1;render(<Positions/>);await open();await sourceBoard();fireEvent.change(screen.getByLabelText('Filter recruiter'),{target:{value:'mine'}});expect(screen.queryByText('Synthetic Candidate')).toBeNull();fireEvent.change(screen.getByLabelText('Filter recruiter'),{target:{value:'all'}});expect(screen.getByText('Synthetic Candidate')).toBeVisible();fireEvent.click(screen.getByRole('button',{name:'Actions for Synthetic Candidate'}));expect(screen.getByRole('button',{name:'Record screening'})).toBeVisible();expect(screen.queryByRole('button',{name:'Record feedback'})).toBeNull()
})
it('records contextual client feedback without selecting the same candidate or mandate again',async()=>{
 current.candidates[0]={...current.candidates[0],stage:'submitted',step:'submitted',revision:4};render(<Positions/>);await open();await sourceBoard();fireEvent.click(screen.getByRole('button',{name:'Actions for Synthetic Candidate'}));fireEvent.click(screen.getByRole('button',{name:'Record feedback'}));await screen.findByRole('form',{name:'Record client decision'});expect(screen.queryByLabelText('Candidate')).toBeNull();expect(screen.queryByLabelText('Company')).toBeNull();fireEvent.change(screen.getByLabelText('Client decision'),{target:{value:'selected'}});fireEvent.change(screen.getByLabelText('Feedback comments'),{target:{value:'Client requested a technical discussion.'}});fireEvent.click(screen.getByLabelText(/Also move from/));fireEvent.submit(screen.getByRole('form',{name:'Record client decision'}));await waitFor(()=>expect(vi.mocked(intelligenceRequest).mock.calls.some(([path,options])=>path==='/positions/7/feedback/'&&options?.method==='POST'&&JSON.parse(String(options.body)).candidate===4&&JSON.parse(String(options.body)).step==='client_review')).toBe(true))
})
it('shows only Screening and the configured interview rounds in Feedback Board',async()=>{
 render(<Positions/>);await open();fireEvent.click(screen.getByRole('tab',{name:'Feedback & Activity'}));expect(await screen.findByRole('region',{name:'Hiring pipeline board'})).toBeVisible();expect(screen.getByRole('region',{name:'Screening stage'})).toBeVisible();expect(screen.getByRole('region',{name:'R1 — Assessment stage'})).toBeVisible();expect(screen.getByRole('region',{name:'R2 — Technical Round stage'})).toBeVisible();for(const name of ['Sourced','Qualified','Submitted to Client','Client Shortlisted','Pending','Selected','On Hold','Rejected','Duplicate'])expect(screen.queryByRole('heading',{name})).toBeNull();expect(screen.queryByLabelText('Filter pipeline stages')).toBeNull();expect(screen.queryByLabelText('Filter recruiter')).toBeNull();expect(screen.queryByRole('button',{name:'Add Candidate'})).toBeNull();fireEvent.click(screen.getByRole('tab',{name:'Activity Log'}));expect(await screen.findByText('No activity has been recorded for this mandate.')).toBeVisible();expect(screen.queryByRole('button',{name:'Refresh'})).toBeNull();expect(screen.queryByRole('form')).toBeNull()
})

it('does not invent interview rounds when the mandate has no configured process',async()=>{
 const original=vi.mocked(intelligenceRequest).getMockImplementation()!;vi.mocked(intelligenceRequest).mockImplementation(async(path,...args)=>path==='/positions/7/'?{...role,interview_process:[]} as never:original(path,...args));render(<Positions/>);await open();fireEvent.click(screen.getByRole('tab',{name:'Pipeline'}));expect(await screen.findByText(/Interview rounds are unconfirmed/)).toBeVisible()
})
it('reuses candidate details and the approved POC for a single submission action',async()=>{
 current.candidates[0]={...current.candidates[0],stage:'screened',step:'screened',revision:3};render(<Positions/>);await open();await sourceBoard();fireEvent.click(screen.getByRole('button',{name:'Actions for Synthetic Candidate'}));fireEvent.click(screen.getByRole('button',{name:'Prepare submission'}));expect(screen.getByLabelText('Client recipient / POC')).toHaveValue('Synthetic POC');expect(screen.queryByLabelText('Reason / review notes')).toBeNull();expect((screen.getByLabelText('Submission summary') as HTMLTextAreaElement).value).toContain('Synthetic Candidate');await waitFor(()=>expect(screen.getByRole('option',{name:'Submitted'})).not.toBeDisabled());fireEvent.click(screen.getByLabelText('I reviewed the suitability warnings and shared this profile manually with the client.'));fireEvent.submit(screen.getByRole('form',{name:'Record manual client submission'}));await waitFor(()=>expect(vi.mocked(intelligenceRequest).mock.calls.some(([path,options])=>path==='/positions/7/pipeline/4/'&&options?.method==='PATCH'&&JSON.parse(String(options.body)).history?.kind==='submission'&&JSON.parse(String(options.body)).history.details.summary.includes('Synthetic Candidate'))).toBe(true))
})
it('reuses profile compensation for equivalent approved CTC questions without duplicate fields',async()=>{
 const original=vi.mocked(intelligenceRequest).getMockImplementation()!;vi.mocked(intelligenceRequest).mockImplementation(async(path,...args)=>path==='/positions/7/'?{...role,screening_questions:['Current CTC','Expected CTC']} as never:path==='/candidates/4/360/'?{candidate:{current_salary_lpa:25,expected_salary_lpa:35}} as never:original(path,...args));render(<Positions/>);await open();fireEvent.click(screen.getByRole('tab',{name:'Screening'}));await startScreen();expect(screen.getByLabelText('Current CTC')).toHaveValue('₹25 LPA');expect(screen.getByLabelText('Expected CTC')).toHaveValue('₹35 LPA');expect(screen.queryByLabelText('Current compensation')).toBeNull()
})
it('does not require a repeated written summary when a screening outcome is recorded',async()=>{
 render(<Positions/>);await open();fireEvent.click(screen.getByRole('tab',{name:'Screening'}));await startScreen();expect(screen.getByLabelText('Screening summary')).not.toBeRequired();fireEvent.change(screen.getByLabelText('Screening outcome'),{target:{value:'advance'}});fireEvent.submit(screen.getByRole('form',{name:'Record candidate screening'}));await waitFor(()=>expect(vi.mocked(intelligenceRequest).mock.calls.some(([,options])=>options?.method==='PATCH'&&JSON.parse(String(options.body)).history?.details.summary==='Recorded screening outcome: advance.')).toBe(true))
})
it('preserves drag-and-drop across the sourcing view and confirms the persisted move',async()=>{
 render(<Positions/>);await open();await sourceBoard();const store=new Map<string,string>();const dataTransfer={setData:(type:string,value:string)=>store.set(type,value),getData:(type:string)=>store.get(type)||''};const card=screen.getByText('Synthetic Candidate').closest('article')!;fireEvent.dragStart(card,{dataTransfer});const target=screen.getByRole('region',{name:'Screening stage'});fireEvent.dragOver(target,{dataTransfer});fireEvent.drop(target,{dataTransfer});expect(screen.getByLabelText('Destination stage')).toHaveValue('contacted');fireEvent.change(screen.getByLabelText('Reason / review notes'),{target:{value:'Dragged the synthetic candidate into screening.'}});fireEvent.submit(screen.getByRole('form',{name:'Confirm candidate stage'}));await waitFor(()=>expect(current.candidates[0].step).toBe('contacted'))
})

it('uses compact dropdowns and configured display numbering without changing stored rounds',async()=>{
 render(<Positions/>);await open();fireEvent.click(screen.getByRole('tab',{name:'Pipeline'}));expect(await screen.findByLabelText('Filter pipeline stages')).toHaveValue('all');expect(screen.getByLabelText('Filter recruiter')).toHaveValue('all');expect(screen.queryByRole('button',{name:'Sourcing & Screening'})).toBeNull();expect(screen.queryByRole('button',{name:'All Candidates'})).toBeNull();fireEvent.change(screen.getByLabelText('Filter pipeline stages'),{target:{value:'step:round:a'}});expect(screen.getByRole('region',{name:'R1 — Assessment stage'})).toBeVisible();expect(screen.queryByRole('region',{name:'R2 — Technical Round stage'})).toBeNull();expect(screen.queryByRole('region',{name:'Sourced stage'})).toBeNull();expect(role.interview_process).toEqual(['Assessment','Technical Round','Final Discussion'])
})
it('keeps card actions contextual and joined outcomes complete with submission history',async()=>{
 current.stages.push({key:'joined',stage:'joined',label:'Joined'});current.candidates[0]={...current.candidates[0],stage:'joined',step:'joined',screened:true};render(<Positions/>);await open();fireEvent.click(screen.getByRole('tab',{name:'Pipeline'}));await screen.findByText('Synthetic Candidate');expect(screen.getByText('Joined · Completed')).toBeVisible();expect(screen.queryByRole('button',{name:'Submission'})).toBeNull();expect(screen.queryByRole('button',{name:'Move Synthetic Candidate'})).toBeNull();fireEvent.click(screen.getByRole('button',{name:'Open recruitment details for Synthetic Candidate'}));expect(screen.getByRole('button',{name:'Submission history'})).toBeVisible();expect(screen.queryByRole('button',{name:'Move candidate / record outcome'})).toBeNull();expect(screen.queryByRole('button',{name:'Prepare submission'})).toBeNull();fireEvent.click(screen.getByRole('button',{name:'Submission history'}));expect(screen.getByRole('heading',{name:'Historical submission details'})).toBeVisible();expect(screen.queryByRole('form',{name:'Record manual client submission'})).toBeNull()
})
it('keeps context and counts visible while a background pipeline refresh is loading',async()=>{
 render(<Positions/>);await open();await sourceBoard();fireEvent.click(screen.getByRole('button',{name:'Actions for Synthetic Candidate'}));const original=vi.mocked(intelligenceRequest).getMockImplementation()!;vi.mocked(intelligenceRequest).mockImplementation((path,...args)=>path==='/positions/7/pipeline/'?new Promise(()=>{}):original(path,...args));fireEvent(window,new Event('focus'));expect(screen.queryByText('Previous stage not established')).toBeNull();expect(screen.getByRole('button',{name:'Move candidate / record outcome'})).toBeVisible();expect(screen.getByRole('region',{name:'Sourced stage'})).toBeVisible()
})
it('opens the approved JD filename in a new viewer tab without downloading from the overview',async()=>{
 const original=vi.mocked(intelligenceRequest).getMockImplementation()!
 vi.mocked(intelligenceRequest).mockImplementation(async(path,...args)=>path==='/positions/7/'?{...role,workspace:{...role.workspace,can_download_jd:true}} as never:path==='/positions/7/documents/'?{...empty,results:[{id:9,original_filename:'approved-jd.pdf',content_type:'application/pdf'}]} as never:original(path,...args))
 render(<Positions/>);await open()
 expect(await screen.findByText('approved-jd.pdf')).toBeVisible()
 const attachment=screen.getByRole('link',{name:'View approved-jd.pdf in a new tab'})
 expect(attachment).toHaveAttribute('href','/recruiter/jd?position=7&document=9')
 expect(attachment).toHaveAttribute('target','_blank')
 expect(screen.queryByRole('button',{name:'Download JD'})).toBeNull()
 expect(screen.queryByText('Extract & Continue')).toBeNull()
})
it('mirrors the Admin brief sections including additional details and renders the approved manager-entered values',async()=>{
 const original=vi.mocked(intelligenceRequest).getMockImplementation()!
 const approved={...role,hiring_preferences:'Manager notes: confirm availability.\nShare the portfolio with the client.',title:'Manager-entered position',openings:3,location:'Gurugram',work_model:'hybrid',compensation_min_lpa:'20.00',compensation_max_lpa:'25.00',technology_stack:['Ruby on Rails','PostgreSQL'],exclusions:['No production ownership'],interview_process:['HR + VP','Head of Product','Founder'],hiring_details:{company_overview:'Manager-entered company introduction.',company_website:'https://manager.example.test/',company_linkedin:'https://www.linkedin.com/company/manager-example/'}}
 vi.mocked(intelligenceRequest).mockImplementation(async(path,...args)=>path==='/positions/7/'?approved as never:original(path,...args))
 render(<Positions/>);await open()
 const brief=screen.getByRole('article',{name:'Approved hiring overview'})
 expect(within(brief).getAllByRole('heading',{level:3}).map(h=>h.textContent)).toEqual(['About the company','About the position','Interview process','Attached JD','Additional details'])
 expect(within(brief).getByText('Manager-entered company introduction.')).toBeVisible()
 expect(within(brief).getByRole('region',{name:'Additional details'})).toHaveTextContent('Manager notes: confirm availability. Share the portfolio with the client.')
 expect(within(brief).getByRole('link',{name:'Website'})).toHaveAttribute('href','https://manager.example.test/')
 const position=within(screen.getByRole('region',{name:'About the position'}))
 for(const value of ['Manager-entered position','3','Gurugram','Hybrid','₹20 LPA','₹25 LPA','Ruby on Rails','PostgreSQL','No production ownership'])expect(position.getByText(value)).toBeVisible()
 for(const round of ['HR + VP','Head of Product','Founder'])expect(within(brief).getByText(round)).toBeVisible()
})
it('opens the shared workspace as a modal and restores the directory on Escape',async()=>{
 const previousOverflow=document.body.style.overflow
 render(<Positions/>);await open()
 const dialog=screen.getByRole('dialog',{name:'Hiring mandate'})
 expect(dialog).toHaveAttribute('aria-modal','true')
 expect(within(dialog).getByRole('tab',{name:'Hiring Overview'})).toBeVisible()
 expect(document.body.style.overflow).toBe('hidden')
 expect(screen.queryByRole('textbox',{name:'Search role or company'})).toBeNull()
 fireEvent.keyDown(dialog,{key:'Escape'})
 expect(screen.queryByRole('dialog',{name:'Hiring mandate'})).toBeNull()
 expect(screen.getByRole('textbox',{name:'Search role or company'})).toBeVisible()
 expect(document.body.style.overflow).toBe(previousOverflow)
})
it('loads older screening responses across history pages',async()=>{
 const original=vi.mocked(intelligenceRequest).getMockImplementation()!
 vi.mocked(intelligenceRequest).mockImplementation(async(path,...args)=>path==='/projects/9/candidates/4/recruitment-history/?revision=0'?{count:2,results:[{id:20,kind:'round_updated',payload:{}}],next:'/api/v1/projects/9/candidates/4/recruitment-history/?page=2',previous:null} as never:path==='/projects/9/candidates/4/recruitment-history/?page=2'?{...empty,results:[{id:10,kind:'screening',payload:{outcome:'pending',summary:'Saved role-specific observations.',answers:[{question:'Describe production ownership.',answer:'Older saved answer preserved.'}]}}]} as never:original(path,...args))
 render(<Positions/>);await open();fireEvent.click(screen.getByRole('tab',{name:'Screening'}));await startScreen()
 expect(await screen.findByLabelText('Describe production ownership.')).toHaveValue('Older saved answer preserved.')
 expect(screen.getByLabelText('Screening summary')).toHaveValue('Saved role-specific observations.')
})
it('records the selected rejection reason with the role screening decision',async()=>{
 current.rejection_reasons={technical_skill_mismatch:'Technical skill mismatch',reason_not_provided:'Reason not provided'}
 render(<Positions/>);await open();fireEvent.click(screen.getByRole('tab',{name:'Screening'}));await startScreen()
 fireEvent.change(screen.getByLabelText('Screening outcome'),{target:{value:'reject'}})
 fireEvent.change(screen.getByLabelText('Rejection reason'),{target:{value:'technical_skill_mismatch'}})
 fireEvent.submit(screen.getByRole('form',{name:'Record candidate screening'}))
 await waitFor(()=>expect(vi.mocked(intelligenceRequest).mock.calls.some(([,options])=>options?.method==='PATCH'&&JSON.parse(String(options.body)).history?.details.rejection_reasons?.[0]==='technical_skill_mismatch')).toBe(true))
})
it('avoids saving an identical screening again and keeps only earlier records in history',async()=>{
 const original=vi.mocked(intelligenceRequest).getMockImplementation()!
 vi.mocked(intelligenceRequest).mockImplementation(async(path,...args)=>String(path).includes('/recruitment-history/')?{...empty,results:[{id:12,kind:'screening',happened_at:'2026-11-30T10:00:00Z',payload:{summary:'Current saved screening.',outcome:'pending',answers:[],rejection_reasons:[]}},{id:11,kind:'screening',happened_at:'2026-11-29T10:00:00Z',payload:{summary:'Earlier saved screening.',outcome:'pending',answers:[],rejection_reasons:[]}}]} as never:original(path,...args))
 render(<Positions/>);await open();fireEvent.click(screen.getByRole('tab',{name:'Screening'}));await startScreen()
 expect(screen.getByLabelText('Screening summary')).toHaveValue('Current saved screening.')
 expect(screen.getByText('Earlier screenings · 1')).toBeInTheDocument()
 expect(screen.queryByText('Recorded Screening · 2')).toBeNull()
 fireEvent.submit(screen.getByRole('form',{name:'Record candidate screening'}))
 expect(await screen.findByRole('alert')).toHaveTextContent('No changes to save.')
 expect(vi.mocked(intelligenceRequest).mock.calls.some(([,options])=>options?.method==='POST'||(options?.method==='PATCH'&&JSON.parse(String(options.body)).history?.kind==='screening'))).toBe(false)
})
it('shows essential stages and retains populated secondary outcomes without empty extra columns',async()=>{
 current.stages.push({key:'on_hold',stage:'on_hold',label:'On hold'},{key:'withdrawn',stage:'withdrawn',label:'Withdrawn'},{key:'placement_closed',stage:'placement_closed',label:'Placement closed'})
 current.candidates.push({...current.candidates[0],id:2,candidate_id:5,name:'Candidate on hold',stage:'on_hold',step:'on_hold'})
 render(<Positions/>);await open();fireEvent.click(screen.getByRole('tab',{name:'Pipeline'}))
 expect(await screen.findByRole('region',{name:'Qualified stage'})).toBeVisible()
 expect(screen.getByRole('region',{name:'Submitted to Client stage'})).toBeVisible()
 expect(screen.getByRole('region',{name:'Client Shortlisted stage'})).toBeVisible()
 expect(screen.getByRole('region',{name:'On hold stage'})).toHaveTextContent('Candidate on hold')
 expect(screen.queryByRole('region',{name:'Withdrawn stage'})).toBeNull()
 expect(screen.queryByRole('region',{name:'Placement closed stage'})).toBeNull()
})
it('keeps the stage dropdown only in Pipeline and lists actual configured stages',async()=>{
 render(<Positions/>);await open();fireEvent.click(screen.getByRole('tab',{name:'Feedback & Activity'}))
 await screen.findByRole('region',{name:'Hiring pipeline board'})
 expect(screen.queryByLabelText('Filter pipeline stages')).toBeNull()
 fireEvent.click(screen.getByRole('tab',{name:'Pipeline'}))
 const filter=await screen.findByLabelText('Filter pipeline stages')
 expect(within(filter).getAllByRole('option').map(option=>option.textContent)).toEqual(['All stages','Sourced','Screening','Qualified','Submitted to Client','Client Shortlisted','R1 — Assessment','R2 — Technical Round'])
 fireEvent.change(filter,{target:{value:'step:round:b'}})
 expect(screen.getByRole('region',{name:'R2 — Technical Round stage'})).toBeVisible()
 expect(screen.queryByRole('region',{name:'Screening stage'})).toBeNull()
})


it('always advances a Qualified screening even when the optional outcome checkbox was cleared',async()=>{
 render(<Positions/>);await open();fireEvent.click(screen.getByRole('tab',{name:'Screening'}));await startScreen();fireEvent.click(screen.getByLabelText('Apply the screening outcome to the pipeline'));fireEvent.change(screen.getByLabelText('Describe production ownership.'),{target:{value:'Owns the production payments service.'}});fireEvent.change(screen.getByLabelText('Screening outcome'),{target:{value:'advance'}});fireEvent.submit(screen.getByRole('form',{name:'Record candidate screening'}));await waitFor(()=>expect(vi.mocked(intelligenceRequest).mock.calls.some(([path,options])=>path==='/positions/7/pipeline/4/'&&options?.method==='PATCH'&&JSON.parse(String(options.body)).step==='screened'&&JSON.parse(String(options.body)).history.details.answers.some((answer:{question:string;answer:string})=>answer.answer==='Owns the production payments service.'))).toBe(true))
})
it('saves edited answers for an already Qualified candidate without a redundant stage move',async()=>{
 current.candidates[0]={...current.candidates[0],stage:'screened',step:'screened',screened:true};render(<Positions/>);await open();fireEvent.click(screen.getByRole('tab',{name:'Screening'}));fireEvent.click(await screen.findByRole('button',{name:'View Screening — Synthetic Candidate'}));await screen.findByLabelText('Screening outcome');fireEvent.change(screen.getByLabelText('Screening outcome'),{target:{value:'advance'}});fireEvent.change(screen.getByLabelText('Screening summary'),{target:{value:'Updated screening details stay saved.'}});fireEvent.submit(screen.getByRole('form',{name:'Record candidate screening'}));await waitFor(()=>expect(vi.mocked(intelligenceRequest).mock.calls.some(([path,options])=>path==='/projects/9/candidates/4/recruitment-history/'&&options?.method==='POST'&&JSON.parse(String(options.body)).details.summary==='Updated screening details stay saved.')).toBe(true))
})

it('automatically moves a Qualified candidate when recording a manual client submission',async()=>{
 current.candidates[0]={...current.candidates[0],stage:'screened',step:'screened',revision:3};render(<Positions/>);await open();await sourceBoard();fireEvent.click(screen.getByRole('button',{name:'Actions for Synthetic Candidate'}));fireEvent.click(screen.getByRole('button',{name:'Prepare submission'}));expect(screen.queryByLabelText('Also move to Submitted to Client')).toBeNull();fireEvent.change(screen.getByLabelText('Submission notes (optional)'),{target:{value:'Shared resume and screening summary with the hiring manager.'}});await waitFor(()=>expect(screen.getByRole('option',{name:'Submitted'})).not.toBeDisabled());fireEvent.click(screen.getByLabelText('I reviewed the suitability warnings and shared this profile manually with the client.'));fireEvent.submit(screen.getByRole('form',{name:'Record manual client submission'}));await waitFor(()=>expect(vi.mocked(intelligenceRequest).mock.calls.some(([path,options])=>path==='/positions/7/pipeline/4/'&&options?.method==='PATCH'&&JSON.parse(String(options.body)).step==='submitted'&&JSON.parse(String(options.body)).history.details.recipient==='Synthetic POC'&&JSON.parse(String(options.body)).history.details.summary==='Shared resume and screening summary with the hiring manager.')).toBe(true))
})

it('passes the saved next action and optional follow-up date through the screening command',async()=>{
 render(<Positions/>);await open();fireEvent.click(screen.getByRole('tab',{name:'Screening'}));await startScreen();fireEvent.click(screen.getByText('More candidate details'));fireEvent.change(screen.getByLabelText('Next action'),{target:{value:'Confirm candidate availability'}});fireEvent.change(screen.getByLabelText('Create follow-up · due date (optional)'),{target:{value:'2026-12-03T10:00'}});fireEvent.change(screen.getByLabelText('Screening summary'),{target:{value:'Synthetic screening call completed.'}});fireEvent.submit(screen.getByRole('form',{name:'Record candidate screening'}));await waitFor(()=>expect(vi.mocked(intelligenceRequest).mock.calls.some(([,options])=>options?.method==='POST'&&JSON.parse(String(options.body)).followup_due_at&&JSON.parse(String(options.body)).details.next_action==='Confirm candidate availability')).toBe(true))
})
