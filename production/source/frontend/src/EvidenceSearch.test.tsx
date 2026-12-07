import {afterEach,expect,it,vi} from 'vitest'
import {cleanup,fireEvent,render,screen,waitFor,within} from '@testing-library/react'
import EvidenceSearch from './EvidenceSearch'
import {intelligenceRequest} from './api'
vi.mock('./api',()=>({intelligenceRequest:vi.fn()}))
vi.mock('./EngineeringIntelligence',()=>({default:()=>null}))
afterEach(()=>{cleanup();vi.resetAllMocks()})
const criteria={domain:'backend',signals:[],location:'',min_experience:null,max_experience:null,min_events_per_day:null,recent_months:null,preferred:'',alternative:''}
const row={candidate:{id:7,name:'Synthetic Engineer',headline:'Backend engineer',experience:'6',location:'Bengaluru'},reasons:[],missing:['Scale unknown'],assertions:[],ranking:{explanation:'Evidence review needed',known_factors:0,total_factors:6,factors:{}}}
function setup(clarify=false){vi.mocked(intelligenceRequest).mockImplementation(async(path)=>{
 if(path.includes('catalog'))return [] as never
 if(path.includes('execute'))return {results:[],requires_verification:[row]} as never
 return {intent_id:1,revision:1,criteria,ready:!clarify || path.includes('clarify'),notice:'',questions:clarify?[{id:'q1',text:'Is Java mandatory?',kind:'choice',choices:[{value:'preferred',label:'Prefer Java'}]}]:[]} as never
})}
it('automatically executes clear searches and preserves results while filters change',async()=>{
 setup();const open=vi.fn();render(<EvidenceSearch query="Find backend engineers" onOpenProfile={open}/>);
 await screen.findByText('More filters');
 await screen.findByText('Synthetic Engineer')
 expect(vi.mocked(intelligenceRequest).mock.calls.filter(([p])=>p.includes('execute'))).toHaveLength(1)
 fireEvent.click(screen.getByText('More filters'))
 fireEvent.change(screen.getByPlaceholderText('For example: kept checkout working when a payment partner failed'),{target:{value:'payments'}})
 expect(screen.getByText('Synthetic Engineer')).toBeTruthy()
 fireEvent.click(screen.getByText('View candidate profile'));expect(open).toHaveBeenCalledWith(7)
})
it('executes after required clarification',async()=>{
 setup(true);const visible=vi.fn();render(<EvidenceSearch query="Java required or preferred" onResults={visible}/>);
 await screen.findByText('Is Java mandatory?');expect(visible).toHaveBeenCalledWith(true);expect(vi.mocked(intelligenceRequest).mock.calls.some(([p])=>p.includes('execute'))).toBe(false)
 fireEvent.change(screen.getByLabelText('Clarification choice'),{target:{value:'preferred'}})
 fireEvent.click(screen.getByText('Apply clarification'))
 await screen.findByRole('button',{name:/^Apply filters$/})
 await waitFor(()=>expect(vi.mocked(intelligenceRequest).mock.calls.some(([p])=>p.includes('execute'))).toBe(true))
 await waitFor(()=>expect(screen.getByText('Synthetic Engineer')).toBeTruthy())
})
it('lets recruiters review and edit engineering conditions before the first search',async()=>{
 const exact={...criteria,signals:['backend-distributed-systems','universal-0-to-1-builder','universal-architecture-decisions'],min_experience:'5',max_experience:'8',min_events_per_day:'1000000',recent_months:24,preferred:'java',alternative:'go',required_skills:['Kafka','PostgreSQL']}
 vi.mocked(intelligenceRequest).mockImplementation(async(path)=>{
  if(path.includes('catalog'))return [{key:'backend-distributed-systems',label:'Distributed Systems',domain:'backend'}] as never
  if(path.includes('execute'))return {results:[],requires_verification:[row]} as never
  return {intent_id:1,revision:1,criteria:exact,ready:true,questions:[],notice:'Review evidence conditions.'} as never
 })
 render(<EvidenceSearch query="Find backend engineers with 5–8 years, distributed systems, at least 1M events/day, recent hands-on experience. Java preferred, Go acceptable." renderCandidate={c=><div>{c.full_name}</div>} />)
 await screen.findByText('More filters')
 await waitFor(()=>expect(vi.mocked(intelligenceRequest).mock.calls.some(([p])=>p.includes('execute'))).toBe(true))
 expect((screen.getByLabelText('Minimum events/day') as HTMLInputElement).value).toBe('1000000')
 expect((screen.getByLabelText('Recent work within months') as HTMLInputElement).value).toBe('24')
 fireEvent.change(screen.getByLabelText('Minimum events/day'),{target:{value:'2000000'}})
 fireEvent.click(screen.getByRole('button',{name:/^Apply filters$/}))
 await waitFor(()=>expect(vi.mocked(intelligenceRequest).mock.calls.some(([p])=>p.includes('execute'))).toBe(true))
 const execution=vi.mocked(intelligenceRequest).mock.calls.filter(([p])=>p.includes('execute')).at(-1)!
 const submitted=JSON.parse(execution[1]!.body as string).criteria
 expect(submitted.min_events_per_day).toBe('2000000')
 expect(submitted.required_skills).toEqual(['Kafka','PostgreSQL'])
 expect(submitted.required_any).toEqual([])
})
it('submits explicit career filters and presents missing evidence as a follow-up',async()=>{
 setup();render(<EvidenceSearch query="backend engineers"/>);
 await screen.findByText('Synthetic Engineer')
 fireEvent.click(screen.getByText('More filters'))
 fireEvent.change(screen.getByLabelText('Career track'),{target:{value:'manager'}})
 fireEvent.change(screen.getByLabelText('Minimum direct reports'),{target:{value:'5'}})
 fireEvent.change(screen.getByLabelText('Minimum current-job tenure (months)'),{target:{value:'24'}})
 fireEvent.click(screen.getByRole('button',{name:/^Apply filters$/}))
 await waitFor(()=>expect(vi.mocked(intelligenceRequest).mock.calls.filter(([p])=>p.includes('execute'))).toHaveLength(2))
 const calls=vi.mocked(intelligenceRequest).mock.calls.filter(([p])=>p.includes('execute'))
 const c=JSON.parse(calls[1][1]!.body as string).criteria
 expect(c.career_track).toBe('manager');expect(c.min_direct_reports).toBe(5);expect(c.min_current_tenure_months).toBe(24)
 expect(screen.getByText(/Missing evidence does not establish lack of ability/)).toBeDefined()
})

