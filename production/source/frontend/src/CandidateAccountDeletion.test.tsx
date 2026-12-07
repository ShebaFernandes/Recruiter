import '@testing-library/jest-dom/vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { CandidateAccountMenu } from './PlatformScreens'
import { api } from './api'
import type { Candidate, User } from './types'

afterEach(() => { cleanup(); vi.restoreAllMocks(); sessionStorage.clear(); localStorage.clear() })
it('uses Google for linked legacy accounts and clears drafts only after successful deletion', async () => {
  vi.spyOn(api, 'candidateProfile').mockResolvedValue({ id: 17 } as Candidate)
  const remove = vi.spyOn(api, 'deleteCandidateAccount').mockRejectedValueOnce(new Error('Verify again')).mockResolvedValueOnce(undefined)
  const removed = vi.fn()
  const user = { id: 5, role: 'candidate', full_name: 'Fictional Candidate', email: 'fictional@example.com', has_google: true, has_password: true } as User
  sessionStorage.setItem('enter:candidate:17:answer-draft', 'Fictional draft')
  render(<CandidateAccountMenu user={user} accountDeleted={removed} viewProfile={vi.fn()} updateResume={vi.fn()} logout={vi.fn()} />)
  fireEvent.click(screen.getByRole('button', { name: 'Fictional Candidate' }))
  fireEvent.click(screen.getByRole('button', { name: 'Account Settings' }))
  fireEvent.click(screen.getByRole('button', { name: 'Delete my account' }))
  expect(screen.getByRole('button', { name: 'Verify with Google' })).toBeVisible()
  expect(screen.queryByLabelText('Current password')).not.toBeInTheDocument()
  fireEvent.change(screen.getByLabelText('Type DELETE to confirm'), { target: { value: 'DELETE' } })
  fireEvent.submit(screen.getByRole('button', { name: 'Permanently delete my account' }).closest('form')!)
  expect(await screen.findByRole('alert')).toHaveTextContent('Verify again')
  expect(sessionStorage.getItem('enter:candidate:17:answer-draft')).not.toBeNull()
  fireEvent.submit(screen.getByRole('button', { name: 'Permanently delete my account' }).closest('form')!)
  await waitFor(() => expect(removed).toHaveBeenCalledOnce())
  expect(remove).toHaveBeenLastCalledWith('', 'DELETE')
  expect(sessionStorage.getItem('enter:candidate:17:answer-draft')).toBeNull()
})
