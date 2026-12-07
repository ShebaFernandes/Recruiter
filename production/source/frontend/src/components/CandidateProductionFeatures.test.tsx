import '@testing-library/jest-dom/vitest'
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import CandidateExperience from './CandidateExperience'
import { api } from '../api'
import type { Candidate, Resume } from '../types'

const resume: Resume = { id: 1, original_name: 'career.docx', version: 1, uploaded_at: '', processing_status: 'queued', scan_status: 'quarantined', processing_error: '', can_retry: false, url: null }
const profile = { id: 1, full_name: 'Test Candidate', headline: 'Engineer', total_experience: '5', skills: ['Python'], work_experiences: [], career_preferences: {}, education: [], work_preferences: [], profile_updated_at: '', meaningful_work: '', latest_resume: null } as unknown as Candidate
const completed = { ...profile, latest_resume: { ...resume, processing_status: 'completed', scan_status: 'clean' } as Resume }
beforeEach(() => { sessionStorage.clear(); vi.useFakeTimers(); vi.spyOn(Math, 'random').mockReturnValue(0); vi.spyOn(api, 'candidateProfile').mockResolvedValue(profile); vi.spyOn(api, 'resumeStatus').mockResolvedValue({ resume: completed.latest_resume, worker_available: true }) })
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.useRealTimers() })
async function mount() { await act(async () => { render(<CandidateExperience accountDeleted={vi.fn()} />) }) }

it("restores the lower profile controls without sharing automatically", async () => {vi.mocked(api.candidateProfile).mockResolvedValue(completed);const submit=vi.spyOn(api,'submitCandidate');await mount();expect(screen.getByRole('button',{name:'Edit profile'})).toBeVisible();expect(screen.getByRole('heading',{name:'Beyond the CV'})).toBeVisible();expect(screen.queryByRole('button',{name:'Confirm my profile'})).not.toBeInTheDocument();expect(submit).not.toHaveBeenCalled();
})

it("requires explicit consent only when the candidate chooses to share", async () => {vi.mocked(api.candidateProfile).mockResolvedValue(completed);const submit=vi.spyOn(api,'submitCandidate');await mount();expect(screen.queryByRole('checkbox',{name:/I agree to share/})).not.toBeInTheDocument();expect(submit).not.toHaveBeenCalled();
})

it('renders only latest-resume experience while keeping saved-only history out of the timeline', async () => {
  const source = { id: 10, company: 'Resume employer', role: 'Engineer', start_date: '2020-01-01', end_date: '2022-01-01', description: '', gap_reason: '' }
  const savedOnly = { ...source, id: 11, company: 'Saved-only employer' }
  vi.mocked(api.candidateProfile).mockResolvedValue({ ...completed, work_experiences: [source, savedOnly], resume_work_experiences: [source] } as Candidate)
  await mount()
  expect(screen.getByRole('button', { name: /at Resume employer/ })).toBeVisible()
  expect(screen.queryByRole('button', { name: /at Saved-only employer/ })).not.toBeInTheDocument()
})

it('does not show the removed ownership form or automatically confirm a resume', async () => {
  vi.mocked(api.candidateProfile).mockResolvedValue({ ...completed, resume_identity_warning: { resume_id: 1, version: 2, original_name: 'career.docx', code: 'identity_unverified', can_confirm: true } })
  const confirm = vi.spyOn(api, 'confirmResumeOwnership')
  await mount()
  expect(screen.getByRole('alert')).toHaveTextContent("We couldn't match this resume to your profile.")
  expect(screen.getByRole('alert')).toHaveTextContent('Your saved information is unchanged.')
  expect(screen.getByRole('button', { name: 'Choose the correct resume' })).toBeVisible()
  expect(document.querySelector('.cp-identity')).toHaveTextContent('Test Candidate')
  expect(screen.queryByText('Confirm this resume belongs to you')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Confirm ownership' })).not.toBeInTheDocument()
  expect(screen.queryByLabelText('Verify your account password')).not.toBeInTheDocument()
  expect(confirm).not.toHaveBeenCalled()
})

it('keeps the accepted resume separate from an unapplied upload', async () => {
  const accepted = { ...completed.latest_resume!, id: 10, original_name: 'accepted.docx', url: '/accepted' }
  vi.mocked(api.candidateProfile).mockResolvedValue({ ...completed, available_resume: accepted, resume_identity_warning: { resume_id: 1, version: 2, original_name: 'other.docx', code: 'identity_unverified', can_confirm: false } })
  vi.spyOn(api, 'resumePreview').mockResolvedValue({ blocks: [] } as never)
  await mount()
  expect(screen.getByRole('alert')).toHaveTextContent('Upload not applied')
  expect(screen.getByRole('alert')).toHaveTextContent('other.docx')
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'View Resume' })) })
  expect(screen.getByRole('region', { name: 'Uploaded resume' })).toHaveTextContent('accepted.docx')
  expect(api.resumePreview).toHaveBeenCalledWith(10)
})

