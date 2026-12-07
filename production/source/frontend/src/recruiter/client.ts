import { intelligenceRequest } from '../api'
export type Row = { id: number; [key: string]: unknown }
export type Page<T> = { results: T[]; count: number; next: string | null; previous: string | null }
export const get = <T,>(path: string, signal?: AbortSignal) => intelligenceRequest<T>(path, { signal, cache: 'no-store' })
export const send = <T,>(path: string, body: unknown, method = 'POST') => intelligenceRequest<T>(path, { method, body: body instanceof FormData ? body : JSON.stringify(body) })
export const remove = (path: string) => intelligenceRequest<void>(path, { method: 'DELETE' })
export function localPath(next: string) {
  const url = new URL(next, window.location.origin)
  if (!url.pathname.startsWith('/api/v1/')) throw new Error('Invalid page link.')
  return url.pathname.slice('/api/v1'.length) + url.search
}
export async function all<T>(path: string, signal?: AbortSignal): Promise<T[]> {
  const result: T[] = []; const seen = new Set<string>(); let next: string | null = path
  while (next) {
    if (seen.has(next)) throw new Error('Repeated page link. Please retry.')
    seen.add(next)
    const page: Page<T> | T[] = await get<Page<T> | T[]>(next, signal)
    if (Array.isArray(page)) return page
    result.push(...page.results); next = page.next ? localPath(page.next) : null
  }
  return result
}
export function label(value: unknown): string {
  if (value == null || value === '') return 'Not recorded'
  if (Array.isArray(value)) return value.map(label).join(', ')
  if (typeof value === 'object') return Object.entries(value).map(([key, v]) => `${key.replaceAll('_', ' ')}: ${label(v)}`).join(' · ')
  return String(value).replaceAll('_', ' ')
}
export const text = (row: Row, key: string) => typeof row[key] === 'string' ? row[key] as string : ''
export const num = (data: FormData, key: string) => data.get(key) ? Number(data.get(key)) : null
export const str = (data: FormData, key: string) => String(data.get(key) || '').trim()
export const list = (data: FormData, key: string) => str(data, key).split('\n').map(v => v.trim()).filter(Boolean)
export const keyFor = (data: FormData) => str(data, '_command_key') || crypto.randomUUID()
export const command = (data: FormData) => ({ key: keyFor(data), reason: str(data, 'reason') })
export const scope = (project: number, candidate: number) => `/projects/${project}/candidates/${candidate}`
export async function download(path: string, filename: string) {
  const blob = await intelligenceRequest<Blob>(path, { cache: 'no-store' }, true)
  const url = URL.createObjectURL(blob); const a = document.createElement('a'); a.href = url; a.download = filename; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000)
}
