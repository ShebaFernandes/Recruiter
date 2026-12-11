import '@testing-library/jest-dom/vitest'
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react'
import {afterEach,it,expect,vi} from 'vitest'
import ApplicationDetails from './ApplicationDetails'
import {api} from '../api'
import type {Candidate} from '../types'
afterEach(()=>{cleanup();vi.restoreAllMocks();sessionStorage.clear()})
vi.mock('../legalReview',()=>({legalPublished:false,useLegalDocuments:()=>null}))
it('saves essential details, requires compensation and submits with consent',async()=>{
 const profile={full_name:'Alex Example',email:'alex@example.com',phone:'+919876543210',location:'Bengaluru',career_preferences:{preferred_locations:['Bengaluru']},total_experience:'5',notice_period_days:30,current_salary_lpa:'20',expected_salary_lpa:'25',skills:[],latest_resume:{original_name:'resume.pdf'}} as unknown as Candidate
 const update=vi.spyOn(api,'updateCandidate').mockResolvedValue(profile)
 vi.spyOn(api,'submitCandidate').mockResolvedValue(profile)
 const submit=vi.fn();render(<ApplicationDetails profile={profile} busy={false} submit={submit} replace={vi.fn()}/> )
 expect(screen.queryByText('Prefer to skip')).not.toBeInTheDocument()
 expect(screen.queryByRole('link',{name:/Personalise my profile/})).not.toBeInTheDocument()
 expect(screen.getByRole('spinbutton',{name:/Current CTC/})).toBeRequired()
 expect(screen.getByRole('spinbutton',{name:/Expected CTC/})).toBeRequired()
 fireEvent.click(screen.getByRole('checkbox',{name:/I confirm/}))
 fireEvent.submit(screen.getByRole('button',{name:'Submit application'}).closest('form')!)
 await waitFor(()=>expect(submit).toHaveBeenCalledWith(profile))
 expect(update).toHaveBeenCalledWith(expect.objectContaining({current_salary_lpa:'20',expected_salary_lpa:'25',notice_period_days:30}))
 expect(api.submitCandidate).toHaveBeenCalledWith(true,undefined,undefined)
})

it('requires contact details, CTC and consent and leaves career history untouched', () => {
 const profile={full_name:'Alex',email:'alex@example.com',phone:'9876543210',location:'Bengaluru',career_preferences:{preferred_locations:['Bengaluru']},total_experience:'5.0',notice_period_days:0,current_salary_lpa:'0.00',expected_salary_lpa:'25.00',skills:[]} as unknown as Candidate
 render(<ApplicationDetails profile={profile} busy={false} submit={vi.fn()} replace={vi.fn()}/> )
 const form=screen.getAllByRole('button',{name:'Submit application'}).at(-1)!.closest('form')!
 expect(form.checkValidity()).toBe(false)
 const consent=form.querySelector<HTMLInputElement>('input[type=checkbox]')!
 expect(consent.required).toBe(true)
 fireEvent.click(consent)
 expect(form.checkValidity()).toBe(true)
 const phone=form.querySelector<HTMLInputElement>('input[name=phone]')!
 fireEvent.change(phone,{target:{value:'12345'}})
 expect(form.checkValidity()).toBe(false)
 fireEvent.change(phone,{target:{value:'9876543210'}})
 for(const name of ['current','expected']){
  const field=form.querySelector<HTMLInputElement>(`input[name=${name}]`)!
  expect(field.required).toBe(true)
  const old=field.value
  fireEvent.change(field,{target:{value:''}})
  expect(form.checkValidity()).toBe(false)
  fireEvent.change(field,{target:{value:old}})
 }
 expect(form.checkValidity()).toBe(true)
})

