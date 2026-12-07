import '@testing-library/jest-dom/vitest'
import {cleanup,fireEvent,render,screen} from '@testing-library/react'
import {afterEach,beforeEach,expect,it,vi} from 'vitest'
import Opportunities from './Opportunities'
import {api} from '../api'
beforeEach(()=>{window.history.replaceState({},'','/opportunities');sessionStorage.clear();vi.spyOn(window,'scrollTo').mockImplementation(()=>{})})
afterEach(()=>{cleanup();vi.restoreAllMocks();sessionStorage.clear()})
it('shows a centred matching invitation and sends guests to candidate sign-in with fit intent',()=>{
 const subscribe=vi.spyOn(api,'setCandidateRoleWatch'),login=vi.fn()
 render(<Opportunities loggedIn={false} onLogin={login}/>)
 fireEvent.click(screen.getByRole('tab',{name:'For you'}))
 const button=screen.getByRole('button',{name:'Find my matches'})
 expect(button.closest('.opp-match-prompt')).not.toBeNull()
 fireEvent.click(button)
 expect(window.location.pathname).toBe('/candidate/login')
 expect(sessionStorage.getItem('enter-feature-intent')).toBe('fit')
 expect(sessionStorage.getItem('enter-resume-upload-entry')).toBe('1')
 expect(subscribe).not.toHaveBeenCalled();expect(login).not.toHaveBeenCalled()
})
