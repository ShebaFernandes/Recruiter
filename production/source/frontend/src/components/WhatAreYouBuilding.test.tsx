import '@testing-library/jest-dom/vitest'
import { act, cleanup, fireEvent, render, waitFor, screen, within } from '@testing-library/react'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api'
import WhatAreYouBuilding from './WhatAreYouBuilding'
import { loadHiringDrawer } from './hiringDrawerLoader'

// The regular landing prewarms its dialog after the intro.
beforeAll(() => loadHiringDrawer())

beforeEach(() => { vi.spyOn(api, 'checkHiringAttachment').mockResolvedValue({ detail: 'Checked' }) })

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('WhatAreYouBuilding', () => {
  it('opens the hiring enquiry with blank fields', () => {
    render(<WhatAreYouBuilding />)
    fireEvent.click(screen.getByRole('button', { name: 'Find Talent' }))
    expect(screen.getByRole('dialog', { name: "Let's find your next great hire." })).toBeVisible()
    expect(within(screen.getByRole('dialog')).queryByText(/I'm looking for a/)).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Close hiring enquiry' }))
    fireEvent.animationEnd(screen.getByRole('dialog'))
  })

  it('opens team and drive enquiries without prefilling fields', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date(2026, 9, 28, 12))
    render(<WhatAreYouBuilding />)
    fireEvent.click(screen.getByRole('tab', { name: 'Build My Team' }))
    fireEvent.click(screen.getByRole('button', { name: 'Build My Team' }))
    expect(screen.getByRole('dialog', { name: "Let's build your team." })).toBeVisible()
    expect(screen.queryByLabelText('Team or department focus')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Exact openings')).not.toBeInTheDocument()
    fireEvent.keyDown(document, { key: 'Escape' })
    act(() => { vi.advanceTimersByTime(300) })
    fireEvent.click(screen.getByRole('tab', { name: 'Conduct a Recruitment Drive' }))
    fireEvent.click(screen.getByRole('button', { name: 'Plan My Drive' }))
    expect(screen.getByRole('dialog', { name: "Let's plan your hiring drive." })).toBeVisible()
    expect(screen.queryByLabelText('Exact openings')).not.toBeInTheDocument()
    expect(within(screen.getByRole('dialog')).queryByLabelText('Target hiring date')).not.toBeInTheDocument()
  })

  it('checks an uploaded JD and restores focus after closing', async () => {
    vi.useFakeTimers()
    render(<WhatAreYouBuilding />)
    const opener = screen.getByRole('button', { name: 'Find Talent' })
    opener.focus()
    fireEvent.click(opener)
    const dialog = screen.getByRole('dialog')
    expect(within(dialog).getByRole('button', { name: 'Close hiring enquiry' })).toHaveFocus()
    const upload = within(dialog).getByLabelText("Upload JD's")
    fireEvent.change(upload, { target: { files: [new File(['test'], 'role.pdf', { type: 'application/pdf' })] } })
    await act(async () => { await Promise.resolve() })
    expect(within(dialog).getByText('role.pdf')).toBeVisible()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Remove' }))
    expect(within(dialog).queryByText('role.pdf')).toBeNull()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Close hiring enquiry' }))
    act(() => { vi.advanceTimersByTime(300) })
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(opener).toHaveFocus()
  })

  it('renders once with Hire Talent selected by default', () => {
    render(<WhatAreYouBuilding />)
    expect(screen.getAllByRole('heading', { name: 'What are you building next?' })).toHaveLength(1)
    expect(screen.getByRole('tab', { name: 'Hire Talent' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('button', { name: 'Find Talent' })).toBeVisible()
  })

  it('switches tabs with pointer and keyboard controls', () => {
    render(<WhatAreYouBuilding />)
    fireEvent.click(screen.getByRole('tab', { name: 'Build My Team' }))
    expect(screen.getByRole('button', { name: 'Build My Team' })).toBeVisible()

    const teamTab = screen.getByRole('tab', { name: 'Build My Team' })
    fireEvent.keyDown(teamTab, { key: 'ArrowRight' })
    expect(screen.getByRole('tab', { name: 'Conduct a Recruitment Drive' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('button', { name: 'Plan My Drive' })).toBeVisible()
  })

  it('keeps selected hiring values in frontend state', () => {
    render(<WhatAreYouBuilding />)
    fireEvent.click(screen.getByRole('button', { name: 'Role to hire: Frontend Engineer' }))
    fireEvent.click(screen.getByRole('option', { name: 'Backend Engineer' }))
    fireEvent.click(screen.getByRole('button', { name: 'Hiring location: Hyderabad' }))
    fireEvent.click(screen.getByRole('option', { name: 'Pune' }))
    expect(screen.getByRole('button', { name: 'Role to hire: Backend Engineer' })).toBeVisible()
    expect(screen.getByRole('button', { name: 'Hiring location: Pune' })).toBeVisible()

    fireEvent.click(screen.getByRole('tab', { name: 'Build My Team' }))
    const panel = screen.getByRole('tabpanel')
    fireEvent.click(within(panel).getByRole('button', { name: 'Team size: 6 people' }))
    fireEvent.click(screen.getByRole('option', { name: '10 people' }))
    expect(within(panel).getByRole('button', { name: 'Team size: 10 people' })).toBeVisible()

    fireEvent.click(screen.getByRole('tab', { name: 'Conduct a Recruitment Drive' }))
    fireEvent.click(screen.getByRole('button', { name: 'Role for recruitment drive: Backend Engineer' }))
    fireEvent.click(screen.getByRole('option', { name: 'AI/ML / Data Science' }))
    fireEvent.click(screen.getByRole('button', { name: 'Recruitment drive location: Bengaluru' }))
    fireEvent.click(screen.getByRole('option', { name: 'Pune' }))
    expect(screen.getByRole('button', { name: 'Role for recruitment drive: AI/ML / Data Science' })).toBeVisible()
    expect(screen.getByRole('button', { name: 'Recruitment drive location: Pune' })).toBeVisible()
  })

  it('supports keyboard selection in compact dropdowns', () => {
    render(<WhatAreYouBuilding />)
    const roleTrigger = screen.getByRole('button', { name: 'Role to hire: Frontend Engineer' })
    fireEvent.keyDown(roleTrigger, { key: 'ArrowDown' })
    fireEvent.keyDown(screen.getByRole('option', { name: 'Backend Engineer' }), { key: 'Enter' })
    expect(screen.getByRole('button', { name: 'Role to hire: Backend Engineer' })).toBeVisible()
  })

  it('offers only the next 30 days', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date(2026, 9, 28, 12))
    render(<WhatAreYouBuilding />)
    fireEvent.click(screen.getByRole('tab', { name: 'Conduct a Recruitment Drive' }))
    fireEvent.click(screen.getByRole('button', { name: 'Recruitment drive deadline: 11 November 2026' }))
    expect(screen.getByRole('grid')).toBeVisible()
    expect(screen.getByRole('gridcell', { name: '27 November 2026' })).toBeDisabled()
    fireEvent.click(screen.getByRole('button', { name: 'Previous month' }))
    fireEvent.click(screen.getByRole('gridcell', { name: '28 October 2026' }))
    expect(screen.getByRole('button', { name: 'Recruitment drive deadline: 28 October 2026' })).toBeVisible()
  })

  it('closes dropdowns and the calendar with Escape', () => {
    render(<WhatAreYouBuilding />)
    const roleTrigger = screen.getByRole('button', { name: 'Role to hire: Frontend Engineer' })
    fireEvent.click(roleTrigger)
    fireEvent.keyDown(screen.getByRole('option', { name: 'Frontend Engineer' }), { key: 'Escape' })
    expect(screen.queryByRole('listbox', { name: 'Role to hire' })).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('tab', { name: 'Conduct a Recruitment Drive' }))
    const calendarTrigger = screen.getByRole('button', { name: /Recruitment drive deadline:/ })
    fireEvent.click(calendarTrigger)
    const selectedDate = screen.getByRole('gridcell', { selected: true })
    fireEvent.keyDown(selectedDate, { key: 'Escape' })
    expect(screen.queryByRole('dialog', { name: 'Choose recruitment drive deadline' })).not.toBeInTheDocument()
  })

  it('closes a dropdown when focus moves outside it', () => {
    render(<WhatAreYouBuilding />)
    const trigger = screen.getByRole('button', { name: 'Hiring location: Hyderabad' })
    fireEvent.click(trigger)
    expect(screen.getByRole('listbox', { name: 'Hiring location' })).toBeVisible()
    fireEvent.blur(trigger, { relatedTarget: document.body })
    expect(screen.queryByRole('listbox', { name: 'Hiring location' })).not.toBeInTheDocument()
  })

  it('validates and submits the selected hiring context', async () => {
    window.history.replaceState({}, '', '/')
    const submit = vi.spyOn(api, 'submitHiringEnquiry').mockResolvedValue({ id: 1, detail: 'Received' })
    render(<WhatAreYouBuilding />)
    fireEvent.click(screen.getByRole('button', { name: 'Find Talent' }))
    const dialog = screen.getByRole('dialog')
    fireEvent.change(within(dialog).getByLabelText('Your name'), { target: { value: 'Alex' } })
    fireEvent.change(within(dialog).getByLabelText('Company name'), { target: { value: 'Example' } })
    fireEvent.change(within(dialog).getByLabelText('Work email'), { target: { value: 'alex@gmail.com' } })
    fireEvent.change(within(dialog).getByLabelText('Phone number'), { target: { value: '9876543210' } })
    fireEvent.click(within(dialog).getByRole('button', { name: '2 weeks' }))
    fireEvent.click(within(dialog).getByRole('button', { name: '30 days' }))
    expect(within(dialog).getByRole('button', { name: '2 weeks' })).toHaveAttribute('aria-pressed', 'false')
    fireEvent.change(within(dialog).getByLabelText('Your timeline'), { target: { value: '6 weeks' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Find Talent' }))
    expect(within(dialog).getByLabelText('Work email')).toBeInvalid()
    fireEvent.change(within(dialog).getByPlaceholderText('Work email'), { target: { value: 'alex@example.com' } })
    fireEvent.drop(dialog.querySelector('.enquiry-upload')!, {
      dataTransfer: { files: [new File(['%PDF-1.4'], 'role.pdf', { type: 'application/pdf' })] },
    })
    await waitFor(() => expect(within(dialog).getByText('Job description checked. Ready to attach.')).toBeVisible())
    fireEvent.click(within(dialog).getByRole('button', { name: 'Find Talent' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(submit).toHaveBeenCalledOnce()
    const body = submit.mock.calls[0][0]
    expect(body.get('self_description')).toBeNull()
    expect(body.get('how_soon')).toBe('Other')
    expect(body.get('how_soon_details')).toBe('6 weeks')
    expect(body.get('phone')).toBe('9876543210')
    expect(body.get('kind')).toBe('hire')
    expect(body.get('role')).toBe('Frontend Engineer')
    expect(body.get('location')).toBe('Hyderabad')
    expect(body.get('headcount')).toBe('1')
    expect(body.getAll('departments')).toEqual([])
    expect((body.get('jd') as File).name).toBe('role.pdf')
    expect(window.location.pathname).toBe('/')
  })

  it('submits the selected team focus and size', async () => {
    const submit = vi.spyOn(api, 'submitHiringEnquiry').mockResolvedValue({ id: 2, detail: 'Received' })
    render(<WhatAreYouBuilding />)
    fireEvent.click(screen.getByRole('tab', { name: 'Build My Team' }))
    fireEvent.click(screen.getByRole('button', { name: 'Build My Team' }))
    const dialog = screen.getByRole('dialog', { name: "Let's build your team." })
    fireEvent.change(within(dialog).getByLabelText('Your name'), { target: { value: 'Alex' } })
    fireEvent.change(within(dialog).getByLabelText('Company name'), { target: { value: 'Example' } })
    fireEvent.change(within(dialog).getByLabelText('Work email'), { target: { value: 'alex@example.com' } })
    fireEvent.change(within(dialog).getByLabelText('Phone number'), { target: { value: '1234567890' } })
    fireEvent.change(within(dialog).getByLabelText("Upload JD's"), { target: { files: [new File(['Job Description'], 'role.pdf', { type: 'application/pdf' })] } })
    await waitFor(() => expect(within(dialog).getByText('Job description checked. Ready to attach.')).toBeVisible())
    fireEvent.click(within(dialog).getByRole('button', { name: 'Build My Team' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    const body = submit.mock.calls[0][0]
    expect(body.get('kind')).toBe('team')
    expect(body.get('team_focus')).toBe('Backend Engineer')
    expect(body.get('headcount')).toBe('6')
    expect(body.getAll('departments')).toEqual([])
  })

  it('submits the recruitment drive deadline and location', async () => {
    const submit = vi.spyOn(api, 'submitHiringEnquiry').mockResolvedValue({ id: 3, detail: 'Received' })
    render(<WhatAreYouBuilding />)
    fireEvent.click(screen.getByRole('tab', { name: 'Conduct a Recruitment Drive' }))
    fireEvent.click(screen.getByRole('button', { name: 'Plan My Drive' }))
    const dialog = screen.getByRole('dialog', { name: "Let's plan your hiring drive." })
    fireEvent.change(within(dialog).getByLabelText('Your name'), { target: { value: 'Alex' } })
    fireEvent.change(within(dialog).getByLabelText('Company name'), { target: { value: 'Example' } })
    fireEvent.change(within(dialog).getByLabelText('Work email'), { target: { value: 'alex@example.com' } })
    fireEvent.change(within(dialog).getByLabelText('Phone number'), { target: { value: '1234567890' } })
    fireEvent.change(within(dialog).getByLabelText("Upload JD's"), { target: { files: [new File(['Job Description'], 'role.pdf', { type: 'application/pdf' })] } })
    fireEvent.change(within(dialog).getByPlaceholderText('eg. 10-20'), { target: { value: '20' } })
    await waitFor(() => expect(within(dialog).getByText('Job description checked. Ready to attach.')).toBeVisible())
    fireEvent.click(within(dialog).getByRole('button', { name: 'Plan My Drive' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    const body = submit.mock.calls[0][0]
    expect(body.get('kind')).toBe('drive')
    expect(body.get('role')).toBe('Backend Engineer')
    expect(body.get('location')).toBe('Bengaluru')
    expect(body.get('headcount')).toBe('12')
    expect(body.get('notes')).toContain('Expected candidates for the drive: 20')
    expect(body.get('deadline')).toMatch(/^\d{4}-\d{2}-\d{2}$/)
  })

  it('dismisses the calendar from month controls and outside pointer clicks', () => {
    render(<WhatAreYouBuilding />)
    fireEvent.click(screen.getByRole('tab', { name: 'Conduct a Recruitment Drive' }))
    const trigger = screen.getByRole('button', { name: /Recruitment drive deadline:/ })
    fireEvent.click(trigger)
    fireEvent.keyDown(screen.getByRole('gridcell', { selected: true }), { key: 'Escape' })
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(trigger).toHaveFocus()
    fireEvent.click(trigger)
    fireEvent.pointerDown(document.body)
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('handles year boundaries and refreshes an expired date when the page regains focus', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date(2026, 11, 20, 23, 30))
    render(<WhatAreYouBuilding />)
    fireEvent.click(screen.getByRole('tab', { name: 'Conduct a Recruitment Drive' }))
    fireEvent.click(screen.getByRole('button', { name: /Recruitment drive deadline:/ }))
    expect(screen.getByRole('gridcell', { name: '19 January 2027' })).toBeDisabled()
    expect(screen.getByRole('grid')).toBeVisible()
    fireEvent.click(screen.getByRole('button', { name: 'Previous month' }))
    fireEvent.click(screen.getByRole('gridcell', { name: '20 December 2026' }))
    act(() => { vi.setSystemTime(new Date(2026, 11, 22, 9)); window.dispatchEvent(new Event('focus')) })
    expect(screen.getByRole('button', { name: 'Recruitment drive deadline: 22 December 2026' })).toBeVisible()
  })
})

it('keeps the card open while saving and after an API error so the request can be retried', async () => {
  let rejectRequest!: (error: Error) => void
  vi.spyOn(api, 'submitHiringEnquiry').mockImplementation(() => new Promise((_, reject) => { rejectRequest = reject }))
  render(<WhatAreYouBuilding />)
  fireEvent.click(screen.getByRole('button', { name: 'Find Talent' }))
  const dialog = screen.getByRole('dialog')
  fireEvent.change(within(dialog).getByLabelText('Your name'), { target: { value: 'Fictional Contact' } })
  fireEvent.change(within(dialog).getByLabelText('Company name'), { target: { value: 'Fictional Company' } })
  fireEvent.change(within(dialog).getByLabelText('Work email'), { target: { value: 'contact@example.test' } })
  fireEvent.change(within(dialog).getByLabelText('Phone number'), { target: { value: '1234567890' } })
  fireEvent.click(within(dialog).getByRole('button', { name: '2 weeks' }))
  fireEvent.change(within(dialog).getByLabelText("Upload JD's"), { target: { files: [new File(['Job Description'], 'role.pdf', { type: 'application/pdf' })] } })
    await waitFor(() => expect(within(dialog).getByText('Job description checked. Ready to attach.')).toBeVisible())
  fireEvent.click(within(dialog).getByRole('button', { name: 'Find Talent' }))
  expect(within(dialog).getByRole('button', { name: /Sending/ })).toBeDisabled()
  rejectRequest(new Error('Unable to send. Try again.'))
  expect(await screen.findByText('Unable to send. Try again.')).toBeVisible()
  expect(screen.getByRole('dialog')).toBeVisible()
  expect(within(dialog).getByRole('button', { name: 'Find Talent' })).toBeEnabled()
})

it.each([
  ['Hire Talent', 'Find Talent'],
  ['Build My Team', 'Build My Team'],
  ['Conduct a Recruitment Drive', 'Plan My Drive'],
])('shows the immediate phone warning in %s', (tab, action) => {
  render(<WhatAreYouBuilding />)
  fireEvent.click(screen.getByRole('tab', { name: tab }))
  fireEvent.click(screen.getByRole('button', { name: action }))
  fireEvent.input(within(screen.getByRole('dialog')).getByRole('textbox', { name: 'Phone number' }), { target: { value: '1234567' } })
  expect(screen.getByRole('alert')).toHaveTextContent('Please enter a valid 10-digit phone number.')
})
