import '@testing-library/jest-dom/vitest'
import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import FrameworkSearch from './FrameworkSearch'
import { intelligenceRequest } from '../api'

vi.mock('../api', () => ({ intelligenceRequest: vi.fn() }))
afterEach(() => { cleanup(); vi.resetAllMocks() })
const filter = (id: string, label: string) => ({ id, label, investigate: `Investigate ${label}` })
const mapping = (domains: string[], leadership = 'none', context = false) => ({ required_domains: domains, domain_choices: [], optional_domains: [], requires_domain_context: context, leadership })
const framework = {
  version: '1.0', universal: { id: 'universal', label: 'Universal Engineering Filters', filters: [filter('engineering-v1:universal:0-to-1-builder', '0→1 Builder')] },
  domains: ['backend', 'frontend', 'ai_ml', 'devops_sre'].map(id => ({ id, label: id, filters: [filter(`engineering-v1:${id}:sample`, `${id} capability`)] })),
  leadership: { id: 'leadership', label: 'Engineering Leadership', filters: [filter('engineering-v1:leadership:organisation-building', 'Organisation Building')] },
  roles: { 'Full-Stack Engineer': mapping(['backend', 'frontend']), 'AI Infrastructure Engineer': mapping(['ai_ml', 'devops_sre']), 'Engineering Manager': mapping([], 'required', true), 'Founding CTO': mapping([], 'conditional', true) },
}
async function open() {
  fireEvent.click(screen.getByText('Engineering framework filters'))
  return screen.findByLabelText('Engineering role')
}
it('loads only when opened and submits cross-domain criteria from API mappings', async () => {
  vi.mocked(intelligenceRequest).mockResolvedValue(framework)
  const search = vi.fn(); render(<FrameworkSearch onSearch={search} />)
  expect(intelligenceRequest).not.toHaveBeenCalled()
  const select = await open()
  fireEvent.click(screen.getByRole('button', { name: 'Show all roles' }))
  expect(intelligenceRequest).toHaveBeenCalledWith('/intelligence/framework/v1/')
  fireEvent.change(select, { target: { value: 'Full-Stack Engineer' } })
  expect(screen.getByLabelText('backend capability')).toBeTruthy()
  expect(screen.getByLabelText('frontend capability')).toBeTruthy()
  expect(screen.queryByLabelText('ai_ml capability')).toBeNull()
  fireEvent.click(screen.getByLabelText('0→1 Builder'))
  fireEvent.click(screen.getByRole('button', { name: 'Search engineering evidence' }))
  expect(search).toHaveBeenCalledWith({ framework_version: '1.0', engineering_role: 'Full-Stack Engineer', domains: ['backend', 'frontend'], leadership: false, framework_filters: ['engineering-v1:universal:0-to-1-builder'] })
  fireEvent.change(select, { target: { value: 'AI Infrastructure Engineer' } })
  expect(screen.getByLabelText('ai_ml capability')).toBeTruthy()
  expect(screen.getByLabelText('devops_sre capability')).toBeTruthy()
  expect(screen.queryByLabelText('frontend capability')).toBeNull()
})
it('requires explicit leadership context and does not carry hidden filters between roles', async () => {
  vi.mocked(intelligenceRequest).mockResolvedValue(framework)
  render(<FrameworkSearch onSearch={vi.fn()} />)
  const select = await open()
  fireEvent.click(screen.getByRole('button', { name: 'Show all roles' }))
  fireEvent.change(select, { target: { value: 'Engineering Manager' } })
  expect(screen.getByLabelText('Organisation Building')).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Search engineering evidence' })).toBeDisabled()
  fireEvent.click(screen.getByLabelText('backend', { exact: true }))
  expect(screen.getByRole('button', { name: 'Search engineering evidence' })).not.toBeDisabled()
  fireEvent.click(screen.getByLabelText('Organisation Building'))
  fireEvent.change(select, { target: { value: 'Founding CTO' } })
  fireEvent.click(screen.getByLabelText('backend', { exact: true }))
  expect(screen.getByRole('button', { name: 'Search engineering evidence' })).toBeDisabled()
  fireEvent.change(screen.getByLabelText('Does organisational leadership apply?'), { target: { value: 'yes' } })
  expect(screen.getByLabelText('Organisation Building')).not.toBeChecked()
  expect(screen.getByRole('button', { name: 'Search engineering evidence' })).not.toBeDisabled()
})
it('shows API access errors without allowing a search', async () => {
  vi.mocked(intelligenceRequest).mockRejectedValue(new Error('Recruiter access is not approved'))
  render(<FrameworkSearch onSearch={vi.fn()} />)
  fireEvent.click(screen.getByText('Engineering framework filters'))
  await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('not approved'))
  expect(screen.queryByRole('button', { name: 'Search engineering evidence' })).toBeNull()
})
it('keeps a compact landing state and removes selected chips without running a search silently',async()=>{
 vi.mocked(intelligenceRequest).mockResolvedValue(framework);const search=vi.fn();render(<FrameworkSearch onSearch={search}/>);expect(screen.queryByRole('dialog')).toBeNull();const select=await open();fireEvent.change(select,{target:{value:'Full-Stack Engineer'}});fireEvent.click(screen.getByLabelText('backend capability'));fireEvent.click(screen.getByLabelText('0→1 Builder'));fireEvent.click(screen.getByRole('button',{name:'Close engineering filters'}));expect(screen.queryByRole('dialog')).toBeNull();fireEvent.click(screen.getByRole('button',{name:'Remove backend capability'}));expect(search).not.toHaveBeenCalled();fireEvent.click(screen.getByRole('button',{name:'Apply changes'}));expect(search).toHaveBeenLastCalledWith(expect.objectContaining({framework_filters:['engineering-v1:universal:0-to-1-builder']}))
})
it('preserves unrelated selections when an optional domain is removed and restores trigger focus',async()=>{
 vi.mocked(intelligenceRequest).mockResolvedValue(framework);render(<FrameworkSearch onSearch={vi.fn()}/>);const select=await open();fireEvent.change(select,{target:{value:'Full-Stack Engineer'}});fireEvent.click(screen.getByLabelText('0→1 Builder'));fireEvent.click(screen.getByLabelText('ai_ml',{exact:true}));fireEvent.click(screen.getByLabelText('ai_ml capability'));fireEvent.click(screen.getByLabelText('ai_ml',{exact:true}));expect(screen.getByLabelText('0→1 Builder')).toBeChecked();expect(screen.queryByLabelText('ai_ml capability')).toBeNull();fireEvent.keyDown(screen.getByRole('dialog'),{key:'Escape'});expect(screen.getByRole('button',{name:/Engineering framework filters/})).toHaveFocus()
})
it('shows saved framework selections and retains the exact submitted identifiers',async()=>{
 vi.mocked(intelligenceRequest).mockResolvedValue(framework);const search=vi.fn();render(<FrameworkSearch onSearch={search} activeCriteria={{engineering_role:'Full-Stack Engineer',domains:['backend','frontend'],leadership:false,framework_filters:['engineering-v1:backend:sample']}}/>);expect(await screen.findByRole('button',{name:'Remove backend capability'})).toBeVisible();await open();fireEvent.click(screen.getByRole('button',{name:'Search engineering evidence'}));expect(search).toHaveBeenCalledWith(expect.objectContaining({engineering_role:'Full-Stack Engineer',domains:['backend','frontend'],framework_filters:['engineering-v1:backend:sample']}))
})
