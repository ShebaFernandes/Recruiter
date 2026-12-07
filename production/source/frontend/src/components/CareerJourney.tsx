import { useEffect, useId, useRef, useState, type CSSProperties } from 'react'
import { createPortal } from 'react-dom'
import type { EmploymentExtraction, WorkExperience } from '../types'
import { careerStartYear, sortCareerHistory } from '../careerHistory'
import { CandidateMilestoneIcon } from './CandidateMilestoneIcon'
import { careerTimelineLayout, coarseDates, endTime, isInternship, ongoing, time } from './careerTimelineLayout'
import EmploymentHistoryStatus from './EmploymentHistoryStatus'
import './career-journey.css'
import { companyCareerHistory } from './companyCareerHistory'

// Compact recruiter lists can omit summaries; profile views retain saved role labels.
type CareerJourneyProps = { resumeOnly?: boolean; items: WorkExperience[]; detailed?: boolean; showCompanyLabels?: boolean; compactMarkers?: boolean; profilePresentation?: boolean; minimal?: boolean; reverse?: boolean; presentAtEnd?: boolean; candidateMilestones?: boolean; groupCompanies?: boolean; extraction?: EmploymentExtraction | null; identityWarning?: string | null; onEditRole?: (item: WorkExperience) => void }
type Detail = { key:string; company?:string; title:string; period:string; employment?:string; verification?:string; note?:string; description?:string; item?:WorkExperience; roles?:WorkExperience[] }
type OpenDetail = Detail & { x:number; y:number; above:boolean }
const companyDisplayName = (name: string) => name.replace(
  /(?:[,\s]+(?:pvt\.?\s*(?:ltd\.?|limited)|private\s+limited|limited|ltd\.?|inc\.?|incorporated|llc))\s*$/i, '',
).trim() || name
const briefDescription = (description?: string) => {
  const text = description?.replace(/\s+/g, ' ').trim() || ''
  return text.length > 180 ? `${text.slice(0, 177).replace(/\s+\S*$/, '')}…` : text
}
const monthNames = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const monthYear = (value:string | null) => {
  const matched = value?.match(/^((?:19|20)\d{2})-(0[1-9]|1[0-2])(?:-|$)/)
  return matched ? `${monthNames[Number(matched[2]) - 1]} ${matched[1]}` : value || ''
}
function period(item:WorkExperience) {
  if (item.date_label && (coarseDates(item) || !item.start_date || (!item.end_date && !ongoing(item)))) return item.date_label
  return `${monthYear(item.start_date) || 'Start not specified'} — ${monthYear(item.end_date) || (ongoing(item) ? 'Present' : 'End not specified')}`
}
function employment(item:WorkExperience) {
  if (isInternship(item)) return 'Internship'
  // Neither a long duration nor the absence of an internship label proves full-time work.
  if (['supported', 'candidate_confirmed'].includes(item.confidence_status || '') && item.employment_type) return item.employment_type
  return ''
}

