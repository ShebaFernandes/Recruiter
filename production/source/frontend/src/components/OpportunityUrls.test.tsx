import '@testing-library/jest-dom/vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import Opportunities from './Opportunities'
import { safeCandidateDestination } from '../candidateNavigation'

afterEach(() => { cleanup(); sessionStorage.clear(); window.history.replaceState({}, '', '/opportunities') })
it('opens a shareable job path and clears it on close', () => {
  window.history.replaceState({}, '', '/opportunities')
  render(<Opportunities loggedIn={false} onLogin={vi.fn()} />)
  fireEvent.change(screen.getByLabelText('Search opportunities'), {target:{value:'Lead Product Manager — Consumer'}})
  fireEvent.click(screen.getByRole('button', { name: 'Lead Product Manager — Consumer' }))
  expect(window.location.pathname).toBe('/opportunities/lead-product-manager-consumer')
  expect(screen.getByRole('dialog')).toHaveTextContent('Lead Product Manager — Consumer')
  fireEvent.click(screen.getByRole('button', { name: 'Close job description' }))
  expect(window.location.pathname).toBe('/opportunities')
})
it('opens a shared path without browser storage and follows history', () => {
  window.history.replaceState({}, '', '/opportunities/backend-engineer')
  render(<Opportunities loggedIn={false} onLogin={vi.fn()} />)
  expect(screen.getByRole('dialog')).toHaveTextContent('Backend Engineer')
  window.history.replaceState({}, '', '/opportunities')
  fireEvent.popState(window)
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  window.history.replaceState({}, '', '/opportunities/ai-ml-engineer')
  fireEvent.popState(window)
  expect(screen.getByRole('dialog')).toHaveTextContent('AI / ML Engineer')
})
it('preserves sign-in intent and rejects conflicting or external destinations', () => {
  expect(safeCandidateDestination('/opportunities/backend-engineer?apply=1')).toBe('/opportunities/backend-engineer?apply=1')
  expect(safeCandidateDestination('/opportunities/backend-engineer?role=data-scientist&apply=1')).toBe('/')
  expect(safeCandidateDestination('/opportunities/unknown')).toBe('/')
  expect(safeCandidateDestination('//evil.example/opportunities/backend-engineer')).toBe('/')
})
