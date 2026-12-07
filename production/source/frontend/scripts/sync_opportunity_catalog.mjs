import fs from 'node:fs'
import { roles } from '../src/components/opportunityRoles.ts'
const manifest = JSON.parse(fs.readFileSync(new URL('../catalog/opportunity-publication.json', import.meta.url)))
if (manifest.reviewStatus !== 'reviewed') throw new Error('Catalog publication review is required')
const published = roles.filter(role => manifest.opportunities[role.id]?.approved && manifest.opportunities[role.id]?.published)
if (new Set(published.map(role => role.id)).size !== published.length) throw new Error('Duplicate opportunity IDs')
fs.writeFileSync(new URL('../../backend/talent/data/public_opportunities.json',import.meta.url),JSON.stringify(published,null,2)+'\n')
console.log(`Synced ${published.length} reviewed public opportunities to backend`)
