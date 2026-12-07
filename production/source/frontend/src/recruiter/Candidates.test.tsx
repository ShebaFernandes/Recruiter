import '@testing-library/jest-dom/vitest'
import {afterEach,beforeEach,expect,it,vi} from 'vitest'
import {cleanup,fireEvent,render,screen,within,waitFor} from '@testing-library/react'
import {ApiError,intelligenceRequest} from '../api'
import {Candidates} from './Candidates'
vi.mock('../api',async()=>({...await vi.importActual<typeof import('../api')>('../api'),intelligenceRequest:vi.fn()}))
vi.mock('../EngineeringIntelligence',()=>({default:()=> <p>Existing evidence panel</p>}))
const empty={results:[],count:0,next:null,previous:null},candidate={id:42,full_name:'Synthetic Engineer',headline:'Backend Engineer',current_company:'Synthetic Systems',location:'Bengaluru',skills:['Python'],total_experience:'5',notice_period_days:30}
const detail={candidate,resume_versions:[],projects:[{id:8,name:'Synthetic Hiring',stage_label:'Screened',status:'active'}],ownership:{status:'not_established',revision:0}}
let user=100
beforeEach(()=>{user++;vi.mocked(intelligenceRequest).mockImplementation(async path=>path==='/auth/me/'?{id:user,full_name:'Synthetic Recruiter'} as never:path==='/projects/'?[{id:8,name:'Synthetic Hiring'}] as never:path==='/projects/8/'?{project:{id:8},candidates:[{candidate}]} as never:path==='/candidates/42/360/'?detail as never:empty as never)})
afterEach(()=>{cleanup();vi.resetAllMocks()})
async function choose(){fireEvent.change(screen.getByLabelText('Candidate list'),{target:{value:'projects'}});await screen.findByRole('option',{name:'Synthetic Hiring'});fireEvent.change(screen.getByLabelText('Candidate list project'),{target:{value:'8'}});fireEvent.click(await screen.findByRole('button',{name:/Synthetic Engineer/}));await screen.findByRole('heading',{name:'Synthetic Engineer'})}
it('does not fetch a global candidate directory or run a search on default load',async()=>{
 render(<Candidates onInterview={vi.fn()}/>);await screen.findByText('Open a candidate from Search or a project to see them here.');expect(screen.getByRole('option',{name:'My Candidates · unavailable'})).toBeDisabled();expect(screen.queryByLabelText('Candidate ID')).toBeNull();expect(vi.mocked(intelligenceRequest).mock.calls.some(([p])=>p==='/intelligence/search/execute/'||p==='/intelligence/candidates/'||p.includes('/360/'))).toBe(false)
})
it('loads only the chosen authorised project and preserves the four detail areas',async()=>{
 render(<Candidates onInterview={vi.fn()}/>);await choose();expect(screen.getAllByRole('tab').map(n=>n.textContent)).toEqual(['Profile','Evaluation','Hiring History','Notes & Activity']);expect(vi.mocked(intelligenceRequest).mock.calls.some(([p])=>p.includes('/download/')||p==='/candidate/profile/')).toBe(false)
})
it('fails closed on a revoked profile and hides the stale project-list entry',async()=>{
 const original=vi.mocked(intelligenceRequest).getMockImplementation()!;vi.mocked(intelligenceRequest).mockImplementation(async(path,...args)=>{if(path==='/candidates/42/360/')throw new ApiError('Profile unavailable.',404);return original(path,...args)})
 render(<Candidates onInterview={vi.fn()}/>);fireEvent.change(screen.getByLabelText('Candidate list'),{target:{value:'projects'}});await screen.findByRole('option',{name:'Synthetic Hiring'});fireEvent.change(screen.getByLabelText('Candidate list project'),{target:{value:'8'}});fireEvent.click(await screen.findByRole('button',{name:/Synthetic Engineer/}));expect(await screen.findByRole('alert')).toHaveTextContent('Profile unavailable.');expect(screen.queryByRole('tab')).toBeNull();expect(screen.queryByRole('button',{name:'Add Note'})).toBeNull();expect(screen.queryByRole('button',{name:/Synthetic Engineer/})).toBeNull()
})
it('keeps note creation contextual, project names readable and unsaved changes protected',async()=>{
 render(<Candidates initialId={42} onInterview={vi.fn()}/>);fireEvent.click(await screen.findByRole('button',{name:'Add Note'}));const form=screen.getByRole('form',{name:'Add recruiter note'});fireEvent.click(screen.getByText('Visibility & project (optional)'));expect(within(form).getByRole('option',{name:'Synthetic Hiring'})).toHaveValue('8');fireEvent.change(within(form).getByLabelText('Note',{exact:true}),{target:{value:'Synthetic unsaved note'}});fireEvent.click(screen.getByRole('tab',{name:'Evaluation'}));await waitFor(()=>expect(screen.getByRole('alert')).toHaveTextContent('Save or discard'));expect(screen.getByRole('tab',{name:'Profile'})).toHaveAttribute('aria-selected','true')
})
it('preserves different resume records with the same filename and hides only repeated IDs',async()=>{
 const original=vi.mocked(intelligenceRequest).getMockImplementation()!;const resumes=[{id:1,version:1,original_name:'same.pdf',uploaded_at:'2026-01-01T10:00:00Z'},{id:2,version:2,original_name:'same.pdf',uploaded_at:'2026-02-01T10:00:00Z'}]
 vi.mocked(intelligenceRequest).mockImplementation(async(path,...args)=>path==='/candidates/42/360/'?{...detail,resume_versions:[resumes[0],resumes[1],resumes[1]]} as never:original(path,...args))
 render(<Candidates initialId={42} onInterview={vi.fn()}/>);await screen.findByRole('heading',{name:'Synthetic Engineer'});expect(screen.getByText(/Version 2 ·/)).toBeVisible();fireEvent.click(screen.getByText('Earlier resume versions (1)'));expect(screen.getAllByRole('button',{name:'Download permitted resume'})).toHaveLength(2);expect(resumes).toHaveLength(2);expect(vi.mocked(intelligenceRequest).mock.calls.some(([,o])=>['DELETE','PATCH'].includes(o?.method||''))).toBe(false)
})
