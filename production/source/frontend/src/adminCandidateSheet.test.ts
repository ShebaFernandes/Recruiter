import { afterEach, expect, it, vi } from 'vitest'
import { readFileSync } from 'node:fs'
const script = readFileSync('../backend/talent/static/admin/enter/spreadsheet.js', 'utf8')
const innerTextDescriptor = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'innerText')
let frames: FrameRequestCallback[] = []
function mount(compact = false) {
  frames = []
  Object.defineProperty(HTMLElement.prototype, 'innerText', { configurable: true, get() { return this.textContent } })
  document.body.innerHTML = `<div class="results"><table id="result_list"><thead><tr>
  <th class="column-skills_display"><span class="text">Skills</span></th>
  <th class="column-company_display"><span class="text">Company</span></th></tr></thead>
  <tbody><tr style="height:70px"><td>${compact ? `<div class="sheet-compact-values"><div>Python · SQL</div><template class="sheet-original-details"><ul><li data-sheet-original-item>Python</li><li data-sheet-original-item>SQL</li><li data-sheet-original-item>Hidden rare skill</li></ul></template></div>` : 'Python, SQL, Django, distributed systems and long detailed skills'}</td>
  <td>Example Labs</td></tr></tbody></table></div>`
  vi.stubGlobal('requestAnimationFrame', vi.fn((cb: FrameRequestCallback) => { frames.push(cb); return 1 }))
  vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockImplementation(function (this: HTMLElement) { return this.classList.contains('sheet-display') ? 36 : 0 })
  vi.spyOn(HTMLElement.prototype, 'scrollHeight', 'get').mockImplementation(function (this: HTMLElement) {
    return this.textContent?.startsWith('Python, SQL') ? 150 : 28
  })
  vi.stubGlobal('fetch', vi.fn(() => { throw Error('Read-only details must not make requests') }))
  window.eval(script)
  for (const cb of frames.splice(0)) cb(0)
}
afterEach(() => {
  document.querySelector<HTMLButtonElement>('.sheet-detail-popover button')?.click()
  vi.restoreAllMocks(); vi.unstubAllGlobals(); document.body.replaceChildren()
  if (innerTextDescriptor) Object.defineProperty(HTMLElement.prototype, 'innerText', innerTextDescriptor)
  else Reflect.deleteProperty(HTMLElement.prototype, 'innerText')
})
it('shows full long values in a popover without expanding the row or making requests', () => {
  mount()
  const row = document.querySelector('tbody tr') as HTMLElement
  const original = row.style.height
  const button = document.querySelector('.sheet-expand') as HTMLButtonElement
  button.click()
  expect(button.getAttribute('aria-expanded')).toBe('true')
  expect(document.querySelector('[role=dialog]')?.textContent).toContain('long detailed skills')
  expect(row.style.height).toBe(original)
  expect(document.querySelector('.sheet-expanded')).toBeNull()
  document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
  expect(button.getAttribute('aria-expanded')).toBe('false')
  expect(document.activeElement).toBe(button)
  expect(fetch).not.toHaveBeenCalled()
  expect(document.querySelector('.sheet-editor')).toBeNull()
})
it('keeps all original skills for copying without adding Skills or Education controls', () => {
  mount(true)
  expect((document.querySelector('.sheet-value') as HTMLInputElement).value).toBe('Python, SQL, Hidden rare skill')
  const cell = document.querySelector('td') as HTMLElement
  cell.focus()
  const copy = new Event('copy', { bubbles: true, cancelable: true })
  const setData = vi.fn()
  Object.defineProperty(copy, 'clipboardData', { value: { setData } })
  document.dispatchEvent(copy)
  expect(setData).toHaveBeenCalledWith('text/plain', '"Python\nSQL\nHidden rare skill"')
  expect(document.querySelector('.sheet-detail-trigger')).toBeNull()
  expect(document.querySelector('template')?.content.textContent).toContain('Hidden rare skill')
  expect(fetch).not.toHaveBeenCalled()
})
it('does not duplicate controls on resize, and closes detached popovers on grid scroll', () => {
  mount()
  ;(document.querySelector('.sheet-expand') as HTMLButtonElement).click()
  document.querySelector('.results')?.dispatchEvent(new Event('scroll'))
  expect(document.querySelector('[role=dialog]')).toBeNull()
  window.dispatchEvent(new Event('resize'))
  for (const cb of frames.splice(0)) cb(0)
  expect(document.querySelectorAll('.sheet-expand')).toHaveLength(1)
})
