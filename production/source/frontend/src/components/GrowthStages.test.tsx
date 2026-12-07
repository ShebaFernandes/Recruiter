import '@testing-library/jest-dom/vitest'
import { act, cleanup, fireEvent, render, waitFor, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api'
import GrowthStages from './GrowthStages'

beforeEach(() => {
  vi.spyOn(api, 'checkHiringAttachment').mockResolvedValue({ detail: 'Checked' })
  Object.defineProperty(HTMLDialogElement.prototype, 'showModal', { configurable: true, value: vi.fn(function (this: HTMLDialogElement) { this.setAttribute('open', '') }) })
})

afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); vi.useRealTimers() })

describe('GrowthStages', () => {
  it('opens the founding form beside the selected card and restores both cards on close', () => {
    render(<GrowthStages />)
    fireEvent.click(screen.getByRole('button', { name: /build your founding team/i }))
    const form = screen.getByRole('form', { name: 'Founding team enquiry' })
    expect(within(form).getByLabelText('Company')).toBeRequired()
    expect(within(form).getByLabelText('Designation')).toBeRequired()
    expect(within(screen.getByRole('dialog')).getByRole('heading', { name: /your first few people/i })).toBeVisible()
    expect(within(screen.getByRole('dialog')).queryByRole('heading', { name: /the right leader changes/i })).not.toBeInTheDocument()
    fireEvent.click(within(form).getByRole('button', { name: 'Founding Engineer' }))
    expect(within(form).getByRole('button', { name: 'Founding Engineer' })).toHaveAttribute('aria-pressed', 'true')
    fireEvent.click(screen.getByRole('button', { name: 'Close growth enquiry' }))
    expect(screen.queryByRole('form')).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /the right leader changes/i })).toBeVisible()
  })

  it('submits the founding team details and uploaded notes', async () => {
    const submit = vi.spyOn(api, 'submitHiringEnquiry').mockResolvedValue({ id: 2, detail: 'Received' })
    render(<GrowthStages />)
    fireEvent.click(screen.getByRole('button', { name: /build your founding team/i }))
    const form = screen.getByRole('form', { name: 'Founding team enquiry' })
    fireEvent.change(within(form).getByLabelText('Phone / WhatsApp'), { target: { value: '1234567890' } })
    fireEvent.change(within(form).getByLabelText('Company'), { target: { value: 'Example Co' } })
    fireEvent.change(within(form).getByLabelText('Your name'), { target: { value: 'Alex Example' } })
    fireEvent.change(within(form).getByLabelText('Work email'), { target: { value: 'alex@example.com' } })
    fireEvent.click(within(form).getByText('Choose designation'))
    fireEvent.click(within(form).getByRole('button', { name: 'Founder' }))
    fireEvent.change(within(form).getByLabelText('What are you building?'), { target: { value: 'A useful product' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Founding Engineer' }))
    fireEvent.click(within(form).getByText('Choose location'))
    fireEvent.click(within(form).getByRole('button', { name: 'Bengaluru' }))
    fireEvent.change(within(form).getByLabelText('Upload JD or notes'), {
      target: { files: [new File(['Job Description'], 'notes.pdf', { type: 'application/pdf' })] },
    })
    await waitFor(() => expect(within(form).getByText('Job description checked. Ready to attach.')).toBeVisible())
    fireEvent.submit(form)
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    const body = submit.mock.calls[0][0]
    expect(body.get('kind')).toBe('founding')
    expect(body.get('product')).toBe('A useful product')
    expect(body.getAll('categories')).toEqual(['Founding Engineer'])
    expect(body.has('people_count')).toBe(false)
    expect((body.get('attachment') as File).name).toBe('notes.pdf')
  })

  it('validates and submits the leadership search with confidentiality choice', async () => {
    const submit = vi.spyOn(api, 'submitHiringEnquiry').mockResolvedValue({ id: 3, detail: 'Received' })
    render(<GrowthStages />)
    fireEvent.click(screen.getByRole('button', { name: 'Find Leadership' }))
    const form = screen.getByRole('form', { name: 'Leadership enquiry' })
    fireEvent.change(within(form).getByLabelText('Upload JD or notes'), { target: { files: [new File(['Job Description'], 'role.pdf', { type: 'application/pdf' })] } })
    expect(within(form).getByRole('switch', { name: 'Keep this search confidential' })).toBeChecked()
    await waitFor(() => expect(within(form).getByText('Job description checked. Ready to attach.')).toBeVisible())
    fireEvent.submit(form)
    expect(screen.getByText('Please select at least one hiring category.')).toHaveAttribute('role', 'status')
    fireEvent.change(within(form).getByLabelText('Phone / WhatsApp'), { target: { value: '1234567890' } })
    fireEvent.change(within(form).getByLabelText('Company'), { target: { value: 'Example Co' } })
    fireEvent.change(within(form).getByLabelText('Your name'), { target: { value: 'Alex Example' } })
    fireEvent.change(within(form).getByLabelText('Work email'), { target: { value: 'alex@example.com' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Engineering Leader' }))
    fireEvent.change(within(form).getByLabelText('What needs to be fundamentally different 12 months after this person joins for you to call them an exceptional hire?'), { target: { value: 'Raise the bar' } })
    fireEvent.click(within(form).getByLabelText('Keep this search confidential'))
    await waitFor(() => expect(within(form).getByText('Job description checked. Ready to attach.')).toBeVisible())
    fireEvent.submit(form)
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    const body = submit.mock.calls[0][0]
    expect(body.get('kind')).toBe('leadership')
    expect(body.getAll('categories')).toEqual(['Engineering Leader'])
    expect(body.get('role_title')).toBe('Engineering Leader')
    expect(body.get('confidential')).toBe('false')
    expect(body.get('outcome')).toBe('Raise the bar')
  })
})

it('shows dedicated Figma photos in enquiry panels and restores focus', () => {
  render(<GrowthStages />)
  const opener = screen.getByRole('button', { name: 'Build Your Founding Team' })
  opener.focus()
  fireEvent.click(opener)
  expect(within(screen.getByRole('dialog')).getByRole('img')).toHaveAttribute('src', expect.stringContaining('founding-panel'))
  fireEvent.click(screen.getByRole('button', { name: 'Close growth enquiry' }))
  expect(document.activeElement).toBe(opener)
  fireEvent.click(screen.getByRole('button', { name: 'Find Leadership' }))
  expect(within(screen.getByRole('dialog')).getByRole('img')).toHaveAttribute('src', expect.stringContaining('leadership-panel'))
})

it('keeps the selected outer photos static with no carousel controls', () => {
  vi.useFakeTimers()
  vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() })))
  render(<GrowthStages />)
  const founding = screen.getByRole('region', { name: 'founding stories' })
  const leadership = screen.getByRole('region', { name: 'leadership stories' })
  expect(within(founding).getByRole('img')).toHaveAttribute('src', expect.stringContaining('founding-2'))
  expect(within(leadership).getByRole('img')).toHaveAttribute('src', expect.stringContaining('leadership-2'))
  fireEvent.keyDown(founding, { key: 'ArrowRight' })
  act(() => vi.advanceTimersByTime(20000))
  for (const card of [founding, leadership]) {
    expect(card).toHaveAttribute('data-motion-phase', 'rest')
    expect(card).not.toHaveAttribute('aria-roledescription', 'carousel')
    expect(within(card).queryByRole('navigation')).not.toBeInTheDocument()
    expect(within(card).getAllByRole('img')).toHaveLength(1)
  }
  expect(within(founding).getByRole('img')).toHaveAttribute('src', expect.stringContaining('founding-2'))
})

 it('animates enquiry photos without changing entered form data', () => {
  vi.useFakeTimers()
  vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() })))
  render(<GrowthStages />)
  fireEvent.click(screen.getByRole('button', { name: 'Build Your Founding Team' }))
  const form = screen.getByRole('form', { name: 'Founding team enquiry' })
  fireEvent.change(within(form).getByLabelText('Company'), { target: { value: 'Keep my draft' } })
  const photos = screen.getByRole('region', { name: 'founding enquiry photos' })
  act(() => vi.advanceTimersByTime(4500))
  expect(photos).toHaveAttribute('data-motion-phase', 'contract')
  act(() => vi.advanceTimersByTime(350))
  expect(photos).toHaveAttribute('data-motion-phase', 'travel')
  act(() => vi.advanceTimersByTime(930))
  expect(photos).toHaveAttribute('data-motion-phase', 'expand')
  act(() => vi.advanceTimersByTime(570))
  expect(photos).toHaveAttribute('data-motion-phase', 'rest')
  expect(within(photos).getByRole('group')).toHaveAttribute('aria-label', '2 of 3')
  expect(within(form).getByLabelText('Company')).toHaveValue('Keep my draft')
})


