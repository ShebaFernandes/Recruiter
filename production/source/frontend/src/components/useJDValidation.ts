import { useRef, useState } from 'react'
import { api } from '../api'

/** File-selection feedback uses the same server validator as final submission. */
export function useJDValidation() {
  const version = useRef(0)
  const [checking, setChecking] = useState(false)
  const [message, setMessage] = useState('')
  const [failed, setFailed] = useState(false)
  const [validationId, setValidationId] = useState(0)
  const validate = async (file: File | null) => {
    const current = ++version.current
    setValidationId(current)
    setMessage('')
    setFailed(false)
    setChecking(false)
    if (!file) return false
    if (!/\.(pdf|docx)$/i.test(file.name) || file.size > 10 * 1024 * 1024) {
      setFailed(true)
      setMessage('Choose a PDF or DOCX job description smaller than 10 MB.')
      return false
    }
    setChecking(true)
    setMessage('Checking your job description…')
    try {
      const body = new FormData()
      body.set('attachment', file)
      await api.checkHiringAttachment(body)
      if (version.current !== current) return null
      setMessage('Job description checked. Ready to attach.')
      return true
    } catch (error) {
      if (version.current !== current) return null
      setFailed(true)
      setMessage(error instanceof Error ? error.message.replace(/\s+/g, ' ').trim() : 'The file could not be checked. Please try again.')
      return false
    } finally {
      if (version.current === current) setChecking(false)
    }
  }
  return { validate, checking, message, failed, validationId }
}
