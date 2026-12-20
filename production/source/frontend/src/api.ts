import { trackSuccess } from './analytics'
import type { Candidate, CareerRolePatch, DocumentPreview, Notification, Project, ProjectDetail, Resume, Search, SearchResult, User } from './types'
import type { LegalDocuments } from './legalReview'

export type ResumeReview = {
 id:number;state:string;filename:string;extension:string;error:string;pages:number;
 can_improve:boolean;ai_available:boolean;editable_blocks:number;consent_version:string;
 insights:{score:number;basis:string;criteria:{label:string;points:number;passed:boolean}[];strengths:string[];improvements:string[];notices:string[]};
 suggestions:{id:string;section:string;original:string;replacement:string;explanation:string;available:boolean;unavailable_reason:string}[];
 decisions:{id:string;action:'accept'|'edit'|'skip';text?:string}[];
}
export type AuthPayload = { token?: string; user: User }
export type SignupResponse = AuthPayload | { detail: string; requires_email_verification: true; local_verification_url?: string }

// The shared local frontend must follow the explicitly selected backend on 8010.
const sharedLocalFrontend = import.meta.env.DEV
  && ['127.0.0.1', 'localhost'].includes(window.location.hostname)
  && window.location.port === '5174'
// Production ENTER always calls its own HTTPS backend, even if a developer's
// local build environment contains an API override.
const enterProductionHost = ['enter.careers', 'www.enter.careers'].includes(window.location.hostname)
export const API_URL = sharedLocalFrontend || enterProductionHost ? '/api/v1' : import.meta.env.VITE_API_URL || '/api/v1'

export const auth = { save: (payload: AuthPayload) => void payload, clear: () => undefined }

export class ApiError extends Error {
  status: number
  code: string
  retryAfterMs: number
  constructor(message: string, status: number, code = '', retryAfterMs = 0) { super(message); this.status = status; this.code = code; this.retryAfterMs = retryAfterMs }
}

let csrfToken = ''

async function ensureCsrfToken() {
  if (csrfToken) return csrfToken
  let response: Response
  try {
    response = await fetch(`${API_URL}/auth/csrf/`, { credentials: 'include' })
  } catch {
    throw new ApiError('We can’t reach Enter right now. Check your connection and try again.', 0, 'connection')
  }
  if (!response.ok) throw new ApiError('Enter is temporarily unavailable. Please try again.', response.status, 'server')
  const body = await response.json() as { csrfToken: string }
  csrfToken = body.csrfToken
  return csrfToken
}

// Mobile file providers can invalidate a selected file while the CSRF request is
// pending. Read it before starting any network request, then upload owned bytes.
async function prepareResumeUpload(file: File): Promise<File> {
  if (!/\.(pdf|docx)$/i.test(file.name) || file.size > 5 * 1024 * 1024) {
    throw new ApiError('Choose a PDF or DOCX, up to 5 MB.', 0, 'invalid_file')
  }
  const bytes = await new Promise<ArrayBuffer>((resolve, reject) => {
    const reader = new FileReader()
    const failed = () => reject(new ApiError('We could not read this CV from your device. Save it to your device, then choose the file again.', 0, 'file_unreadable'))
    reader.onload = () => reader.result instanceof ArrayBuffer ? resolve(reader.result) : failed()
    reader.onerror = failed
    reader.onabort = failed
    reader.readAsArrayBuffer(file)
  })
  return new File([bytes], file.name, { type: file.type, lastModified: file.lastModified })
}

function validationMessage(value: unknown): string {
  if (typeof value === 'string') return value
  if (Array.isArray(value)) return value.map(validationMessage).filter(Boolean).join(' ')
  if (value && typeof value === 'object') return Object.entries(value).filter(([key]) => key !== 'code').map(([key, error]) => `${key.replaceAll('_', ' ')}: ${validationMessage(error)}`).join(' ')
  return ''
}