const normalizedLabel = (value: string) => value.trim().replace(/\s+/g, ' ').toLocaleLowerCase()
const titleIdentity = (value: string) => [...new Set(normalizedLabel(value).match(/[\p{L}\p{N}+#]+/gu) || [])].sort().join(' ')
const locationSuffix = /^(?:bengaluru|bangalore|mumbai|delhi|hyderabad|pune|chennai|gurugram|gurgaon|noida|kolkata)$/i

// Match complete appointments across formatting-only employer/title variations.
// Preserve original records and prefer a verified source for the edit action.
function profileTimelineRoles(items: WorkExperience[], verifiedIds: number[] = []) {
  const verified = new Set(verifiedIds)
  const employers = new Set(items.map(item => normalizedLabel(item.company)))
  const locations = new Set(items.map(item => normalizedLabel(item.location || '')).filter(Boolean))
  const employerIdentity = (company: string) => {
    const normalized = normalizedLabel(company)
    const comma = normalized.lastIndexOf(',')
    if (comma < 0) return normalized
    const employer = normalized.slice(0, comma).trim()
    const suffix = normalized.slice(comma + 1).trim()
    return employers.has(employer) && (locations.has(suffix) || locationSuffix.test(suffix)) ? employer : normalized
  }
  const typeIdentity = (item: WorkExperience) => {
    const value = normalizedLabel(item.employment_type || '').replace(/[\s-]/g, '')
    if (/^intern(?:ship)?$/.test(value) || (!value && /\bintern(?:ship)?\b/i.test(item.role))) return 'internship'
    return value
  }
  const appointments = new Map<string, number>()
  const result: WorkExperience[] = []
  for (const item of items) {
    if (!item.company.trim() || !item.role.trim() || !Number.isFinite(time(item.start_date)) || coarseDates(item) || (!ongoing(item) && !Number.isFinite(time(item.end_date)))) {
      result.push(item)
      continue
    }
    const key = JSON.stringify([employerIdentity(item.company), titleIdentity(item.role), item.start_date, item.end_date, item.is_current ?? false, item.date_label?.trim().toLocaleLowerCase() || '', typeIdentity(item)])
    const index = appointments.get(key)
    if (index === undefined) {
      appointments.set(key, result.length)
      result.push(item)
    } else if (item.id != null && verified.has(item.id) && (result[index].id == null || !verified.has(result[index].id))) {
      result[index] = item
    }
  }
  return result
}

/** No example history or fetching: every marker represents a supplied saved record. */
export default function CareerJourney({ resumeOnly = false, items, extraction, onEditRole, detailed = false, showCompanyLabels = detailed, profilePresentation = false, candidateMilestones = false, groupCompanies = false, identityWarning }: CareerJourneyProps) {
  const companies = groupCompanies ? companyCareerHistory(items) : []
  const sorted = groupCompanies ? companies.map(group => group.item) : sortCareerHistory(profilePresentation ? profileTimelineRoles(items, extraction?.verified_role_ids) : items)
  const hasCompanyPresent = groupCompanies && companies.some(company => company.roles.some(ongoing))
  const [now] = useState(Date.now)
  const layout = careerTimelineLayout(sorted, now, !showCompanyLabels)
  const id = useId()
  const root = useRef<HTMLDivElement>(null)
  const [viewportWidth, setViewportWidth] = useState(0)
  useEffect(() => {
    if (!root.current || typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(entries => setViewportWidth(entries[0].target.clientWidth))
    observer.observe(root.current)
    return () => observer.disconnect()
  }, [items.length])
  const fillDatedAxis = (showCompanyLabels || profilePresentation) && layout.datedEnd > 0 && layout.rows.every(row => row.dated)
  const availableWidth = Math.max(1, Math.min(profilePresentation && !groupCompanies ? 720 : Infinity, viewportWidth - 48))
  const calendarWidth = profilePresentation && viewportWidth > 0
    ? availableWidth
    : Math.max(layout.width, availableWidth)
  // Fit every saved role, including incomplete-date markers, inside the profile card.
  const stretch = profilePresentation && viewportWidth > 0
    ? availableWidth / (fillDatedAxis ? layout.datedEnd : layout.width)
    : fillDatedAxis ? calendarWidth / layout.datedEnd : Math.max(1, availableWidth / layout.width)
  const contentWidth = groupCompanies && viewportWidth > 0 ? Math.max(160, availableWidth) : fillDatedAxis ? calendarWidth : layout.width * stretch
  const [active, setActive] = useState<OpenDetail | null>(null)
  const pinned = useRef<string | null>(null)
  const trigger = useRef<HTMLElement | null>(null)
  const suppressFocus = useRef(false)
  const hideTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const close = (restoreFocus = false) => { clearTimeout(hideTimer.current); pinned.current = null; setActive(null); if (restoreFocus) { suppressFocus.current = true; trigger.current?.focus(); suppressFocus.current = false } }
  const leave = () => { if (pinned.current !== active?.key) hideTimer.current = setTimeout(close, 180) }
  useEffect(() => {
    const dismiss = (event:Event) => {
      if (event.type === 'keydown') {
        if ((event as KeyboardEvent).key === 'Escape') close(true)
        return
      }
      const target = event.target instanceof Element ? event.target : null
      if (target?.closest('.career-popover')) return
      if (event.type === 'pointerdown' && root.current?.contains(event.target as Node)) return
      close()
    }
    document.addEventListener('keydown', dismiss)
    document.addEventListener('pointerdown', dismiss)
    window.addEventListener('resize', dismiss)
    window.addEventListener('wheel', dismiss, { passive:true }); window.addEventListener('touchmove', dismiss, { passive:true })
    return () => { clearTimeout(hideTimer.current); document.removeEventListener('keydown', dismiss); document.removeEventListener('pointerdown', dismiss); window.removeEventListener('resize', dismiss); window.removeEventListener('wheel', dismiss); window.removeEventListener('touchmove', dismiss) }
  }, [])
  const show = (element:HTMLElement, data:Detail) => {
    trigger.current = element
    clearTimeout(hideTimer.current)
    if (pinned.current !== data.key) pinned.current = null
    const box = element.getBoundingClientRect()
    const width = Math.min(360, window.innerWidth - 24)
    const above = window.innerHeight - box.bottom < 280 && box.top > 280
    setActive({ ...data, x:Math.max(12, Math.min(box.left - width / 2 + box.width / 2, window.innerWidth - width - 12)), y:above ? window.innerHeight - box.top + 10 : Math.max(12, Math.min(box.bottom + 10, window.innerHeight - 272)), above })
  }
  const handlers = (data:Detail) => ({
    onMouseEnter: (event:React.MouseEvent<HTMLButtonElement>) => { if (event.buttons === 0) show(event.currentTarget, data) },
    onMouseLeave: leave,
    onFocus: (event:React.FocusEvent<HTMLButtonElement>) => { if (!suppressFocus.current) show(event.currentTarget, data) },
    onBlur: (event:React.FocusEvent<HTMLButtonElement>) => { if (pinned.current !== data.key && !(event.relatedTarget as HTMLElement | null)?.closest('.career-popover')) close() },
    onClick: (event:React.MouseEvent<HTMLButtonElement>) => { if (pinned.current === data.key) close(); else { pinned.current = data.key; show(event.currentTarget, data) } },
  })
  // Close/simultaneous starts keep their actual horizontal date coordinate. Only
  // their hit targets/years use extra lanes, so no overlapping job is discarded.
  const markerLanes:number[] = []
  const lanes = layout.rows.map(row => {
    let lane = markerLanes.findIndex(end => row.left * stretch - end >= 52)
    if (lane < 0) lane = markerLanes.length
    markerLanes[lane] = row.left * stretch
    return profilePresentation ? 0 : lane
  })
  const summaryEdges:number[] = []
  const summaries = layout.rows.map(row => {
    const left = Math.max(0, Math.min(row.left * stretch, contentWidth - 240))
    let lane = summaryEdges.findIndex(end => left >= end + 24)
    if (lane < 0) lane = summaryEdges.length
    summaryEdges[lane] = left + 240
    return { left, lane }
  })
  // Profile markers share a compact horizontal row; retain every role's details.
  const profileStep = groupCompanies ? (contentWidth - 96) / Math.max(1, sorted.length - 1) : contentWidth / Math.max(1, sorted.length)
  const markerLeft = (index: number) => groupCompanies ? 16 + index * profileStep : profilePresentation
    ? index * profileStep : layout.rows[index].left * stretch
  const seenYears = new Set<string>()
  const markerYears = sorted.map(item => {
    const year = careerStartYear(item)
    if (candidateMilestones && !groupCompanies) return year || 'Date missing'
    if (profilePresentation && year && seenYears.has(year)) return ''
    if (year) seenYears.add(year)
    return year || (groupCompanies ? 'Date missing' : '?')
  })
  const popupPeriod = (value: string) => groupCompanies ? value.replace(/(.+?)\s*[–—-]\s*Present\b/i, 'Since $1') : value
  const verified = new Set(extraction?.verified_role_ids || [])
  const anyUnverified = items.some(item => item.id == null || !verified.has(item.id))
  const lastDatedEnd = Math.max(...sorted.filter((_, i) => layout.rows[i].dated).map(item => endTime(item, now)).filter(Number.isFinite))
  const endYear = Number.isFinite(lastDatedEnd) ? new Date(lastDatedEnd).getUTCFullYear() : null
  const showEndYear = endYear !== null && !sorted.some((item, index) =>
    layout.rows[index].dated && careerStartYear(item) === String(endYear))
  const endYearNeedsLane = profilePresentation && layout.rows.some(row =>
    row.dated && (layout.datedEnd - row.left) * stretch < 48)
  const gapBefore = (index: number) => {
    const item = sorted[index]
    if (!item) return 0
    const start = time(item.start_date)
    const earlier = sorted.slice(0, index).filter(row => Number.isFinite(time(row.start_date)))
    const uncertain = sorted.some(row => !Number.isFinite(time(row.start_date)) || coarseDates(row)) || earlier.some(row => !Number.isFinite(endTime(row, now)))
    const latestEnd = Math.max(...earlier.map(row => endTime(row, now)).filter(Number.isFinite))
    const gapStart = Number.isFinite(latestEnd) ? Date.UTC(new Date(latestEnd).getUTCFullYear(), new Date(latestEnd).getUTCMonth() + 1, 1) : NaN
    return !uncertain && start - gapStart >= 28 * 86400000 ? Math.round((start - gapStart) / 2629800000) : 0
  }
  const summaryRole = active?.roles ? sortCareerHistory(active.roles.filter(role => careerStartYear(role))).at(-1) || active.roles.at(-1) : undefined
  return <div className="career-history">
    <EmploymentHistoryStatus resumeOnly={resumeOnly} items={items} extraction={extraction} identityWarning={identityWarning} />
    {items.length > 0 && <>
      {!profilePresentation && anyUnverified && <p className="career-review-key">Hollow markers show earlier saved roles.</p>}
      <div ref={root} className={`career-journey shared calendar-timeline marker-only ${profilePresentation ? 'fit-profile' : ''} ${showCompanyLabels ? 'with-role-summaries' : ''} ${groupCompanies ? 'company-milestones' : ''} ${detailed ? 'detailed' : 'compact'} ${!groupCompanies && sorted.length === 1 && layout.rows[0].span > 0 ? 'has-single-period' : ''}`} aria-label="Career journey" role="list" tabIndex={0}>
        <div className="career-calendar" role="presentation" style={{ width:contentWidth, height:groupCompanies ? 110 : showCompanyLabels ? 104 + Math.max(0, ...lanes) * 52 + summaryEdges.length * layout.labelHeight : 112 + Math.max(0, ...lanes) * 52 }}>
          <span className={`career-axis ${(groupCompanies || sorted.some(item => ongoing(item) && Number.isFinite(time(item.start_date)) && !coarseDates(item))) ? 'is-current' : ''}`} aria-hidden="true" style={{ left:groupCompanies ? 16 : profilePresentation ? markerLeft(sorted.length - 1) : 0, width:groupCompanies ? contentWidth - 32 : profilePresentation ? profileStep : layout.datedEnd * stretch }} />
          {sorted.map((item, index) => {
            const position = layout.rows[index]
            const start = time(item.start_date)
            const earlier = sorted.slice(0, index).filter(row => Number.isFinite(time(row.start_date)))
            const latestEnd = Math.max(...earlier.map(row => endTime(row, now)).filter(Number.isFinite))
            const gapStart = Number.isFinite(latestEnd) ? Date.UTC(new Date(latestEnd).getUTCFullYear(), new Date(latestEnd).getUTCMonth() + 1, 1) : NaN
            const gap = gapBefore(index)
            const overlaps = !coarseDates(item) && earlier.some(row => !coarseDates(row) && endTime(row, now) > start)
            const previousRole = sorted.slice(0, index).reverse().find(row => row.company.trim().toLowerCase() === item.company.trim().toLowerCase() && row.role !== item.role)
            const isVerified = item.id != null && verified.has(item.id)
            const confirmation = item.confidence_status === 'candidate_confirmed' ? 'Candidate-confirmed history. ' : ''
            const verification = isVerified ? 'Matched to the latest resume.' : `${confirmation}Not matched to the latest resume.`
            const key = `${item.id ?? index}-${item.company}-${item.start_date}`
            const companyGroup = groupCompanies ? companies[index] : undefined
            const data:Detail = { key, item, roles: companyGroup?.roles, company:item.company || 'Employer not specified', title:item.role || 'Role not specified', period:companyGroup ? popupPeriod(companyGroup.period) : period(item), employment:employment(item), verification, description:item.description,
              note:[overlaps ? 'Overlapping employment' : '', previousRole ? `Career progression from ${previousRole.role}` : '', !position.dated ? 'Dates incomplete · not placed on the calendar scale' : ''].filter(Boolean).join(' · ') }
            const gapData:Detail = { key:`${key}-gap`, title:'Career gap', period:`Approximately ${gap} ${gap === 1 ? 'month' : 'months'}`, description:item.gap_reason?.trim() || 'Reason not provided in the resume or profile.' }
            return <div className={`career-sequence ${isInternship(item) ? 'is-internship' : ''} ${isVerified ? 'is-verified' : 'needs-review'} ${position.dated ? '' : 'dates-incomplete'}`} key={key}
              style={{ left:markerLeft(index), '--career-role-span':`${profilePresentation ? (index < sorted.length - 1 ? profileStep * (gapBefore(index + 1) > 0 ? 0.55 : 1) : 0) : position.span * stretch}px`, '--career-marker-lane':lanes[index], '--career-summary-left':`${summaries[index].left - position.left * stretch}px`, '--career-summary-top':`${98 + Math.max(0, ...lanes) * 52 + summaries[index].lane * layout.labelHeight}px` } as CSSProperties}>
              <span className="career-period-line" aria-hidden="true" />
              {gap > 0 && <div className="career-gap-period" role="listitem" style={{ left:profilePresentation ? -profileStep * 0.45 : (layout.x(gapStart) - position.left) * stretch, width:profilePresentation ? profileStep * 0.45 : (layout.x(start) - layout.x(gapStart)) * stretch }}>
                <button type="button" className="career-job career-gap-marker" aria-label={`Career gap of approximately ${gap} ${gap === 1 ? 'month' : 'months'}`} aria-expanded={active?.key === gapData.key} aria-describedby={active?.key === gapData.key ? id : undefined} {...handlers(gapData)}><span className="career-gap-line" aria-hidden="true" /></button>
              </div>}
              <div className="career-period" role="listitem">
                {lanes[index] > 0 && <span className="career-marker-stem" aria-hidden="true" />}
                <button type="button" className={`career-job ${active?.key === key ? 'is-active' : ''}`} aria-label={`${data.title} at ${data.company}, ${data.period}${data.employment ? `, ${data.employment}` : ''}${overlaps ? ', overlapping employment' : ''}, ${verification}`} aria-expanded={active?.key === key} aria-describedby={active?.key === key ? id : undefined} {...handlers(data)}>
                  <span className="career-marker-icon" aria-hidden="true"><CandidateMilestoneIcon /></span>
                  {groupCompanies && companyGroup ? <small className="career-company-years" style={{ width: 48, top: 38 + (index > 0 && markerLeft(index) - markerLeft(index - 1) < 42 ? index % 2 * 18 : 0) }}>{markerYears[index]}</small> : markerYears[index] && <small>{markerYears[index]}</small>}
                </button>
                {showCompanyLabels && <div className="career-role-summary">
                  <span className="career-company-initial" aria-hidden="true">{data.company?.trim().charAt(0).toUpperCase()}</span>
                  <div><strong>{data.company}</strong><span>{data.title}</span><span className="career-summary-dates">{data.period}</span>
                    {data.employment && <span className="career-summary-type">{data.employment}</span>}
                  </div>
                </div>}
              </div>
            </div>
          })}
          {groupCompanies && !hasCompanyPresent && endYear !== null && !markerYears.includes(String(endYear)) && <span className="career-end-year career-company-present" style={{ left: contentWidth - 16 }}>{endYear}</span>}
          {hasCompanyPresent && <span className="career-end-year career-company-present" style={{ left: contentWidth - 16 }}>Present</span>}
          {!groupCompanies && showEndYear && <span className="career-end-year" style={{ left:profilePresentation ? contentWidth : layout.datedEnd * stretch, top:endYearNeedsLane ? 88 : undefined }} aria-hidden="true">{endYear}</span>}
        </div>
      </div>
    </>}
    {active && createPortal(<div id={id} className="career-popover" role="tooltip" onMouseEnter={() => clearTimeout(hideTimer.current)} onMouseLeave={leave} style={{ left:active.x, ...(active.above ? { bottom:active.y } : { top:active.y }) }}>
      {profilePresentation ? <>
        <strong>{active.company ? companyDisplayName(active.company) : active.title}</strong>
        {!active.roles && active.company && <b className="career-detail-role">{active.title}</b>}
        <span className="career-detail-dates">{popupPeriod(active.period)}</span>
        {summaryRole && <><b className="career-detail-role">{summaryRole.role || 'Role not specified'}</b><span>{popupPeriod(period(summaryRole))}</span>{active.roles!.length > 1 && <span>{active.roles!.length} roles at this company</span>}{summaryRole.description?.trim() && <p>{briefDescription(summaryRole.description)}</p>}{onEditRole && summaryRole.id != null && <button type="button" className="career-popover-edit" onClick={() => { onEditRole(summaryRole); close() }}>Edit this role</button>}</>}

        {active.description?.trim() && active.description.trim() !== active.title.trim() && <p>{active.title === 'Career gap' ? `Reason: ${active.description}` : briefDescription(active.description)}</p>}
        {!active.roles && onEditRole && active.item?.id != null && <button type="button" className="career-popover-edit" onClick={() => { onEditRole(active.item!); close() }}>Edit this role</button>}
      </> : <>
      <strong>{active.company || active.title}</strong>{active.company && <b>{active.title}</b>}
      <span className="career-detail-dates">{popupPeriod(active.period)}</span>
      {active.employment && <span className="career-detail-type">{active.employment}</span>}
      {active.verification && <p className="career-detail-verification">{active.verification}</p>}
        {onEditRole && active.item?.id != null && <button type="button" className="career-popover-edit" onClick={() => { onEditRole(active.item!); close() }}>Edit this role</button>}
      {active.note && <p>{active.note}</p>}{active.description && <p>{active.description}</p>}
      </>}
    </div>, document.body)}
  </div>
}
