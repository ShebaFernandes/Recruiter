import useDeferredArtwork from './useDeferredArtwork'
import observeLandingReveal from './observeLandingReveal'
import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties } from 'react'
import GrowthEnquiry from './GrowthEnquiry'
import GrowthMotion from './GrowthMotion'
import founding2 from '../assets/growth/optimized/founding-2-1856.webp'
import founding3 from '../assets/growth/optimized/founding-3-1856.webp'
import leadership2 from '../assets/growth/optimized/leadership-2-1856.webp'
import leadership3 from '../assets/growth/optimized/leadership-3-1856.webp'
import './growth-stages.css'
import foundingPanel from '../assets/growth/optimized/founding-panel-1856.webp'
import leadershipPanel from '../assets/growth/optimized/leadership-panel-1856.webp'
import founding1 from '../assets/growth/optimized/founding-1-1856.webp'
import leadership1 from '../assets/growth/optimized/leadership-1-1856.webp'

import foundingPanel_480 from '../assets/growth/optimized/founding-panel-480.webp'
import foundingPanel_960 from '../assets/growth/optimized/founding-panel-960.webp'
import leadershipPanel_480 from '../assets/growth/optimized/leadership-panel-480.webp'
import leadershipPanel_960 from '../assets/growth/optimized/leadership-panel-960.webp'
import founding1_480 from '../assets/growth/optimized/founding-1-480.webp'
import founding1_960 from '../assets/growth/optimized/founding-1-960.webp'
import founding2_480 from '../assets/growth/optimized/founding-2-480.webp'
import founding2_960 from '../assets/growth/optimized/founding-2-960.webp'
import founding3_480 from '../assets/growth/optimized/founding-3-480.webp'
import founding3_960 from '../assets/growth/optimized/founding-3-960.webp'
import leadership1_480 from '../assets/growth/optimized/leadership-1-480.webp'
import leadership1_960 from '../assets/growth/optimized/leadership-1-960.webp'
import leadership2_480 from '../assets/growth/optimized/leadership-2-480.webp'
import leadership2_960 from '../assets/growth/optimized/leadership-2-960.webp'
import leadership3_480 from '../assets/growth/optimized/leadership-3-480.webp'
import leadership3_960 from '../assets/growth/optimized/leadership-3-960.webp'

const growthImageSources: Record<string, string> = {
  [foundingPanel]: `${foundingPanel_480} 480w, ${foundingPanel_960} 960w, ${foundingPanel} 1856w`,
  [leadershipPanel]: `${leadershipPanel_480} 480w, ${leadershipPanel_960} 960w, ${leadershipPanel} 1856w`,
  [founding1]: `${founding1_480} 480w, ${founding1_960} 960w, ${founding1} 1856w`,
  [founding2]: `${founding2_480} 480w, ${founding2_960} 960w, ${founding2} 1856w`,
  [founding3]: `${founding3_480} 480w, ${founding3_960} 960w, ${founding3} 1856w`,
  [leadership1]: `${leadership1_480} 480w, ${leadership1_960} 960w, ${leadership1} 1856w`,
  [leadership2]: `${leadership2_480} 480w, ${leadership2_960} 960w, ${leadership2} 1856w`,
  [leadership3]: `${leadership3_480} 480w, ${leadership3_960} 960w, ${leadership3} 1856w`,
}
const growthImageFallbacks: Record<string, string> = {
  [foundingPanel]: foundingPanel_960,
  [leadershipPanel]: leadershipPanel_960,
  [founding1]: founding1_960,
  [founding2]: founding2_960,
  [founding3]: founding3_960,
  [leadership1]: leadership1_960,
  [leadership2]: leadership2_960,
  [leadership3]: leadership3_960,
}
const preloadedGrowthImages = new Map<string, HTMLImageElement>()
function preloadGrowthArtwork(stage: typeof stages[number]) {
  const size = window.innerWidth <= 760 ? Math.min(320, window.innerWidth - 48) : 438
  for (const src of [stage.image, ...stage.images.slice(1)]) {
    const key = `${src}:${size}`
    if (preloadedGrowthImages.has(key)) continue
    const image = new Image()
    image.decoding = 'async'
    image.fetchPriority = 'low'
    image.sizes = `${size}px`
    image.srcset = growthImageSources[src]
    image.src = growthImageFallbacks[src]
    preloadedGrowthImages.set(key, image)
    void image.decode?.().catch(() => {})
  }
}

