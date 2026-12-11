import { afterEach, expect, it, vi } from 'vitest'
import '@testing-library/jest-dom/vitest'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import Landing from './Landing'

afterEach(() => { cleanup(); vi.unstubAllEnvs(); vi.unstubAllGlobals() })
it('hides recruiter entry points while retaining candidate entry in candidate-only builds', () => {
  vi.stubEnv('VITE_CANDIDATE_ONLY', 'true')
  const choose = vi.fn()
  render(<Landing choose={choose} />)
  expect(screen.queryByTestId('for-recruiters')).not.toBeInTheDocument()
  expect(screen.queryByText('Recruiter log in')).not.toBeInTheDocument()
  expect(screen.getByTestId('for-candidates')).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Upload your resume' })).not.toBeInTheDocument()
  expect(choose).not.toHaveBeenCalled()
})
it('keeps company and candidate navigation without advertising recruiters', () => {
  vi.stubEnv('VITE_CANDIDATE_ONLY', 'false')
  render(<Landing choose={vi.fn()} />)
  expect(screen.queryByTestId('for-recruiters')).not.toBeInTheDocument()
  expect(screen.getByTestId('for-companies')).toBeVisible()
  expect(screen.getByTestId('for-candidates')).toBeVisible()
})

it('offers direct public opportunities in the candidate dropdown and closes with Escape', () => {
  const {container}=render(<Landing choose={vi.fn()}/>)
  const summary=screen.getByTestId('for-candidates'),menu=summary.closest('details')!
  menu.open=true
  expect(within(menu).getByRole('link',{name:'Opportunities'})).toHaveAttribute('href','/opportunities')
  fireEvent.keyDown(summary,{key:'Escape'})
  expect(menu.open).toBe(false);expect(summary).toHaveFocus()
  const mobile=container.querySelector('.ce-candidates-menu--mobile')!
  expect(mobile.querySelector('a')).toHaveAttribute('href','/opportunities')
})
it('closes an open candidate dropdown when clicking elsewhere', () => {
  render(<Landing choose={vi.fn()}/>)
  const menu=screen.getByTestId('for-candidates').closest('details')!;menu.open=true
  fireEvent.pointerDown(document.body)
  expect(menu.open).toBe(false)
})

it('opens for a fine mouse hover and closes when that pointer leaves', () => {
  vi.stubGlobal('matchMedia',vi.fn(()=>({matches:true,addEventListener:vi.fn(),removeEventListener:vi.fn()})))
  render(<Landing choose={vi.fn()}/>)
  const menu=screen.getByTestId('for-candidates').closest('details')!
  const enter=new Event('pointerover',{bubbles:true});Object.defineProperty(enter,'pointerType',{value:'mouse'})
  fireEvent(menu,enter);expect(menu.open).toBe(true)
  const leave=new Event('pointerout',{bubbles:true});Object.defineProperty(leave,'pointerType',{value:'mouse'});Object.defineProperty(leave,'relatedTarget',{value:document.body})
  fireEvent(menu,leave);expect(menu.open).toBe(false)
})
it('does not treat touch input as a hover', () => {
  vi.stubGlobal('matchMedia',vi.fn(()=>({matches:true,addEventListener:vi.fn(),removeEventListener:vi.fn()})))
  render(<Landing choose={vi.fn()}/>)
  const menu=screen.getByTestId('for-candidates').closest('details')!
  const enter=new Event('pointerover',{bubbles:true});Object.defineProperty(enter,'pointerType',{value:'touch'})
  fireEvent(menu,enter);expect(menu.open).toBe(false)
})


it('places candidate login below opportunities in desktop and mobile menus', () => {
  const {container} = render(<Landing choose={vi.fn()} />)
  for (const menu of container.querySelectorAll('.ce-candidates-menu__items')) {
    const links = within(menu as HTMLElement).getAllByRole('link', {hidden: true})
    expect(links.map(link => link.textContent)).toEqual(['Opportunities', 'Log in'])
    expect(links[1]).toHaveAttribute('href', '/candidate/login')
  }
})
