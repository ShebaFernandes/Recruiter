import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react'
import '@testing-library/jest-dom/vitest'
import {afterEach,beforeEach,expect,it,vi} from 'vitest'
import {intelligenceRequest} from '../api'
import {download} from './client'
import RoleJDViewer from './RoleJDViewer'
vi.mock('../api',()=>({intelligenceRequest:vi.fn()}))
vi.mock('./client',async original=>({...await original<typeof import('./client')>(),download:vi.fn()}))
beforeEach(()=>{
 window.history.replaceState({},'','/recruiter/jd?position=7&document=9')
 vi.spyOn(URL,'createObjectURL').mockReturnValue('blob:local-jd')
 vi.spyOn(URL,'revokeObjectURL').mockImplementation(()=>{})
 vi.mocked(download).mockReset()
 vi.mocked(intelligenceRequest).mockImplementation(async path=>path==='/positions/7/documents/'?[{id:9,original_filename:'approved.pdf',content_type:'application/pdf'}] as never:new Blob(['%PDF-1.4'],{type:'application/pdf'}) as never)
})
afterEach(()=>{cleanup();vi.restoreAllMocks()})
it('previews a protected PDF without downloading until the user asks',async()=>{
 render(<RoleJDViewer/>)
 const preview=await screen.findByTitle('JD: approved.pdf')
 expect(preview).toHaveAttribute('src','blob:local-jd')
 expect(intelligenceRequest).toHaveBeenCalledWith('/positions/7/documents/9/file/?preview=true',expect.objectContaining({cache:'no-store'}),true)
 expect(download).not.toHaveBeenCalled()
 fireEvent.click(screen.getByRole('button',{name:'Download JD'}))
 await waitFor(()=>expect(download).toHaveBeenCalledWith('/positions/7/documents/9/file/','approved.pdf'))
})
it('shows access failures without exposing or previewing a file',async()=>{
 vi.mocked(intelligenceRequest).mockRejectedValue(new Error('You do not have access.'))
 render(<RoleJDViewer/>)
 expect(await screen.findByRole('alert')).toHaveTextContent('You do not have access.')
 expect(screen.queryByTitle(/JD:/)).toBeNull()
 expect(screen.queryByRole('button',{name:'Download JD'})).toBeNull()
})
