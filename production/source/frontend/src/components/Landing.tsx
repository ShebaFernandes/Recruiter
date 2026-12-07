import ChristmasAnnouncement from './ChristmasAnnouncement'
import { useEffect, useRef } from 'react'
import { ChevronDown } from 'lucide-react'
import DeferredArtwork from './DeferredArtwork'
import EnterLogo from './EnterLogo'
import useLandingMotion from './useLandingMotion'
import LandingBackground from './LandingBackground'
import CompanyLogoMarquee from './company-preview/CompanyLogoPreview'
import WhatAreYouBuilding from './WhatAreYouBuilding'
import BrandStatement from './BrandStatement'
import GrowthStages from './GrowthStages'
import TalentPrinciples from './TalentPrinciples'
import AmbitionHires from './AmbitionHires'
import WhenTeamsChange from './WhenTeamsChange'
import TestimonialsCarousel from './TestimonialsCarousel'
import ForTalent from './ForTalent'
import ClosingFooter from './ClosingFooter'
import { navigateToHiringSection } from './hiringSectionNavigation'
import './landing.css'
import './simple-landing.css'
import './landing-flow.css'
import './mobile-layout.css'
import './desktop-company-visibility.css'
import './candidate-navigation.css'


function CandidateOpportunitiesMenu({ mobile = false }: { mobile?: boolean }) {
  const menu = useRef<HTMLDetailsElement>(null)
  useEffect(() => {
    const outside = (event: PointerEvent) => {
      if (event.target instanceof Node && !menu.current?.contains(event.target) && menu.current) menu.current.open = false
    }
    document.addEventListener('pointerdown', outside)
    return () => document.removeEventListener('pointerdown', outside)
  }, [])
  const mouseHover = () => !mobile && Boolean(window.matchMedia?.('(hover: hover) and (pointer: fine)').matches)
  return <details ref={menu} onPointerEnter={event => { if (event.pointerType === 'mouse' && mouseHover()) event.currentTarget.open = true }} onPointerLeave={event => { if (event.pointerType === 'mouse' && mouseHover()) event.currentTarget.open = false }} className={`ce-candidates-menu${mobile ? ' ce-candidates-menu--mobile' : ''}`} onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) event.currentTarget.open = false }} onKeyDown={event => {
    if (event.key === 'Escape') { event.stopPropagation(); event.currentTarget.open = false; event.currentTarget.querySelector('summary')?.focus() }
  }}>
    <summary className="ce-audience-link" onClick={event => { if (event.detail > 0 && mouseHover()) { event.preventDefault(); if (menu.current) menu.current.open = true } }} data-testid={mobile ? undefined : 'for-candidates'}>For Candidates<ChevronDown size={13} aria-hidden="true" /></summary>
    <div className="ce-candidates-menu__items"><a href="/opportunities" onClick={() => { if (menu.current) menu.current.open = false }}>Opportunities</a></div>
  </details>
}

