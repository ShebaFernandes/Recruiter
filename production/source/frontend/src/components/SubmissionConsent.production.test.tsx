import '@testing-library/jest-dom/vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeAll, expect, it, vi } from 'vitest'
import { api } from '../api'
import type { Candidate } from '../types'
import type { LegalDocuments } from '../legalReview'
import type { ComponentType, ComponentProps } from 'react'

let Details: ComponentType<ComponentProps<typeof import('./ApplicationDetails').default>>
beforeAll(async () => {
  vi.stubEnv('VITE_LEGAL_CONTENT_APPROVED', 'true')
  Details = (await import('./ApplicationDetails')).default
})
afterEach(() => { cleanup(); vi.restoreAllMocks() })
const profile = { id: 900001, full_name: 'Synthetic Candidate', email: 'synthetic@example.test',
  career_preferences: {preferred_locations: ['Bengaluru']}, phone: '9876543210', location: 'Bengaluru', total_experience: '5', notice_period_days: 30,
  current_salary_lpa: '20', expected_salary_lpa: '25', skills: [] } as unknown as Candidate
const docs = Object.fromEntries(['terms', 'privacy', 'age', 'submission'].map(purpose => [purpose, {
  text: `Current ${purpose} consent`, version: `${purpose}-approved-current`, sha256: 'synthetic-digest', unpublished: false,
}])) as LegalDocuments

it('loads current published consent and submits its exact version after explicit confirmation', async () => {
  vi.spyOn(api, 'legalDocuments').mockResolvedValue({ enabled: true, documents: docs })
  vi.spyOn(api, 'updateCandidate').mockResolvedValue(profile)
  const submit = vi.spyOn(api, 'submitCandidate').mockResolvedValue(profile)
  render(<Details profile={profile} busy={false} submit={vi.fn()} replace={vi.fn()} />)
  const checkbox = await screen.findByRole('checkbox', { name: 'Current submission consent' })
  expect(checkbox).toBeRequired()
  expect(checkbox).not.toBeChecked()
  const button = screen.getByRole('button', { name: 'Submit application' })
  expect(button.closest('form')!.checkValidity()).toBe(false)
  fireEvent.click(checkbox)
  fireEvent.submit(button.closest('form')!)
  await waitFor(() => expect(submit).toHaveBeenCalledWith(true, 'submission-approved-current', undefined))
})

it('blocks submission while current documents cannot load', async () => {
  vi.spyOn(api, 'legalDocuments').mockRejectedValue(new Error('Unavailable'))
  const submit = vi.spyOn(api, 'submitCandidate')
  render(<Details profile={profile} busy={false} submit={vi.fn()} replace={vi.fn()} />)
  await waitFor(() => expect(api.legalDocuments).toHaveBeenCalled())
  expect(screen.getByRole('button', { name: 'Submit application' })).toBeDisabled()
  expect(submit).not.toHaveBeenCalled()
})

it('rejects unpublished consent metadata rather than bypassing approval checks', async () => {
  vi.spyOn(api, 'legalDocuments').mockResolvedValue({ enabled: true, documents: {
    ...docs, submission: { ...docs.submission, unpublished: true },
  } })
  render(<Details profile={profile} busy={false} submit={vi.fn()} replace={vi.fn()} />)
  await waitFor(() => expect(api.legalDocuments).toHaveBeenCalled())
  expect(screen.getByRole('button', { name: 'Submit application' })).toBeDisabled()
})
