import { roles } from './components/opportunityRoles'

export type PublicOpportunity = (typeof roles)[number] & { industry?: string }
export const isManagedOpportunityId = (value: string) => /^job-[a-z0-9-]+-[a-f0-9]{12}$/.test(value) && value.length <= 100
export function readPublishedJobs(value: unknown): PublicOpportunity[] {
  if (!value || typeof value !== 'object' || !('jobs' in value) || !Array.isArray(value.jobs)) throw new Error('Invalid jobs response')
  const seen = new Set<string>()
  return value.jobs.map((job: unknown) => {
    if (!job || typeof job !== 'object') throw new Error('Invalid job')
    const row = job as Record<string, unknown>
    if (typeof row.id !== 'string' || !isManagedOpportunityId(row.id) || seen.has(row.id)) throw new Error('Invalid job reference')
    for (const key of ['title','salary','location','experience','mode','category','domain','description','standout','mismatch']) {
      if (typeof row[key] !== 'string') throw new Error('Invalid job details')
    }
    for (const key of ['skills','interviews','expect','techEnvironment']) {
      if (!Array.isArray(row[key]) || !row[key].every(item => typeof item === 'string')) throw new Error('Invalid job tags')
    }
    if (row.industry !== undefined && typeof row.industry !== 'string') throw new Error('Invalid industry')
    seen.add(row.id)
    return row as PublicOpportunity
  })
}
