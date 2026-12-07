import { afterEach, expect, it, vi } from 'vitest'

afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
  vi.resetModules()
})

it('routes shared local 5174 through its proxy despite an inherited old API override', async () => {
  vi.stubEnv('DEV', true)
  vi.stubEnv('VITE_API_URL', 'http://127.0.0.1:18010/api/v1')
  vi.stubGlobal('window', { location: { hostname: '127.0.0.1', port: '5174' } })
  expect((await import('./api')).API_URL).toBe('/api/v1')
})

it('preserves explicit API destinations for isolated frontends on other ports', async () => {
  vi.stubEnv('DEV', true)
  vi.stubEnv('VITE_API_URL', 'http://127.0.0.1:8026/api/v1')
  vi.stubGlobal('window', { location: { hostname: '127.0.0.1', port: '5176' } })
  expect((await import('./api')).API_URL).toBe('http://127.0.0.1:8026/api/v1')
})
