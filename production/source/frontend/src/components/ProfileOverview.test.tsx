import '@testing-library/jest-dom/vitest'
import {cleanup,render,screen} from '@testing-library/react'
import {afterEach,expect,it,vi} from 'vitest'
import {intelligenceRequest} from '../api'
import {ProfileEvidence,ProfileProjects} from './ProfileOverview'
vi.mock('../api',()=>({intelligenceRequest:vi.fn()}))
afterEach(()=>{cleanup();vi.resetAllMocks()})
it('shows recorded evidence with its status and provenance',async()=>{
 vi.mocked(intelligenceRequest).mockResolvedValue({signals:[{key:'systems',assertions:[{id:1,finding:'Owned service migration',status:'unverified',origin:'resume'}]}]})
 render(<ProfileEvidence candidateId={7}/>);expect(await screen.findByText('Owned service migration')).toBeVisible();expect(screen.getByText('unverified · resume')).toBeVisible();expect(screen.queryByText('verified · resume')).toBeNull()
})
it('does not display projects when permission is denied',async()=>{
 vi.mocked(intelligenceRequest).mockRejectedValue(new Error('You do not have permission.'))
 render(<ProfileProjects candidateId={7}/>);expect(await screen.findByRole('alert')).toHaveTextContent('You do not have permission.');expect(screen.queryByRole('button',{name:'Interviews and submissions'})).toBeNull()
})
it('uses only accessible project memberships and recorded stages',async()=>{
 vi.mocked(intelligenceRequest).mockResolvedValue({projects:[{id:4,name:'Permitted project',stage_label:'Screening'}]})
 render(<ProfileProjects candidateId={7}/>);expect(await screen.findByText(/Permitted project/)).toBeVisible();expect(screen.getByText('Screening')).toBeVisible();expect(intelligenceRequest).toHaveBeenCalledWith('/candidates/7/360/',expect.anything())
})
