import { expect, it } from 'vitest'
import { matchesOpportunityExperience, opportunityIndustry, opportunityLocations } from './opportunityFilters'

it('matches exact years inside published intervals, including decimals and boundaries', () => {
  expect(matchesOpportunityExperience('4.5–6 years', 5)).toBe(true)
  expect(matchesOpportunityExperience('4.5–6 years', 6)).toBe(true)
  expect(matchesOpportunityExperience('4.5–6 years', 4)).toBe(false)
  expect(matchesOpportunityExperience('7–10 years', 10)).toBe(true)
  expect(matchesOpportunityExperience('7–10 years', 11)).toBe(false)
  expect(matchesOpportunityExperience('8+ years', 7)).toBe(false)
  expect(matchesOpportunityExperience('8+ years', 25)).toBe(true)
  expect(matchesOpportunityExperience('', 26)).toBe(true)
  expect(matchesOpportunityExperience('', 5)).toBe(false)
})

it('uses only explicit published industry wording and separates alternative locations', () => {
  expect(opportunityIndustry({ title: 'Engineer', description: 'Build healthcare systems.' })).toBe('Healthcare & healthtech')
  expect(opportunityIndustry({ title: 'Engineer', description: 'Build internal tools.' })).toBe('Not specified')
  expect(opportunityLocations('Mumbai / Bengaluru / Remote')).toEqual(['Mumbai', 'Bengaluru', 'Remote'])
})
