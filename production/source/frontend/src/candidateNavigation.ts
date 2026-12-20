import { opportunityIdFromPath } from './opportunityRoutes'
import { api } from './api'
import { isManagedOpportunityId } from './publishedOpportunities'
import { opportunityIds } from './opportunityIds'
import type { Candidate, User } from './types'

export type CandidateTab = 'profile' | 'opportunities'
const landingKey = 'enter-candidate-landing'
const roleExists = (id: string) => (opportunityIds.some(role => role === id) || isManagedOpportunityId(id))

// Only public opportunity identifiers and UI intent are accepted; never an arbitrary return URL.
export function safeCandidateDestination(value: string | null | undefined) {
  if (!value || !value.startsWith('/') || value.startsWith('//')) return '/'
  const url = new URL(value, window.location.origin)
  const pathRole = opportunityIdFromPath(url.pathname)
  if (url.origin !== window.location.origin || url.hash || (url.pathname !== '/opportunities' && !pathRole)) return '/'
  if ([...url.searchParams.keys()].some(key => !['role', 'apply'].includes(key))) return '/'
  if (url.searchParams.getAll('role').length > 1 || url.searchParams.getAll('apply').length > 1) return '/'
  const role = url.searchParams.get('role')
  if (pathRole && role && role !== pathRole) return '/'
  const apply = url.searchParams.get('apply')
  if ((url.searchParams.has('role') && (!role || !roleExists(role))) || (url.searchParams.has('apply') && (apply !== '1' || !(role || pathRole)))) return '/'
  const query = new URLSearchParams()
  if (role) query.set('role', role)
  if (apply) query.set('apply', apply)
  return (pathRole ? `/opportunities/${pathRole}` : '/opportunities') + (query.size ? `?${query}` : '')
}

export function candidateAuthDestination() {
  if (sessionStorage.getItem('enter-resume-upload-entry') === '1') return '/'
  const current = safeCandidateDestination(window.location.pathname + window.location.search)
  const role = sessionStorage.getItem('enter-opportunity-intent')
  if (role && roleExists(role) && sessionStorage.getItem('enter-opportunity-action') === 'apply') {
    return safeCandidateDestination(`/opportunities?role=${encodeURIComponent(role)}&apply=1`)
  }
  return current
}

export function candidateLanding(_profile: Candidate, intended: string) {
  const next = safeCandidateDestination(intended)
  if (next !== '/') return { path: next, tab: 'opportunities' as const }
  return { path: '/candidate/profile', tab: 'profile' as const }
}

export async function finishCandidateLogin(user: User, intended: string) {
  if (user.role !== 'candidate') throw new Error('Sign in with a candidate account to continue.')
  const profile = await api.candidateProfile()
  const resume = profile.available_resume || profile.latest_resume
  const hasResume = resume?.processing_status === 'completed' && resume?.scan_status === 'clean'
  const feature = sessionStorage.getItem('enter-feature-intent')
  const landing = feature && (hasResume || feature==='network') ? {path:'/opportunities',tab:'opportunities' as const} : candidateLanding(profile, intended)
  if(feature && (hasResume || feature==='network'))sessionStorage.removeItem('enter-resume-upload-entry')
  sessionStorage.setItem(landingKey, JSON.stringify({ userId: user.id, tab: landing.tab }))
  clearCandidateIntent()
  return landing.path
}

export function savedCandidateTab(userId: number): CandidateTab | undefined {
  try {
    const value = JSON.parse(sessionStorage.getItem(landingKey) || 'null')
    return value?.userId === userId && ['profile', 'opportunities'].includes(value.tab)
      ? value.tab as CandidateTab : undefined
  } catch { return undefined }
}

export function clearCandidateLanding() { sessionStorage.removeItem(landingKey) }

export function clearCandidateIntent() {
  sessionStorage.removeItem('enter-opportunity-intent')
  sessionStorage.removeItem('enter-opportunity-action')
}

export function clearDeletedCandidateBrowserData(candidateId?: number) {
  // Never clear unrelated site storage. No private draft may survive account deletion.
  for (const storageName of ['sessionStorage', 'localStorage'] as const) {
    try {
      const storage = window[storageName]
      for (let index = storage.length - 1; index >= 0; index--) {
        const key = storage.key(index) || ''
        if (key.startsWith(candidateId === undefined ? 'enter:candidate:' : `enter:candidate:${candidateId}:`)
          || ['enter-candidate-landing', 'enter-opportunity-intent', 'enter-opportunity-action',
            'enter-feature-intent', 'enter-talent-network-entry', 'enter-account-deletion-return'].includes(key)) storage.removeItem(key)
      }
    } catch { /* Restricted browser storage must not turn a completed deletion into an error. */ }
  }
}

export function notifyCandidateDeletion(userId: number, candidateId?: number) {
  clearDeletedCandidateBrowserData(candidateId)
  try {
    localStorage.setItem('enter-account-deletion-event', JSON.stringify({ userId, candidateId }))
    localStorage.removeItem('enter-account-deletion-event')
  } catch { /* Server session revocation still applies when browser storage is unavailable. */ }
}

export function listenForCandidateDeletion(userId: number, deleted: () => void) {
  const receive = (event: StorageEvent) => {
    if (event.key !== 'enter-account-deletion-event' || !event.newValue) return
    try {
      const value = JSON.parse(event.newValue)
      if (value.userId !== userId) return
      clearDeletedCandidateBrowserData(Number.isInteger(value.candidateId) ? value.candidateId : undefined)
      deleted()
    } catch { /* Ignore malformed or unrelated browser messages. */ }
  }
  window.addEventListener('storage', receive)
  return () => window.removeEventListener('storage', receive)
}
