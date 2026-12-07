export function opportunityLocations(value: string) {
  return value.split(/\s*[/,]\s*/).map(place => place.trim()).filter(Boolean)
}

export function opportunityIndustry(role: { title: string; description?: string }) {
  const text = `${role.title} ${role.description || ''}`
  if (/\b(?:healthtech|healthcare|health tech)\b/i.test(text)) return 'Healthcare & healthtech'
  if (/\bfintech\b/i.test(text)) return 'Fintech'
  if (/\b(?:e-commerce|ecommerce)\b/i.test(text)) return 'E-commerce'
  if (/\bSaaS\b/.test(text)) return 'SaaS'
  return 'Not specified'
}

// 26 is the All position. Match the published interval, not a guessed seniority band.
export function matchesOpportunityExperience(value: string, years: number) {
  if (years === 26) return true
  const range = value.match(/^(\d+(?:\.\d+)?)\s*[–—-]\s*(\d+(?:\.\d+)?)/)
  if (range) return years >= Number(range[1]) && years <= Number(range[2])
  const minimum = value.match(/^(\d+(?:\.\d+)?)\s*\+/)
  if (minimum) return years >= Number(minimum[1])
  const exact = value.match(/^(\d+(?:\.\d+)?)\s+years?\b/i)
  return Boolean(exact && years === Number(exact[1]))
}
