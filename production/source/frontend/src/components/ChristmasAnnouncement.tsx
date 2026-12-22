import { lazy, Suspense, useEffect, useState } from 'react'
import './christmas-announcement.css'

const HiringEnquiryDrawer = lazy(() => import('./HiringEnquiryDrawer'))
export const christmasMessage = '2027 hiring starts NOW. Let’s talk about your hiring plans over lunch — our treat, its holiday time!'

export default function ChristmasAnnouncement() {
  const [open, setOpen] = useState(() => window.location.hash === '#hire-talent')
  useEffect(() => {
    let frame = 0
    const syncHash = () => {
      const hash = window.location.hash
      setOpen(hash === '#hire-talent')
      if (hash === '#testimonials') {
        frame = requestAnimationFrame(() => {
          document.getElementById('testimonials-heading')?.scrollIntoView({ block: 'start', behavior: 'instant' })
        })
      }
    }
    syncHash()
    const onLoad = () => { if (window.location.hash === '#testimonials') syncHash() }
    void document.fonts?.ready.then(onLoad)
    window.addEventListener('load', onLoad)
    window.addEventListener('hashchange', syncHash)
    window.addEventListener('popstate', syncHash)
    return () => {
      cancelAnimationFrame(frame)
      window.removeEventListener('load', onLoad)
      window.removeEventListener('hashchange', syncHash)
      window.removeEventListener('popstate', syncHash)
    }
  }, [])
  const close = () => {
    setOpen(false)
    if (window.location.hash === '#hire-talent') window.history.replaceState(window.history.state, '', '#enter-home')
  }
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
    {open && <Suspense fallback={<div className="christmas-loading" role="status">Opening your hiring form…</div>}><HiringEnquiryDrawer enquiry={{ kind: 'hire', headcount: 1, showStats: true, holiday: true }} minimumDate={minimumDate} opener={opener} onClose={close} /></Suspense>}
  </>
}