const stages = [
  {
    marker: '0 → 1',
    category: 'FOUNDING TEAMS',
    heading: 'Your first few people shape everything that follows.',
    description: 'We find the early builders who can turn an idea into a product and build the technical foundations for what comes next.',
    specializations: 'FOUNDING ENGINEERS · FOUNDING AI/ML · EARLY TECHNICAL LEADERS',
    cta: 'Build Your Founding Team',
    image: foundingPanel,
    imageAlt: 'Founding team planning together at a wall of sticky notes',
    tone: 'founding',
    images: [founding1, founding2, founding3],
    cardAlt: 'Founders mapping their product at a whiteboard',

  },
  {
    marker: 'SCALE →',
    category: 'LEADERSHIP',
    heading: 'The right leader changes what an entire team can become.',
    description: 'We find leaders who can raise the bar, build exceptional teams and lead the company through its next stage of scale.',
    specializations: 'ENGINEERING LEADERS · PRODUCT LEADERS · FUNCTIONAL LEADERS',
    cta: 'Find Leadership',
    image: leadershipPanel,
    imageAlt: 'Leadership team walking and talking through their office',
    tone: 'leadership',
    images: [leadership1, leadership2, leadership3],
    cardAlt: 'A leader addressing an engineering team',

  },
] as const

type Stage = typeof stages[number]

