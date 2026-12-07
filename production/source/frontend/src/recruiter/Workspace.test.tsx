import '@testing-library/jest-dom/vitest'
import {afterEach,expect,it,vi} from 'vitest'
import {act,cleanup,fireEvent,render,screen,waitFor,within} from '@testing-library/react'
import {ApiError,intelligenceRequest} from '../api'
import {Companies} from './Directory'
import {Imports} from './Imports'
import {Tasks} from './Tasks'
import {Candidates} from './Candidates'
import {all,localPath} from './client'
import {ActionForm} from './ui'
vi.mock('../api',async()=>{const original=await vi.importActual<typeof import('../api')>('../api');return {...original,intelligenceRequest:vi.fn()}})
vi.mock('../EngineeringIntelligence',()=>({default:()=>null}))
afterEach(()=>{cleanup();vi.resetAllMocks()})
const page={results:[],count:0,next:null,previous:null}
it('follows server pagination and only returns an API-relative page path',async()=>{vi.mocked(intelligenceRequest).mockResolvedValueOnce({...page,results:[{id:1}],next:'http://127.0.0.1:8010/api/v1/companies/?page=2'}).mockResolvedValueOnce({...page,results:[{id:2}]});expect(await all('/companies/')).toEqual([{id:1},{id:2}]);expect(intelligenceRequest).toHaveBeenLastCalledWith('/companies/?page=2',expect.anything());expect(()=>localPath('https://other.test/not-api')).toThrow()})
it('does not load commercial details without an explicit request',async()=>{vi.mocked(intelligenceRequest).mockImplementation(async path=>path==='/recruiter/companies/1/workspace/'?{id:1,name:'Synthetic Co',mandates:[],members:[],submissions:[],feedback:[],interviews:[],placements:[]} as never:{...page,results:path==='/recruiter/companies/'?[{id:1,name:'Synthetic Co'}]:[]} as never);render(<Companies/>);fireEvent.click(await screen.findByRole('button',{name:/Synthetic Co/}));await screen.findByRole('heading',{name:'Synthetic Co'});expect(vi.mocked(intelligenceRequest).mock.calls.some(([p])=>p.includes('commercial'))).toBe(false);expect(screen.queryByRole('button',{name:'Commercial details (separate permission)'})).toBeNull()})
it('manual staging stays private and never invokes candidate creation or publication',async()=>{vi.mocked(intelligenceRequest).mockResolvedValue(page);render(<Imports/>);expect(screen.getByRole('tab',{name:'Google Drive Import'})).toBeVisible();fireEvent.click(screen.getByRole('tab',{name:'Manual Entry'}));const f=screen.getByRole('form',{name:'Stage manual candidate'});fireEvent.change(within(f).getByLabelText('full name'),{target:{value:'Synthetic Manual'}});fireEvent.change(within(f).getByLabelText('Source reference'),{target:{value:'Synthetic referral'}});vi.mocked(intelligenceRequest).mockImplementation(async(path,opts)=>path==='/recruiter/manual-intakes/'&&opts?.method==='POST'?{batch:3,item:4,reviews_url:'/api/v1/recruiter/resume-imports/3/rows/4/reviews/'} as never:page as never);fireEvent.submit(f);await within(f).findByText('Saved.');const call=vi.mocked(intelligenceRequest).mock.calls.find(([p,o])=>p==='/recruiter/manual-intakes/'&&o?.method==='POST')!;expect(JSON.parse(String(call[1]?.body))).toMatchObject({fields:{full_name:'Synthetic Manual'},source_reference:'Synthetic referral'});expect(vi.mocked(intelligenceRequest).mock.calls.some(([p,o])=>(p.includes('publication')||p==='/candidate/profile/')&&o?.method==='POST')).toBe(false);expect(screen.queryByRole('button',{name:/Publish candidate/})).not.toBeInTheDocument()})
it('my tasks omit the overdue filter; team tasks require an explicit project',async()=>{vi.mocked(intelligenceRequest).mockResolvedValue(page);render(<Tasks openInterview={vi.fn()}/>);await screen.findByText('No tasks to show');expect(vi.mocked(intelligenceRequest).mock.calls.some(([p])=>p==='/recruiter/tasks/?scope=my&status=all')).toBe(true);expect(vi.mocked(intelligenceRequest).mock.calls.some(([p])=>p.includes('overdue='))).toBe(false);fireEvent.change(screen.getByLabelText('Task view'),{target:{value:'team'}});expect(screen.getByText(/Select a project to view team tasks/)).toBeVisible();expect(vi.mocked(intelligenceRequest).mock.calls.some(([p])=>p.includes('scope=team'))).toBe(false)})
it('denied candidate details never render a profile or mutation form',async()=>{vi.mocked(intelligenceRequest).mockRejectedValue(new ApiError('Not found.',404));render(<Candidates initialId={42} onInterview={vi.fn()}/>);expect((await screen.findAllByRole('alert')).every(n=>n.textContent?.includes('Not found.'))).toBe(true);expect(screen.queryByRole('form',{name:'Add recruiter note'})).not.toBeInTheDocument()})
it('blocks repeated submissions while saving and displays server validation',async()=>{let reject:(e:Error)=>void=()=>undefined;const save=vi.fn(()=>new Promise((_r,j)=>{reject=j}));render(<ActionForm title="Safe action" save={save}><input name="title"/></ActionForm>);const f=screen.getByRole('form');fireEvent.submit(f);fireEvent.submit(f);expect(save).toHaveBeenCalledTimes(1);reject(new ApiError('A source reference is required.',400));expect(await screen.findByRole('alert')).toHaveTextContent('A source reference is required.')})
it('uses the newest staged review across ascending paginated history',async()=>{
 const snapshot=(name:string)=>({fields:{full_name:{value:name,status:'reviewed',origin:'recruiter_claim'}}})
 vi.mocked(intelligenceRequest).mockImplementation(async(path,opts)=>{
  if(path==='/recruiter/manual-intakes/'&&opts?.method==='POST')return {reviews_url:'/api/v1/recruiter/resume-imports/3/rows/4/reviews/'} as never
  if(path==='/recruiter/resume-imports/3/rows/4/reviews/'&&opts?.method==='PATCH')return {revision:3,snapshot:snapshot('Current')} as never
  if(path==='/recruiter/resume-imports/3/rows/4/reviews/')return {...page,results:[{revision:1,snapshot:snapshot('Stale')}],next:'/api/v1/recruiter/resume-imports/3/rows/4/reviews/?page=2'} as never
  if(path.endsWith('/reviews/?page=2'))return {...page,results:[{revision:2,snapshot:snapshot('Current')}]} as never
  if(path.endsWith('/duplicate-decisions/'))return {...page,current_revision:0,possible_duplicates:[]} as never
  return page as never
 })
 render(<Imports/>);fireEvent.click(screen.getByRole('tab',{name:'Manual Entry'}));const create=screen.getByRole('form',{name:'Stage manual candidate'});fireEvent.change(within(create).getByLabelText('full name'),{target:{value:'Current'}});fireEvent.change(within(create).getByLabelText('Source reference'),{target:{value:'Synthetic staged source'}});fireEvent.submit(create)
 fireEvent.click(await screen.findByRole('button',{name:'Review & Correct Fields'}));const review=await screen.findByRole('form',{name:'Save human-reviewed revision'});expect(within(review).getByLabelText('full name')).toHaveValue('Current');fireEvent.change(within(review).getByLabelText('Reason / review notes'),{target:{value:'Synthetic explicit review decision.'}});fireEvent.submit(review);await waitFor(()=>{const call=vi.mocked(intelligenceRequest).mock.calls.find(([p,o])=>p.endsWith('/rows/4/reviews/')&&o?.method==='PATCH');expect(JSON.parse(String(call?.[1]?.body))).toMatchObject({expected_revision:2})})
})
it('unchanged retries reuse a command key while changed fields start a new action',async()=>{
 const keys:string[]=[];const save=vi.fn(async(d:FormData)=>{keys.push(String(d.get('_command_key')));throw new ApiError('Please retry this action.',0)})
 render(<ActionForm title="Retry-safe action" save={save}><input name="title" aria-label="Draft title" defaultValue="Synthetic follow-up"/></ActionForm>);const f=screen.getByRole('form',{name:'Retry-safe action'});fireEvent.submit(f);await screen.findByRole('alert');await waitFor(()=>expect(within(f).getByRole('button')).toBeEnabled());fireEvent.submit(f);await waitFor(()=>expect(save).toHaveBeenCalledTimes(2));expect(keys[1]).toBe(keys[0]);await waitFor(()=>expect(within(f).getByRole('button')).toBeEnabled());fireEvent.change(screen.getByLabelText('Draft title'),{target:{value:'A different follow-up'}});fireEvent.submit(f);await waitFor(()=>expect(save).toHaveBeenCalledTimes(3));expect(keys[2]).not.toBe(keys[0])
})
it('saves a visible candidate to a project without submitting any candidate facts',async()=>{
 vi.mocked(intelligenceRequest).mockImplementation(async(path,opts)=>{
  if(path==='/candidates/42/360/')return {id:42,candidate:{id:42,full_name:'Synthetic Visible'},resume_versions:[],projects:[],ownership:{revision:0,status:'not_established'}} as never
  if(path==='/projects/')return [{id:9,name:'Synthetic Active Project',status:'active'}] as never
  if(path==='/projects/9/candidates/'&&opts?.method==='POST')return {id:3} as never
  return page as never
 });render(<Candidates initialId={42} onInterview={vi.fn()}/>);fireEvent.click(await screen.findByRole('button',{name:'Add to Project'}));const f=await screen.findByRole('form',{name:'Save candidate to project'});fireEvent.submit(f);await waitFor(()=>{const call=vi.mocked(intelligenceRequest).mock.calls.find(([p,o])=>p==='/projects/9/candidates/'&&o?.method==='POST');expect(JSON.parse(String(call?.[1]?.body))).toEqual({candidate_id:42})});expect(vi.mocked(intelligenceRequest).mock.calls.some(([p,o])=>p==='/candidate/profile/'&&o?.method==='PATCH')).toBe(false)
})
it('shows authorised recruiter names without accepting a raw assignee ID',async()=>{
 const {RecruiterSelect}=await import('./RecruiterSelect')
 vi.mocked(intelligenceRequest).mockResolvedValue([{id:7,name:'Synthetic Assignee'}])
 render(<RecruiterSelect project={9} candidate={42}/>)
 expect(await screen.findByRole('option',{name:'Synthetic Assignee'})).toHaveValue('7')
 expect(screen.queryByRole('spinbutton')).not.toBeInTheDocument()
 expect(vi.mocked(intelligenceRequest)).toHaveBeenCalledWith('/projects/9/assignments/?eligible=true&purpose=tasks&candidate=42',expect.anything())
})
it('shows a complete interview starting state on a direct module load',async()=>{
 const {Interviews}=await import('./Interviews')
 vi.mocked(intelligenceRequest).mockImplementation(async path=>path==='/projects/'?[{id:1,name:'Synthetic Project'}] as never:page as never)
 render(<Interviews/>);expect(screen.getByRole('heading',{name:'Interviews'})).toBeVisible();expect(screen.getByRole('heading',{name:'Keep every round in context'})).toBeVisible();expect(screen.getByLabelText('Visible project candidate')).toBeDisabled();expect(screen.getByRole('button',{name:'Open project candidate'})).toBeDisabled();expect(screen.queryByRole('form',{name:'Schedule interview round'})).not.toBeInTheDocument()
})
it('offers a usable next step when the interview project list is empty',async()=>{
 const {Interviews}=await import('./Interviews');vi.mocked(intelligenceRequest).mockResolvedValue([])
 render(<Interviews/>);expect(await screen.findByRole('link',{name:'Open Projects'})).toHaveAttribute('href','/recruiter/projects');expect(screen.getByRole('button',{name:'Open project candidate'})).toBeDisabled()
})
it('protects a new note draft from navigation until explicitly saved or discarded',async()=>{
 vi.mocked(intelligenceRequest).mockImplementation(async path=>path==='/candidates/42/360/'?{candidate:{id:42,full_name:'Synthetic'},resume_versions:[],ownership:{revision:0},projects:[]} as never:page as never)
 render(<Candidates initialId={42} onInterview={vi.fn()}/>);fireEvent.click(await screen.findByRole('button',{name:'Add Note'}));const note=await screen.findByLabelText('Note',{exact:true});fireEvent.change(note,{target:{value:'Unsaved private synthetic draft'}})
 let allowed=true;act(()=>{allowed=window.dispatchEvent(new Event('enter-recruiter-before-navigate',{cancelable:true}))});expect(allowed).toBe(false);expect(screen.getByRole('alert')).toHaveTextContent('Save or discard')
 vi.spyOn(window,'confirm').mockReturnValue(true);fireEvent.click(screen.getByRole('button',{name:'Discard new note draft'}));expect(note).toHaveValue('');expect(window.dispatchEvent(new Event('enter-recruiter-before-navigate',{cancelable:true}))).toBe(true);vi.mocked(window.confirm).mockRestore()
})
