import '@testing-library/jest-dom/vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { CandidateProcessing } from './CandidatePresentation'
import type { Resume } from '../types'

afterEach(cleanup)

it('keeps the replacement upload neutral without an AI notice or AI checkbox', () => {
  const resume = { id: 1, original_name: 'synthetic.pdf', processing_status: 'failed', scan_status: 'clean', processing_error: '', can_retry: true } as Resume
  render(<CandidateProcessing resume={resume} uploading={false} retry={vi.fn()} upload={vi.fn()} error="" />)
  expect(screen.getByText('Upload a different resume')).toBeVisible()
  expect(screen.queryByText(/paid Gemini API/)).not.toBeInTheDocument()
  expect(screen.queryByRole('checkbox')).not.toBeInTheDocument()
})