function GrowthCard({ stage, ready, suspended, autoPage, open, panel = false }: {
  stage: Stage; ready: boolean; suspended: boolean; autoPage: number; panel?: boolean
  open: (tone: Stage['tone'], card: HTMLElement) => void
}) {
  const cardRef = useRef<HTMLElement>(null)
  const [manualPage, setPage] = useState(0)
  const page = panel ? autoPage + manualPage : 0
  const [shownPage, setShownPage] = useState(0)
  const [phase, setPhase] = useState<'rest' | 'contract' | 'travel' | 'expand' | 'reveal'>('rest')
  const shownPageRef = useRef(0)
  const moving = useRef(false)
  const [lane, setLane] = useState(508)
  const [motionReduced, setReduced] = useState(true)
  const reduced = !panel || motionReduced
  const [request, setRequest] = useState({ page: 0, reduced: true })
  const touch = useRef<{ x: number; y: number } | null>(null)
  const selected = ((page % 3) + 3) % 3
  const direction = stage.tone === 'founding' ? 1 : -1
  const width = lane
  const height = width * (panel ? 2304 / 1856 : 239 / 214)
  const images = panel ? [stage.image, ...stage.images.slice(1)] : stage.images
  const stopped = reduced || suspended || !ready
  const readable = !panel || reduced || phase === 'rest' || phase === 'reveal'
  const contracted = panel && (phase === 'contract' || phase === 'travel')
  const railWidth = width * (contracted ? .58 : 1)

  // Reset the timeline before React commits a new requested slide, rather than
  // painting a stale phase and then triggering another render from an effect.
  if (request.page !== page || request.reduced !== reduced) {
    setRequest({ page, reduced })
    if (reduced) {
      setShownPage(page)
      setPhase('rest')
    } else if (page === shownPage) {
      setPhase(phase === 'rest' ? 'rest' : 'expand')
    } else {
      setPhase('contract')
    }
  }

  useLayoutEffect(() => {
    const measure = () => {
      setLane(cardRef.current?.clientWidth || 508)
    }
    measure()
    if (typeof ResizeObserver === 'function') {
      const observer = new ResizeObserver(measure)
      if (cardRef.current) observer.observe(cardRef.current)
      return () => observer.disconnect()
    }
    window.addEventListener('resize', measure)
    return () => window.removeEventListener('resize', measure)
  }, [])
  useEffect(() => {
    const media = window.matchMedia?.('(prefers-reduced-motion: reduce)')
    if (!media) return
    const update = () => setReduced(media.matches)
    update(); media.addEventListener('change', update)
    return () => media.removeEventListener('change', update)
  }, [])
  useEffect(() => {
    if (reduced) {
      shownPageRef.current = page
      moving.current = false
      return
    }
    if (page === shownPageRef.current && !moving.current) return
    const timers: number[] = []
    const later = (delay: number, action: () => void) => timers.push(window.setTimeout(action, delay))
    if (page === shownPageRef.current) {
      // Reversing a selection expands the existing card without restarting its position.
      later(200, () => setPhase('reveal'))
      later(350, () => { moving.current = false; setPhase('rest') })
    } else {
      moving.current = true
      later(panel ? 350 : 140, () => {
        shownPageRef.current = page
        setShownPage(page)
        setPhase('travel')
      })
      later(panel ? 1280 : 400, () => setPhase('expand'))
      later(panel ? 1500 : 560, () => setPhase('reveal'))
      later(panel ? 1850 : 750, () => { moving.current = false; setPhase('rest') })
    }
    return () => timers.forEach(timer => window.clearTimeout(timer))
  }, [page, reduced, panel])
  const select = (index: number) => setPage(value => value + ((index - selected + 4) % 3 - 1))

  return <article ref={cardRef} className={`growth-motion-lane growth-stage-card--${stage.tone}${panel ? ' growth-enquiry-photo' : ' growth-motion-lane--simple'}`}
    style={{ '--motion-height': `${height}px`, '--motion-width': `${width}px` } as CSSProperties}
    role="region" aria-roledescription={panel ? 'carousel' : undefined} aria-label={`${stage.tone}${panel ? ' enquiry photos' : ' stories'}`} data-motion-phase={phase} tabIndex={panel ? 0 : undefined}
    onKeyDown={event => {
      if (!panel) return
      if (['ArrowRight', 'ArrowLeft', 'Home', 'End'].includes(event.key)) {
        event.preventDefault()
        if ((event.target as HTMLElement).closest('.growth-motion-slide')) event.currentTarget.focus({ preventScroll: true })
        if (event.key === 'Home') select(0)
        else if (event.key === 'End') select(2)
        else setPage(value => value + (event.key === 'ArrowRight' ? 1 : -1))
      }
    }}
    onTouchStart={event => { if (!panel) return; const p = event.touches[0]; touch.current = p ? { x: p.clientX, y: p.clientY } : null }}
    onTouchEnd={event => {
      if (!panel) return
      const p = event.changedTouches[0]
      if (p && touch.current && Math.abs(p.clientX - touch.current.x) > 50 && Math.abs(p.clientX - touch.current.x) > Math.abs(p.clientY - touch.current.y)) setPage(value => value + (p.clientX < touch.current!.x ? 1 : -1) * direction)
      touch.current = null
    }} onTouchCancel={() => { touch.current = null }}>
    <div className="growth-motion-track" aria-live={stopped ? 'polite' : 'off'}>
      {(panel ? [-2, -1, 0, 1, 2] : [0]).map(offset => {
        const index = shownPage + offset
        const imageIndex = ((index % 3) + 3) % 3
        const distance = Math.abs(offset)
        const w = distance === 0 ? railWidth : width * (panel ? .138 : 1)
        const h = height * (!panel || (distance === 0 && !contracted) ? 1 : .71)
        const x = !panel ? direction * offset * (width + 16) - w / 2 : offset === 0 ? -w / 2 : direction * Math.sign(offset) * (railWidth / 2 + Math.min(10, width * .025) + width * .069 + (distance - 1) * width * .2) - w / 2
        return <GrowthMotion key={index} className={`growth-stage-card growth-static-card growth-motion-slide growth-stage-card--${stage.tone}`}
          target={{ x, y: -h / 2, width: w, height: h, opacity: distance === 0 ? 1 : distance === 1 ? (panel ? .6 : 1) : 0 }} canvas={{ width, height }} reduced={reduced} speed={panel ? .8 : 1} cornerRadius={panel && width <= 360 ? 18 : 24}
          role="group" aria-roledescription="slide" aria-label={`${imageIndex + 1} of 3`} aria-hidden={offset !== 0} inert={offset !== 0}>
          <img className="growth-static-card__image" src={ready ? growthImageFallbacks[panel ? images[imageIndex] : stage.images[1]] : undefined} alt={offset === 0 ? (!panel ? (stage.tone === 'founding' ? 'Product planning with a notebook and laptop' : 'A leader mentoring a colleague') : imageIndex === 0 ? stage.imageAlt : stage.cardAlt) : ''} width={600} height={720} srcSet={ready ? growthImageSources[panel ? images[imageIndex] : stage.images[1]] : undefined} sizes={panel ? '(max-width: 760px) min(320px, calc(100vw - 48px)), 438px' : `${width}px`} fetchPriority={panel && offset === 0 ? 'high' : 'low'} decoding="async" draggable={false} style={{ width, height, left: '50%', top: '50%', transform: 'translate(-50%, -50%)' }} />
          <div className="growth-static-card__fade" />
          <div className="growth-stage-card__body" data-readable={offset === 0 && readable} inert={offset !== 0 || !readable} aria-hidden={offset !== 0 || !readable} style={{ width, opacity: offset === 0 && readable ? 1 : 0 }}>
            <p className="growth-stage-card__marker">{stage.marker}</p>
            <p className="growth-stage-card__category">{stage.category}</p>
            <h3>{stage.heading}</h3>
            <p className="growth-stage-card__description">{stage.description}</p>
            {!panel && <p className="growth-stage-card__specializations">{stage.specializations}</p>}
            {!panel && <button type="button" className="growth-stage-card__cta" onClick={() => { if (cardRef.current) open(stage.tone, cardRef.current) }}>{stage.cta}</button>}
          </div>
          {panel && <div className="growth-enquiry-photo__captions" style={{ opacity: offset === 0 && readable ? 1 : 0 }}>{(stage.tone === 'founding' ? ['Culture-setting first hires', 'Day-one ownership'] : ['Raises the bar', 'Scales teams & culture']).map(caption => <span key={caption}>{caption}</span>)}</div>}
        </GrowthMotion>
      })}
    </div>
    {panel && <nav className="growth-motion-controls" aria-label={`${stage.tone}${panel ? ' enquiry' : ''} carousel controls`}>
      <div className="growth-motion-dots">{stage.images.map((image, index) => <button type="button" key={image} aria-label={`${stage.tone} card ${index + 1}`} aria-pressed={selected === index} onClick={() => select(index)}><i key={`${page}-${stopped}`} className={selected === index && !stopped ? 'is-running' : ''} /></button>)}</div>
    </nav>}
  </article>
}

