import '@testing-library/jest-dom/vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import CandidateEngineeringReview from './CandidateEngineeringReview'
import { intelligenceRequest } from '../api'
vi.mock('../api', () => ({ intelligenceRequest: vi.fn() }))
const request = vi.mocked(intelligenceRequest)
beforeEach(() => { cleanup(); vi.clearAllMocks() })
it('loads on request and appends a candidate clarification', async () => {
  request.mockResolvedValue({ assertions: [{ id: 3, revision: 2, finding: 'Owned checkout', origin: 'ai_inference', status: 'unverified', evidence: [{ id: 7, quote: 'Implemented retries' }] }], projects: [], jobs: [] })
  render(<CandidateEngineeringReview />)
  expect(request).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: 'Review engineering evidence' }))
  await screen.findByText('Owned checkout')
  fireEvent.change(screen.getByLabelText('Correction or clarification'), { target: { value: 'Only implemented retries' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save clarification' }))
  await waitFor(() => expect(request).toHaveBeenCalledWith('/candidate/engineering/', expect.objectContaining({ method: 'POST', body: JSON.stringify({ assertion_id: 3, revision: 2, correction: 'Only implemented retries' }) })))
})
it('shows authorization errors', async () => {
  request.mockRejectedValue(new Error('Access denied'))
  render(<CandidateEngineeringReview />)
  fireEvent.click(screen.getByRole('button', { name: 'Review engineering evidence' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Access denied')
})
it('offers a simple source-linked correction without advanced tools or repeated job messages', async () => {
  request.mockResolvedValue({ assertions: [{ id: 3, revision: 2, signal_label: 'Event-Driven Architecture', finding: 'Implemented message retries', origin: 'ai_inference', status: 'unverified', evidence: [{ id: 7, quote: 'I implemented message retries.' }] }], projects: [], jobs: [{ id: 1, state: 'completed' }, { id: 2, state: 'completed' }] })
  render(<CandidateEngineeringReview simple />)
  await screen.findByText('Event-Driven Architecture: Implemented message retries')
  expect(screen.queryByText(/Extraction:/)).not.toBeInTheDocument()
  expect(screen.queryByText('Skill experience claims')).not.toBeInTheDocument()
  fireEvent.click(screen.getByText('Event-Driven Architecture: Implemented message retries'))
  fireEvent.change(screen.getByLabelText('Correction or clarification'), { target: { value: 'I implemented retries; another engineer chose the topology.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save clarification' }))
  await waitFor(() => expect(request).toHaveBeenCalledWith('/candidate/engineering/', expect.objectContaining({ method: 'POST', body: JSON.stringify({ assertion_id: 3, revision: 2, correction: 'I implemented retries; another engineer chose the topology.' }) })))
})
