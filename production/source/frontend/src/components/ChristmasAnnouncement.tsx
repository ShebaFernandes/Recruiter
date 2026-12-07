import { lazy, Suspense, useState } from 'react'
import './christmas-announcement.css'

const HiringEnquiryDrawer = lazy(() => import('./HiringEnquiryDrawer'))
export const christmasMessage = '2027 hiring starts NOW. Let’s talk about your hiring plans over lunch — our treat, its holiday time!'

export default function ChristmasAnnouncement() {
  const [open, setOpen] = useState(false)
  const [opener, setOpener] = useState<HTMLButtonElement | null>(null)
  const [minimumDate] = useState(() => {
    const day = new Date()
    return `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, '0')}-${String(day.getDate()).padStart(2, '0')}`
  })
  return <>
    <div className="christmas-announcement">
      <span className="christmas-announcement__end christmas-announcement__end--left" aria-hidden="true" />
      <button type="button" className="christmas-announcement__message" aria-haspopup="dialog" aria-expanded={open} onClick={event => { setOpener(event.currentTarget); setOpen(true) }}>{christmasMessage}</button>
      <span className="christmas-announcement__end christmas-announcement__end--right" aria-hidden="true" />
    </div>
    {open && <Suspense fallback={<div className="christmas-loading" role="status">Opening your hiring form…</div>}><HiringEnquiryDrawer enquiry={{ kind: 'hire', headcount: 1, showStats: true, holiday: true }} minimumDate={minimumDate} opener={opener} onClose={() => setOpen(false)} /></Suspense>}
  </>
}
