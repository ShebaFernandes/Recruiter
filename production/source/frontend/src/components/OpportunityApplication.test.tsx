import '@testing-library/jest-dom/vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, afterEach, describe, expect, it, vi } from 'vitest'
import type { Candidate } from '../types'
import { api } from '../api'
import OpportunityApplication from './OpportunityApplication'
import { applicationProfileReady } from '../opportunityApplication'

const { reviewed } = vi.hoisted(() => ({ reviewed: { value: null as Candidate | null } }))
vi.mock('./ApplicationDetails', () => ({ default: ({ busy, submit }: { busy?: boolean; submit: (p: Candidate) => void }) => <button disabled={busy} onClick={() => submit(reviewed.value!)}>{busy ? 'Submitting…' : 'Submit application'}</button> }))
vi.mock('./PlatformBackground', () => ({ default: ({ children }: { children: React.ReactNode }) => <>{children}</> }))
const ready = { full_name: 'Alex Example', location: 'Bengaluru', profile_status: 'submitted', can_submit: true, profile_updated_at: 'v1', latest_resume: { id: 9, original_name: 'alex.pdf', processing_status: 'completed', scan_status: 'clean' } } as Candidate
const role = { id: 'backend-engineer', title: 'Backend Engineer' }
beforeEach(() => { vi.spyOn(api,'talentNetwork').mockResolvedValue({joined:false,preferred_role:'',preferred_location:'',work_preference:'',notice_period_days:null,availability:'open'});vi.spyOn(window, 'scrollTo').mockImplementation(() => {}) })
afterEach(() => { cleanup(); vi.restoreAllMocks(); sessionStorage.clear() })
function setup(profile = ready) {
  reviewed.value = profile
  vi.spyOn(api, 'candidateProfile').mockResolvedValue(profile)
  return render(<OpportunityApplication role={role} onBack={vi.fn()} />)
}
async function confirm() {
  await screen.findByRole('button', { name: 'Submit application' })
}
describe('opportunity application', () => {
  it('opens a processed CV for completion but does not submit a draft profile', async () => {
    const submit = vi.spyOn(api, 'applyOpportunity')
    setup({ ...ready, profile_status: 'draft', can_submit: false })
    expect(await screen.findByRole('button', { name: 'Submit application' })).toBeVisible()
    expect(screen.queryByRole('heading', { name: 'Review your application' })).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Choose your CV' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Submit application' })).toBeEnabled()
    fireEvent.click(screen.getByRole('button', { name: 'Submit application' }))
    expect(submit).not.toHaveBeenCalled()
  })

  it('automatically selects the current CV and requires explicit confirmation before submitting the remembered role', async () => {
    sessionStorage.setItem('enter-opportunity-intent', role.id)
    const submit = vi.spyOn(api, 'applyOpportunity').mockResolvedValue({ detail: 'Your application has been received.' })
    setup(); await confirm()
    expect(submit).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Submit application' }))
    expect(await screen.findByText('Your application has been received.')).toBeVisible()
    expect(submit).toHaveBeenCalledWith(role.id, '')
    expect(sessionStorage.getItem('enter-opportunity-intent')).toBeNull()
  })
  it('uploads a new CV through the existing API before opening profile review', async () => {
    const upload = vi.spyOn(api, 'uploadResume').mockResolvedValue(ready)
    setup({ ...ready, latest_resume: null, profile_status: 'draft' })
    const input = await screen.findByLabelText('Upload your CV')
    fireEvent.change(input, { target: { files: [new File(['cv'], 'alex.pdf', { type: 'application/pdf' })] } })
    expect(await screen.findByRole('button', { name: 'Submit application' })).toBeVisible()
    expect(upload).toHaveBeenCalledTimes(1)
  })
  it('uploads a dropped CV through the same protected upload API', async () => {
    const upload = vi.spyOn(api, 'uploadResume').mockResolvedValue(ready)
    const { container } = setup({ ...ready, latest_resume: null, profile_status: 'draft' })
    await screen.findByLabelText('Upload your CV')
    const file = new File(['cv'], 'alex.docx')
    fireEvent.drop(container.querySelector('.opp-cv-dropzone')!, { dataTransfer: { files: [file] } })
    expect(await screen.findByRole('button', { name: 'Submit application' })).toBeVisible()
    expect(upload).toHaveBeenCalledWith(file)
  })
  it('rejects invalid files and retains the upload screen on API errors', async () => {
    const upload = vi.spyOn(api, 'uploadResume').mockRejectedValue(new Error('Scanner unavailable. Please retry.'))
    setup({ ...ready, latest_resume: null })
    const input = await screen.findByLabelText('Upload your CV')
    fireEvent.change(input, { target: { files: [new File(['x'], 'bad.exe')] } })
    expect(upload).not.toHaveBeenCalled()
    expect(screen.getByRole('alert')).toHaveTextContent('Choose a PDF or DOCX')
    fireEvent.change(input, { target: { files: [new File(['cv'], 'alex.pdf')] } })
    expect(await screen.findByText('Scanner unavailable. Please retry.')).toBeVisible()
  })
  it('requires another review when the CV changes before submission', async () => {
    const submit = vi.spyOn(api, 'applyOpportunity')
    setup(); await confirm()
    vi.mocked(api.candidateProfile).mockResolvedValue({ ...ready, profile_updated_at: 'v2' })
    fireEvent.click(screen.getByRole('button', { name: 'Submit application' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Please review it again')
    expect(submit).not.toHaveBeenCalled()
  })
  it('keeps the application retryable after a submission error', async () => {
    vi.spyOn(api, 'applyOpportunity').mockRejectedValue(new Error('Please try again.'))
    setup(); await confirm()
    fireEvent.click(screen.getByRole('button', { name: 'Submit application' }))
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Please try again.'))
    expect(screen.getByRole('button', { name: 'Submit application' })).toBeEnabled()
  })
  it('shows a processing message with a recovery option when the current CV is still being checked', async () => {
    setup({ ...ready, latest_resume: { ...ready.latest_resume!, processing_status: 'processing', scan_status: 'scanning' } })
    expect(await screen.findByRole('heading', { name: 'While we get to know you…' })).toBeVisible()
    expect(screen.queryByRole('heading', { name: 'Choose your CV' })).not.toBeInTheDocument()
  })
  it('shows a failure message with a retry and replace option when CV processing failed', async () => {
    setup({ ...ready, latest_resume: { ...ready.latest_resume!, processing_status: 'failed', can_retry: true } })
    expect(await screen.findByRole('heading', { name: 'We couldn’t finish this resume' })).toBeVisible()
    expect(screen.getByRole('button', { name: 'Retry processing' })).toBeVisible()
    expect(screen.getByLabelText('Upload a replacement resume')).toBeInTheDocument()
  })
  it('blocks draft profiles, pending processing, unsafe scans and unresolved ownership ', () => {
    expect(applicationProfileReady(ready)).toBe(true)
    for (const patch of [{ latest_resume: null }, { profile_status: 'draft' }, { can_submit: false }, { resume_identity_warning: { code: 'identity_unverified' } }, { latest_resume: { ...ready.latest_resume!, processing_status: 'processing' } }, { latest_resume: { ...ready.latest_resume, scan_status: 'infected' } }]) {
      expect(applicationProfileReady({ ...ready, ...patch } as Candidate)).toBeFalsy()
    }
  })
})

it('joins the talent network without creating an opportunity application', async () => {
  reviewed.value = ready
  vi.spyOn(api, 'candidateProfile').mockResolvedValue(ready)
  const apply = vi.spyOn(api, 'applyOpportunity')
  const membership = vi.spyOn(api, 'talentNetwork').mockRejectedValue(new Error('Local membership API is unavailable'))
  render(<OpportunityApplication talentNetwork embedded role={{id:'talent-network',title:'ENTER Talent Network'}} onBack={vi.fn()}/>)
  fireEvent.click(await screen.findByRole('button',{name:'Submit application'}))
  expect(await screen.findByText('You’re in the talent network')).toBeVisible()
  expect(apply).not.toHaveBeenCalled()
  expect(screen.getByRole('link',{name:'Personalise my profile'})).toBeVisible()
  expect(membership).not.toHaveBeenCalled()
})
