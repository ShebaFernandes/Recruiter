// Only fixed event names and route labels cross this boundary. Never pass form data.
const ID = 'G-PJ40XFLG60'
type AnalyticsWindow = Window & { dataLayer?: unknown[]; gtag?: (...args: unknown[]) => void }
const win = window as AnalyticsWindow
let started = false
let previous = ''
export function consented() { try { return localStorage.getItem('enter.analytics.v1') === 'granted' } catch { return false } }
export function publicPage(path = location.pathname): string | null {
  if (['/', '/careers', '/opportunities', '/privacy', '/terms'].includes(path)) return path
  if (/^\/opportunities\/[a-z0-9-]+\/?$/.test(path)) return '/opportunities/job'
  return null
}
function start() {
  if (started || !consented()) return
  started = true
  win.dataLayer = []
  // gtag requires an Arguments object in its command queue.
  // eslint-disable-next-line prefer-rest-params
  win.gtag = function() { win.dataLayer!.push(arguments) }
  win.gtag('consent', 'default', { analytics_storage: 'granted', ad_storage: 'denied', ad_user_data: 'denied', ad_personalization: 'denied' })
  win.gtag('js', new Date())
  win.gtag('config', ID, { send_page_view: false, allow_google_signals: false, allow_ad_personalization_signals: false, page_location: 'https://enter.careers/', page_referrer: '', page_title: 'ENTER' })
  const script = document.createElement('script'); script.src = `https://www.googletagmanager.com/gtag/js?id=${ID}`; script.async = true; script.id = 'enter-ga'; document.head.append(script)
}
export function pageView() {
  Object.assign(win, { ['ga-disable-' + ID]: /^\/(admin|recruiter|auth)(\/|$)/.test(location.pathname) || !consented() })
  const sensitiveQuery = new URLSearchParams(location.search)
  const page = ['verify-email', 'reset-password', 'token', 'code'].some(key => sensitiveQuery.has(key)) ? null : publicPage()
  if (!page || !consented()) { previous = ''; return }
  start()
  const navigationKey = location.pathname
  if (previous === navigationKey) return
  previous = navigationKey
  let referrer = ''
  try { const host = new URL(document.referrer).hostname; if (/^(www\.)?(google\.[a-z.]+|linkedin.com|bing.com)$/.test(host)) referrer = `https://${host}/` } catch { /* no referrer */ }
  win.gtag?.('event', 'page_view', { page_location: 'https://enter.careers'+page, page_title: page === '/' ? 'ENTER' : page, page_referrer: referrer })
  if (page === '/opportunities/job') win.gtag?.('event', 'job_view', { page_location: 'https://enter.careers/opportunities/job', page_title: 'Job opportunity', page_referrer: '' })
}
export type BusinessEvent = 'candidate_registration' | 'resume_submission' | 'job_application' | 'talent_network_submission' | 'matching_job_alert_subscription' | 'hiring_enquiry'
export function trackSuccess(event: BusinessEvent) {
  if (!consented() || /^\/(admin|recruiter|auth)(\/|$)/.test(location.pathname)) return
  start()
  win.gtag?.('event', event, { page_location: 'https://enter.careers/candidate', page_title: 'ENTER', page_referrer: '' })
}
export function setConsent(granted: boolean) {
  try { localStorage.setItem('enter.analytics.v1', granted ? 'granted' : 'denied') } catch { return }
  if (!granted) {
    Object.assign(win, { ['ga-disable-' + ID]: true })
    win.gtag?.('consent', 'update', { analytics_storage: 'denied', ad_storage: 'denied', ad_user_data: 'denied', ad_personalization: 'denied' })
    for (const cookie of document.cookie.split(';')) { const name = cookie.split('=')[0].trim(); if (name === '_ga' || name.startsWith('_ga_')) for (const domain of ['', location.hostname, '.enter.careers']) document.cookie = `${name}=; Max-Age=0; path=/;${domain ? ' domain='+domain+';' : ''}` }
    location.reload()
  } else { pageView(); window.dispatchEvent(new Event('enter-analytics-consent')) }
}
