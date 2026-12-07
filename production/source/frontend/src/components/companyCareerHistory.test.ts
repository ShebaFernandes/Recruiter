import { expect, it } from 'vitest'
import type { WorkExperience } from '../types'
import { companyCareerHistory } from './companyCareerHistory'

const job = (overrides: Partial<WorkExperience>): WorkExperience => ({ company: 'Fictional Studio', role: 'Engineer', start_date: '2018-01-01', end_date: '2020-01-01', description: '', gap_reason: '', ...overrides })
it('groups promotions without changing or dropping saved rows', () => {
  const items = [job({ id: 1 }), job({ id: 2, role: 'Lead', start_date: '2020-02-01', end_date: null, is_current: true })]
  const original = JSON.stringify(items)
  const groups = companyCareerHistory(items)
  expect(groups).toHaveLength(1)
  expect(groups[0].roles.map(role => role.id)).toEqual([1, 2])
  expect(groups[0].period).toBe('2018 – Present')
  expect(JSON.stringify(items)).toBe(original)
})
it('keeps different employers and missing company records separate', () => {
  expect(companyCareerHistory([job({ company: 'A' }), job({ company: 'B' }), job({ company: '' }), job({ company: '' })])).toHaveLength(4)
})
it('preserves year-only precision including abbreviated end years', () => {
  const group = companyCareerHistory([job({ start_date: null, end_date: null, date_label: '1999–00' })])[0]
  expect(group.period).toBe('1999 – 2000')
  expect(group.item.start_date).toBeNull()
  expect(group.item.end_date).toBeNull()
})
it('marks unknown dates and never infers present from a missing end', () => {
  const group = companyCareerHistory([job({ start_date: null, end_date: null })])[0]
  expect(group.period).toBe('Date missing')
  expect(group.item.is_current).toBe(false)
})
it('keeps every promotion available for editing even when dates overlap', () => {
  const groups = companyCareerHistory([job({ id: 1 }), job({ id: 2, role: 'Advisor' })])
  expect(groups).toHaveLength(1)
  expect(groups[0].roles.map(role => role.role)).toEqual(['Engineer', 'Advisor'])
})
it('orders companies by earliest known start rather than input order', () => {
  const items = [job({ company: 'Newest', start_date: '2024-01-01', end_date: null, is_current: true }), job({ company: 'Oldest', start_date: '2010-01-01', end_date: '2012-01-01' }), job({ company: 'Middle', start_date: '2012-01-01', end_date: '2023-01-01' })]
  expect(companyCareerHistory(items).map(group => group.item.company)).toEqual(['Oldest', 'Middle', 'Newest'])
})

it('keeps a return to a previous employer as a separate career stint', () => {
 const groups=companyCareerHistory([
  job({company:'Cedar',start_date:'2005-01-01',end_date:'2008-01-01'}),
  job({company:'Willow',start_date:'2008-01-01',end_date:'2012-01-01'}),
  job({company:'Cedar',start_date:'2012-01-01',end_date:'2021-01-01'}),
 ])
 expect(groups.map(group=>group.item.company)).toEqual(['Cedar','Willow','Cedar'])
 expect(groups[0].item.end_date).toBe('2008-01-01')
})
