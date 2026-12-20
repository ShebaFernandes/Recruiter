import '@testing-library/jest-dom/vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'
import ResumeProcessingNotice, { profileConfirmation } from './ResumeProcessingNotice'
afterEach(cleanup)
it('keeps the existing wording and no additional link by default', () => {
  render(<ResumeProcessingNotice text={profileConfirmation}/>)
  expect(screen.getByText(profileConfirmation)).toBeVisible()
  expect(screen.queryByRole('link')).toBeNull()
  expect(screen.queryByRole('checkbox')).toBeNull()
  expect(screen.queryByRole('button')).toBeNull()
})
it('adds only a review sentence and privacy link without replacing profile confirmation', () => {
  render(<ResumeProcessingNotice text={profileConfirmation} review/>)
  expect(screen.getByText(/I confirm that I have reviewed my profile/)).toBeVisible()
  expect(screen.getByRole('link', {name: 'Privacy Policy'})).toHaveAttribute('href', '/privacy')
  expect(screen.queryByRole('checkbox')).toBeNull()
  expect(screen.queryByRole('button')).toBeNull()
})