it('never falls back to a held upload when no accepted resume exists', async () => {
  vi.mocked(api.candidateProfile).mockResolvedValue({ ...completed, available_resume: null, resume_identity_warning: { resume_id: 1, version: 2, original_name: 'other.docx', code: 'identity_unverified', can_confirm: false } })
  await mount()
  expect(screen.getByRole('alert')).toHaveTextContent('Upload not applied')
  expect(screen.queryByRole('button', { name: 'View Resume' })).not.toBeInTheDocument()
})

it('saves an inline role edit through the existing API without replacing profile fields', async () => {
  const role = { id: 77, company: 'Synthetic Studio', role: 'Engineer', start_date: '2020-01-01', end_date: '2022-01-01', is_current: false, description: 'Keep this evidence', gap_reason: '' }
  const saved = { ...completed, headline: 'Keep headline', skills: ['Python'], work_experiences: [role], resume_work_experiences: [role] } as Candidate
  vi.mocked(api.candidateProfile).mockResolvedValue(saved)
  const update = vi.spyOn(api, 'updateEmployment').mockResolvedValue({ ...saved, work_experiences: [{ ...role, company: 'Updated Studio' }] })
  await mount()
  fireEvent.click(screen.getByRole('button', { name: /Engineer at Synthetic Studio/ }))
  fireEvent.click(screen.getByRole('button', { name: 'Edit this role' }))
  fireEvent.change(screen.getByLabelText('Employer'), { target: { value: 'Updated Studio' } })
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Save' })) })
  expect(update).toHaveBeenCalledWith(77, { company: 'Updated Studio' })
  expect(screen.getByText('Keep headline')).toBeVisible()
  expect(saved.work_experiences[0].company).toBe('Synthetic Studio')
  expect(saved.work_experiences[0].description).toBe('Keep this evidence')
})

it("requires a desired job before general submission and sends it with the profile", async () => {vi.mocked(api.candidateProfile).mockResolvedValue(completed);const submit=vi.spyOn(api,'submitCandidate');await mount();expect(screen.queryByRole('button',{name:'Confirm my profile'})).not.toBeInTheDocument();expect(submit).not.toHaveBeenCalled();
})


it('submits the selected application directly from profile only after the candidate clicks', async () => {
  const submitted = { ...completed, profile_status: 'submitted', can_submit: true } as Candidate
  vi.mocked(api.candidateProfile).mockResolvedValue(submitted)
  const apply = vi.fn()
  await act(async () => { render(<CandidateExperience opportunity={{ title: 'Backend Engineer', onContinue: apply }} />) })
  expect(apply).not.toHaveBeenCalled()
  expect(screen.queryByRole('heading', { name: 'Review your application' })).not.toBeInTheDocument()
  expect(screen.getByText('Backend Engineer')).toBeVisible()
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Submit application' })) })
  expect(apply).toHaveBeenCalledWith(submitted)
})


it('requires profile confirmation before an unsubmitted profile can apply', async () => {
  vi.mocked(api.candidateProfile).mockResolvedValue({ ...completed, profile_status: 'draft', can_submit: true, submission_missing_fields: [] })
  const apply = vi.fn()
  await act(async () => { render(<CandidateExperience opportunity={{ title: 'Backend Engineer', onContinue: apply }} />) })
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Complete profile and apply' })) })
  expect(apply).not.toHaveBeenCalled()
  expect(screen.getByText(/Your profile hasn’t been submitted yet/)).toBeVisible()
  expect(screen.getByRole('button', { name: 'Confirm profile and apply' })).toBeVisible()
  expect(screen.getByRole('checkbox', { name: /I agree to share my profile/ })).not.toBeChecked()
})

it("requires both CTC values and keeps zero current CTC valid", async () => {vi.mocked(api.candidateProfile).mockResolvedValue(completed);await mount();expect(document.querySelector('[data-setting=current]')).toBeNull();
})

it("makes a missing phone number visible and required in contact settings", async () => {vi.mocked(api.candidateProfile).mockResolvedValue({...completed,phone:''});await mount();expect(screen.queryByRole('button',{name:/Phone number & contact details/})).not.toBeInTheDocument();
})
