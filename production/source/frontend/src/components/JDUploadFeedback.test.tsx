import '@testing-library/jest-dom/vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'
import JDUploadFeedback from './JDUploadFeedback'

afterEach(cleanup)
it('shows the exact resume warning as a compact dismissible popup', () => {
  const message = "This looks like a resume, not a Job Description. This section is for companies looking to hire. If you're looking for a job, please visit our Opportunities page."
  render(<JDUploadFeedback message={message} failed />)
  expect(screen.getByRole('alert')).toHaveClass('jd-upload-popover')
  expect(screen.getByRole('alert')).toHaveTextContent(message)
  expect(screen.queryByText('Please choose a valid job description.')).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Dismiss document message' }))
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})
