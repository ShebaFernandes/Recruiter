import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from './api'

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('API recovery messages', () => {
  it('renders nested workflow validation as readable field guidance', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ schedule: { feedback_due_at: ['Must follow the interview start.'] } }), { status: 400 })))
    await expect(api.me()).rejects.toMatchObject({ message: 'schedule: feedback due at: Must follow the interview start.', status: 400 })
  })

  it('loads public legal documents without a stale session cookie', async () => {
    const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify({ enabled: true })))
    vi.stubGlobal('fetch', fetch)
    await api.legalDocuments()
    expect(fetch).toHaveBeenCalledWith(expect.stringContaining('/legal/documents/'), expect.objectContaining({ credentials: 'omit', cache: 'no-store' }))
  })

  it('does not expire the session when a public legal request is rejected', async () => {
    const expired = vi.fn()
    window.addEventListener('enter-auth-expired', expired)
    try {
      vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: 'Unavailable' }), { status: 401 })))
      await expect(api.legalDocuments()).rejects.toMatchObject({ status: 401 })
      expect(expired).not.toHaveBeenCalled()
    } finally { window.removeEventListener('enter-auth-expired', expired) }
  })

  it('retains session cookies on private candidate requests', async () => {
    const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify({})))
    vi.stubGlobal('fetch', fetch)
    await api.candidateProfile()
    expect(fetch).toHaveBeenCalledWith(expect.stringContaining('/candidate/profile/'), expect.objectContaining({ credentials: 'include' }))
  })

  it('replaces browser network errors with a useful connection message', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    await expect(api.me()).rejects.toMatchObject({
      code: 'connection',
      message: 'We can’t reach Enter right now. Check your connection and try again.',
    })
  })

  it('preserves backend rate-limit recovery guidance', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            detail: 'Too many requests. Please try again in 42 seconds.',
            code: 'rate_limited',
          }),
          { status: 429, headers: { 'Content-Type': 'application/json' } },
        ),
      ),
    )
    await expect(api.me()).rejects.toMatchObject({
      status: 429,
      code: 'rate_limited',
      message: 'Too many requests. Please try again in 42 seconds.',
    })
  })

  it('announces authentication expiry so the app can return to sign-in', async () => {
    const expired = vi.fn()
    window.addEventListener('enter-auth-expired', expired, { once: true })
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: 'Invalid token.' }), {
          status: 401,
          headers: { 'Content-Type': 'application/json' },
        }),
      ),
    )
    await expect(api.candidateProfile()).rejects.toMatchObject({ code: 'auth_expired' })
    expect(expired).toHaveBeenCalledOnce()
  })

  it('preserves a recoverable AI-search service message', async () => {
    const response = new Response(
      JSON.stringify({
        detail: 'Enter could not understand this search right now. Please try again shortly.',
        code: 'search_understanding_unavailable',
      }),
      { status: 503, headers: { 'Content-Type': 'application/json' } },
    )
    vi.stubGlobal(
      'fetch',
      vi.fn()
        .mockResolvedValueOnce(
          new Response(JSON.stringify({ csrfToken: 'test-csrf' }), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          }),
        )
        .mockResolvedValueOnce(response),
    )

    await expect(api.createSearch('AI Full-Stack Developer remote')).rejects.toMatchObject({
      status: 503,
      code: 'search_understanding_unavailable',
      message: 'Enter could not understand this search right now. Please try again shortly.',
    })
  })
})

it('does not cancel signup navigation when the anonymous startup session probe returns 401', async () => {
  const expired = vi.fn()
  window.addEventListener('enter-auth-expired', expired)
  try {
    const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: 'Authentication required.' }), { status: 401 }))
    vi.stubGlobal('fetch', fetch)
    await expect(api.me()).rejects.toMatchObject({ status: 401 })
    expect(fetch).toHaveBeenCalledWith(expect.stringContaining('/auth/me/'), expect.objectContaining({ credentials: 'include' }))
    expect(expired).not.toHaveBeenCalled()
  } finally { window.removeEventListener('enter-auth-expired', expired) }
})

it('preserves server Retry-After delay for safe rate-limit handling',async()=>{
 vi.stubGlobal('fetch',vi.fn().mockResolvedValue(new Response(JSON.stringify({detail:'Wait'}),{status:429,headers:{'Retry-After':'12'}})))
 await expect(api.me()).rejects.toMatchObject({status:429,retryAfterMs:12000})
})
