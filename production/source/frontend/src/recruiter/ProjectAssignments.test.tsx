import '@testing-library/jest-dom/vitest'
import {afterEach,beforeEach,expect,it,vi} from 'vitest'
import {cleanup,fireEvent,render,screen,within,waitFor} from '@testing-library/react'
import {intelligenceRequest} from '../api'
import {ProjectAssignments} from './ProjectAssignments'
vi.mock('../api',async()=>({...await vi.importActual<typeof import('../api')>('../api'),intelligenceRequest:vi.fn()}))
const members=[{id:1,recruiter:30,recruiter_name:'Synthetic Manager',role:'manager'},{id:2,recruiter:31,recruiter_name:'Synthetic Member',role:'recruiter'}]
const eligible=[{id:40,name:'Synthetic Available'}]
beforeEach(()=>vi.mocked(intelligenceRequest).mockResolvedValue({results:members,count:2,next:null,previous:null}))
afterEach(()=>{cleanup();vi.resetAllMocks()})
it('lets the owner grant manager access using recruiter names',async()=>{
 render(<ProjectAssignments id={8} owner status="active" eligible={eligible} updated={vi.fn()}/>);const form=await screen.findByRole('form',{name:'Assign recruiter'});expect(within(form).getByRole('option',{name:'Project manager'})).toBeVisible();expect(within(form).getByRole('option',{name:'Synthetic Available'})).toHaveValue('40');expect(screen.queryByRole('spinbutton')).toBeNull()
})
it('never offers a project manager a manager grant or changes to an existing manager',async()=>{
 render(<ProjectAssignments id={8} owner={false} status="active" eligible={eligible} updated={vi.fn()}/>);const form=await screen.findByRole('form',{name:'Assign recruiter'});expect(within(form).queryByLabelText('Project role')).toBeNull();expect(await screen.findByText('Only the owner can change this manager.')).toBeVisible();expect(screen.getAllByRole('button',{name:'Change or remove'})).toHaveLength(1);fireEvent.click(screen.getByRole('button',{name:'Change or remove'}));expect(screen.queryByRole('option',{name:'Project manager'})).toBeNull();expect(screen.getByRole('form',{name:'Update Synthetic Member'})).toBeVisible();fireEvent.submit(form);await waitFor(()=>expect(vi.mocked(intelligenceRequest).mock.calls.some(([,o])=>o?.method==='POST')).toBe(true))
 const call=vi.mocked(intelligenceRequest).mock.calls.find(([,o])=>o?.method==='POST');expect(JSON.parse(String(call?.[1]?.body))).toEqual({recruiter:40,role:'recruiter'})
})
it('keeps closed-project controls limited to permitted removal',async()=>{
 render(<ProjectAssignments id={8} owner={false} status="completed" eligible={eligible} updated={vi.fn()}/>);await screen.findByText('Synthetic Member');expect(screen.queryByRole('form',{name:'Assign recruiter'})).toBeNull();fireEvent.click(screen.getByRole('button',{name:'Remove assignment'}));expect(within(screen.getByRole('form',{name:'Update Synthetic Member'})).getAllByRole('option').map(n=>(n as HTMLOptionElement).value)).toEqual(['remove'])
})
