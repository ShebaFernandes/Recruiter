import '@testing-library/jest-dom/vitest'
import {cleanup,render,screen} from '@testing-library/react'
import {afterEach,expect,it,vi} from 'vitest'
import ApplicationDetails from './ApplicationDetails'
import type {Candidate} from '../types'
vi.mock('../legalReview',()=>({legalPublished:true,useLegalDocuments:()=>({submission:{version:'existing-version',text:"I confirm that I have reviewed my profile and ask ENTER to save it as submitted. Recruiter access is currently disabled. ENTER will ask for my separate, explicit permission before sharing my profile or resume with approved recruiters."}})}))
afterEach(cleanup)
it('removes the recruiter notice and inline privacy link while retaining required consent',()=>{
 render(<ApplicationDetails profile={{phone:'9876543210',skills:[]} as unknown as Candidate} busy={false} submit={vi.fn()} replace={vi.fn()}/>)
 expect(screen.getByText('I confirm that I have reviewed my profile and ask ENTER to save it as submitted.')).toBeVisible()
 expect(screen.queryByText(/Recruiter access is currently disabled/)).toBeNull()
 expect(screen.queryByText(/separate, explicit permission/)).toBeNull()
 expect(screen.queryByRole('link',{name:'Privacy Policy'})).toBeNull()
 expect(screen.getByRole('checkbox')).toBeRequired()
})
