import '@testing-library/jest-dom/vitest'
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { api } from './api'
import type { User } from './types'
import App from './App'

vi.mock('./components/Landing', () => ({ default: ({ choose }: { choose: (role: 'candidate', mode: 'signup' | 'login') => void }) => <>
  <button onClick={() => choose('candidate', 'signup')}>Join Talent Network</button>
  <button onClick={() => choose('candidate', 'login')}>Network login</button>
</> }))
vi.mock('./PlatformScreens', () => ({
  AuthScreen: ({ initialMode }: { initialMode: string }) => <h1>Candidate {initialMode}</h1>,
  CandidatePortal: ({ initialTab, goHome }: { initialTab?: string; goHome: () => void }) => <>
    <h1>{initialTab === 'profile' ? 'My Profile' : 'Opportunities'}</h1>
    <button onClick={goHome}>Public home</button>
  </>,
}))
vi.mock('./components/PlatformBackground', () => ({ default: ({ children }: { children: React.ReactNode }) => <>{children}</> }))
const user = { id: 7, role: 'candidate', full_name: 'Synthetic Candidate' } as User

afterEach(() => { cleanup(); sessionStorage.clear(); window.history.replaceState({}, '', '/'); vi.restoreAllMocks() })

it('opens existing signup and clears stale Apply intent for a signed-out visitor', async () => {
  vi.spyOn(api, 'me').mockRejectedValue(new Error('Signed out'))
  sessionStorage.setItem('enter-opportunity-intent', 'backend-engineer')
  sessionStorage.setItem('enter-opportunity-action', 'apply')
  render(<App />)
  fireEvent.click(screen.getByRole('button', { name: 'Join Talent Network' }))
  expect(await screen.findByRole('heading', { name: 'Candidate signup' })).toBeVisible()
  expect(window.location.pathname).toBe('/candidate')
  expect(sessionStorage.getItem('enter-opportunity-intent')).toBeNull()
  expect(sessionStorage.getItem('enter-opportunity-action')).toBeNull()
})

it('opens My Profile when a signed-in candidate joins from the public homepage', async () => {
  vi.spyOn(api, 'me').mockResolvedValue(user)
  await act(async () => { render(<App />) })
  fireEvent.click(screen.getByRole('button', { name: 'Join Talent Network' }))
  expect(await screen.findByRole('heading', { name: 'My Profile' })).toBeVisible()
  expect(window.location.pathname).toBe('/candidate/profile')
})

it('keeps My Profile as the destination when account loading finishes after the click', async () => {
  let finish!: (user: User) => void
  vi.spyOn(api, 'me').mockImplementation(() => new Promise(resolve => { finish = resolve }))
  render(<App />)
  fireEvent.click(screen.getByRole('button', { name: 'Join Talent Network' }))
  await act(async () => finish(user))
  expect(await screen.findByRole('heading', { name: 'My Profile' })).toBeVisible()
})

 it('opens candidate signup directly at its shareable URL', async () => {
  vi.spyOn(api, 'me').mockRejectedValue(new Error('Signed out'))
  window.history.replaceState({}, '', '/candidate')
  render(<App />)
  expect(await screen.findByRole('heading', { name: 'Candidate signup' })).toBeVisible()
})
