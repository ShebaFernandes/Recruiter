import {fireEvent,render,screen,waitFor,cleanup} from '@testing-library/react'
import '@testing-library/jest-dom/vitest'
import {afterEach,expect,it,vi} from 'vitest'
import {send} from './client'
import {RoleSearchAssign} from './RoleSearchAssign'
vi.mock('./client',()=>({send:vi.fn()}))
afterEach(()=>{cleanup();vi.resetAllMocks()})
it('adds an existing profile once and announces the existing role association',async()=>{
 vi.mocked(send).mockResolvedValue({});const reload=vi.fn();render(<RoleSearchAssign roleId={16} candidateId={4} added={false} canAdd onAdded={reload}/>);fireEvent.click(screen.getByRole('button',{name:'Add to Role'}));expect(await screen.findByRole('status')).toHaveTextContent('Added to this role');expect(send).toHaveBeenCalledExactlyOnceWith('/positions/16/pipeline/',{candidate:4});expect(reload).toHaveBeenCalledTimes(1);expect(screen.queryByRole('button')).toBeNull()
})
it('shows existing associations and prevents additions without role permission',()=>{
 const view=render(<RoleSearchAssign roleId={16} candidateId={4} added canAdd onAdded={()=>{}}/>);expect(screen.getByRole('status')).toHaveTextContent('Added to this role');expect(send).not.toHaveBeenCalled();view.rerender(<RoleSearchAssign roleId={16} candidateId={4} added={false} canAdd={false} onAdded={()=>{}}/>);expect(screen.getByRole('button',{name:'Add to Role'})).toBeDisabled()
})
it('keeps failed additions retryable without announcing success',async()=>{
 vi.mocked(send).mockRejectedValue(new Error('Role access changed'));render(<RoleSearchAssign roleId={16} candidateId={4} added={false} canAdd onAdded={()=>{}}/>);fireEvent.click(screen.getByRole('button',{name:'Add to Role'}));expect(await screen.findByRole('alert')).toHaveTextContent('Role access changed');await waitFor(()=>expect(screen.getByRole('button')).toBeEnabled());expect(screen.queryByRole('status')).toBeNull()
})