async function request<T>(path: string, options: RequestInit = {}, binary = false): Promise<T> {
  const headers = new Headers(options.headers)
  const method = (options.method || 'GET').toUpperCase()
  if (!['GET', 'HEAD', 'OPTIONS'].includes(method)) headers.set('X-CSRFToken', await ensureCsrfToken())
  if (options.body && !(options.body instanceof FormData)) headers.set('Content-Type', 'application/json')
  let response: Response
  try {
    response = await fetch(`${API_URL}${path}`, { credentials: 'include', ...options, headers })
  } catch {
    throw new ApiError('We can’t reach Enter right now. Check your connection and try again.', 0, 'connection')
  }
  if (!response.ok) {
    let message = 'The request could not be completed.'
    let code = ''
    try {
      const body = await response.json()
      message = validationMessage(body.detail || body) || message
      code = body.code || ''
    } catch { /* preserve fallback */ }
    // An anonymous startup probe is expected and must not cancel signup navigation.
    if (response.status === 401 && options.credentials !== 'omit' && path !== '/auth/me/') {
      message = 'Your session has expired. Please sign in again.'
      window.dispatchEvent(new CustomEvent('enter-auth-expired'))
    }
    else if (response.status === 429 && !code) message = 'Too many requests. Please wait a moment and try again.'
    else if (response.status >= 500 && !code) message = 'Enter is temporarily unavailable. Your information was not lost. Please try again.'
    const retryAfter = response.headers.get('Retry-After')
    const retryAfterMs = retryAfter ? (/^\d+(\.\d+)?$/.test(retryAfter) ? Number(retryAfter) * 1000 : Date.parse(retryAfter) - Date.now()) : 0
    throw new ApiError(message, response.status, code || (response.status === 401 ? 'auth_expired' : ''), Number.isFinite(retryAfterMs) ? Math.max(0, retryAfterMs) : 0)
  }
  if (response.status === 204) return undefined as T
  if (binary) return response.blob() as Promise<T>
  const result = await response.json()
  if (method === 'POST') {
    if (path === '/hiring/enquiries/') trackSuccess('hiring_enquiry')
    if (path === '/candidate/resumes/') trackSuccess('resume_submission')
    if (path === '/opportunities/applications/' && response.status === 201) trackSuccess('job_application')
    if (path === '/auth/signup/' && typeof options.body === 'string' && JSON.parse(options.body).role === 'candidate') trackSuccess('candidate_registration')
    if (path === '/candidate/profile/submit/' && typeof options.body === 'string' && JSON.parse(options.body).talent_network === true) trackSuccess('talent_network_submission')
  }
  if (method === 'PUT' && path === '/candidate/role-watch/' && typeof options.body === 'string' && JSON.parse(options.body).enabled === true) trackSuccess('matching_job_alert_subscription')
  return result as T
}

