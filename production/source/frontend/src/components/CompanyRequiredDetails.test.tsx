import '@testing-library/jest-dom/vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { api } from '../api'
import HiringEnquiryDrawer from './HiringEnquiryDrawer'
import GrowthEnquiry from './GrowthEnquiry'

afterEach(() => { cleanup(); vi.restoreAllMocks() })

it.each(['hire', 'team', 'drive'] as const)('blocks incomplete %s enquiries with compact validation feedback', kind => {
  const submit = vi.spyOn(api, 'submitHiringEnquiry')
  render(<HiringEnquiryDrawer enquiry={{ kind, headcount: 1 }} minimumDate="2026-11-16" opener={null} onClose={vi.fn()} />)
  fireEvent.click(screen.getByRole('button', { name: kind === 'hire' ? 'Find Talent' : kind === 'team' ? 'Build My Team' : 'Plan My Drive' }))
  expect(screen.getByLabelText('Your name')).toBeInvalid()
  expect(screen.getByRole('alert')).toHaveTextContent('Please fill in this field.')
  expect(submit).not.toHaveBeenCalled()
})

it.each(['founding', 'leadership'] as const)('requires contact details and reports invalid %s fields', kind => {
  render(<GrowthEnquiry kind={kind} onClose={vi.fn()} />)
  const phone = screen.getByLabelText('Phone / WhatsApp')
  expect(phone).toBeRequired()
  fireEvent.invalid(phone)
  expect(phone).toBeInvalid()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})
