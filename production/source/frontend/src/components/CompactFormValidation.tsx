import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'

/** Keep native constraint validation, replacing only the browser's oversized bubble. */
export default function CompactFormValidation({ documentFeedback = false, closing = false }: { documentFeedback?: boolean; closing?: boolean }) {
  const anchor = useRef<HTMLSpanElement>(null)
  const activeField = useRef<HTMLElement | null>(null)
  const [notice, setNotice] = useState<{ message: string; left: number; top: number; target: Element } | null>(null)
  useEffect(() => {
    if (!closing) return
    const timer = window.setTimeout(() => setNotice(null), 150)
    return () => window.clearTimeout(timer)
  }, [closing])
  useEffect(() => {
    const form = anchor.current?.closest('form')
    if (!form) return
    const clear = () => { activeField.current = null; setNotice(null) }
    const position = (field: HTMLElement) => {
      const rect = field.getBoundingClientRect()
      return { left: Math.max(8, Math.min(rect.left, window.innerWidth - 248)), top: Math.min(rect.bottom + 4, window.innerHeight - 50), target: field.closest('dialog') || document.body }
    }
    const reposition = () => { if (activeField.current) { const next = position(activeField.current); setNotice(current => current ? { ...current, ...next } : null) } }
    const phoneBlur = (event: Event) => {
      const field = event.target
      if (!(field instanceof HTMLInputElement) || field.type !== 'tel' || !field.value || /^[0-9]{10}$/.test(field.value)) return
      activeField.current = field
      setNotice({ message: 'Please enter a valid 10-digit phone number.', ...position(field) })
    }
    const input = (event: Event) => {
      const field = event.target
      if (field instanceof HTMLInputElement && field.type === 'tel' && field.value && !/^[0-9]{10}$/.test(field.value)) phoneBlur(event)
      else clear()
    }
    const invalid = (event: Event) => {
      const field = event.target
      event.preventDefault()
      if (!(field instanceof HTMLInputElement || field instanceof HTMLSelectElement || field instanceof HTMLTextAreaElement)) return
      if (form.querySelector('input:invalid, select:invalid, textarea:invalid') !== field) return
      if (documentFeedback && field instanceof HTMLInputElement && field.type === 'file') { clear(); return }
      const message = field.validity.valueMissing ? 'Please fill in this field.'
        : field instanceof HTMLInputElement && field.type === 'tel' ? 'Please enter a valid 10-digit phone number.'
        : field.validity.typeMismatch ? 'Please enter a valid email address.'
        : field.validationMessage
      field.focus({ preventScroll: true })
      activeField.current = field
      setNotice({ message, ...position(field) })
    }
    form.addEventListener('invalid', invalid, true)
    form.addEventListener('input', input)
    form.addEventListener('change', input)
    form.addEventListener('focusout', phoneBlur)
    window.addEventListener('scroll', reposition, true)
    return () => { form.removeEventListener('invalid', invalid, true); form.removeEventListener('input', input); form.removeEventListener('change', input); form.removeEventListener('focusout', phoneBlur); window.removeEventListener('scroll', reposition, true) }
  }, [documentFeedback])
  return <><span ref={anchor} hidden />{notice && createPortal(<div role="alert" style={{ opacity: closing ? 0 : 1, transform: closing ? 'translateY(-3px)' : 'translateY(0)', transition: 'opacity 150ms ease-out, transform 150ms ease-out', pointerEvents: 'none', position: 'fixed', left: notice.left, top: notice.top, zIndex: 2147483647, maxWidth: 240, boxSizing: 'border-box', padding: '5px 7px', display: 'flex', alignItems: 'center', gap: 5, border: '1px solid #d6dce5', borderRadius: 6, background: '#fffdf7', color: '#46516a', boxShadow: '0 3px 10px #14203220', font: '400 10px/1.4 sans-serif' }}><span aria-hidden="true" style={{ position: 'absolute', top: -4, left: 12, width: 6, height: 6, transform: 'rotate(45deg)', background: '#fffdf7', borderTop: '1px solid #d6dce5', borderLeft: '1px solid #d6dce5' }} /><span aria-hidden="true" style={{ flex: '0 0 12px', height: 14, display: 'grid', placeItems: 'center', background: '#d56c29', color: '#fff', borderRadius: 2, font: 'bold 11px/1 sans-serif' }}>!</span><span>{notice.message}</span></div>, notice.target)}</>
}
