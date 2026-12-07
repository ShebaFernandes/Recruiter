import observeLandingReveal from './observeLandingReveal'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import './talent-principles.css'

const principles = [
  {
    conventional: <>They have the matching <b>KEYWORDS.</b></>,
    enter: <>We look for <b>ENGINEERING EVIDENCE.</b></>,
    evidence: 'WHAT THEY BUILT · TECH STACK · SYSTEM DESIGN · PRODUCTION USAGE · USERS / REQUESTS / DATA VOLUME',
  },
  {
    conventional: <>Their résumé shows <b>EXPOSURE</b> to the problem.</>,
    enter: <>We look for <b>DEPTH.</b></>,
    evidence: 'WHAT FAILED · WHY IT FAILED · FAILURE MODES · DEBUGGING · ROOT CAUSE · TRADE-OFFS',
  },
  {
    conventional: <>They have the right number of <b>YEARS.</b></>,
    enter: <>We look at <b>COMPLEXITY.</b></>,
    evidence: 'BOTTLENECKS · OPTIMIZATION · LATENCY · THROUGHPUT · CONCURRENCY · CONSTRAINTS',
  },
  {
    conventional: <>They have the relevant <b>DESIGNATION.</b></>,
    enter: <>We look at <b>SCOPE.</b></>,
    evidence: 'WHAT THEY OWNED · DECISIONS THEY MADE · SYSTEMS OWNED · TEAM SIZE · BUSINESS IMPACT',
  },
  {
    conventional: <>They say they <b>BUILT IT.</b></>,
    enter: <>We look for <b>PROOF.</b></>,
    evidence: 'BEFORE → AFTER · METRICS MOVED · WHAT SHIPPED · PRODUCTION IMPACT · CUSTOMER OUTCOME',
  },
] as const

const evidenceCards = [
  {
    label: 'BOTTLENECK FOUND',
    description: 'Checkout service hit 900ms P99 at peak traffic. Candidate isolated database contention.',
    tags: ['LATENCY', 'BOTTLENECK', 'ROOT CAUSE'],
    stage: 'SHIP',
  },
  {
    label: 'PRODUCTION FAILURE',
    description: 'Deployment caused elevated error rates. Candidate owned rollback and identified the failure mode.',
    tags: ['FAILURE MODE', 'DEBUGGING', 'OWNERSHIP'],
    stage: 'BREAK',
  },
  {
    label: 'OPTIMIZATION PROVEN',
    description: 'Redesigned caching strategy and reduced P99 latency from 900ms to 280ms.',
    tags: ['BEFORE → AFTER', 'PERFORMANCE', 'IMPACT'],
    stage: 'OPTIMIZE',
  },
] as const


export default function TalentPrinciples() {
  const [principlesExpanded, setPrinciplesExpanded] = useState(false)
  const sectionRef = useRef<HTMLElement>(null)
  const evidenceRef = useRef<HTMLDetailsElement>(null)
  useEffect(() => {
    const showPrinciples = () => {
      setPrinciplesExpanded(true)
      requestAnimationFrame(() => sectionRef.current?.scrollIntoView({ block: 'start', behavior: 'instant' }))
    }
    window.addEventListener('enter:show-talent-principles', showPrinciples)
    return () => window.removeEventListener('enter:show-talent-principles', showPrinciples)
  }, [])

  useEffect(() => {
    const mobile = window.matchMedia?.('(max-width: 760px)')
    const sync = () => { if (evidenceRef.current) evidenceRef.current.open = !mobile?.matches }
    sync()
    mobile?.addEventListener?.('change', sync)
    return () => mobile?.removeEventListener?.('change', sync)
  }, [])

  useEffect(() => {
    const section = sectionRef.current
    if (section) return observeLandingReveal(section, 0.12)
  }, [])

  useLayoutEffect(() => {
    const section = sectionRef.current
    if (!section) return
    const update = () => {
      const cards = section.querySelectorAll<HTMLElement>('.talent-evidence-card')
      const segments = section.querySelectorAll<HTMLElement>('.talent-timeline__reference-segments .is-evidence')
      cards.forEach((card, index) => {
        const segment = segments[index]
        if (!segment) return
        card.style.removeProperty('translate')
        const box = card.getBoundingClientRect()
        const target = segment.getBoundingClientRect()
        card.style.translate = 'none'
        card.style.setProperty('--connector-x', '50%')
        card.style.setProperty('--connector-height', `${Math.max(0, target.top + target.height / 2 - box.bottom)}px`)
      })
    }
    update()
    const observer = typeof ResizeObserver === 'function' ? new ResizeObserver(update) : null
    observer?.observe(section)
    window.addEventListener('resize', update)
    return () => { observer?.disconnect(); window.removeEventListener('resize', update) }
  }, [])

  return <section ref={sectionRef} id="talent-principles" className="talent-principles" data-principles-expanded={principlesExpanded} aria-labelledby="talent-principles-title">
    <div className="talent-principles__inner">
      <div className="talent-principles__top">
        <header className="talent-principles__header">
          <p className="talent-principles__eyebrow talent-principles__desktop-label">HOW ENTER THINKS ABOUT TALENT</p>
          <button className="talent-principles__mobile-toggle talent-principles__eyebrow" type="button" aria-expanded={principlesExpanded} aria-controls="talent-principles-list talent-principles-title" onClick={() => setPrinciplesExpanded(value => !value)}>HOW ENTER THINKS ABOUT TALENT <span aria-hidden="true">{principlesExpanded ? '−' : '+'}</span></button>
          <h2 id="talent-principles-title">Getting it <br />wrong isn’t <br />an option.</h2>
        </header>

        <ul id="talent-principles-list" className="talent-principles__list">
          {principles.map((principle, index) => <li className="talent-principle" key={index}>
            <div className="talent-principle__comparison">
              <span className="talent-principle__conventional">{principle.conventional}</span>
              <span className="talent-principle__enter">{principle.enter}</span>
            </div>
            <p>{principle.evidence}</p>
          </li>)}
        </ul>
      </div>

      <div className="talent-evidence">
        <h3>WHAT EVIDENCE LOOKS LIKE</h3>

        <details ref={evidenceRef} className="talent-evidence-disclosure" open>
        <summary>Explore evidence examples</summary>
        <div className="talent-evidence__cards">
          {evidenceCards.map(card => <article className="talent-evidence-card" key={card.label}>
            <div className="talent-evidence-card__label"><i aria-hidden="true" />{card.label}</div>
            <p>{card.description}</p>
            <ul aria-label={`${card.label} evidence categories`}>
              {card.tags.map(tag => <li key={tag}>{tag}</li>)}
            </ul>
            <span className="talent-evidence-card__stage">CONNECTED STAGE: {card.stage}</span>
          </article>)}
        </div>
        </details>
        <div className="talent-timeline" aria-label="Engineering evidence timeline">
          <div className="talent-timeline__reference-segments" aria-hidden="true">
            {Array.from({ length: 12 }, (_, index) => <span key={index} className={[1, 5, 9].includes(index) ? 'is-evidence' : ''} />)}
          </div>
          <ol className="talent-timeline__reference-labels">
            {['BUILD', 'SHIP', 'SCALE', 'BREAK', 'OPTIMIZE', 'IMPACT'].map(stage => <li key={stage}>{stage}</li>)}
          </ol>
        </div>
      </div>

      <footer className="talent-principles__closing">
        <p>We look beyond what someone has done <em>to understand how well they've done it.</em></p>
        <div>THAT DIFFERENCE IS WHERE <strong>GREAT HIRING BEGINS.</strong></div>
      </footer>
    </div>
  </section>
}