export const api = {
  publishedOpportunities: () => request<unknown>('/opportunities/published/', {credentials: 'omit', cache: 'no-store'}),
  previewOpportunity: (reference: string) => request<{job: unknown; preview: boolean}>(`/opportunities/preview/${encodeURIComponent(reference)}/`),
  googleConfig: () => request<{ enabled: boolean; simple_signup?: boolean; signup_notice?: { text: string; version: string; challenge: string; terms_url: string; privacy_url: string } }>('/auth/google/config/', { cache: 'no-store' }),
  googleStart: (next = '/', notice?: { challenge: string; version: string }) => request<{ url: string }>('/auth/google/start/', { method: 'POST', body: JSON.stringify({ next, notice_challenge: notice?.challenge, notice_version: notice?.version }) }),
  googlePending: () => request<{ stage: 'signup' | 'link' | 'confirm_link'; email: string; full_name: string; signup_available?: boolean; account_issue?: {code:string;detail:string}|null }>('/auth/google/pending/', { cache: 'no-store' }),
  googleComplete: (body: Record<string, unknown>) => request<SignupResponse>('/auth/google/complete/', { method: 'POST', body: JSON.stringify(body) }),
  googleLinkStart: (email: string, password: string, next = '/') => request<{ url: string }>('/auth/google/link/start/', { method: 'POST', body: JSON.stringify({ email, password, next }) }),
  googleLinkConfirm: () => request<AuthPayload>('/auth/google/link/confirm/', { method: 'POST', body: JSON.stringify({ confirm: true }) }),
  googleReauth: (action: 'delete_account' | 'confirm_resume') => request<{ url: string }>('/auth/google/reauth/', { method: 'POST', body: JSON.stringify({ action }) }),
  opportunityRecommendations: () => request<{matches:{opportunity_id:string;score:number;reasons:string[];cautions:string[];relevant:boolean}[]}>('/candidate/recommendations/'),
  talentNetwork: () => request<import('./components/TalentNetwork').NetworkState>('/candidate/talent-network/'),
  updateTalentNetwork: (value:import('./components/TalentNetwork').NetworkState) => request<import('./components/TalentNetwork').NetworkState>('/candidate/talent-network/', {method:'PUT',body:JSON.stringify(value)}),
  startResumeReview: () => request<ResumeReview>('/candidate/resume-reviews/',{method:'POST',body:'{}'}),
  resumeReviewStatus: (id:number) => request<ResumeReview>(`/candidate/resume-reviews/${id}/`),
  improveResume: (id:number,consent_version:string) => request<ResumeReview>(`/candidate/resume-reviews/${id}/improve/`,{method:'POST',body:JSON.stringify({consent:true,consent_version})}),
  previewResumeReview: (id:number,decisions:ResumeReview['decisions']) => request<ResumeReview>(`/candidate/resume-reviews/${id}/preview/`,{method:'POST',body:JSON.stringify({decisions})}),
  downloadResumeReview: (id:number) => request<Blob>(`/candidate/resume-reviews/${id}/download/`,{},true),
  resumeDraft: () => request<{resume_id:number;content:string;original_name:string}>('/candidate/formatted-resume/'),
  formatResume: (resume_id:number, content:string) => request<Blob>('/candidate/formatted-resume/', {method:'POST',body:JSON.stringify({resume_id,content})}, true),
  candidateResumeFeedback: () => request<{ready:boolean;suggestions:string[];strengths?:string[];basis?:string}>('/candidate/resume-feedback/'),
  candidateRoleWatch: () => request<{enabled:boolean;channel:string;initial_matches?:number;alerts:{opportunity_id:string;created_at:string}[]}>('/candidate/role-watch/'),
  setCandidateRoleWatch: (enabled:boolean) => request<{enabled:boolean;channel:string;initial_matches?:number;alerts:{opportunity_id:string;created_at:string}[]}>('/candidate/role-watch/',{method:'PUT',body:JSON.stringify({enabled})}),
  opportunityApplications: () => request<{id:number; opportunity_id:string; created_at:string}[]>('/opportunities/applications/'),
  applyOpportunity: (opportunity_id: string, note: string) => request<{detail:string}>(
    '/opportunities/applications/', {method: 'POST', body: JSON.stringify({opportunity_id, note})},
  ),
  submitCareerApplication: (body: FormData) => request<{ id: number; detail: string }>(
    '/careers/applications/', { method: 'POST', body },
  ),
  checkHiringAttachment: (body: FormData) => request<{ detail: string }>('/hiring/enquiries/?check_attachment=1', { method: 'POST', body }),
  submitHiringEnquiry: (body: FormData) => request<{ id: number; detail: string }>(
    '/hiring/enquiries/', { method: 'POST', body },
  ),
  submitEmployeeTransitionEnquiry: (body: FormData) => request<{ id: number; detail: string }>(
    '/support/employee-transition/', { method: 'POST', body },
  ),
  legalStatus: () => request<{ accepted: Partial<Record<'age' | 'terms', boolean>>; versions: Partial<Record<'age' | 'terms', string>> }>('/candidate/legal/accept/', { cache: 'no-store' }),
  // Public publication must remain readable even when a saved session has expired.
  legalDocuments: () => request<{ enabled: boolean; documents?: LegalDocuments }>('/legal/documents/', { cache: 'no-store', credentials: 'omit' }),
  acceptLegal: (body: Record<string, unknown>) => request('/candidate/legal/accept/', { method: 'POST', body: JSON.stringify(body) }),
  resumePreview: (id: number) => request<DocumentPreview>(`/candidate/resumes/${id}/preview/`, { cache: 'no-store' }),
  reviewResume: (id: number, fields: string[], profile_updated_at: string, keep_pending = false) => request<Candidate>(`/candidate/resumes/${id}/review/`, { method: 'POST', body: JSON.stringify({ fields, profile_updated_at, keep_pending }) }),
  resumeDocument: (id: number) => request<Blob>(`/resumes/${id}/download/`, { cache: 'no-store' }, true),
  me: () => request<User>('/auth/me/'),
  signup: (body: Record<string, unknown>) => request<SignupResponse>('/auth/signup/', { method: 'POST', body: JSON.stringify(body) }),
  login: (body: { email: string; password: string }) => request<AuthPayload>('/auth/login/', { method: 'POST', body: JSON.stringify(body) }),
  verifyEmail: (token: string) => request<AuthPayload>('/auth/verify-email/', { method: 'POST', body: JSON.stringify({ token }) }),
  resendVerification: (email: string) => request<{ detail: string }>('/auth/resend-verification/', { method: 'POST', body: JSON.stringify({ email }) }),
  requestPasswordReset: (email: string) => request<{ detail: string }>('/auth/password-reset/request/', { method: 'POST', body: JSON.stringify({ email }) }),
  confirmPasswordReset: (token: string, password: string) => request<{ detail: string; role?: 'candidate' | 'recruiter' }>('/auth/password-reset/confirm/', { method: 'POST', body: JSON.stringify({ token, password }) }),
  logout: () => request<void>('/auth/logout/', { method: 'POST' }),
  deleteCandidateAccount: (password: string, confirmation: string) => request<void>('/candidate/account/', { method: 'DELETE', body: JSON.stringify({ password, confirmation }) }),
  resumeCandidateVisibility: (visibility: 'approved_recruiters' | 'matching_roles') => request<Candidate>('/candidate/visibility/resume/', { method: 'POST', body: JSON.stringify({ visibility, confirmed: true }) }),
  updateEmployment: (id: number, body: CareerRolePatch) => request<Candidate>(`/candidate/work-experiences/${id}/`, { method: 'PATCH', body: JSON.stringify(body) }),
  confirmResumeOwnership: (id: number, version: number, password: string) => request<Candidate>(`/candidate/resumes/${id}/confirm-ownership/`, { method: 'POST', body: JSON.stringify({ version, password, confirmation: true }) }),
  candidateProfile: (signal?: AbortSignal) => request<Candidate>('/candidate/profile/', { signal }),
  resumeStatus: (signal?: AbortSignal) => request<{ resume: Pick<Resume, 'id' | 'processing_status' | 'processing_stage' | 'scan_status' | 'processing_error' | 'can_retry'> | null; worker_available: boolean }>('/candidate/resume-status/', { signal, cache: 'no-store' }),
  updateCandidate: (body: Partial<Candidate>) => request<Candidate>('/candidate/profile/', { method: 'PATCH', body: JSON.stringify(body) }),
  uploadCandidatePhoto: (file: File) => { const body = new FormData(); body.append('file', file); return request<Candidate>('/candidate/photo/', { method: 'POST', body }) },
  candidatePhoto: () => request<Blob>('/candidate/photo/', { cache: 'no-store' }, true),
  removeCandidatePhoto: () => request<Candidate>('/candidate/photo/', { method: 'DELETE' }),
  submitCandidate: (consent: boolean, submissionVersion?: string, desiredRole?: string, talentNetwork = false, resumeProcessingVersion?: string) => request<Candidate>('/candidate/profile/submit/', { method: 'POST', body: JSON.stringify({ consent, submission_accepted: consent, submission_version: submissionVersion, ...(resumeProcessingVersion ? { resume_processing_version: resumeProcessingVersion } : {}), ...(desiredRole !== undefined ? { desired_role: desiredRole } : {}), ...(talentNetwork ? { talent_network: true } : {}) }) }),
  uploadResume: async (file: File, aiConsent?: { version: string }) => { const prepared = await prepareResumeUpload(file); const body = new FormData(); body.append('file', prepared); body.append('resume_ai_accepted', String(Boolean(aiConsent))); if (aiConsent) body.append('resume_ai_version', aiConsent.version); return request<Candidate>('/candidate/resumes/', { method: 'POST', body }) },
  retryResume: (id: number) => request<Candidate>(`/candidate/resumes/${id}/retry/`, { method: 'POST' }),
  searches: () => request<Search[]>('/searches/'),
  createSearch: (query: string, project?: number, engineering?: import('./EvidenceSearch').EngineeringSaved, sourceRole?: number) => request<Search>('/searches/', { method: 'POST', body: JSON.stringify({ query, project, engineering, ...(sourceRole?{source_role:sourceRole}:{}) }) }),
  answerSearch: (id: number, answer: string) => request<Search>(`/searches/${id}/answer/`, { method: 'POST', body: JSON.stringify({ answer }) }),
  results: (id: number, filters = '') => request<{ count: number; results: SearchResult[]; search: Search }>(`/searches/${id}/results/${filters}`),
  candidate: (id: number) => request<Candidate>(`/candidates/${id}/`),
  setStatus: (id: number, status: string, reason = '', note = '') => request(`/candidates/${id}/status/`, { method: 'PUT', body: JSON.stringify({ status, reason, note }) }),
  clearStatus: (id: number) => request<void>(`/candidates/${id}/status/`, { method: 'DELETE' }),
  compare: (candidate_ids: number[]) => request<Candidate[]>('/candidates/compare/', { method: 'POST', body: JSON.stringify({ candidate_ids }) }),
  notifications: () => request<Notification[]>('/notifications/'),
  markNotificationRead: (id: number) => request<void>(`/notifications/${id}/read/`, { method: 'POST' }),
  projects: () => request<Project[]>('/projects/'),
  createProject: (name: string, description = '') => request<Project>('/projects/', { method: 'POST', body: JSON.stringify({ name, description }) }),
  project: (id: number) => request<ProjectDetail>(`/projects/${id}/`),
  addCandidateToProject: (projectId: number, candidateId: number) => request(`/projects/${projectId}/candidates/`, { method: 'POST', body: JSON.stringify({ candidate_id: candidateId }) }),
  removeCandidateFromProject: (projectId: number, candidateId: number) => request<void>(`/projects/${projectId}/candidates/${candidateId}/`, { method: 'DELETE' }),
}

export const intelligenceRequest = request
