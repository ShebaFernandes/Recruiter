import '@testing-library/jest-dom/vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { api } from '../api'
import Careers from './Careers'

const serviceNotice = vi.hoisted(() => ({ enabled: false }))
vi.mock('../legalReview', () => ({ useLegalDocuments: () => serviceNotice.enabled ? { resume_processing: { text:'Fictional requested service', version:'fictional-service-v1', sha256:'a'.repeat(64), unpublished:false } } : null }))

vi.mock('../api', () => ({ api: { submitCareerApplication: vi.fn() } }))
afterEach(() => { serviceNotice.enabled = false; document.body.innerHTML = ''; vi.restoreAllMocks(); vi.clearAllMocks(); vi.unstubAllGlobals() })

it.each([false, true])('submits the selected position and truthful notice version (notice=%s)', async enabled => {
  serviceNotice.enabled = enabled
  vi.mocked(api.submitCareerApplication).mockResolvedValue({ id: 1, detail: 'Received' })
  // jsdom does not populate FormData from programmatically assigned FileLists.
  const BrowserFormData = globalThis.FormData
  vi.stubGlobal('FormData', class extends BrowserFormData {
    constructor(form?: HTMLFormElement) {
      super(form)
      if (form) for (const input of form.querySelectorAll<HTMLInputElement>('input[type="file"]')) {
        if (input.files?.[0]) this.set(input.name, input.files[0])
      }
    }
  })
  render(<Careers />)
  fireEvent.click(screen.getByRole('button', { name: /Recruitment Specialist/ }))
  fireEvent.click(screen.getByRole('tab', { name: 'Application' }))
  fireEvent.change(screen.getByLabelText('Name *', { exact: true }), { target: { value: 'Fictional Applicant' } })
  fireEvent.change(screen.getByLabelText('Email *', { exact: true }), { target: { value: 'fictional@example.test' } })
  fireEvent.change(screen.getByLabelText('Phone *', { exact: true }), { target: { value: '9000000000' } })
  fireEvent.change(screen.getByLabelText(/Current company/), {target: {value: 'Example Ltd'}})
  fireEvent.change(screen.getByLabelText('Current location'), {target: {value: 'Pune'}})
  fireEvent.change(screen.getByLabelText(/Total experience/), {target: {value: '0'}})
  fireEvent.change(screen.getByLabelText(/Notice period/), {target: {value: '0'}})
  fireEvent.change(screen.getByLabelText(/Current CTC/), { target: { value: '12.5' } })
  fireEvent.change(screen.getByLabelText(/Expected CTC/), { target: { value: '18' } })
  fireEvent.change(screen.getByLabelText('LinkedIn Profile *'), { target: { value: 'https://linkedin.com/in/fictional' } })
  fireEvent.change(screen.getByLabelText(/Why ENTER\?/), { target: { value: 'My original answer' } })
  fireEvent.change(screen.getByLabelText(/Resume Upload/), { target: { files: [new File(['%PDF-1.4 fictional'], 'fictional.pdf', { type: 'application/pdf' })] } })
  // jsdom cannot mark its synthetic FileList as satisfying a native required upload.
  vi.spyOn(HTMLFormElement.prototype, 'reportValidity').mockReturnValue(true)
  fireEvent.submit(document.querySelector('#career-application')!)
  await waitFor(() => expect(api.submitCareerApplication).toHaveBeenCalledOnce())
  await waitFor(() => expect(screen.queryByRole('region', { name: 'Job details' })).not.toBeInTheDocument())
  const body = vi.mocked(api.submitCareerApplication).mock.calls[0][0]
  expect(body.get('position')).toBe('Recruitment Specialist · Recruiters-IND · Bengaluru -IND')
  expect(body.get('motivation')).toBe('My original answer')
  expect(body.get('resume_processing_version')).toBe(enabled ? 'fictional-service-v1' : null)
})

it('requires every visible application field', () => {
  render(<Careers />)
  fireEvent.click(screen.getByRole('button', { name: /Recruitment Specialist/ }))
  fireEvent.click(screen.getByRole('tab', { name: 'Application' }))
  const form = document.querySelector('#career-application') as HTMLFormElement
  for (const field of form.querySelectorAll('input, select, textarea')) expect(field).toBeRequired()
  expect(form.checkValidity()).toBe(false)
})