it('uses numeric experience and LPA fields without changing other saved locations',async()=>{
 const profile={full_name:'Example',email:'example@example.test',phone:'9876543210',location:'bangalore',total_experience:'10.0',notice_period_days:15,current_salary_lpa:'35.00',expected_salary_lpa:'45.00',skills:[],career_preferences:{preferred_locations:['bangalore','Mumbai']}} as unknown as Candidate
 const update=vi.spyOn(api,'updateCandidate').mockResolvedValue(profile)
 vi.spyOn(api,'submitCandidate').mockResolvedValue(profile)
 const {container}=render(<ApplicationDetails profile={profile} busy={false} submit={vi.fn()} replace={vi.fn()}/> )
 expect(screen.getByRole('spinbutton',{name:/Total experience/})).toHaveValue(10)
 expect(screen.queryByRole('combobox',{name:/Total experience/})).toBeNull()
 expect(container.querySelector('.application-resume-facts')).toHaveTextContent('10 years experience')
 expect(container.querySelector('.application-resume-facts')).not.toHaveTextContent('Bengaluru')
 expect(container.querySelector('.application-resume-facts')).not.toHaveTextContent('bangalore')
 expect(screen.getByRole('spinbutton',{name:/Current CTC.*LPA/})).toHaveValue(35)
 expect(screen.getByRole('spinbutton',{name:/Expected CTC.*LPA/})).toHaveValue(45)
 fireEvent.change(screen.getByRole('spinbutton',{name:/Current CTC.*LPA/}),{target:{value:'40'}})
 fireEvent.click(screen.getByRole('button',{name:'Location *'}))
 fireEvent.click(screen.getByRole('checkbox',{name:'Bengaluru'}))
 fireEvent.click(screen.getByRole('checkbox',{name:'Delhi/NCR'}))
 fireEvent.click(screen.getByRole('button',{name:'Done'}))
 fireEvent.click(screen.getByRole('checkbox'))
 fireEvent.submit(screen.getByRole('button',{name:'Submit application'}).closest('form')!)
 await waitFor(()=>expect(update).toHaveBeenCalledWith(expect.objectContaining({current_salary_lpa:'40',expected_salary_lpa:'45',total_experience:'10',career_preferences:{availability:'Actively looking',preferred_locations:['Mumbai','Delhi/NCR']}})))
 expect(update.mock.calls[0][0]).not.toHaveProperty('location')
})

it('recovers the optional account-scoped draft in the application and saves it with the details',async()=>{
 const profile={id:1,full_name:'Example',email:'example@example.test',phone:'9876543210',location:'Bengaluru',career_preferences:{preferred_locations:['Bengaluru']},total_experience:'10',notice_period_days:15,current_salary_lpa:'35',expected_salary_lpa:'45',skills:[],meaningful_work:'Saved answer'} as unknown as Candidate
 sessionStorage.setItem('enter:candidate:1:answer-draft','My unfinished contribution')
 sessionStorage.setItem('enter:candidate:2:answer-draft','Other account')
 const update=vi.spyOn(api,'updateCandidate').mockResolvedValue(profile)
 vi.spyOn(api,'submitCandidate').mockResolvedValue(profile)
 const done=vi.fn();render(<ApplicationDetails profile={profile} busy={false} submit={done} replace={vi.fn()}/> )
 const answer=screen.getByRole('textbox',{name:/What is the most meaningful thing/})
 expect(answer).toHaveValue('My unfinished contribution')
 expect(answer).not.toBeRequired()
 fireEvent.change(answer,{target:{value:'Built a reliable payment system'}})
 expect(update).not.toHaveBeenCalled()
 expect(sessionStorage.getItem('enter:candidate:1:answer-draft')).toBe('Built a reliable payment system')
 fireEvent.click(screen.getByRole('checkbox'))
 fireEvent.submit(screen.getByRole('button',{name:'Submit application'}).closest('form')!)
 await waitFor(()=>expect(done).toHaveBeenCalled())
 expect(update).toHaveBeenCalledWith(expect.objectContaining({meaningful_work:'Built a reliable payment system',current_salary_lpa:'35',expected_salary_lpa:'45'}))
 expect(sessionStorage.getItem('enter:candidate:1:answer-draft')).toBeNull()
 expect(sessionStorage.getItem('enter:candidate:2:answer-draft')).toBe('Other account')
})
it('retains the optional answer after a failed save and retries without losing text',async()=>{
 const profile={id:1,full_name:'Example',email:'example@example.test',phone:'9876543210',location:'Bengaluru',career_preferences:{preferred_locations:['Bengaluru']},total_experience:'10',notice_period_days:15,current_salary_lpa:'35',expected_salary_lpa:'45',skills:[]} as unknown as Candidate
 const update=vi.spyOn(api,'updateCandidate').mockRejectedValueOnce(new Error('Connection unavailable')).mockResolvedValue(profile)
 vi.spyOn(api,'submitCandidate').mockResolvedValue(profile)
 const done=vi.fn();render(<ApplicationDetails profile={profile} busy={false} submit={done} replace={vi.fn()}/> )
 const answer=screen.getByRole('textbox',{name:/What is the most meaningful thing/})
 fireEvent.change(answer,{target:{value:'Keep my contribution'}})
 fireEvent.click(screen.getByRole('checkbox'))
 const form=screen.getByRole('button',{name:'Submit application'}).closest('form')!
 fireEvent.submit(form)
 await screen.findByText('Connection unavailable')
 expect(answer).toHaveValue('Keep my contribution')
 expect(sessionStorage.getItem('enter:candidate:1:answer-draft')).toBe('Keep my contribution')
 expect(done).not.toHaveBeenCalled()
 fireEvent.submit(form)
 await waitFor(()=>expect(done).toHaveBeenCalled())
 expect(update).toHaveBeenLastCalledWith(expect.objectContaining({meaningful_work:'Keep my contribution'}))
})

