import {fireEvent,render,screen,waitFor,cleanup} from '@testing-library/react'
import '@testing-library/jest-dom/vitest'
import {afterEach,beforeEach,expect,it,vi} from 'vitest'
import {intelligenceRequest} from '../api'
import {RoleSearchContext} from './RoleSearchContext'
vi.mock('../api',async original=>({...await original<typeof import('../api')>(),intelligenceRequest:vi.fn()}))
let added=false
beforeEach(()=>{added=false;vi.mocked(intelligenceRequest).mockReset();vi.mocked(intelligenceRequest).mockImplementation(async(path,options)=>{
 if(path==='/positions/17/')return {title:'Intern',status:'open',workspace:{company:{name:'Enter'}}} as never
 if(path==='/positions/17/pipeline/'&&options?.method==='POST'){added=true;return {} as never}
 if(path==='/candidates/4/roles/')return {roles:added?[{role:17,title:'Intern',company_name:'Enter',stage_label:'Sourced',recruiter:'Synthetic recruiter',shortlisted:false}]:[]} as never
 if(path==='/recruiter/my-candidates/bulk/')return {saved:1} as never
 if(path==='/positions/17/pipeline/')return {can_move:true,candidates:added?[{candidate_id:4}]:[]} as never
 throw new Error('Unexpected request')
})})
afterEach(cleanup)
it('adds the existing candidate to the originating mandate and links to its Screening',async()=>{
 render(<RoleSearchContext roleId={17} candidateId={4}/>);const button=await screen.findByRole('button',{name:'Add to this Primary Role'});await waitFor(()=>expect(button).toBeEnabled());fireEvent.click(button);expect(await screen.findByText('Added to this role')).toBeVisible();expect(screen.getByRole('link',{name:'Open Screening'})).toHaveAttribute('href','/recruiter/positions?position=17&tab=Screening');expect(vi.mocked(intelligenceRequest).mock.calls.some(([path,options])=>path==='/positions/17/pipeline/'&&options?.method==='POST'&&JSON.parse(String(options.body)).candidate===4)).toBe(true)
})
it('recognizes an existing association without offering duplicate additions',async()=>{
 added=true;render(<RoleSearchContext roleId={17} candidateId={4}/>);expect(await screen.findByText('Added to this role')).toBeVisible();expect(screen.queryByRole('button',{name:'Add to this Primary Role'})).toBeNull()
})
it('keeps failed additions retryable without claiming success',async()=>{
 const original=vi.mocked(intelligenceRequest).getMockImplementation()!;vi.mocked(intelligenceRequest).mockImplementation(async(path,options)=>{if(options?.method==='POST')throw new Error('No longer assigned');return original(path,options)});render(<RoleSearchContext roleId={17} candidateId={4}/>);const button=await screen.findByRole('button',{name:'Add to this Primary Role'});await waitFor(()=>expect(button).toBeEnabled());fireEvent.click(button);expect(await screen.findByRole('alert')).toHaveTextContent('No longer assigned');expect(screen.queryByText('Added to this role')).toBeNull()
})

it('shortlists against the originating mandate without changing the general interaction',async()=>{
 added=true;render(<RoleSearchContext roleId={17} candidateId={4}/>);fireEvent.click(await screen.findByRole('button',{name:'Shortlist for this role'}));await waitFor(()=>expect(vi.mocked(intelligenceRequest).mock.calls.some(([path,options])=>path==='/recruiter/my-candidates/bulk/'&&options?.method==='POST'&&JSON.parse(String(options.body)).role===17&&JSON.parse(String(options.body)).action==='shortlist')).toBe(true));expect(vi.mocked(intelligenceRequest).mock.calls.some(([path])=>path.includes('/status/'))).toBe(false)
})
