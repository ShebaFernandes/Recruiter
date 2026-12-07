import { afterEach, expect, it, vi } from 'vitest'

afterEach(() => { vi.unstubAllEnvs(); vi.unstubAllGlobals(); vi.resetModules() })

it.each(['enter.careers', 'www.enter.careers'])('keeps %s on its own backend despite local overrides', async hostname => {
  vi.resetModules()
  vi.stubEnv('VITE_API_URL', 'http://127.0.0.1:18010/api/v1')
  vi.stubGlobal('window', { location: { hostname, port: '' } })
  const { API_URL } = await import('./api')
  expect(API_URL).toBe('/api/v1')
})

it('keeps the shared local frontend on the 8010 proxy', async () => {
  vi.resetModules()
  vi.stubEnv('DEV', true)
  vi.stubEnv('VITE_API_URL', 'http://127.0.0.1:18010/api/v1')
  vi.stubGlobal('window', { location: { hostname: 'localhost', port: '5174' } })
  const { API_URL } = await import('./api')
  expect(API_URL).toBe('/api/v1')
})
