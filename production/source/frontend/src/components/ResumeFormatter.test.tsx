import '@testing-library/jest-dom/vitest'
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react'
import {afterEach,expect,it,vi} from 'vitest'
import ResumeFormatter from './ResumeFormatter'
import TalentNetwork from './TalentNetwork'
import {api,API_URL} from '../api'
afterEach(()=>{cleanup();vi.restoreAllMocks()})
it('requires consent and reviews approved original-format suggestions before preview',async()=>{
 const base={id:1,state:'review',filename:'original.docx',extension:'.docx',error:'',pages:0,can_improve:true,ai_available:true,editable_blocks:1,consent_version:'test',decisions:[],suggestions:[],insights:{score:80,basis:'CV checks',criteria:[],strengths:['Summary exists.'],improvements:[],notices:[]}}
 vi.spyOn(api,'startResumeReview').mockResolvedValue(base)
 const suggestion={id:'one',section:'summary',original:'Utilized Python to build APIs.',replacement:'Used Python to build APIs.',explanation:'Clearer wording.',available:true,unavailable_reason:''}
 const improve=vi.spyOn(api,'improveResume').mockResolvedValue({...base,state:'suggestions',suggestions:[suggestion]})
 const preview=vi.spyOn(api,'previewResumeReview').mockResolvedValue({...base,state:'ready',pages:1,suggestions:[suggestion],decisions:[{id:'one',action:'accept'}]})
 render(<ResumeFormatter/>);
 const button=await screen.findByRole('button',{name:'Improve my resume'})
 expect(button).toBeDisabled()
 fireEvent.click(screen.getByRole('checkbox'))
 fireEvent.click(button)
 expect(await screen.findByText('Clearer wording.')).toBeInTheDocument()
 expect(improve).toHaveBeenCalledWith(1,'test')
 expect(screen.getByRole('button',{name:'Preview improved resume'})).toBeDisabled()
 fireEvent.click(screen.getByRole('button',{name:'Accept'}))
 fireEvent.click(screen.getByRole('button',{name:'Preview improved resume'}))
 expect(await screen.findByRole('button',{name:'Download improved resume'})).toBeEnabled()
 expect(preview).toHaveBeenCalledWith(1,[{id:'one',action:'accept'}])
 expect(screen.getByAltText('Improved resume page 1')).toHaveAttribute('src',`${API_URL}/candidate/resume-reviews/1/pages/1/`)
 fireEvent.click(screen.getByRole('button',{name:'Back'}))
 fireEvent.click(screen.getByRole('button',{name:'Skip'}))
 expect(screen.getByRole('button',{name:/Download/})).toBeDisabled()
 expect(screen.queryByText('Download PDF')).not.toBeInTheDocument()
})
it('keeps rule-based insights available when Gemini is disabled',async()=>{
 vi.spyOn(api,'startResumeReview').mockResolvedValue({id:2,state:'review',filename:'original.pdf',extension:'.pdf',error:'',pages:0,can_improve:false,ai_available:false,editable_blocks:1,consent_version:'test',decisions:[],suggestions:[],insights:{score:80,basis:'CV checks',criteria:[],strengths:['Summary exists.'],improvements:[],notices:[]}})
 render(<ResumeFormatter/>);
 expect(await screen.findByText('Summary exists.')).toBeInTheDocument()
 expect(screen.getByRole('button',{name:'Improve my resume'})).toBeDisabled()
 expect(screen.queryByRole('checkbox')).not.toBeInTheDocument()
})
it('does not enable network consent or email alerts automatically',async()=>{
 vi.spyOn(api,'talentNetwork').mockResolvedValue({joined:false,preferred_role:'Backend',preferred_location:'Mumbai',work_preference:'remote',availability:'open',notice_period_days:30})
 const save=vi.spyOn(api,'updateTalentNetwork').mockResolvedValue({joined:true,preferred_role:'Backend',preferred_location:'Mumbai',work_preference:'remote',availability:'open',notice_period_days:30})
 const alerts=vi.spyOn(api,'setCandidateRoleWatch')
 const onSaved=vi.fn();render(<TalentNetwork onSaved={onSaved}/>)
 const consent=await screen.findByRole('checkbox')
 expect(consent).not.toBeChecked()
 expect(screen.getByRole('button',{name:'Join Talent Network'})).toBeDisabled()
 fireEvent.click(consent);fireEvent.click(screen.getByRole('button',{name:'Join Talent Network'}))
 await waitFor(()=>expect(save).toHaveBeenCalledWith(expect.objectContaining({joined:true,consent:true,preferred_role:'Backend'})))
 expect(alerts).not.toHaveBeenCalled()
})
