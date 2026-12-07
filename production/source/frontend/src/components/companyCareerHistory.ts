import type { WorkExperience } from '../types'
import { careerStartYear, sortCareerHistory } from '../careerHistory'
import { coarseDates, ongoing } from './careerTimelineLayout'

/** Presentation only: never merge, delete or rewrite persisted employment records. */
export function companyCareerHistory(items: WorkExperience[]) {
  const groups: {key:string; roles:WorkExperience[]}[] = []
  for (const item of sortCareerHistory(items)) {
    const name = item.company.trim().replace(/\s+/g, ' ')
    const key = name ? name.toLocaleLowerCase() : `missing:${item.id ?? groups.length}`
    const previous=groups.at(-1)
    if(previous?.key===key)previous.roles.push(item)
    else groups.push({key,roles:[item]})
  }
  return groups.map(({roles}) => {
    const years = roles.map(careerStartYear).filter((year): year is string => Boolean(year)).sort()
    const current = roles.some(ongoing)
    const ends = roles.map(role => role.end_date?.match(/^\d{4}/)?.[0]
      || role.date_label?.match(/[–—-]\s*((?:19|20)\d{2})\s*$/)?.[1]
      || (() => {
        const match = role.date_label?.match(/^\s*((?:19|20)\d{2})\s*[–—-]\s*(\d{2})\s*$/)
        if (!match) return ''
        const year = Number(match[1].slice(0, 2) + match[2])
        return String(year < Number(match[1]) ? year + 100 : year)
      })()).filter(Boolean).sort()
    const start = years[0] || 'Date missing'
    const end = current ? 'Present' : ends.at(-1) || 'Date missing'
    const complete = years.length === roles.length && (current || ends.length === roles.length)
    const period = start === 'Date missing' && end === 'Date missing' ? 'Date missing' : `${start} – ${end}${complete ? '' : ' · Dates incomplete'}`
    const first = roles[0]
    return {
      roles,
      period,
      item: { ...first, role: roles.length === 1 ? first.role : `${roles.length} roles`,
        start_date: roles.some(coarseDates) ? null : first.start_date, end_date: current ? null : roles.map(role => role.end_date).filter((date): date is string => Boolean(date)).sort().at(-1) || null,
        is_current: current, date_label: roles.some(coarseDates) ? period : first.date_label || '', description: '' } satisfies WorkExperience,
    }
  })
}