export default function Landing({ choose }: {
  choose: (role: 'recruiter' | 'candidate', mode?: 'signup' | 'login') => void
}) {
  useLandingMotion()
  useEffect(() => {
    if (window.location.pathname !== '/talent' && window.location.hash !== '#for-talent-title') return
    window.history.replaceState(window.history.state, '', '/talent')
    const frame = requestAnimationFrame(() => {
      document.getElementById('for-talent-title')?.closest('section')?.scrollIntoView({ behavior: 'instant', block: 'start' })
    })
    return () => cancelAnimationFrame(frame)
  }, [])
  // "For Candidates" entry points land on the in-page candidate pitch first,
  // where visitors can browse roles or sign in/up — not straight into the job list.
  const openCandidate = () => {
    const reducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
    window.history.pushState(window.history.state, '', '/talent')
    const section = document.getElementById('for-talent-title')?.closest('section')
    section?.scrollIntoView({
      behavior: reducedMotion ? 'instant' : 'smooth',
      block: section.getBoundingClientRect().height > window.innerHeight ? 'start' : 'center',
    })
  }

  return <main className="career-edition simple-landing"><ChristmasAnnouncement /><LandingBackground>
    <a className="ce-skip" href="#enter-home">Skip to content</a>
    <div className="ce-mountain-hero">
    <header className="ce-masthead">
      <div className="ce-brand-lockup">
      <a className="ce-logo" href="#enter-home" aria-label="enter home"><EnterLogo className="ce-header-logo" decorative /></a>
      <span className="ce-masthead-note">Humanity. Integrity and Possibility.</span>
      </div>
      <nav aria-label="Main navigation">
        <button className="ce-audience-link" data-testid="for-companies" onClick={() => navigateToHiringSection('hire')}>For Companies</button>
        <CandidateOpportunitiesMenu />
        {import.meta.env.VITE_CANDIDATE_ONLY !== 'true' && <a className="ce-audience-link" href="/recruiter">For Recruiters</a>}
      </nav>
      <details className="ce-mobile-nav" onKeyDown={event => { if (event.key === 'Escape') { event.currentTarget.open = false; event.currentTarget.querySelector('summary')?.focus() } }} onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) event.currentTarget.open = false }}>
        <summary aria-label="Main menu"><span className="ce-menu-lines" aria-hidden="true"><span /><span /></span></summary>
        <nav className="ce-mobile-nav__items" aria-label="Mobile navigation" onClick={event => { const target = event.target as HTMLElement; if (target.closest('button,a')) event.currentTarget.closest('details')!.open = false }}>
          <button onClick={() => navigateToHiringSection('hire')}>For Companies</button>
          <CandidateOpportunitiesMenu mobile />
          {import.meta.env.VITE_CANDIDATE_ONLY !== 'true' && <button onClick={() => choose('recruiter', 'login')}>For Recruiters</button>}
        </nav>
      </details>
    </header>

    <section className="ce-intro ce-page-width" id="enter-home" tabIndex={-1} aria-labelledby="ce-title">
      <div className="ce-intro-grid">
        <h1 id="ce-title" aria-label="The best teams are built by enter.">The best teams are<br />built by <span className="ce-headline-brand" aria-hidden="true"><EnterLogo className="ce-headline-logo" decorative />.</span></h1>
        <div className="ce-intro-aside">
          <p className="ce-supporting-headline">What You Build Tomorrow Depends on Who You Hire Today</p>
          <p>Every breakthrough product, high-performing team, and successful company is built by exceptional people. We help ambitious companies hire them.</p>
          <div className="ce-landing-ctas" aria-label="Explore enter">
            <button className="ce-landing-cta ce-landing-cta--companies" onClick={() => navigateToHiringSection('hire')}>For Companies</button>
            <button className="ce-landing-cta ce-landing-cta--candidates" onClick={openCandidate}>For Candidates</button>
          </div>
        </div>
      </div>
    </section>
    </div>

    <CompanyLogoMarquee />
  </LandingBackground>
    <div className="opening-landscape-wrap">
      <div className="hiring-scroll-light" aria-hidden="true" />
      <WhatAreYouBuilding />
    </div>
    <BrandStatement />
    <GrowthStages />
    <DeferredArtwork className="evidence-to-hires">
      <TalentPrinciples />
      <AmbitionHires />
    </DeferredArtwork>
    <WhenTeamsChange />
    <TestimonialsCarousel />
    <ForTalent onLogin={() => { sessionStorage.removeItem('enter-opportunity-intent'); window.scrollTo(0, 0); choose('candidate', 'login') }} onJoin={() => { sessionStorage.removeItem('enter-opportunity-intent'); window.scrollTo(0, 0); choose('candidate', 'signup') }} />
    <ClosingFooter onCandidate={openCandidate} onJoinNetwork={() => { sessionStorage.removeItem('enter-opportunity-intent'); window.scrollTo(0, 0); choose('candidate', 'signup') }} />
  </main>
}
