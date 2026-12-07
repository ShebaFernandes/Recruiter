import '@testing-library/jest-dom/vitest'
import {act,cleanup,fireEvent,render,screen} from '@testing-library/react'
import {afterEach,beforeEach,expect,it,vi} from 'vitest'
import Opportunities from './Opportunities'
import {api} from '../api'
beforeEach(()=>{
 vi.useFakeTimers();window.history.replaceState({},'','/opportunities');sessionStorage.clear()
 vi.spyOn(window,'scrollTo').mockImplementation(()=>{})
 vi.stubGlobal('matchMedia',vi.fn(()=>({matches:false})))
})
afterEach(()=>{cleanup();vi.useRealTimers();vi.restoreAllMocks();vi.unstubAllGlobals();sessionStorage.clear()})
it('shows gentle progress, keeps consent off and navigates once without reloading',()=>{
 const save=vi.spyOn(api,'setCandidateRoleWatch'),back=vi.fn();window.addEventListener('popstate',back)
 render(<Opportunities loggedIn={false} onLogin={vi.fn()}/>)
 const toggle=screen.getByRole('switch',{name:'Email me new matching jobs'})
 fireEvent.click(toggle);fireEvent.click(toggle)
 expect(toggle).toHaveAttribute('aria-busy','true');expect(toggle).toBeDisabled()
 expect(toggle).toHaveAttribute('aria-checked','false');expect(toggle).toHaveTextContent('Opening sign-in…')
 expect(screen.getByText('Continue securely with Google. Alerts stay off until you confirm.')).toHaveAttribute('role','status')
 act(()=>vi.advanceTimersByTime(259));expect(window.location.pathname).toBe('/opportunities')
 act(()=>vi.advanceTimersByTime(1));expect(window.location.pathname).toBe('/candidate/login')
 expect(back).toHaveBeenCalledTimes(1);expect(save).not.toHaveBeenCalled()
 expect(sessionStorage.getItem('enter-feature-intent')).toBe('notify')
 window.removeEventListener('popstate',back)
})
it('honours reduced motion without an animation delay',()=>{
 vi.stubGlobal('matchMedia',vi.fn(()=>({matches:true})))
 render(<Opportunities loggedIn={false} onLogin={vi.fn()}/>)
 fireEvent.click(screen.getByRole('switch',{name:'Email me new matching jobs'}))
 act(()=>vi.advanceTimersByTime(0));expect(window.location.pathname).toBe('/candidate/login')
})
it('cancels delayed navigation if the page is left before it runs',()=>{
 const {unmount}=render(<Opportunities loggedIn={false} onLogin={vi.fn()}/>)
 fireEvent.click(screen.getByRole('switch',{name:'Email me new matching jobs'}));unmount()
 act(()=>vi.runAllTimers());expect(window.location.pathname).toBe('/opportunities')
})
