import '@testing-library/jest-dom/vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import ChristmasAnnouncement, { christmasMessage } from './ChristmasAnnouncement'
import { api } from '../api'

afterEach(() => { cleanup(); vi.restoreAllMocks() })
it('opens the Christmas form and restores focus and scrolling after Escape', async () => {
  render(<main><ChristmasAnnouncement /></main>)
  const opener = screen.getByRole('button', { name: christmasMessage })
  opener.focus(); fireEvent.click(opener)
  const dialog = await screen.findByRole(
    'dialog', { name: "Let's find your next great hire." }, { timeout: 3000 },
  )
  expect(dialog.closest('.enquiry-backdrop')).toHaveClass('enquiry-backdrop--christmas')
  await waitFor(() => expect(document.body.style.overflow).toBe('hidden'), { timeout: 3000 })
  expect(within(dialog).getByLabelText('Your name')).toHaveValue('')
  expect(within(dialog).getByLabelText('Company name')).toHaveValue('')
  expect(within(dialog).getByLabelText("Upload JD's")).toBeInTheDocument()
  expect(screen.getByText('24 Hours')).toBeVisible()
  fireEvent.keyDown(document, { key: 'Escape' })
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  await waitFor(() => expect(opener).toHaveFocus())
  await waitFor(() => expect(document.body.style.overflow).not.toBe('hidden'), { timeout: 3000 })
})
it('uses the existing validated hiring submission with its JD attachment', async () => {
  const check = vi.spyOn(api, 'checkHiringAttachment').mockResolvedValue({ detail: 'Checked' })
  const submit = vi.spyOn(api, 'submitHiringEnquiry').mockResolvedValue({ id: 7, detail: 'Received' })
  render(<main><ChristmasAnnouncement /></main>)
  fireEvent.click(screen.getByRole('button', { name: christmasMessage }))
  const dialog = await screen.findByRole('dialog')
  for (const [name, value] of [['Your name','Synthetic Test'],['Company name','Example Company'],['Work email','synthetic@example.com'],['Phone number','9876543210'],['Role or job title','Backend Engineer'],['Hiring location','Bengaluru']]) {
    fireEvent.change(within(dialog).getByLabelText(name), { target: { value } })
  }
  fireEvent.click(within(dialog).getByRole('button', { name:'30 days' }))
  fireEvent.change(within(dialog).getByLabelText("Upload JD's"), { target:{files:[new File(['Synthetic job description'], 'synthetic-jd.pdf', {type:'application/pdf'})]} })
  await waitFor(() => expect(check).toHaveBeenCalledOnce())
  await waitFor(() => expect(within(dialog).getByRole('button', {name:'Find Talent'})).toBeEnabled())
  fireEvent.submit(dialog.querySelector('form')!)
  await waitFor(() => expect(submit).toHaveBeenCalledOnce())
  const body = submit.mock.calls[0][0] as FormData
  expect(body.get('kind')).toBe('hire')
  expect(body.get('headcount')).toBe('1')
  expect(body.get('how_soon')).toBe('30 days')
  expect((body.get('jd') as File).name).toBe('synthetic-jd.pdf')
})

it('opens a direct hiring link and returns to home on close without reloading', async () => {
  window.history.replaceState(null, '', '/#hire-talent')
  render(<ChristmasAnnouncement />)
  expect(await screen.findByRole('dialog')).toBeVisible()
  fireEvent.keyDown(document, { key: 'Escape' })
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  expect(window.location.hash).toBe('#enter-home')
})

it('follows hash and history navigation to testimonials without a popup', async () => {
  window.history.replaceState(null, '', '/#enter-home')
  const scroll = vi.fn()
  render(<><ChristmasAnnouncement /><h2 id="testimonials-heading">Testimonials</h2></>)
  document.getElementById('testimonials-heading')!.scrollIntoView = scroll
  window.history.pushState(null, '', '#hire-talent')
  fireEvent(window, new HashChangeEvent('hashchange'))
  expect(await screen.findByRole('dialog')).toBeVisible()
  window.history.replaceState(null, '', '#testimonials')
  fireEvent(window, new PopStateEvent('popstate'))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  await waitFor(() => expect(scroll).toHaveBeenCalled())
  window.history.replaceState(null, '', '/')
})
