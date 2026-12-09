import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import AnalyticsConsent from './AnalyticsConsent'

vi.mock('../analytics', () => ({
  consented: () => localStorage.getItem('enter.analytics.v1') === 'granted',
  pageView: vi.fn(),
  publicPage: () => '/',
  setConsent: vi.fn(),
}))
afterEach(() => { cleanup(); localStorage.clear() })

it.each([null, 'granted', 'denied'])('does not open automatically or alter consent %s', choice => {
  if (choice) localStorage.setItem('enter.analytics.v1', choice)
  render(<AnalyticsConsent />)
  expect(screen.queryByText(/Allow optional analytics/)).toBeNull()
  expect(localStorage.getItem('enter.analytics.v1')).toBe(choice)
  expect(screen.queryByRole('button', { name: /Analytics preferences/ })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Allow analytics' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Decline' })).toBeNull()
  expect(localStorage.getItem('enter.analytics.v1')).toBe(choice)
})
