import { opportunityTracks, specialtiesForTrack, matchesOpportunityTrack, matchesOpportunitySpecialty } from './opportunityTracks'
import { isPublicActiveRole, matchesCareerDirection } from './opportunityEligibility'
import { opportunityIdFromPath, opportunityPath, isOpportunitiesPath } from '../opportunityRoutes'
import { previewCompanies } from './company-preview/companies'
import '../platform-styles.css'
import { api } from '../api'
import type { Candidate } from '../types'

import OpportunityApplication from './OpportunityApplication'
import { PUBLIC_HOME, navigateSmoothly } from './smoothPageNavigation'
import SiteFooter from './SiteFooter'
import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { Search, LogOut, X, ChevronDown, MapPin, BriefcaseBusiness, Rocket, TrendingUp, Users, BrainCircuit, Bell } from 'lucide-react'
import EnterLogo from './EnterLogo'
import './opportunities.css'
import { matchesOpportunityExperience, opportunityLocations } from './opportunityFilters'

import { readPublishedJobs, isManagedOpportunityId, type PublicOpportunity } from '../publishedOpportunities'
import { roles as catalogRoles } from './opportunityRoles'
import publicationManifest from '../../catalog/opportunity-publication.json'
import { approvedPublicOpportunityIds } from '../publicationContract'

function Sparkles({size = 24, ...props}: {size?:number; 'aria-hidden'?:boolean | 'true' | 'false'}) {
 return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" {...props}>
  <path d="M10 5c1.2 5.3 2.7 6.8 8 8-5.3 1.2-6.8 2.7-8 8-1.2-5.3-2.7-6.8-8-8 5.3-1.2 6.8-2.7 8-8Z"/>
  <circle cx="19" cy="4" r="2"/>
 </svg>
}

function WorkModeSelect({ value, options, onChange }: {
 value: string; options: string[]; onChange: (value: string) => void
}) {
 const menu = useRef<HTMLDetailsElement>(null)
 return <details ref={menu} className="opp-work-mode" onBlur={event => {
  if (!event.currentTarget.contains(event.relatedTarget)) event.currentTarget.open = false
 }} onKeyDown={event => {
  if (event.key === 'Escape') {
   event.preventDefault()
   event.currentTarget.open = false
   event.currentTarget.querySelector('summary')?.focus()
  }
 }}>
  <summary aria-label={`Work mode: ${value || 'All'}`}>{value || 'Select work mode'}<ChevronDown size={14} strokeWidth={1.7} aria-hidden="true" /></summary>
  <div className="opp-work-mode__menu" role="group" aria-label="Work mode options">
   {['', ...options].map(option => <button type="button" key={option} aria-pressed={value === option} onClick={() => {
    onChange(option)
    if (menu.current) { menu.current.open = false; menu.current.querySelector('summary')?.focus() }
   }}>{option || 'All work modes'}</button>)}
  </div>
 </details>
}

function companyLogoSize(ratio: number) {
 // Balance visible area instead of giving square symbols the width of wordmarks.
 const width = Math.min(72, Math.sqrt(800 * ratio))
 const height = Math.min(28, width / ratio)
 return { width: height * ratio, height }
}

const approvedIds = new Set(approvedPublicOpportunityIds(publicationManifest, catalogRoles.map(role => role.id), true))
// Keep a mixed order stable across pagination and filter changes.
const approvedRoles = catalogRoles.filter(role => approvedIds.has(role.id) && isPublicActiveRole(role))
function mixedOpportunityOrder<T>(items: T[]): T[] {
 const mixed = [...items]
 let seed = 20261203
 for (let index = mixed.length - 1; index > 0; index--) {
  seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0
  const target = seed % (index + 1)
  ;[mixed[index], mixed[target]] = [mixed[target], mixed[index]]
 }
 return mixed
}
const originalRoles = mixedOpportunityOrder(approvedRoles)
const opportunityCompanies = ["Nurix", "CRED", "MobiKwik", "Nanonets", "CoinDCX", "Navi", "MPL", "Shiprocket", "Dream11", "Truefoundry", "Kindred Group", "Curefit", "Practo", "Arintra", "Orange Health", "Zepto", "District", "Spiny", "CoinSwitch", "Pagarbook", "HackerEarth", "JustAnswer", "Shield", "Mindtickle", "CommerceIQ", "Satsure", "SpiceJet", "Signeasy", "Locus", "SpotOn", "Parspec", "Sentisum", "WazirX"]
const directions = [
 { id:'zero', title:'Build from zero', subtitle:'Founding & 0→1', icon:Rocket },
 { id:'scale', title:'Scale a product', subtitle:'Growth & scale', icon:TrendingUp },
 { id:'lead', title:'Lead a team', subtitle:'Leadership', icon:Users },
 { id:'ai', title:'Frontier AI', subtitle:'AI & research', icon:BrainCircuit },
]

