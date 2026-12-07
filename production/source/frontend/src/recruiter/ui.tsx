import {useResource} from './resources'
import { useRef, useState, type ReactNode } from 'react'
import { ApiError } from '../api'
import { label, localPath, type Page, type Row } from './client'
export function State({ loading, error, empty }: { loading?: boolean; error?: string; empty?: boolean }) { return <>{loading && <p role="status">Loading…</p>}{error && <p className="error" role="alert">{error}</p>}{!loading && !error && empty && <p className="muted">No records available in your current scope.</p>}</> }
export function Field({ name, title, value, required = false, type = 'text', options, multiline = false, min, max }: { name: string; title: string; value?: unknown; required?: boolean; type?: string; options?: (string | [string, string])[]; multiline?: boolean; min?: number; max?: number }) {
  const initial = Array.isArray(value) ? value.join('\n') : value == null ? '' : String(value)
  return <label>{title}{options ? <select aria-label={title} name={name} defaultValue={initial} required={required}>{!required && <option value="">Choose…</option>}{options.map(v => { const [key, text] = Array.isArray(v) ? v : [v, v.replaceAll('_', ' ')]; return <option key={key} value={key}>{text}</option> })}</select> : multiline ? <textarea aria-label={title} name={name} defaultValue={initial} required={required} maxLength={6000} rows={3} /> : <input aria-label={title} name={name} type={type} defaultValue={initial} required={required} min={min} max={max} maxLength={type === 'text' ? 500 : undefined} step={type === 'number' ? 'any' : undefined} />}</label>
}
export function Reason() { return <label>Reason / review notes<textarea name="reason" required minLength={10} maxLength={2000} rows={2} /></label> }
export function ActionForm({ title, children, save, done, submit = 'Save', reset = false }: { title: string; children: ReactNode; save: (data: FormData) => Promise<unknown>; done?: () => void; submit?: string; reset?: boolean }) {
  const attempt = useRef<{ fingerprint: string; key: string } | null>(null)
  const [busy, setBusy] = useState(false), [error, setError] = useState(''), [message, setMessage] = useState('')
  return <form className="recruiter-operation-form" aria-label={title} onSubmit={async event => {
    event.preventDefault(); if (busy) return
    const form = event.currentTarget; const data = new FormData(form); const fingerprint = JSON.stringify([...data].map(([key, value]) => [key, value instanceof File ? [value.name, value.size, value.lastModified] : value])); if (attempt.current?.fingerprint !== fingerprint) attempt.current = { fingerprint, key: crypto.randomUUID() }; data.set('_command_key', attempt.current.key); setBusy(true); setError(''); setMessage('')
    try { await save(data); attempt.current = null; setMessage('Saved.'); if (reset) form.reset(); done?.(); window.dispatchEvent(new CustomEvent('enter-recruiter-saved', { detail: title })) }
    catch (e) { if (e instanceof ApiError && [403, 404].includes(e.status)) window.dispatchEvent(new Event('enter-recruiter-access-changed')); setError(e instanceof Error ? e.message : 'Could not save. Please retry.') }
    finally { setBusy(false) }
  }}><h3>{title}</h3><fieldset disabled={busy}>{children}<button className="primary" disabled={busy}>{busy ? 'Saving…' : submit}</button></fieldset>{error && <p role="alert" className="error">{error}</p>}{message && <p role="status">{message}</p>}</form>
}
export function ResourceList({ path, title, render }: { path: string; title: string; render: (row: Row, reload: () => void) => ReactNode }) {
  const [page, setPage] = useState(path); const resource = useResource<Page<Row>>(page)
  // Remount ResourceList when changing its entity scope.
  return <section aria-label={title}><h3>{title}</h3><State {...resource} empty={resource.data?.results.length === 0} />{resource.data && <><ul className="operation-records">{resource.data.results.map((row, index) => <li key={row.id ?? String(row.revision ?? index)}>{render(row, resource.reload)}</li>)}</ul><div className="operation-actions">{resource.data.previous && <button onClick={() => setPage(localPath(resource.data!.previous!))}>Previous {title}</button>}{resource.data.next && <button onClick={() => setPage(localPath(resource.data!.next!))}>Next {title}</button>}<button onClick={resource.reload}>Refresh {title}</button></div></>}</section>
}
export function Facts({ row, fields }: { row: Row | Record<string, unknown>; fields: string[] }) { return <dl className="operation-facts">{fields.filter(key => Object.hasOwn(row, key)).map(key => <div key={key}><dt>{key.replaceAll('_', ' ')}</dt><dd>{label(row[key])}</dd></div>)}</dl> }
