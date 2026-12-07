import type { FormEvent } from 'react'

export const phoneInputProps = {
  placeholder: '10-digit phone number',
  pattern: '[0-9]{10}',
  minLength: 10,
  maxLength: 10,
  inputMode: 'numeric' as const,
  title: 'Enter a 10-digit phone number without the country code.',
  onInvalid: (event: FormEvent<HTMLInputElement>) => {
    event.currentTarget.setCustomValidity('Please enter a valid 10-digit phone number.')
  },
  onInput: (event: FormEvent<HTMLInputElement>) => {
    const field = event.currentTarget
    field.value = field.value.replace(/[^0-9]/g, '').slice(0, 10)
    field.setCustomValidity('')
  },
}
