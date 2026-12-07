import '@testing-library/jest-dom/vitest'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
vi.hoisted(() => {
  vi.stubEnv('VITE_CANDIDATE_SIMPLE_SIGNUP', 'true')
  vi.stubEnv('VITE_LEGAL_CONTENT_APPROVED', 'true')
})
import { api } from '../api'
import { AuthScreen } from '../PlatformScreens'
import { LegalChecks } from './LegalReview'
import type { LegalDocuments } from '../legalReview'

const documents = Object.fromEntries(['terms', 'privacy', 'age', 'submission'].map(p => [p, {
  text: 'Synthetic document', version: p + '-synthetic', sha256: 'synthetic-hash', unpublished: false,
}])) as LegalDocuments
const configuration = { enabled: true, simple_signup: true, signup_notice: {
  text: '',
  version: 'terms-only-synthetic', challenge: 'synthetic-challenge',
  terms_url: '/terms', privacy_url: '/privacy',
} }
afterEach(() => { cleanup(); vi.restoreAllMocks() })

it('offers only Google signup without email fields', async () => {
  vi.spyOn(api, 'legalDocuments').mockResolvedValue({ enabled: true, documents })
  vi.spyOn(api, 'googleConfig').mockResolvedValue(configuration)
  const signup = vi.spyOn(api, 'signup')
  render(<AuthScreen role="candidate" initialMode="signup" onDone={vi.fn()} back={vi.fn()} />)
  await waitFor(() => expect(screen.getByRole('button', { name: 'Continue with Google' })).toBeEnabled())
  expect(screen.queryByText('Continue with email', { exact: true })).not.toBeInTheDocument()
  expect(screen.queryByLabelText('Email')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Create account' })).not.toBeInTheDocument()
  expect(signup).not.toHaveBeenCalled()
})

it('simple signup review renders no legal notice or acceptance fields', () => {
  render(<LegalChecks documents={documents} />)
  expect(screen.queryByRole('checkbox')).not.toBeInTheDocument()
  expect(screen.queryByText(/By continuing|Privacy Policy/)).not.toBeInTheDocument()
  expect(document.querySelector('input[name="age_version"]')).not.toBeInTheDocument()
})
