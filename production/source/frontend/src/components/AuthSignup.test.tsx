import '@testing-library/jest-dom/vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { AuthScreen } from '../PlatformScreens'
import { api } from '../api'
afterEach(() => { cleanup(); vi.restoreAllMocks() })
it('keeps email signup unavailable when Google is disabled', async () => {
  vi.spyOn(api, 'googleConfig').mockResolvedValue({ enabled: false })
  render(<AuthScreen role="candidate" back={vi.fn()} onDone={vi.fn()} />)
  expect(await screen.findByText(/Please try again later/)).toBeVisible()
  expect(screen.getByRole('button', { name: 'Continue with Google' })).toBeDisabled()
  expect(screen.queryByRole('button', { name: 'Create account' })).not.toBeInTheDocument()
  expect(screen.queryByLabelText('Email')).not.toBeInTheDocument()
})
