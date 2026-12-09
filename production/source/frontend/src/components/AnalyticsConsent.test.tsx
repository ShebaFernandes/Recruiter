import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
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
  fireEvent.click(screen.getByRole('button', { name: /Analytics preferences/ }))
  expect(screen.getByRole('button', { name: 'Allow analytics' })).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Decline' })).toBeTruthy()
  expect(localStorage.getItem('enter.analytics.v1')).toBe(choice)
})
