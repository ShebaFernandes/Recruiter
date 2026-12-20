import { isManagedOpportunityId } from './publishedOpportunities'
import { opportunityIds } from './opportunityIds'

export function opportunityIdFromPath(path: string): string | null {
  const match = /^\/opportunities\/([a-z0-9-]+)\/?$/.exec(path)
  if (match?.[1] === 'head-of-ai') return 'head-of-ai-document-legal-ai'
  return match && (opportunityIds.some(id => id === match[1]) || isManagedOpportunityId(match[1])) ? match[1] : null
}

export function isOpportunitiesPath(path: string) {
  return path === '/opportunities' || path.startsWith('/opportunities/')
}

export function opportunityPath(id: string) {
  return `/opportunities/${encodeURIComponent(id === 'head-of-ai-document-legal-ai' ? 'head-of-ai' : id)}`
}