it('uses responsive compressed photos and prioritizes the active dialog image', () => {
  render(<GrowthStages />)
  const outside = screen.getByAltText('Product planning with a notebook and laptop')
  expect(outside).toHaveAttribute('src', expect.stringContaining('.webp'))
  expect(outside).toHaveAttribute('srcset', expect.stringContaining('480w'))
  expect(outside).toHaveAttribute('srcset', expect.stringContaining('960w'))
  fireEvent.click(screen.getByRole('button', { name: 'Build Your Founding Team' }))
  const image = within(screen.getByRole('dialog')).getByRole('img')
  expect(image).toHaveAttribute('srcset', expect.stringContaining('960w'))
  expect(image).toHaveAttribute('fetchpriority', 'high')
})

it('checks a selected resume immediately without submitting an enquiry', async () => {
  vi.mocked(api.checkHiringAttachment).mockRejectedValue(new Error('This looks like a resume. Please upload a job description.'))
  const submit = vi.spyOn(api, 'submitHiringEnquiry')
  render(<GrowthStages />)
  fireEvent.click(screen.getByRole('button', { name: 'Find Leadership' }))
  const form = screen.getByRole('form', { name: 'Leadership enquiry' })
  expect(within(form).getByText('Leadership')).toBeVisible()
  expect(within(form).getByRole('textbox', { name: /What needs to be fundamentally/ })).not.toBeRequired()
  fireEvent.change(within(form).getByLabelText('Upload JD or notes'), { target: { files: [new File(['Synthetic resume'], 'resume.pdf', { type: 'application/pdf' })] } })
  expect(await within(form).findByText('This looks like a resume. Please upload a job description.')).toBeVisible()
  expect(api.checkHiringAttachment).toHaveBeenCalledTimes(1)
  expect(submit).not.toHaveBeenCalled()
})


it.each(['Build Your Founding Team', 'Find Leadership'])('shows a missing JD popup for %s', (action) => {
  render(<GrowthStages />)
  fireEvent.click(screen.getByRole('button', { name: action }))
  const field = screen.getByLabelText('Upload JD or notes')
  fireEvent.invalid(field)
  expect(screen.getAllByRole('alert').some(item => item.textContent?.includes('Please upload a JD'))).toBe(true)
  expect(field).toBeInvalid()
})

it.each(['Build Your Founding Team', 'Find Leadership'])('shows an immediate phone warning in %s', action => {
  render(<GrowthStages />)
  fireEvent.click(screen.getByRole('button', { name: action }))
  fireEvent.input(screen.getByLabelText('Phone / WhatsApp'), { target: { value: '1234567' } })
  expect(screen.getByRole('alert')).toHaveTextContent('Please enter a valid 10-digit phone number.')
})
