import '@testing-library/jest-dom/vitest'
import {cleanup,render,screen,fireEvent,waitFor} from '@testing-library/react'
import {afterEach,expect,it,vi} from 'vitest'
import ApplicationDetails from './ApplicationDetails'
import type {Candidate} from '../types'
import {api} from '../api'
const notice = vi.hoisted(() => ({ enabled: false }))
vi.mock('../api',()=>({api:{updateCandidate:vi.fn(),submitCandidate:vi.fn()}}))
vi.mock('../legalReview',()=>({legalPublished:true,useLegalDocuments:()=>({resume_processing:notice.enabled ? {version:'fictional-service-v1',text:'Fictional requested service',sha256:'a'.repeat(64),unpublished:false}:undefined,submission:{version:'existing-version',text:"I confirm that I have reviewed my profile and ask ENTER to save it as submitted. Recruiter access is currently disabled. ENTER will ask for my separate, explicit permission before sharing my profile or resume with approved recruiters."}})}))
afterEach(()=>{cleanup();notice.enabled=false;vi.clearAllMocks()})
it('removes the recruiter notice and inline privacy link while retaining required consent',()=>{
 render(<ApplicationDetails profile={{phone:'9876543210',skills:[]} as unknown as Candidate} busy={false} submit={vi.fn()} replace={vi.fn()}/>)
 expect(screen.getByText('I confirm that I have reviewed my profile and ask ENTER to save it as submitted.')).toBeVisible()
 expect(screen.queryByText(/Recruiter access is currently disabled/)).toBeNull()
 expect(screen.queryByText(/separate, explicit permission/)).toBeNull()
 expect(screen.queryByRole('link',{name:'Privacy Policy'})).toBeNull()
 expect(screen.getByRole('checkbox')).toBeRequired()
})

it('uses the same checkbox/button to send a disclosed service version without AI consent',async()=>{
 notice.enabled=true
 const profile={id:123,phone:'9876543210',skills:[]} as unknown as Candidate
 vi.mocked(api.updateCandidate).mockResolvedValue(profile)
 vi.mocked(api.submitCandidate).mockResolvedValue(profile)
 const done=vi.fn()
 render(<ApplicationDetails profile={profile} busy={false} submit={done} replace={vi.fn()} talentNetwork/>)
 expect(screen.getAllByRole('checkbox')).toHaveLength(1)
 expect(screen.getByRole('checkbox')).toBeRequired()
 expect(screen.getByRole('button',{name:'Join talent network'})).toBeVisible()
 expect(screen.getByRole('link',{name:'Privacy Policy'})).toHaveAttribute('href','/privacy')
 fireEvent.submit(document.querySelector('form')!)
 await waitFor(()=>expect(api.submitCandidate).toHaveBeenCalledWith(true,'existing-version',undefined,true,'fictional-service-v1'))
 expect(done).toHaveBeenCalledWith(profile)
})