it('shows the three locations and Other, keeps consent required without a star, and anchors compact validation to the first field',()=>{
 const profile={id:1,full_name:'',email:'example@example.test',phone:'9876543210',location:'Bengaluru',career_preferences:{preferred_locations:['Bengaluru']},total_experience:'10',notice_period_days:15,current_salary_lpa:'35',expected_salary_lpa:'45',skills:[]} as unknown as Candidate
 const {container}=render(<ApplicationDetails profile={profile} busy={false} submit={vi.fn()} replace={vi.fn()}/> )
 fireEvent.click(screen.getByRole('button',{name:'Location *'}))
 for(const city of ['Bengaluru','Delhi/NCR','Mumbai','Other']) expect(screen.getByRole('checkbox',{name:city})).toBeInTheDocument()
 fireEvent.keyDown(screen.getByRole('button',{name:'Location *'}),{key:'Escape'})
 const consent=screen.getByRole('checkbox')
 expect(consent).toBeRequired()
 expect(consent.closest('label')).not.toHaveTextContent('*')
 const name=container.querySelector<HTMLInputElement>('input[name=name]')!
 vi.spyOn(name,'getBoundingClientRect').mockReturnValue({left:80,right:380,top:100,bottom:138,width:300,height:38,x:80,y:100,toJSON:()=>({})})
 const invalid=new Event('invalid',{cancelable:true})
 fireEvent(name,invalid)
 expect(invalid.defaultPrevented).toBe(true)
 expect(screen.getByRole('alert')).toHaveTextContent('Please fill in this field.')
 expect(screen.getByRole('alert')).toHaveStyle({left:'80px',top:'142px'})
 expect(screen.getByRole('alert').style.fontSize).toBe('10px')
 expect(screen.getByRole('alert').style.maxWidth).toBe('240px')
 fireEvent.input(name,{target:{value:'Example'}})
 expect(screen.queryByRole('alert')).toBeNull()
})

it('restores original career-interest form without extra recruiter consent or automatic discovery opt-in',async()=>{
 const profile={id:42,full_name:'Alex Example',email:'alex@example.invalid',phone:'9876543210',location:'Bengaluru',total_experience:'5',notice_period_days:30,current_salary_lpa:'20',expected_salary_lpa:'25',skills:[],work_preferences:['Remote'],career_preferences:{desired_role:'Backend Engineer',preferred_locations:['Bengaluru']},latest_resume:{original_name:'synthetic.pdf'}} as unknown as Candidate
 const update=vi.spyOn(api,'updateCandidate').mockResolvedValue(profile)
 vi.spyOn(api,'submitCandidate').mockResolvedValue(profile)
 const membership=vi.spyOn(api,'updateTalentNetwork').mockResolvedValue({joined:true,preferred_role:'Backend Engineer',preferred_location:'Bengaluru',work_preference:'remote',notice_period_days:30,availability:'open'})
 const apply=vi.spyOn(api,'applyOpportunity'),alerts=vi.spyOn(api,'setCandidateRoleWatch')
 const done=vi.fn();render(<ApplicationDetails talentNetwork profile={profile} busy={false} submit={done} replace={vi.fn()}/>)
 expect(screen.queryByRole('checkbox',{name:/authorised ENTER recruiters/})).not.toBeInTheDocument()
 expect(screen.queryByText(/consent has been withdrawn/)).not.toBeInTheDocument()
 expect(screen.queryByRole('textbox',{name:/What role are you looking for/})).not.toBeInTheDocument()
 expect(document.querySelector('input[name="desired_role"]')).toBeNull()
 expect(screen.getByRole('textbox',{name:/Phone number/}).closest('label')).toHaveClass('application-contact-phone')
 expect(screen.getByRole('combobox',{name:'Work setup'}).closest('fieldset')).toHaveClass('application-network-work')
 fireEvent.click(screen.getByRole('checkbox',{name:/I confirm/}))
 fireEvent.submit(screen.getByRole('button',{name:'Join talent network'}).closest('form')!)
 await waitFor(()=>expect(done).toHaveBeenCalled())
 expect(api.submitCandidate).toHaveBeenCalledWith(true,undefined,undefined,true)
 expect(membership).not.toHaveBeenCalled()
 expect(update).toHaveBeenCalled()
 expect(apply).not.toHaveBeenCalled();expect(alerts).not.toHaveBeenCalled()
})

