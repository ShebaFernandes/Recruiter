import '@testing-library/jest-dom/vitest'
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import CompactFormValidation from './CompactFormValidation'

afterEach(cleanup)
it('suppresses native bubbles and displays only the first invalid field', () => {
  render(<form><CompactFormValidation /><input aria-label="Company" required /><input aria-label="Name" required /></form>)
  const first = screen.getByLabelText('Company')
  const event = new Event('invalid', { cancelable: true })
  fireEvent(first, event)
  fireEvent.invalid(screen.getByLabelText('Name'))
  expect(event.defaultPrevented).toBe(true)
  expect(screen.getAllByRole('alert')).toHaveLength(1)
  expect(screen.getByRole('alert')).toHaveStyle({ fontSize: '10px' })
  fireEvent.input(first, { target: { value: 'Example' } })
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})
it('leaves document guidance to the single existing JD popup', () => {
  render(<form><CompactFormValidation documentFeedback /><input aria-label="JD" type="file" required /><input aria-label="Company" required /></form>)
  const event = new Event('invalid', { cancelable: true })
  fireEvent(screen.getByLabelText('JD'), event)
  fireEvent.invalid(screen.getByLabelText('Company'))
  expect(event.defaultPrevented).toBe(true)
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

it('fades with a closing card and removes the portal before the card finishes closing', () => {
  vi.useFakeTimers()
  const form = (closing: boolean) => <form><CompactFormValidation closing={closing} /><input aria-label="Company" required /></form>
  const view = render(form(false))
  fireEvent.invalid(screen.getByLabelText('Company'))
  view.rerender(form(true))
  expect(screen.getByRole('alert')).toHaveStyle({ opacity: '0', pointerEvents: 'none' })
  act(() => vi.advanceTimersByTime(150))
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  view.rerender(form(false))
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  vi.useRealTimers()
})

it('shows a clear phone warning on blur and retains it when focus causes scrolling', () => {
  render(<form><CompactFormValidation /><input aria-label="Phone" type="tel" pattern="[0-9]{10}" required /></form>)
  const phone = screen.getByLabelText('Phone')
  fireEvent.input(phone, { target: { value: '8197399' } })
  fireEvent.focusOut(phone)
  expect(screen.getByRole('alert')).toHaveTextContent('Please enter a valid 10-digit phone number.')
  fireEvent.scroll(window)
  expect(screen.getByRole('alert')).toBeInTheDocument()
  fireEvent.input(phone, { target: { value: '9876543210' } })
  fireEvent.focusOut(phone)
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

it('warns immediately while typing seven digits without needing blur or submit', () => {
  render(<form><CompactFormValidation /><input aria-label="Phone" type="tel" pattern="[0-9]{10}" required /></form>)
  const phone = screen.getByLabelText('Phone')
  fireEvent.input(phone, { target: { value: '8197399' } })
  expect(screen.getByRole('alert')).toHaveTextContent('Please enter a valid 10-digit phone number.')
  fireEvent.input(phone, { target: { value: '9876543210' } })
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

it('renders the warning inside a native dialog so its top layer cannot hide it', () => {
  render(<dialog open aria-label="Leadership"><form><CompactFormValidation /><input aria-label="Phone" type="tel" pattern="[0-9]{10}" required /></form></dialog>)
  fireEvent.input(screen.getByLabelText('Phone'), { target: { value: '1234567' } })
  expect(screen.getByRole('alert').closest('dialog')).toBe(screen.getByRole('dialog'))
})

it('uses compact required-field guidance without relaxing phone validation', () => {
  render(<form><CompactFormValidation /><input aria-label="Required name" required /><input aria-label="Contact phone" type="tel" pattern="[0-9]{10}" required /></form>)
  const missing = new Event('invalid', {cancelable:true})
  fireEvent(screen.getByLabelText('Required name'), missing)
  expect(missing.defaultPrevented).toBe(true)
  expect(screen.getByRole('alert')).toHaveTextContent('Please fill in this field.')
  fireEvent.input(screen.getByLabelText('Contact phone'), {target:{value:'1234567'}})
  expect(screen.getByRole('alert')).toHaveTextContent('Please enter a valid 10-digit phone number.')
  expect(screen.getByLabelText('Contact phone')).toBeInvalid()
})