function industry(role: PublicOpportunity) {
 if (role.industry) return role.industry
 // Use explicit role titles; do not infer an employer sector from skills or candidate requirements.
 if (/healthtech/i.test(role.title)) return 'Healthcare & Healthtech'
 if (/AI.*strateg|strateg.*AI/i.test(role.title)) return 'AI Strategy'
 if (/gaming/i.test(role.title)) return 'Gaming'
 if (/e-?commerce/i.test(role.title)) return 'Ecommerce'
 if (/lending/i.test(role.title)) return 'Financial Services'
 if (/SaaS/i.test(role.title)) return 'Software / SaaS'
 return 'Not specified'
}
function filterLocations(value: string) {
 return [...new Set(opportunityLocations(value).filter(place => place !== 'Remote').map(place => /^(Delhi|Gurugram|Gurgaon|Noida)$/i.test(place) ? 'Delhi/NCR' : place))]
}
type Opportunity = PublicOpportunity
function OpportunityFacts({ role }: { role: Opportunity }) {
 return <div className="opp-inline-facts" aria-label="Role details">
  <span><MapPin size={14} aria-hidden="true" />{role.location || 'Location not specified'}</span>
  <span><BriefcaseBusiness size={14} aria-hidden="true" />{role.experience || 'Experience not specified'}</span>
  <span>{role.salary || 'Compensation not specified'}</span>
 </div>
}
export default function Opportunities({loggedIn, onLogin, embedded = false, onDetailClose, applicationDetails = false}: {loggedIn:boolean;onLogin:()=>void;embedded?:boolean;onDetailClose?:()=>void;applicationDetails?:boolean}) {
 const [roles, setRoles] = useState<PublicOpportunity[]>(originalRoles)
 const [jobsError, setJobsError] = useState('')
 const [jobsLoaded, setJobsLoaded] = useState(false)
 const [previewReference] = useState(() => new URLSearchParams(window.location.search).get('preview-job'))
 const previewMode = Boolean(previewReference)
 const jobsAdminUrl = import.meta.env.DEV && ['127.0.0.1', 'localhost'].includes(window.location.hostname)
  ? 'http://127.0.0.1:8010/admin/jobs/' : '/admin/jobs/'
 useEffect(() => {
  let active = true
  async function loadJobs() {
   try {
    if (previewReference) {
     if (!isManagedOpportunityId(previewReference)) throw new Error('Invalid preview')
     const response = await api.previewOpportunity(previewReference)
     if (!response.preview) throw new Error('Preview unavailable')
     const preview = readPublishedJobs({jobs: [response.job]})
     if (preview[0].id !== previewReference) throw new Error('Invalid preview')
     if (active) setRoles([...originalRoles, ...preview])
    } else {
     const additions = readPublishedJobs(await api.publishedOpportunities())
     if (active) setRoles(mixedOpportunityOrder([...approvedRoles, ...additions]))
    }
   } catch {
    if (active) setJobsError(previewReference ? 'This private preview is unavailable. Sign in to admin and open it again.' : 'Newly published jobs could not be loaded. Please refresh to try again. Existing listings are still available.')
   } finally { if (active) setJobsLoaded(true) }
  }
  void loadJobs()
  return () => { active = false }
 }, [previewReference])

 useEffect(() => {
  const id = opportunityIdFromPath(window.location.pathname)
  if (!id || window.location.pathname === opportunityPath(id)) return
  const url = new URL(window.location.href)
  url.pathname = opportunityPath(id)
  window.history.replaceState(window.history.state, '', url.pathname + url.search + url.hash)
 }, [])
 const [view,setView]=useState(sessionStorage.getItem('enter-feature-intent')==='fit'?'for-you':'all')
 const [resumeReady,setResumeReady]=useState(false)
 const [networkFlow,setNetworkFlow]=useState(loggedIn&&sessionStorage.getItem('enter-feature-intent')==='network')
 const [direction,setDirection]=useState('')
 const [serverMatches,setServerMatches]=useState<Record<string,{score:number;reasons:string[];cautions:string[];relevant:boolean}>>({})
 const [discoveryError,setDiscoveryError]=useState('')
 const [watchBusy,setWatchBusy]=useState(false)
 const [openingSignIn,setOpeningSignIn]=useState(false)
 const signInPending=useRef(false)
 const signInTimer=useRef<number|undefined>(undefined)
 useEffect(()=>()=>window.clearTimeout(signInTimer.current),[])
 const [watchLoaded,setWatchLoaded]=useState(!loggedIn)
 const [profile,setProfile]=useState<Candidate|null>(null)
 const [resumeGuide,setResumeGuide]=useState<'resume'|'notify'|null>(null)
 const resumeGuideRef=useRef<HTMLDivElement>(null)
 useEffect(() => {
  if (!resumeGuide) return
  const opener=document.activeElement as HTMLElement|null
  const previous=document.body.style.overflow
  document.body.style.overflow='hidden'
  resumeGuideRef.current?.querySelector<HTMLElement>('button')?.focus()
  const keyboard=(event:KeyboardEvent) => {
   if(event.key === 'Escape') {event.preventDefault();setResumeGuide(null)}
   if(event.key !== 'Tab') return
   const controls=Array.from(resumeGuideRef.current?.querySelectorAll<HTMLElement>('button:not(:disabled), a[href], textarea, summary, input, select') || [])
   const first=controls[0],last=controls[controls.length-1]
   if(event.shiftKey && document.activeElement === first) {event.preventDefault();last?.focus()}
   else if(!event.shiftKey && document.activeElement === last) {event.preventDefault();first?.focus()}
  }
  document.addEventListener('keydown',keyboard)
  return () => {document.body.style.overflow=previous;document.removeEventListener('keydown',keyboard);opener?.focus()}
 },[resumeGuide])
 const [watching,setWatching]=useState(false)
 useEffect(() => {
  if (!loggedIn) return
  let active=true
  api.candidateProfile().then(value => {if(active) setProfile(value)}).catch(() => {})
  api.candidateResumeFeedback().then(value=>{if(active){setResumeReady(value.ready);const intent=sessionStorage.getItem('enter-feature-intent');if(value.ready&&intent){if(intent!=='network')sessionStorage.removeItem('enter-feature-intent');if(intent==='fit')setView('for-you');else if(intent==='network')setNetworkFlow(true);else if(intent==='resume'||intent==='notify')setResumeGuide(intent)}}}).catch(()=>{})

  return () => {active=false}
 },[loggedIn])
 useEffect(() => {
  if (!loggedIn) return
  let active=true
  api.opportunityRecommendations().then(result => {if(active) setServerMatches(Object.fromEntries(result.matches.map(row=>[row.opportunity_id,row])))}).catch(()=>{if(active) setDiscoveryError('Could not load personalised matches. Try refreshing the page.')})
  api.candidateRoleWatch().then(result=>{if(active) {setWatching(result.enabled)}}).catch(()=>{if(active) setDiscoveryError('Could not load job-alert preferences. Please refresh to try again.')}).finally(()=>{if(active) setWatchLoaded(true)})
  return ()=>{active=false}
 },[loggedIn])
 function roleMatch(item:Opportunity) {return serverMatches[item.id] || {score:0,relevant:false,reasons:[],cautions:[]}}
 async function toggleWatch() {
  if (!loggedIn||!resumeReady) {featureEntry('notify'); return}
  setWatchBusy(true);setDiscoveryError('')
  try {const result=await api.setCandidateRoleWatch(!watching);setWatching(result.enabled)}
  catch(cause) {setDiscoveryError(cause instanceof Error ? cause.message : 'Could not save alerts.')}
  finally {setWatchBusy(false)}
 }
 function featureEntry(intent:'fit'|'resume'|'notify'|'network') {
  if(loggedIn&&intent==='network'){sessionStorage.setItem('enter-feature-intent','network');setNetworkFlow(true);return}
  if(loggedIn&&resumeReady){if(intent==='fit')setView('for-you');else if(intent!=='network')setResumeGuide(intent);return}
  sessionStorage.setItem('enter-feature-intent',intent)
  if(!loggedIn&&(intent==='network'||intent==='notify'||intent==='fit')) {
   sessionStorage.setItem('enter-resume-upload-entry','1')
   sessionStorage.removeItem('enter-opportunity-intent')
   sessionStorage.removeItem('enter-opportunity-action')
   if(intent==='notify') {
    if(signInPending.current)return
    signInPending.current=true
    setOpeningSignIn(true)
    const reducedMotion=window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    signInTimer.current=window.setTimeout(()=>{
     // Keep the existing candidate sign-in route without a full-page reload.
     window.history.pushState({},'', '/candidate/login')
     window.dispatchEvent(new PopStateEvent('popstate'))
     window.scrollTo(0,0)
    },reducedMotion?0:260)
   } else if(intent==='fit') {
    window.history.pushState({},'', '/candidate/login')
    window.dispatchEvent(new PopStateEvent('popstate'))
    window.scrollTo(0,0)
   } else window.location.assign('/candidate/login')
   return
  }
  uploadResumeEntry()
 }
 function uploadResumeEntry() {
  sessionStorage.setItem('enter-resume-upload-entry','1')
  sessionStorage.removeItem('enter-opportunity-intent')
  sessionStorage.removeItem('enter-opportunity-action')
  onLogin()
 }
 const [applying,setApplying]=useState(() => loggedIn && new URLSearchParams(window.location.search).get('apply') === '1')
 const [applicationResults, setApplicationResults] = useState<Record<string, {message:string;success:boolean}>>({})
 useEffect(() => {
   if (!loggedIn) return
   let active = true
   api.opportunityApplications().then(items => {
     if (!active) return
     setApplicationResults(() => {
       const saved: Record<string, { message: string; success: boolean }> = {}
       for (const item of items) saved[item.opportunity_id] = { message: 'Already applied', success: true }
       return saved
     })
   }).catch(() => { /* Submission still checks duplicates on the server. */ })
   return () => { active = false }
 }, [loggedIn, applying])
 const [category,setCategory]=useState('')
 const [specialty,setSpecialty]=useState('')
 const [industries,setIndustries]=useState<string[]>([])
 const [search,setSearch]=useState('')
 const [locations,setLocations]=useState<string[]>([])
 const [experience,setExperience]=useState(26)
 const [filtersOpen,setFiltersOpen]=useState(false)
 const [mode,setMode]=useState('')
 const [pageState, setPageState] = useState({ key: '', page: 1 })
 function selectionFromUrl() {
   if (window.location.pathname.startsWith('/opportunities/')) return opportunityIdFromPath(window.location.pathname)
   return new URLSearchParams(window.location.search).get('role') || sessionStorage.getItem('enter-opportunity-intent')
 }
 const [selected,setSelectedState]=useState<string|null>(selectionFromUrl)
 function setSelected(id: string | null) {
   setSelectedState(id)
   const url = new URL(window.location.href)
   url.searchParams.delete('role'); url.searchParams.delete('apply'); url.searchParams.delete('fresh_resume')
   if (id) {
     url.pathname = opportunityPath(id)
     window.history.pushState({}, '', url.pathname + url.search)
   } else if (isOpportunitiesPath(url.pathname)) {
     url.pathname = '/opportunities'
     window.history.pushState({}, '', url.pathname + url.search)
   }
 }
 useEffect(() => {
   const syncSelection = () => {
     // History is authoritative; a closed job must not reopen from a stale login intent.
     const id = opportunityIdFromPath(window.location.pathname) || new URLSearchParams(window.location.search).get('role')
     setSelectedState(id)
     setApplying(loggedIn && new URLSearchParams(window.location.search).get('apply') === '1')
   }
   window.addEventListener('popstate', syncSelection)
   return () => window.removeEventListener('popstate', syncSelection)
 }, [loggedIn])
 const panelRef = useRef<HTMLDivElement>(null)
 const descriptionRef = useRef<HTMLElement>(null)
 const role=roles.find(item=>item.id===selected)
 const detailClosed = useEffectEvent(() => onDetailClose?.())
 useEffect(() => {
   if (!role || applying) return
   const previousOverflow = document.body.style.overflow
   const opener = document.activeElement as HTMLElement | null
   document.body.style.overflow = 'hidden'
   descriptionRef.current?.focus({ preventScroll: true })
   const keyboard = (event: KeyboardEvent) => {
     if (event.key === 'Escape') {
       event.preventDefault()
       setSelected(null); setApplying(false)
       sessionStorage.removeItem('enter-opportunity-intent'); sessionStorage.removeItem('enter-opportunity-action')
       detailClosed()
       return
     }
     if (event.key !== 'Tab') return
     const controls = Array.from(panelRef.current?.querySelectorAll<HTMLElement>('button:not([disabled]):not([hidden]), a[href], textarea, input, select') || []).filter(element => element.getClientRects().length > 0)
     const first = controls[0], last = controls[controls.length - 1]
     if (!first) { event.preventDefault(); return }
     if (document.activeElement === descriptionRef.current) {
       event.preventDefault(); (event.shiftKey ? last : first).focus(); return
     }
     if (event.shiftKey && (document.activeElement === first || document.activeElement === panelRef.current)) { event.preventDefault(); last.focus() }
     else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus() }
   }
   document.addEventListener('keydown', keyboard)
   return () => {
     document.removeEventListener('keydown', keyboard)
     document.body.style.overflow = previousOverflow
     if (opener?.isConnected) opener.focus({ preventScroll: true })
   }
 }, [role, applying])
 const filteredRoles=roles.filter(item=>(view !== 'for-you' || matchesCareerDirection(item,direction)) && (!category || matchesOpportunityTrack(item, category)) && (!specialty || (specialty === 'Frontend/Mobile' ? ['Frontend Engineer', 'Mobile Engineer'].some(value => matchesOpportunitySpecialty(item, category, value)) : matchesOpportunitySpecialty(item, category, specialty))) && (!industries.length || industries.includes(industry(item)) || (industries.includes('Wellness & Healthtech') && industry(item) === 'Healthcare & Healthtech')) && `${item.title} ${item.domain} ${item.location} ${item.skills.join(' ')}`.toLowerCase().includes(search.toLowerCase()) && (!locations.length || filterLocations(item.location).some(place => locations.includes(place))) && matchesOpportunityExperience(item.experience, experience) && (!mode || item.mode===mode))
 const showDirectionResults = view !== 'for-you' || Boolean(direction)
 const visible = !showDirectionResults ? [] : view === 'for-you' && resumeReady ? [...filteredRoles].filter(item => roleMatch(item).relevant).sort((a,b) => roleMatch(b).score - roleMatch(a).score) : filteredRoles
 const filterKey = JSON.stringify([industries, search, locations, experience, mode, category, specialty, view, direction])
 const pageCount = Math.max(1, Math.ceil(visible.length / 10))
 const currentPage = pageState.key === filterKey ? Math.min(pageState.page, pageCount) : 1
 const pageRoles = visible.slice((currentPage - 1) * 10, currentPage * 10)
 function changePage(page: number) {
   setPageState({ key: filterKey, page })
   document.getElementById('opportunity-list')?.scrollIntoView({ block: 'start', behavior: 'smooth' })
 }
 async function apply(){
   sessionStorage.removeItem('enter-talent-network-entry')
   if (!role || previewMode || applicationDetails || applicationResults[role.id]?.success) return
   const id = role.id
   if (!loggedIn) { sessionStorage.setItem('enter-opportunity-intent', id); sessionStorage.setItem('enter-opportunity-action', 'apply'); const url = new URL(window.location.href); url.searchParams.set('role', id); url.searchParams.set('apply', '1'); window.history.replaceState({}, '', url.pathname + url.search); onLogin(); return }
   setApplying(true)
 }


 if (networkFlow && loggedIn) return <OpportunityApplication talentNetwork embedded={embedded} role={{id:'talent-network',title:'ENTER Talent Network'}} onBack={()=>{setNetworkFlow(false);sessionStorage.removeItem('enter-feature-intent');sessionStorage.removeItem('enter-talent-network-entry');sessionStorage.removeItem('enter-application-return-role')}}/>
 if (role && applying && loggedIn && !previewMode) return <OpportunityApplication embedded={embedded} key={role.id} role={role} onBack={() => { setApplying(false); setSelected(null); sessionStorage.removeItem('enter-application-return-role'); sessionStorage.removeItem('enter-opportunity-intent'); sessionStorage.removeItem('enter-opportunity-action'); const url = new URL(window.location.href); url.searchParams.delete('role'); url.searchParams.delete('apply'); url.searchParams.delete('fresh_resume'); window.history.replaceState({}, '', url.pathname + url.search); window.scrollTo(0, 0) }} />
 function closeDetails() {
   setSelected(null); setApplying(false)
   sessionStorage.removeItem('enter-opportunity-intent'); sessionStorage.removeItem('enter-opportunity-action')
   onDetailClose?.()
 }
 function resetFilters() {
   setSearch(''); setLocations([]); setExperience(26)
   setMode(''); setIndustries([]); setCategory(''); setSpecialty(''); setDirection('')
 }
 function choices(label: string, values: string[], selectedValues: string[], change: (values: string[]) => void, count: (value: string) => number) {
   return <fieldset className="opp-filter-group"><legend>{label}</legend>
     <label><input type="checkbox" aria-label={`All ${label.toLowerCase()}`} checked={!selectedValues.length} onChange={() => change([])} />All ({roles.length})</label>
     <div className="opp-filter-options">{values.map(value => <label key={value}><input type="checkbox" aria-label={value} checked={selectedValues.includes(value)} onChange={() => change(selectedValues.includes(value) ? selectedValues.filter(item => item !== value) : [...selectedValues, value])} /><span>{value} <small>({count(value)})</small></span></label>)}</div>
     <div className="opp-filter-selection" aria-label={`${label} selection`}>{selectedValues.length ? selectedValues.map(value => <button type="button" key={value} aria-label={`Remove ${value}`} onClick={() => change(selectedValues.filter(item => item !== value))}>{value}<X size={13} aria-hidden="true" /></button>) : <span>Select {label.toLowerCase()}</span>}</div>
   </fieldset>
 }
 return <main className={`opportunities-page opp-directory-redesign${role ? ' has-opportunity-panel' : ''}`}>
 {previewMode && <aside className="opp-preview-notice" role="status">Private draft preview · This job is not being published here. Applications are disabled. <a href={jobsAdminUrl}>Back to jobs</a></aside>}
 {jobsError && <p role="alert" className="opp-preview-notice">{jobsError}</p>}
 {jobsLoaded && selected && !role && !jobsError && <p role="status" className="opp-preview-notice">This job is unavailable or closed. You can explore other opportunities below.</p>}
 <div className="opp-background" inert={Boolean(role) || Boolean(resumeGuide)}>
 <header className="opp-header"><a href={PUBLIC_HOME} onClick={navigateSmoothly} aria-label="Enter home"><EnterLogo /></a><nav><a className="opp-back-home" href={PUBLIC_HOME} onClick={navigateSmoothly}>Back to enter <LogOut size={16}/></a></nav></header>
 <div className="opp-browse"><section className="opp-hero"><p className="opp-eyebrow">OPPORTUNITIES</p><h1>Find something worth building next.</h1><p>Explore opportunities across Engineering, AI &amp; ML, Founding, Product, Design, Leadership and Business.</p><div className="opp-tools"><Search className="opp-search-icon" size={21} aria-hidden="true" /><input id="opp-role-search" type="search" autoComplete="off" aria-label="Search opportunities" placeholder="Search by role, skills or location" value={search} onChange={event => setSearch(event.target.value)} /><button type="button" className="opp-search-button" onClick={() => document.getElementById('opp-role-search')?.focus()}>Search</button></div>
 <div className="opp-quick-browse">
 <div className="opp-category-tabs" role="group" aria-label="Browse job categories">{opportunityTracks.map(value => <button key={value} type="button" aria-pressed={category === value} onClick={() => { setCategory(category === value ? '' : value); setSpecialty('') }}>{value}</button>)}</div>
 {category === 'Engineering' && <div className="opp-specialties" role="group" aria-label={`${category} specialties`}>{specialtiesForTrack(category).filter(value => value !== 'Mobile Engineer').map(value => value === 'Frontend Engineer' ? 'Frontend/Mobile' : value).map(value => <button type="button" key={value} aria-pressed={specialty === value} onClick={() => setSpecialty(specialty === value ? '' : value)}>{value === 'QA/SDET' ? 'SDET/QA' : value.replace(/ Engineer$/, '')}</button>)}</div>}