it('requires a candidate selection and supports multiple locations plus Other',async()=>{
 const profile={id:1,full_name:'Example',email:'example@example.test',phone:'9876543210',location:'Bengaluru',total_experience:'5',notice_period_days:30,current_salary_lpa:'20',expected_salary_lpa:'25',skills:[]} as unknown as Candidate
 const update=vi.spyOn(api,'updateCandidate').mockResolvedValue(profile)
 vi.spyOn(api,'submitCandidate').mockResolvedValue(profile)
 render(<ApplicationDetails profile={profile} busy={false} submit={vi.fn()} replace={vi.fn()}/>)
 const form=screen.getByRole('button',{name:'Submit application'}).closest('form')!
 fireEvent.click(screen.getByRole('checkbox',{name:/I confirm/}))
 expect(form.checkValidity()).toBe(false)
 fireEvent.submit(form)
 expect(update).not.toHaveBeenCalled()
 if(!screen.queryByRole('checkbox',{name:'Mumbai'}))fireEvent.click(screen.getByRole('button',{name:'Location *'}))
 fireEvent.click(screen.getByRole('checkbox',{name:'Mumbai'}))
 fireEvent.click(screen.getByRole('checkbox',{name:'Bengaluru'}))
 fireEvent.click(screen.getByRole('checkbox',{name:'Other'}))
 expect(form.checkValidity()).toBe(false)
 expect(form.contains(screen.getByRole('textbox',{name:/Other locations/}))).toBe(false)
 expect(screen.queryByText('Separate locations with commas.')).toBeNull()
 fireEvent.change(screen.getByRole('textbox',{name:/Other locations/}),{target:{value:'  Pune, Hyderabad, pune  '}})
 expect(form.checkValidity()).toBe(true)
 fireEvent.click(screen.getByRole('button',{name:'Done'}))
 fireEvent.submit(form)
 await waitFor(()=>expect(update).toHaveBeenCalledWith(expect.objectContaining({career_preferences:{availability:'Actively looking',preferred_locations:['Mumbai','Bengaluru','Pune','Hyderabad']}})))
 expect(update.mock.calls[0][0]).not.toHaveProperty('location')
})

it.each([false,true])('saves company in confirmation (network=%s)',async(talentNetwork)=>{
 const profile={full_name:'Example',email:'example@example.test',phone:'9876543210',current_company:'Previous company',career_preferences:{preferred_locations:['Bengaluru']},skills:[]} as unknown as Candidate
 const update=vi.spyOn(api,'updateCandidate').mockResolvedValue(profile)
 vi.spyOn(api,'submitCandidate').mockResolvedValue(profile)
 render(<ApplicationDetails profile={profile} talentNetwork={talentNetwork} busy={false} submit={vi.fn()} replace={vi.fn()}/>)
 const company=screen.getByRole('textbox',{name:'Current company'})
 expect(company).toHaveValue('Previous company')
 expect(company).not.toBeRequired()
 expect(company).toHaveAttribute('maxlength','180')
 fireEvent.change(company,{target:{value:' New company '}})
 fireEvent.click(screen.getByRole('checkbox',{name:/I confirm/}))
 fireEvent.submit(company.closest('form')!)
 await waitFor(()=>expect(update).toHaveBeenCalledWith(expect.objectContaining({current_company:'New company'})))
})