it('groups existing capabilities and updates the summary without re-executing', async () => {
 vi.mocked(intelligenceRequest).mockImplementation(async path => {
  if(path.includes('catalog')) return [{key:'ownership',label:'Ownership depth',domain:'universal'},{key:'systems',label:'Distributed systems',domain:'backend'}] as never
  if(path.includes('execute')) return {results:[],requires_verification:[]} as never
  return {intent_id:1,revision:1,criteria:{...criteria,signals:['ownership','systems'],min_experience:'5'},ready:true,questions:[],notice:''} as never
 })
 render(<EvidenceSearch query="Backend ownership" />)
 const summary=await screen.findByRole('region',{name:'Interpreted conditions summary'})
 expect(within(summary).getByText(/Ownership depth; Distributed systems/)).toBeTruthy()
 expect(within(screen.getByRole('region',{name:'Universal Engineering Filters'})).getByRole('checkbox',{name:/Ownership depth/})).toBeTruthy()
 expect(within(screen.getByRole('region',{name:'Domain-Specific Engineering Filters'})).getByRole('checkbox',{name:/Distributed systems/})).toBeTruthy()
 fireEvent.change(within(screen.getByRole('region',{name:'Traditional Filters'})).getByLabelText('Minimum years'),{target:{value:'7'}})
 expect(within(summary).getByText('7',{exact:false})).toBeTruthy()
 expect(vi.mocked(intelligenceRequest).mock.calls.filter(([path])=>path.includes('execute'))).toHaveLength(1)
})
it('keeps results primary and opens filters only on request', async () => {
 setup()
 render(<EvidenceSearch query="Backend engineers" renderCandidate={()=><div>Candidate card</div>} renderToolbar={(_count, refine)=><button onClick={refine}>Refine</button>} />)
 await screen.findByText('Synthetic Engineer')
 expect(screen.getByRole('button',{name:'Refine'})).toBeTruthy()
 expect(screen.getByRole('region',{name:'Traditional Filters',hidden:true}).closest('.search-refinements')?.hasAttribute('hidden')).toBe(true)
 expect(screen.queryByRole('complementary',{name:'Filter results'})).toBeNull()
 fireEvent.click(screen.getByRole('button',{name:'Refine'}))
 expect(screen.getByRole('complementary',{name:'Filter results'})).toBeTruthy()
 fireEvent.click(screen.getByRole('button',{name:'More filters'}))
 expect(screen.getByRole('region',{name:'Traditional Filters'})).toBeTruthy()
 expect(screen.queryByRole('complementary',{name:'Filter results'})).toBeNull()
})
it('saves and executes explicit framework criteria without replacing ordinary filters', async () => {
 setup();const structured={framework_version:'1.0',engineering_role:'Full-Stack Engineer',domains:['backend','frontend'],leadership:false,framework_filters:[]}
 vi.mocked(intelligenceRequest).mockImplementation(async path=>{
  if(path.includes('catalog'))return [] as never
  if(path.includes('execute'))return {results:[],requires_verification:[{...row,missing:['Frontend: Not Established'],assertions:[{id:1,finding:'I implemented replication.',origin:'candidate_claim',status:'unverified',evidence:[{id:1,quote:'I implemented replication.'}]}]}]} as never
  return {intent_id:3,revision:1,criteria:{...criteria,...structured},ready:true,questions:[]} as never
 })
 render(<EvidenceSearch query="Full-Stack Engineer" structuredCriteria={structured}/>);
 await screen.findByText('Frontend: Not Established')
 expect(screen.getByText(/candidate claim · unverified/)).toBeTruthy()
 const call=vi.mocked(intelligenceRequest).mock.calls.find(([path])=>path.includes('execute'))
 expect(JSON.parse(call?.[1]?.body as string).criteria).toMatchObject(structured)
 expect(JSON.parse(call?.[1]?.body as string).criteria).toHaveProperty('required_skills',[])
})
it('restores exact saved engineering criteria, keyword mode and quick filter',async()=>{
 const exact={...criteria,required_skills:['Python','Django'],framework_version:'1.0',engineering_role:'Backend Engineer',domains:['backend'],leadership:false,framework_filters:['engineering-v1:backend:distributed-systems'],required_any:[]}
 vi.mocked(intelligenceRequest).mockImplementation(async(path)=>path.includes('catalog')?[] as never:path.includes('execute')?{results:[],requires_verification:[]} as never:{intent_id:4,revision:1,criteria:exact,ready:true,questions:[]} as never)
 const snapshot=vi.fn()
 render(<EvidenceSearch query="Saved explicit search" savedSearch={{criteria:exact as unknown as import('./EvidenceSearch').Criteria,keyword_mode:'any',stage_filter:'unviewed'}} onSnapshot={snapshot} renderToolbar={(_n,_f,control)=><>{control}</>}/>)
 await waitFor(()=>expect(vi.mocked(intelligenceRequest).mock.calls.some(([p])=>p.includes('execute'))).toBe(true))
 const interpret=vi.mocked(intelligenceRequest).mock.calls.find(([p])=>p.includes('interpret'))!
 expect(JSON.parse(String(interpret[1]?.body)).criteria).toEqual(exact)
 const execution=vi.mocked(intelligenceRequest).mock.calls.find(([p])=>p.includes('execute'))!
 const sent=JSON.parse(String(execution[1]?.body)).criteria
 expect(sent.framework_filters).toEqual(exact.framework_filters)
 expect(sent.required_skills).toEqual([])
 expect(sent.required_any).toContainEqual({label:'Resume keywords',options:[{field:'skill',value:'Python'},{field:'skill',value:'Django'}]})
 expect((screen.getByLabelText('Quick result filter') as HTMLSelectElement).value).toBe('unviewed')
 await waitFor(()=>expect(snapshot).toHaveBeenLastCalledWith(expect.objectContaining({keyword_mode:'any',stage_filter:'unviewed',criteria:expect.objectContaining({required_skills:['Python','Django'],framework_filters:exact.framework_filters})})))
})
it('records executed searches and applied refinements, never unsubmitted filter edits',async()=>{
 setup();const completed=vi.fn();render(<EvidenceSearch query="Backend engineers" onExecuted={completed}/>);await waitFor(()=>expect(completed).toHaveBeenCalledTimes(1));expect(completed).toHaveBeenLastCalledWith('Backend engineers',expect.objectContaining({keyword_mode:'all',stage_filter:''}),expect.any(String))
 fireEvent.change(screen.getByLabelText('Minimum years'),{target:{value:'7'}});expect(completed).toHaveBeenCalledTimes(1);fireEvent.click(screen.getByRole('button',{name:'Apply filters'}));await waitFor(()=>expect(completed).toHaveBeenCalledTimes(2));expect(completed.mock.calls[1][1].criteria.min_experience).toBe('7')
})
it('never records failed executions or searches awaiting clarification',async()=>{
 setup(true);const completed=vi.fn();render(<EvidenceSearch query="Clarification required" onExecuted={completed}/>);await screen.findByText('Is Java mandatory?');expect(completed).not.toHaveBeenCalled();cleanup()
 vi.mocked(intelligenceRequest).mockImplementation(async path=>{if(path.includes('catalog'))return [] as never;if(path.includes('execute'))throw new Error('Search unavailable');return {intent_id:1,revision:1,criteria,ready:true,questions:[]} as never});render(<EvidenceSearch query="Failed search" onExecuted={completed}/>);await screen.findByText('Search unavailable');expect(completed).not.toHaveBeenCalled()
})
it('records an immediate result-view filter using applied criteria rather than unsaved draft edits',async()=>{
 setup();const completed=vi.fn();render(<EvidenceSearch query="Backend engineers" onExecuted={completed} renderToolbar={(_count,_refine,control)=><>{control}</>}/>);await waitFor(()=>expect(completed).toHaveBeenCalledTimes(1));fireEvent.change(screen.getByLabelText('Minimum years'),{target:{value:'99'}});expect(completed).toHaveBeenCalledTimes(1);fireEvent.change(screen.getByLabelText('Quick result filter'),{target:{value:'viewed'}});expect(completed).toHaveBeenCalledTimes(2);expect(completed.mock.calls[1][1].stage_filter).toBe('viewed');expect(completed.mock.calls[1][1].criteria.min_experience).toBeNull()
})
it('uses the approved role handoff and executes without free-text clarification',async()=>{
 setup();render(<EvidenceSearch query="Find candidates for VP — Local verification" sourceRole={16}/>);
 await screen.findByText('Synthetic Engineer');
 const request=vi.mocked(intelligenceRequest).mock.calls.find(([path])=>path.includes('interpret'))!;
 expect(JSON.parse(String(request[1]?.body))).toEqual({query:'Find candidates for VP — Local verification',source_role:16});
 expect(screen.queryByRole('region',{name:'Search clarification questions'})).toBeNull();
 expect(vi.mocked(intelligenceRequest).mock.calls.some(([path])=>path.includes('execute'))).toBe(true);
})
it('shows decimal-serialized approved experience correctly in Refine without dropping fractions',async()=>{
 setup();vi.mocked(intelligenceRequest).mockImplementation(async(path)=>path.includes('catalog')?[] as never:path.includes('execute')?{results:[],requires_verification:[]} as never:{intent_id:1,revision:1,ready:true,questions:[],criteria:{...criteria,min_experience:'0.0',max_experience:'2.5'}} as never);
 render(<EvidenceSearch query="Internship" sourceRole={17} renderCandidate={()=><div>Candidate card</div>} renderToolbar={(_count,refine)=><button onClick={refine}>Refine</button>}/>);
 fireEvent.click(await screen.findByRole('button',{name:'Refine'}));
 expect((screen.getByRole('combobox',{name:'Minimum years'}) as HTMLSelectElement).value).toBe('0');
 expect((screen.getByRole('combobox',{name:'Maximum years'}) as HTMLSelectElement).value).toBe('2.5');
})
it('keeps role results free of pipeline and mismatch controls',async()=>{
 setup();render(<EvidenceSearch query="Synthetic approved role" sourceRole={16}/>);await screen.findByText('Synthetic Engineer');expect(screen.queryByRole('checkbox',{name:'Include existing pipeline'})).toBeNull();expect(screen.queryByText(/Established mismatches/)).toBeNull();const execution=vi.mocked(intelligenceRequest).mock.calls.find(([p])=>p.includes('execute'))!;expect(JSON.parse(String(execution[1]?.body))).toEqual(expect.objectContaining({source_role:16,include_pipeline:false}))
})
it('updates interaction filters immediately after a saved candidate status change',async()=>{
 setup()
 const toolbar=(count:number,_refine:()=>void,control:React.ReactNode)=><><output aria-label="Filtered candidates">{count}</output>{control}</>
 const view=render(<EvidenceSearch query="Backend engineers" renderToolbar={toolbar}/>)
 await screen.findByLabelText('Quick result filter')
 fireEvent.change(screen.getByLabelText('Quick result filter'),{target:{value:'sourced'}})
 expect(screen.getByLabelText('Filtered candidates').textContent).toBe('0')
 view.rerender(<EvidenceSearch query="Backend engineers" renderToolbar={toolbar} stageOverrides={{7:'sourced'}}/>)
 expect(screen.getByLabelText('Filtered candidates').textContent).toBe('1')
 expect(vi.mocked(intelligenceRequest).mock.calls.filter(([path])=>path.includes('execute'))).toHaveLength(1)
})
