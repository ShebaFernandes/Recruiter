import '@testing-library/jest-dom/vitest'
import {cleanup,fireEvent,render,screen} from '@testing-library/react'
import {afterEach,it,expect,vi} from 'vitest'
import {ProfileDrawer} from '../PlatformScreens'
import type {Candidate} from '../types'
afterEach(cleanup)
const candidate={id:4,full_name:'Local Candidate',headline:'Engineer',education:['Local college'],skills:['Python'],work_experiences:[],work_preferences:[],summary:'Saved summary',stage:'sourced',latest_resume:null,location:'Bengaluru',notice_period_days:0,total_experience:'3',email:'candidate@example.test'} as unknown as Candidate
function setup(role=false){const close=vi.fn(),open=vi.fn();render(<ProfileDrawer candidate={candidate} close={close} status={vi.fn()} refresh={vi.fn()} projects={[]} selectedProject={null} addToProject={vi.fn()} open360={open} openInterviews={vi.fn()} roleAction={role?<button>Add to Role</button>:undefined}/>);return {close,open}}
it('keeps search profile minimal without duplicate workflow tabs',async()=>{setup();expect(await screen.findByText('Saved summary')).toBeVisible();expect(screen.queryByRole('tab')).toBeNull();expect(screen.queryByLabelText('Profile recruiter interaction')).toBeNull();expect(screen.queryByRole('button',{name:'Add to Role'})).toBeNull();expect(screen.getByRole('link',{name:'Email candidate'})).toHaveAttribute('href','mailto:candidate@example.test')})
it('opens the existing My Candidates workspace for notes and recruitment work',async()=>{const {open}=setup();fireEvent.click(await screen.findByRole('button',{name:'Open in My Candidates'}));expect(open).toHaveBeenCalledWith(4)})
it('adds only the role action to the shared profile and preserves closing',async()=>{const {close}=setup(true);expect(await screen.findByRole('button',{name:'Add to Role'})).toBeVisible();fireEvent.click(screen.getByRole('button',{name:'Close candidate profile'}));expect(close).toHaveBeenCalledOnce()})
