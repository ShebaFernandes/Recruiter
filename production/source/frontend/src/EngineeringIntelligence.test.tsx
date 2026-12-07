import {afterEach,expect,it,vi} from 'vitest'
import {cleanup,fireEvent,render,screen} from '@testing-library/react'
import EngineeringIntelligence from './EngineeringIntelligence'
import {intelligenceRequest} from './api'
vi.mock('./api',()=>({intelligenceRequest:vi.fn()}))
vi.mock('./VerificationWorkbench',()=>({default:()=>null,EvidencePicker:()=>null}))
afterEach(()=>{cleanup();vi.resetAllMocks()})
it('keeps engineering evidence within the selected candidate profile',async()=>{
 vi.mocked(intelligenceRequest).mockImplementation(async path=>path.includes('catalog')?[] as never:{name:'Example Engineer',headline:'Backend engineer',experience:'6',location:'Bengaluru',sources:[],projects:[],signals:[]} as never)
 render(<EngineeringIntelligence initialCandidateId={7} embedded />)
 await screen.findByRole('button', {name:'Refresh evidence'})
 expect(screen.queryByRole('link',{name:'← Recruiter workspace'})).toBeNull()
 expect(screen.queryByRole('combobox',{name:'Candidate'})).toBeNull()
 expect(vi.mocked(intelligenceRequest).mock.calls.some(([path])=>path==='/intelligence/candidates/')).toBe(false)
 expect(vi.mocked(intelligenceRequest).mock.calls.some(([path])=>path==='/intelligence/candidates/7/')).toBe(true)
})
it('renders flat withheld Qwen diagnostics without crashing the profile', async () => {
 vi.mocked(intelligenceRequest).mockImplementation(async path => path.includes('catalog') ? [] as never : {
  name:'Asha Synthetic',headline:'Backend engineer',experience:'6',location:'Bengaluru',sources:[],projects:[],signals:[],
  extraction_jobs:[{engineering_jobs__id:9,review_findings:[{signal_key:'universal-production-depth',quote:'I built Kafka consumers.',reason:['No explicit evidence for this classification.']}]}],
 } as never)
 render(<EngineeringIntelligence initialCandidateId={1} embedded />)
 await screen.findByRole('button', {name:'Refresh evidence'})
 expect(screen.getByText(/No explicit evidence for this classification/)).toBeDefined()
 expect(screen.getByText('I built Kafka consumers.')).toBeDefined()
})
it('keeps withheld historical claims out of highlights and available for source review', async () => {
 vi.mocked(intelligenceRequest).mockImplementation(async path => path.includes('catalog') ? [{key:'universal-architecture-decisions',label:'Architecture Decisions',domain:'universal'}] as never : {
  name:'Asha Synthetic',headline:'Backend engineer',experience:'6',location:'Bengaluru',sources:[],projects:[],signals:[],
  historical_withheld:[{assertion_id:3,reason:'clarify_personal_architecture_decision',finding:{signal_key:'universal-architecture-decisions',quote:'I implemented a consumer.'}}],
 } as never)
 const {container}=render(<EngineeringIntelligence initialCandidateId={1} embedded />)
 await screen.findByRole('button', {name:'Refresh evidence'})
 expect(container.querySelectorAll('.engineering-signal-group').length).toBe(0)
 expect(screen.getByText('Earlier AI findings requiring review (1)')).toBeDefined()
 expect(screen.getByText('I implemented a consumer.')).toBeDefined()
 expect(screen.getByText(/They do not support search or ranking/)).toBeDefined()
})
it('shows traceable metadata and measurement context without inventing attribution',async()=>{
 vi.mocked(intelligenceRequest).mockImplementation(async path=>path.includes('catalog')?[] as never:{
  name:'Synthetic',sources:[],projects:[],signals:[{key:'backend-system-scale',label:'System Scale',domain:'backend',assertions:[{
   id:1,finding:'Processed events in staging',origin:'ai_inference',status:'unverified',revision:1,
   demonstrated_on:null,last_established_at:'2026-11-12T00:00:00Z',needs_verification:'Clarify completed throughput',
   evidence:[{id:2,source_id:8,title:'Synthetic CV',kind:'resume',quote:'Staging load test at 2M events/day.'}],history:[],
   measurements:[{value:'2000000',unit:'events',period:'day',context:'staging load test'}],project_context:null,
  }]}],
 } as never)
 render(<EngineeringIntelligence initialCandidateId={1} embedded />)
 await screen.findByText('Processed events in staging')
 expect(screen.getByText('ai inference · unverified')).toBeDefined()
 expect(screen.getByText(/Project: Not established · Employer: Not established/)).toBeDefined()
 expect(screen.getByText(/Context: staging load test/)).toBeDefined()
 expect(screen.getByText(/Synthetic CV · Source 8 · excerpt #2/)).toBeDefined()
 expect(screen.getByText(/Work demonstrated: Unknown/)).toBeDefined()
})
it('keeps unknown domains explicit and presents a bounded missing-capability follow-up',async()=>{
 vi.mocked(intelligenceRequest).mockImplementation(async path=>path.includes('catalog')?[] as never:{
  name:'Unknown Synthetic',sources:[],projects:[],signals:[{key:'universal-0-to-1-builder',label:'0→1 Builder',domain:'universal',assertions:[]}],
 } as never)
 const {container}=render(<EngineeringIntelligence initialCandidateId={1} embedded />)
 await screen.findByText(/Engineering domain not established/)
 expect(container.querySelectorAll('.engineering-finding').length).toBe(0)
 // Missing capabilities are contextual review prompts, never negative assessments.
 const checkbox=screen.getByLabelText('Show missing evidence') as HTMLInputElement
 fireEvent.click(checkbox)
 await screen.findByText(/Follow up: ask for a specific example of 0→1 Builder/)
 expect(screen.getByText(/does not mean the candidate lacks this capability/)).toBeDefined()
})
