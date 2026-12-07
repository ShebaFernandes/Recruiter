import { useEffect, useRef, useState, type CSSProperties } from 'react'
import { previewCompanies } from './companies'
import './company-logo-preview.css'

/** Public company artwork, without company-description popups. */
export default function CompanyLogoMarquee() {
  const root = useRef<HTMLElement>(null)
  const [paused, setPaused] = useState(false)
  const [inView, setInView] = useState(true)
  const [pageHidden, setPageHidden] = useState(false)
  const sequenceCompanies = Array.from({ length: Math.ceil(10 / previewCompanies.length) }, () => previewCompanies).flat()
  useEffect(() => {
    const element = root.current
    let observer: IntersectionObserver | null = null
    try {
      if (typeof IntersectionObserver === 'function') {
        observer = new IntersectionObserver(entries => setInView(entries[0].isIntersecting))
        if (element) observer.observe(element)
      }
    } catch { observer?.disconnect() }
    const visibility = () => setPageHidden(document.hidden)
    document.addEventListener('visibilitychange', visibility)
    return () => { observer?.disconnect(); document.removeEventListener('visibilitychange', visibility) }
  }, [])
  return <section ref={root} className="ce-company-preview" aria-label="Company logos"
    style={{ '--company-loop-scale': sequenceCompanies.length / 10 } as CSSProperties}
    data-paused={paused || !inView || pageHidden}>
    <button type="button" className="ce-company-pause" aria-pressed={paused} onClick={() => setPaused(value => !value)}>
      {paused ? 'Resume company logos' : 'Pause company logos'}
    </button>
    <div className="ce-company-window"><div className="ce-company-track">
      {[false, true].map(duplicate => <div key={String(duplicate)} className="ce-company-sequence" aria-hidden={duplicate || undefined} data-duplicate={duplicate}>
        {sequenceCompanies.map((company, index) => {
          const repeated = index >= previewCompanies.length
          const mark = <img src={company.logo} alt="" draggable={false} width={company.intrinsicWidth} height={company.intrinsicHeight} loading="lazy" decoding="async" fetchPriority="low" data-treatment={company.treatment} style={{ maxHeight: company.height }} />
          return <span key={`${company.id}-${index}`} className="ce-company-logo" role={duplicate || repeated ? undefined : 'img'} aria-label={duplicate || repeated ? undefined : company.name} aria-hidden={duplicate || repeated || undefined} data-repeated={repeated || undefined}>
            {company.id === 'nanonets' ? <span className="ce-nanonets-lockup">{mark}<span>Nanonets</span></span> : mark}
          </span>
        })}
      </div>)}
    </div></div>
  </section>
}
