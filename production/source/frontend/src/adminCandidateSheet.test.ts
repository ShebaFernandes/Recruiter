import { afterEach, expect, it, vi } from 'vitest'
import { readFileSync } from 'node:fs'
const script = readFileSync('../backend/talent/static/admin/enter/spreadsheet.js', 'utf8')
const innerTextDescriptor = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'innerText')
let frames: FrameRequestCallback[] = []
function mount() {
  frames = []
  Object.defineProperty(HTMLElement.prototype, 'innerText', { configurable: true, get() { return this.textContent } })
  document.body.innerHTML = `<div class="results"><table id="result_list"><thead><tr>
  <th class="column-skills_display"><span class="text">Skills</span></th>
  <th class="column-company_display"><span class="text">Company</span></th></tr></thead>
  <tbody><tr><td>Python, SQL, Django, distributed systems and long detailed skills</td>
  <td>Example Labs</td></tr></tbody></table></div>`
  vi.stubGlobal('requestAnimationFrame', vi.fn((cb: FrameRequestCallback) => { frames.push(cb); return 1 }))
  vi.stubGlobal('getComputedStyle', vi.fn(() => ({ lineHeight: '18px', paddingTop: '5px', paddingBottom: '5px', maxHeight: '54px' })))
  vi.spyOn(HTMLElement.prototype, 'scrollHeight', 'get').mockImplementation(function (this: HTMLElement) {
    return this.textContent?.startsWith('Python, SQL') ? 150 : 28
  })
  vi.stubGlobal('fetch', vi.fn(() => { throw Error('Expanding must never make requests') }))
  window.eval(script)
  for (const cb of frames.splice(0)) cb(0)
}
afterEach(() => {
  vi.restoreAllMocks(); vi.unstubAllGlobals(); document.body.replaceChildren()
  if (innerTextDescriptor) Object.defineProperty(HTMLElement.prototype, 'innerText', innerTextDescriptor)
  else Reflect.deleteProperty(HTMLElement.prototype, 'innerText')
})
it('lets view-only staff expand and collapse the complete value without requests or edits', () => {
  mount()
  const button = document.querySelector('.sheet-expand') as HTMLButtonElement
  expect(button).not.toBeNull()
  expect(button.getAttribute('aria-expanded')).toBe('false')
  button.click()
  expect(button.getAttribute('aria-expanded')).toBe('true')
  expect(button.textContent).toBe('Show less')
  expect(document.querySelector('.sheet-expanded')?.textContent).toContain('long detailed skills')
  expect(document.querySelector('#' + button.getAttribute('aria-controls'))).not.toBeNull()
  button.click()
  expect(button.getAttribute('aria-expanded')).toBe('false')
  expect(fetch).not.toHaveBeenCalled()
  expect(document.querySelector('.sheet-editor')).toBeNull()
})
it('adds no expansion affordance to short values and keeps the complete selected value', () => {
  mount()
  const cells = document.querySelectorAll('#result_list td')
  expect(cells[1].querySelector('.sheet-expand')).toBeNull()
  expect((document.querySelector('.sheet-value') as HTMLInputElement).value).toContain('long detailed skills')
})
it('does not duplicate expansion controls after a resize', () => {
  mount()
  window.dispatchEvent(new Event('resize'))
  for (const cb of frames.splice(0)) cb(0)
  expect(document.querySelectorAll('.sheet-expand')).toHaveLength(1)
})