export default function GrowthStages() {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const sectionRef = useRef<HTMLElement>(null)
  const artworkReady = useDeferredArtwork(sectionRef)
  useEffect(() => {
    if (artworkReady) stages.forEach(preloadGrowthArtwork)
  }, [artworkReady])
  const movingCard = useRef<{ tone: 'founding' | 'leadership'; rect: DOMRect } | null>(null)
  const [active, setActive] = useState<'founding' | 'leadership' | null>(null)
  const [photoPage, setPhotoPage] = useState(0)
  useEffect(() => {
    if (!active || window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return
    const timer = window.setInterval(() => { if (!document.hidden) setPhotoPage(value => value + 1) }, 4500)
    return () => window.clearInterval(timer)
  }, [active])
  useEffect(() => {
    const section = sectionRef.current
    if (section) return observeLandingReveal(section, 0.2)
  }, [])

  useLayoutEffect(() => {
    if (!active) return
    const opener = document.activeElement as HTMLElement | null
    dialogRef.current?.showModal()
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const form = dialogRef.current?.querySelector<HTMLElement>('.growth-enquiry')
    const photo = dialogRef.current?.querySelector<HTMLElement>('.growth-enquiry-photo')
    const image = photo?.querySelector<HTMLImageElement>('img')
    const fitPhoto = () => {
      if (!form || !photo) return
      const ratio = image?.naturalWidth && image.naturalHeight ? image.naturalWidth / image.naturalHeight : 1856 / 2304
      const actions = form.querySelector<HTMLElement>('.growth-enquiry__actions')
      const contentHeight = actions
        ? actions.offsetTop + actions.offsetHeight + parseFloat(getComputedStyle(form).paddingBottom)
        : form.offsetHeight
      photo.style.setProperty('--fitted-photo-width', `${contentHeight * ratio}px`)
    }
    fitPhoto()
    const observer = typeof ResizeObserver === 'function' ? new ResizeObserver(fitPhoto) : null
    if (form) observer?.observe(form)
    image?.addEventListener('load', fitPhoto)
    return () => {
      observer?.disconnect()
      image?.removeEventListener('load', fitPhoto)
      document.body.style.overflow = previousOverflow
      opener?.focus({ preventScroll: true })
    }
  }, [active])

  const openEnquiry = (tone: 'founding' | 'leadership', card: HTMLElement) => {
    preloadGrowthArtwork(stages.find(stage => stage.tone === tone)!)
    movingCard.current = { tone, rect: card.getBoundingClientRect() }
    setActive(tone)
  }

  const closeEnquiry = () => {
    if (active) {
      const card = sectionRef.current?.querySelector<HTMLElement>(`.growth-stage-card--${active}`)
      if (card) movingCard.current = { tone: active, rect: card.getBoundingClientRect() }
    }
    setActive(null)
  }

  return <section ref={sectionRef} className="growth-stages" data-artwork-ready={artworkReady} aria-labelledby="growth-stages-title">
    <div className="growth-stages__inner">
      <header className="growth-stages__header">
        <p className="growth-stages__eyebrow">TAILORED FOR EVERY STAGE OF GROWTH</p>
        <h2 id="growth-stages-title">From the people who start it to the people who scale it.</h2>
        <p className="growth-stages__intro">
          Whether you're building your founding team, scaling fast, or strengthening your leadership,{' '}
          enter helps you find the people you need at every stage of growth.
        </p>
      </header>

      <div className="growth-stages__progress" aria-hidden="true">
        <span>0 → 1</span>
        <i />
        <span>SCALE →</span>
      </div>

      <div className="growth-stages__grid">

        {stages.map(stage => <GrowthCard key={stage.tone} stage={stage} ready={artworkReady} suspended={false} autoPage={0} open={openEnquiry} />)}
      </div>

      {active && <dialog ref={dialogRef} className={`growth-enquiry-modal growth-enquiry-modal--${active}`} aria-label={active === 'founding' ? 'Build your founding team' : 'Find leadership'} onCancel={event => { event.preventDefault(); closeEnquiry() }} onClick={event => { if (event.target === event.currentTarget) closeEnquiry() }}>
        <div className="growth-enquiry-modal__layout">
          <GrowthEnquiry key={active} kind={active} onClose={closeEnquiry} />
          {stages.filter(stage => stage.tone === active).map(stage => <GrowthCard key={stage.tone} stage={stage} ready panel suspended={false} autoPage={photoPage} open={openEnquiry} />)}
        </div>
      </dialog>}
    </div>
  </section>
}