</div></section>

 <section id="opportunity-list" className={`opp-directory opp-catalog-layout${filtersOpen ? ' filters-open' : ''}`}>
 <button type="button" className="opp-filter-toggle" aria-expanded={filtersOpen} aria-controls="opportunity-filters" onClick={() => setFiltersOpen(value => !value)}>{filtersOpen ? 'Hide filters' : 'Filters'}<ChevronDown size={15} aria-hidden="true" /></button>
 <aside id="opportunity-filters" className="opp-filters" aria-label="Opportunity filters"><div className="opp-filter-heading"><h2>Filters</h2><button type="button" onClick={resetFilters}>Reset all</button></div>
 <fieldset className="opp-filter-group"><legend>Experience Level</legend><div className="opp-experience-slider"><input id="opportunity-experience" type="range" aria-label="Experience level" aria-valuetext={experience === 26 ? 'All experience levels' : experience === 25 ? '25 or more years' : `${experience} years`} min={0} max={26} step={1} value={experience} onChange={event => setExperience(Number(event.target.value))} /><output className="opp-experience-value" htmlFor="opportunity-experience" style={{ left: `${experience / 26 * 100}%` }}>{experience === 26 ? 'All' : experience === 25 ? '25+' : experience}</output></div><div className="opp-range-labels"><span>0 years</span><span>25+</span></div></fieldset>
 {choices('Location', [...new Set(roles.flatMap(item => filterLocations(item.location)))].sort(), locations, setLocations, value => roles.filter(item => filterLocations(item.location).includes(value)).length)}
 {choices('Industry', [...new Set([...roles.map(item => industry(item)), 'AI Strategy', 'Wellness & Healthtech', 'Gaming', 'Ecommerce'])].filter(value => value !== 'Not specified').sort(), industries, setIndustries, value => roles.filter(item => industry(item) === value || (value === 'Wellness & Healthtech' && industry(item) === 'Healthcare & Healthtech')).length)}
 <fieldset className="opp-filter-group"><legend>Work mode</legend><WorkModeSelect value={mode} options={[...new Set(roles.map(item => item.mode).filter(Boolean))]} onChange={setMode} /></fieldset>
 <button type="button" className="opp-filter-done" onClick={() => {
  setFiltersOpen(false)
  document.querySelector('.opp-filter-toggle')?.scrollIntoView({ block: 'start', behavior: 'smooth' })
 }}>Show opportunities</button>
 </aside>
 <div className="opp-catalog-main">
 <div className="opp-results-heading"><div className="opp-view-tabs" role="tablist" aria-label="Opportunity views">
 <button role="tab" aria-selected={view === 'all'} onClick={() => {setView('all');setDirection('')}}>All opportunities</button>
 <button role="tab" aria-selected={view === 'for-you'} onClick={() => {setView('for-you');setDirection('');setCategory('');setSpecialty('')}}><Sparkles size={16} aria-hidden="true" />For you</button>
 </div></div>


  <div className="opp-browse-intro">
 {view === 'for-you' && <section className="opp-for-you" aria-label="For you"><h2>What do you want to build next?</h2><div className="opp-directions">{directions.map(choice => <button key={choice.id} aria-pressed={direction === choice.id} onClick={() => {setDirection(direction === choice.id ? '' : choice.id);setCategory('');setSpecialty('')}}><choice.icon size={22} aria-hidden="true" /><strong>{choice.title}</strong><span>{choice.subtitle}</span></button>)}</div>{!resumeReady && <div className="opp-recommended-intro opp-match-prompt"><h2>Discover opportunities based on your experience.</h2><p>Upload your resume or sign in to unlock personalised recommendations.</p><button type="button" className="opp-network-button" onClick={()=>featureEntry('fit')}>Find my matches</button></div>}{direction && resumeReady && <div className="opp-recommended-intro"><h2>Recommended for you</h2><p>Based on your experience, skills and career preferences.</p></div>}</section>}</div>
{discoveryError && <p role="alert" className="opp-match-caution">{discoveryError}</p>}{showDirectionResults && <div className="opp-results">{pageRoles.length===0&&<div className="opp-empty"><h2>Nothing quite matches your experience right now.</h2><p>Join ENTER’s Talent Network to be considered for relevant future and unpublished opportunities, or enable opportunity alerts separately.</p><button className="opp-outline-action" onClick={()=>featureEntry('network')}>Join ENTER’s Talent Network</button></div>}<div className="opp-role-list">{pageRoles.map(item => <article className={`opp-row${item.id === selected ? ' is-selected' : ''}`} key={item.id}><div className="opp-card-heading"><div><h2><button onClick={() => { setSelected(item.id); setApplying(false) }}>{item.title}</button></h2>{applicationResults[item.id]?.success && <span className="opp-applied-badge">Already applied</span>}</div><div className="opp-actions"><button className="opp-link" onClick={() => { setSelected(item.id); setApplying(false) }}>View job</button></div></div><div className="opp-row-body"><OpportunityFacts role={item} />{view === 'for-you' && Boolean(profile && roleMatch(item).relevant) && <div className="opp-fit-reason"><strong><Sparkles size={13} aria-hidden="true" />Why this could be a fit</strong><span>{profile ? roleMatch(item).reasons.join(' · ') || 'This role matches your chosen direction; review the requirements.' : direction ? `Aligned with your choice: ${directions.find(choice => choice.id === direction)?.title}.` : 'Choose a direction or add your profile to see why a role may fit.'}</span>{profile && roleMatch(item).cautions.map(caution => <span className="opp-match-caution" key={caution}>{caution}</span>)}</div>}<div className="opp-list-skills">{item.skills.slice(0,5).map(skill => <span key={skill}>{skill}</span>)}{item.skills.length > 5 && <span>+{item.skills.length - 5}</span>}</div></div></article>)}</div></div>}
 {showDirectionResults && <nav className="opp-pagination" aria-label="Opportunity pages">{currentPage > 1 && <button onClick={() => changePage(currentPage - 1)}>« Previous</button>}{Array.from({ length: pageCount }, (_, index) => index + 1).map(page => <button key={page} aria-label={`Page ${page}`} aria-current={page === currentPage ? 'page' : undefined} onClick={() => changePage(page)}>{page}</button>)}{currentPage < pageCount && <button onClick={() => changePage(currentPage + 1)}>Next »</button>}</nav>}
 </div><aside className="opp-network-aside">
 <section className="opp-action-card opp-stay-discoverable"><small>STAY DISCOVERABLE</small><h2>Nothing here feels quite right?</h2><p>Some searches never make it to the public page, and new opportunities open all the time.</p><p>Tell us what you’ve done and what you’d like to do next. When something relevant comes up, we’ll know where to find you.</p><button className="opp-network-button" onClick={()=>featureEntry('network')}>Join ENTER’s Talent Network</button></section>
 <section className="opp-action-card"><h2 className="opp-icon-heading"><Bell size={17} aria-hidden="true"/>Never miss a relevant role.</h2><p>Get notified when your next opportunity opens up.</p><button className={`opp-email-switch${openingSignIn ? ' is-opening' : ''}`} role="switch" aria-busy={openingSignIn || watchBusy} aria-label="Email me new matching jobs" aria-checked={watching} disabled={openingSignIn || watchBusy || (loggedIn && resumeReady && !watchLoaded)} onClick={() => void toggleWatch()}><span>{openingSignIn ? 'Opening sign-in…' : watchBusy ? 'Saving…' : 'Notify me by email'}</span><span className="opp-switch-track" aria-hidden="true"><span /></span></button><small role={watching || openingSignIn?'status':undefined}>{openingSignIn?'Continue securely with Google. Alerts stay off until you confirm.':!loggedIn?'Sign in and upload your CV to enable alerts.':watching?'Email alerts enabled. Turn off anytime.':'Get matching jobs by email.'}</small></section>
 </aside></section><section className="opp-company-panel" aria-labelledby="opp-company-title"><h2 id="opp-company-title">Companies we have worked with</h2><div className="opp-company-window" tabIndex={0} aria-label="Companies we have worked with"><div className="opp-company-track"><div className="opp-company-grid">{opportunityCompanies.map(name => { const company = previewCompanies.find(item => item.name.toLowerCase() === name.toLowerCase()); return <div className="opp-company-logo" key={name} data-company={company?.id}>{company?.id === 'nanonets' ? <div className="opp-nanonets-wordmark"><img src={company.logo} alt="Nanonets" /><span aria-hidden="true">Nanonets</span></div> : company ? <img style={companyLogoSize(company.intrinsicWidth / company.intrinsicHeight)} src={company.logo} alt={name} className={company.treatment === 'silhouette' ? 'is-silhouette' : undefined} /> : <span>{name}</span>}</div> })}</div><div className="opp-company-grid" aria-hidden="true">{opportunityCompanies.map(name => { const company = previewCompanies.find(item => item.name.toLowerCase() === name.toLowerCase()); return <div className="opp-company-logo" key={name} data-company={company?.id}>{company?.id === 'nanonets' ? <div className="opp-nanonets-wordmark"><img src={company.logo} alt="" /><span>Nanonets</span></div> : company ? <img style={companyLogoSize(company.intrinsicWidth / company.intrinsicHeight)} src={company.logo} alt="" className={company.treatment === 'silhouette' ? 'is-silhouette' : undefined} /> : <span>{name}</span>}</div> })}</div></div></div></section></div>


 <nav className="opp-breadcrumb" aria-label="Breadcrumb"><a href={PUBLIC_HOME} onClick={navigateSmoothly}>Home</a><span aria-hidden="true">›</span><span aria-current="page">Opportunities</span></nav>
 <SiteFooter compact /></div>
 {resumeGuide && <div ref={resumeGuideRef} className="opp-resume-guide" role="dialog" aria-modal="true" aria-label={resumeGuide === 'notify' ? 'Get matching job updates' : 'Upgrade your resume'}><section><button className="opp-guide-close" aria-label="Close resume guide" onClick={() => setResumeGuide(null)}><X size={18}/></button>{resumeGuide === 'notify' ? <><Bell size={24} aria-hidden="true"/><h2>Find jobs that fit your CV.</h2><p>Upload your CV to your candidate profile so we can understand your skills and experience and help you discover matching jobs.</p><p className="opp-guide-note">Sign in securely to upload your CV. After uploading your CV, enable email alerts here for new matching jobs.</p><button className="opp-network-button" onClick={() => {setResumeGuide(null);if(resumeReady){void toggleWatch()}else featureEntry('notify')}}>{resumeReady?'Enable matching-job emails':'Continue to upload CV'}</button></> : null}<button className="opp-text-action" onClick={() => setResumeGuide(null)}>Back to opportunities</button></section></div>}

 {role && <div className="opp-modal-backdrop" onClick={closeDetails} aria-hidden="true" />}
 {role && <div className="opp-dialog-stage" onClick={event => { if (event.target === event.currentTarget) closeDetails() }}><div ref={panelRef} tabIndex={-1} className="opp-detail-layout" role="dialog" aria-modal="true" aria-label="Job description"><div className="opp-detail-toolbar"><button type="button" className="opp-panel-close" aria-label="Close job description" onClick={()=>{setSelected(null);setApplying(false);sessionStorage.removeItem('enter-opportunity-intent'); sessionStorage.removeItem('enter-opportunity-action');onDetailClose?.()}}><X size={20}/></button></div><section ref={descriptionRef} tabIndex={-1} className={`opp-detail${applicationDetails ? ' is-application-details' : ''}`} aria-label="Full job description">{previewMode && <p className="opp-preview-label">Private draft preview</p>}<div className="opp-detail-heading"><h2 className="opp-detail-title">{role.title}</h2><button className="opp-apply" hidden={applying || applicationDetails} disabled={previewMode || applicationResults[role.id]?.success} onClick={() => void apply()}>{applicationResults[role.id]?.success ? 'Already applied' : 'Apply now'}</button></div><dl className="enter-job-overview">{[["Compensation",role.salary||"Not specified"],["Location",role.location||"Not specified"],["Experience",role.experience||"Not specified"],["Work mode",role.mode||"Not specified"]].filter(([label,value])=>label !== "Work mode" || value !== "Not specified").map(([label,value])=><div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl><h2>The role</h2>{'description' in role ? <p>{role.description}</p> : <p className="opp-detail-note">The available role details are listed below. Join the Talent Network to discuss the opportunity with our team.</p>}<h2>Non-negotiables</h2><div className="opp-tags">{role.skills.map(skill=><span key={skill}>{skill}</span>)}</div>{'standout' in role && <><h2>What will make you stand out</h2><p>{role.standout}</p><h2>{'mismatchHeading' in role ? role.mismatchHeading : 'What’s not working in this search'}</h2><p>{role.mismatch}</p><h2>Interviews are likely to go deep on</h2><div className="opp-tags">{role.interviews?.map(skill=><span key={skill}>{skill}</span>)}</div></>}{'expect' in role && Boolean(role.expect?.length) && <><h2>Expect to discuss</h2><ul className="opp-discussion">{role.expect?.map(topic => <li key={topic}>{role.id === "ml-engineer-voice-ai" && topic.includes(": ") ? <><strong>{topic.split(": ")[0]}:</strong> {topic.slice(topic.indexOf(": ") + 2)}</> : topic}</li>)}</ul></>}{'techEnvironment' in role && Boolean(role.techEnvironment?.length) && <><h2>Tech environment</h2><div className="opp-tags">{role.techEnvironment?.map(item => <span key={item}>{item}</span>)}</div></>}{applicationDetails && <p className="opp-application-result" role="status">Application submitted</p>}{applicationResults[role.id] && applicationResults[role.id].message !== "Already applied" && <p className="opp-application-result" role={applicationResults[role.id].success ? 'status' : 'alert'}>{applicationResults[role.id].message}</p>}</section></div></div>}
 </main>
}
