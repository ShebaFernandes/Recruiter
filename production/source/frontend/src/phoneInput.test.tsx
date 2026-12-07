import '@testing-library/jest-dom/vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'
import { phoneInputProps } from './phoneInput'

afterEach(cleanup)
it('keeps only digits from typed or pasted phone input and limits it to ten', () => {
  render(<input {...phoneInputProps} aria-label="Phone" type="tel" />)
  const field = screen.getByLabelText('Phone')
  fireEvent.input(field, { target: { value: 'abc98-765 43210xyz' } })
  expect(field).toHaveValue('9876543210')
  fireEvent.input(field, { target: { value: '1234567890123' } })
  expect(field).toHaveValue('1234567890')
})
