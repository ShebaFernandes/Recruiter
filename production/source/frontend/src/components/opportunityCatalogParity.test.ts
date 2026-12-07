import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { expect, it } from 'vitest'
import { roles } from './opportunityRoles'
import manifest from '../../catalog/opportunity-publication.json'
import { approvedPublicOpportunityIds } from '../publicationContract'

it('keeps Admin display titles aligned with the reviewed backend publication snapshot', () => {
  // Admin resolves current public titles from this snapshot. Source-code line wrapping
  // is not a title contract, and unapproved listings must not be published by this check.
  const snapshot = JSON.parse(readFileSync(resolve(process.cwd(), '../backend/talent/data/public_opportunities.json'), 'utf8')) as {id:string;title:string}[]
  const approved = new Set(approvedPublicOpportunityIds(manifest, roles.map(role => role.id), true))
  expect(Object.fromEntries(snapshot.map(role => [role.id,role.title]))).toEqual(
    Object.fromEntries(roles.filter(role => approved.has(role.id)).map(role => [role.id,role.title])),
  )
})
