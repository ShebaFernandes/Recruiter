import { afterEach, describe, expect, it, vi } from 'vitest'
import { readFileSync } from 'node:fs'
const script = readFileSync('../backend/talent/static/admin/enter/website_analytics.js', 'utf8')
const template = readFileSync('../backend/templates/admin/website_analytics.html', 'utf8')
const report = (rows: (string | number)[][]) => ({ rows: rows.map(values => ({ metricValues: values.map(value => ({ value: String(value) })) })) })
function payload() {
  return { start: '2026-03-01', end: '2026-03-03', traffic: { state: 'live', timestamp: 1, reports: {
    summary: report([[20, 10, 30, 60, 180, 10]]), previous: report([[10, 0, 30, 120, 90, 5]]),
    trend: report([['20260301', 5, 2, 8, 14], ['20260303', 15, 8, 22, 46]]),
    sources: report(Array.from({ length: 8 }, (_, i) => ['Source ' + i, 8 - i])),
    pages: report([['/opportunities', 20]]), countries: report([['India', 20]]), devices: report([['desktop', 8], ['mobile', 2]]),
  } }, realtime: report([[2]]), business: { 'Candidate registrations': 7, 'Resume uploads': 0 } }
}
async function mount(data: unknown, ok = true) {
  document.body.innerHTML = template
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok, status: ok ? 200 : 503, json: async () => data }))
  window.eval(script)
  await vi.waitFor(() => expect((document.querySelector('#wa-period') as HTMLSelectElement).disabled).toBe(false))
}
afterEach(() => { vi.unstubAllGlobals(); document.body.replaceChildren() })
describe('Admin analytics dashboard', () => {
  it('uses actual comparisons, engagement and chart metric switches', async () => {
    await mount(payload())
    expect(document.querySelector('#analytics-cards')?.textContent).toContain('↑ 100.0%')
    expect(document.querySelector('#analytics-cards')?.textContent).toContain('No previous activity')
    expect(document.querySelector('#analytics-cards')?.textContent).toContain('↓ 50.0%')
    expect(document.querySelector('#analytics-engagement')?.textContent).toContain('18.0s per active user')
    ;(document.querySelectorAll('.wa-metric')[2] as HTMLButtonElement).click()
    expect(document.querySelector('#analytics-chart-title')?.textContent).toBe('Sessions over time')
    expect(document.querySelector('#analytics-trend circle')?.getAttribute('aria-label')).toContain('8 Sessions')
    ;(document.querySelector('#analytics-trend circle') as SVGElement).dispatchEvent(new Event('focus'))
    expect((document.querySelector('#analytics-tooltip') as HTMLElement).hidden).toBe(false)
    expect(document.querySelector('#analytics-active')?.textContent).toContain('last 30 min')
  })
  it('shows ranked detail only when available and calculates devices from counts', async () => {
    await mount(payload())
    expect(document.querySelector('.wa-donut')?.textContent).toBe('80%desktop')
    expect(document.querySelectorAll('.wa-more')).toHaveLength(1)
    const more = document.querySelector('.wa-more') as HTMLButtonElement
    more.click()
    expect(more.getAttribute('aria-expanded')).toBe('true')
    expect(document.querySelectorAll('.wa-rank[hidden]')).toHaveLength(0)
  })
  it('distinguishes genuine zero reports from unavailable reports', async () => {
    const data = payload(); data.traffic.reports.summary = report([]); data.traffic.reports.previous = report([]); data.traffic.reports.trend = report([])
    await mount(data)
    expect(document.querySelector('.wa-value')?.textContent).toBe('0')
    expect(document.querySelector('#analytics-trend-empty')?.textContent).toContain('No traffic reported')
    await mount({ ...data, traffic: { state: 'error' }, realtime: null })
    expect(document.querySelector('.wa-value')?.textContent).toBe('—')
    expect(document.querySelector('#analytics-trend-empty')?.textContent).toContain('Traffic unavailable')
    expect(document.querySelector('#analytics-business')?.textContent).toContain('7')
  })
  it('updates automatically when a preset changes without a refresh button', async () => {
    await mount(payload())
    expect(document.querySelector('#analytics-filters button')).toBeNull()
    const select = document.querySelector('#wa-period') as HTMLSelectElement
    select.value = '7'; select.dispatchEvent(new Event('change'))
    await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(2))
    expect(vi.mocked(fetch).mock.calls[1][0]).toContain('period=7')
  })
  it('handles endpoint failure and custom date controls', async () => {
    await mount({}, false)
    expect(document.querySelector('#analytics-status')?.getAttribute('data-state')).toBe('error')
    expect(document.querySelectorAll('.wa-value')).toHaveLength(0)
    const select = document.querySelector('#wa-period') as HTMLSelectElement
    select.value = 'custom'; select.dispatchEvent(new Event('change'))
    expect(document.querySelectorAll('.wa-custom[hidden]')).toHaveLength(0)
    expect((document.querySelector('input[name=start]') as HTMLInputElement).required).toBe(true)
  })
})
