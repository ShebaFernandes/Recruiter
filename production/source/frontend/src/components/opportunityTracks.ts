export const opportunityTracks = ['Engineering', 'AI & ML', 'Product & Design', 'Business & GTM', 'Founding & 0→1', 'Leadership'] as const
export type OpportunityTrack = typeof opportunityTracks[number]
type Role = { id: string; title: string; category?: string; domain?: string; skills?: readonly string[]; description?: string }
const specialties: Record<OpportunityTrack, readonly string[]> = {
 Engineering: ['Backend', 'Frontend Engineer', 'Full Stack', 'Mobile Engineer', 'DevOps/SRE', 'QA/SDET', 'Deployment/Solution Engineer', 'Security Engineer', 'Data'],
 'AI & ML': ['AI Engineer', 'ML Engineer', 'Deep Learning Engineer', 'Applied Scientist', 'Data Scientist', 'Voice AI Engineer', 'Computer Vision Engineer', 'MLOps Engineer', 'AI Evals Engineer', 'OCR/Document AI Engineer'],
 'Product & Design': ['Product Manager', 'Technical PM', 'AI Product Manager', 'Product Designer', 'Product Analyst', 'Product Lead'],
 'Founding & 0→1': ['Founding Engineer', 'Founding AI/ML Engineer', 'Founding Product', 'Founding GTM', 'Early Engineering Leader', 'Ex-Founder / Entrepreneurial Operator'],
 Leadership: ['Engineering Manager', 'Senior EM', 'Director of Engineering', 'VP Engineering', 'CTO', 'Product Leader', 'Business Leader', 'India/Country Head', 'Functional Heads'],
 'Business & GTM': ['Enterprise Sales', 'Business Development', 'Growth', 'Marketing', 'Customer Success', 'Partnerships', 'Strategy', 'Finance', 'CA', 'CS'],
}
// Reviewed assignments for the 48 published roles. Job text and publication status stay unchanged.
const reviewedAssignments: Record<string, Record<string, readonly string[]>> = {
 "backend-engineer": {
  "Engineering": [
   "Backend"
  ]
 },
 "senior-backend-engineer": {
  "Engineering": [
   "Backend"
  ]
 },
 "backend-engineer-java-distributed-systems": {
  "Engineering": [
   "Backend"
  ]
 },
 "backend-engineer-python-distributed-systems": {
  "Engineering": [
   "Backend"
  ]
 },
 "frontend-engineer-sde-iii": {
  "Engineering": [
   "Frontend Engineer"
  ]
 },
 "mobile-engineer-flutter": {
  "Engineering": [
   "Mobile Engineer"
  ]
 },
 "mobile-platform-engineer-react-native-ios": {
  "Engineering": [
   "Mobile Engineer"
  ]
 },
 "senior-sre-devops-engineer": {
  "Engineering": [
   "DevOps/SRE"
  ]
 },
 "devops-lead-cloud-infrastructure": {
  "Engineering": [
   "DevOps/SRE"
  ]
 },
 "devops-architect": {
  "Engineering": [
   "DevOps/SRE"
  ]
 },
 "security-engineer-application-cloud-ai": {
  "Engineering": [
   "Security Engineer"
  ]
 },
 "cyber-grc-lead": {
  "Engineering": [
   "Security Engineer"
  ]
 },
 "full-stack-engineer-ruby-on-rails-react": {
  "Engineering": [
   "Full Stack"
  ]
 },
 "ai-full-stack-architect": {
  "Engineering": [
   "Full Stack"
  ],
  "AI & ML": [
   "AI Engineer",
   "OCR/Document AI Engineer"
  ]
 },
 "founding-full-stack-engineer": {
  "Engineering": [
   "Full Stack"
  ],
  "Founding & 0→1": [
   "Founding Engineer"
  ]
 },
 "ai-ml-engineer": {
  "AI & ML": [
   "AI Engineer",
   "ML Engineer"
  ]
 },
 "voice-ai-engineer": {
  "AI & ML": [
   "AI Engineer",
   "Voice AI Engineer"
  ]
 },
 "ai-ml-engineer-speech-models": {
  "AI & ML": [
   "AI Engineer",
   "ML Engineer",
   "Voice AI Engineer"
  ]
 },
 "founding-ai-evals-engineer": {
  "AI & ML": [
   "AI Engineer",
   "AI Evals Engineer"
  ],
  "Founding & 0→1": [
   "Founding AI/ML Engineer"
  ]
 },
 "ai-evaluation-engineer-healthtech": {
  "AI & ML": [
   "AI Engineer",
   "AI Evals Engineer"
  ]
 },
 "ml-engineer-voice-ai": {
  "AI & ML": [
   "ML Engineer",
   "Voice AI Engineer"
  ]
 },
 "ml-engineer-signal-processing-sensor-fusion": {
  "AI & ML": [
   "ML Engineer"
  ]
 },
 "deep-learning-engineer": {
  "AI & ML": [
   "Deep Learning Engineer"
  ]
 },
 "data-scientist": {
  "AI & ML": [
   "Data Scientist"
  ]
 },
 "lead-data-scientist-recommendations": {
  "AI & ML": [
   "Data Scientist"
  ]
 },
 "lead-product-manager-consumer": {
  "Product & Design": [
   "Product Manager",
   "Product Lead"
  ]
 },
 "lead-product-manager-consumer-healthtech": {
  "Product & Design": [
   "Product Manager",
   "Product Lead"
  ]
 },
 "ai-product-manager-agentic-ai": {
  "Product & Design": [
   "Product Manager",
   "AI Product Manager"
  ]
 },
 "product-manager-internal-tools-ai-platform": {
  "Product & Design": [
   "Product Manager",
   "Technical PM"
  ]
 },
 "product-manager-ai-products": {
  "Product & Design": [
   "Product Manager",
   "AI Product Manager"
  ]
 },
 "lead-product-manager-b2b-growth": {
  "Product & Design": [
   "Product Manager",
   "Product Lead"
  ]
 },
 "product-manager-ai-powered-experiences": {
  "Product & Design": [
   "Product Manager",
   "AI Product Manager"
  ],
  "Founding & 0→1": ["Founding Product"]
 },
 "senior-product-designer-b2c": {
  "Product & Design": [
   "Product Designer"
  ]
 },
 "senior-product-designer-b2b-saas": {
  "Product & Design": [
   "Product Designer"
  ]
 },
 "product-designer-ai-products": {
  "Product & Design": [
   "Product Designer"
  ]
 },
 "senior-ai-product-designer-ux-ui": {
  "Product & Design": [
   "Product Designer"
  ]
 },
 "founding-backend-engineer": {
  "Founding & 0→1": [
   "Founding Engineer"
  ],
  "Engineering": [
   "Backend"
  ]
 },
 "senior-engineering-manager-ai-ml": {
  "Leadership": [
   "Engineering Manager",
   "Senior EM"
  ]
 },
 "engineering-manager-enterprise-saas": {
  "Leadership": [
   "Engineering Manager"
  ]
 },
 "director-of-engineering-ai-platform": {
  "Leadership": [
   "Director of Engineering"
  ]
 },
 "vp-engineering-enterprise-ai": {
  "Leadership": [
   "VP Engineering"
  ]
 },
 "vp-of-engineering-ai": {
  "Leadership": [
   "VP Engineering"
  ]
 },
 "head-of-data-ai-lending": {
  "Leadership": [
   "Functional Heads"
  ]
 },
 "head-of-ai-document-legal-ai": {
  "Leadership": [
   "Functional Heads"
  ]
 },
 "head-of-growth": {
  "Leadership": [
   "Functional Heads",
   "Business Leader"
  ],
  "Business & GTM": [
   "Growth"
  ]
 },
 "ml-lead-signal-processing-edge-ml": {
  "Leadership": [
   "Functional Heads"
  ]
 },
 "enterprise-sales-leader": {
  "Leadership": [
   "Business Leader"
  ],
  "Business & GTM": [
   "Enterprise Sales"
  ]
 },
 "enterprise-sales-b2b-technology": {
  "Business & GTM": [
   "Enterprise Sales"
  ]
 }
}
export function specialtiesForTrack(track: string): readonly string[] {
 return specialties[track as OpportunityTrack] || []
}
function primaryTrack(role: Role): OpportunityTrack {
 if (role.category === 'Leadership') return 'Leadership'
 if (/^founding|ex[ -]founder|entrepreneurial operator/i.test(role.title)) return 'Founding & 0→1'
 if (/director|^VP\b|^head\b|\bCTO\b|chief technology/i.test(role.title)) return 'Leadership'
 if (/designer|product manager|product analyst|product lead|technical pm/i.test(role.title) || ['Product', 'Product & Design', 'Design'].includes(role.category || '')) return 'Product & Design'
 if (/engineering manager|\bsenior EM\b/i.test(role.title)) return 'Leadership'
 if (role.category === 'AI & ML' || /data scientist|deep learning|machine learning|applied scientist|voice ai|computer vision|\bmlops\b|ai.*eval/i.test(role.title)) return 'AI & ML'
 if (role.category === 'Engineering' || /engineer|devops|\bSRE\b/i.test(role.title)) return 'Engineering'
 if (/\bAI\b|\bML\b/i.test(role.title)) return 'AI & ML'
 return 'Business & GTM'
}
export function matchesOpportunityTrack(role: Role, track: string): boolean {
 if (reviewedAssignments[role.id]) return Boolean(reviewedAssignments[role.id][track])
 const primary = primaryTrack(role)
 if (primary === track) return true
 if (primary === 'Founding & 0→1') {
  if (track === 'Engineering') return /engineer/i.test(role.title)
  if (track === 'AI & ML') return /\bAI\b|\bML\b/i.test(role.title)
  if (track === 'Product & Design') return /product|design/i.test(role.title)
  if (track === 'Business & GTM') return /gtm|sales|growth|marketing|business/i.test(role.title)
 }
 if (primary === 'Leadership' && track === 'Business & GTM' && /business|commercial|sales|growth|marketing|finance|customer success|partnership/i.test(role.title)) return true
 if (primary === 'Leadership' && track === 'Product & Design' && /product/i.test(role.title)) return true
 return primary === 'AI & ML' && track === 'Engineering' && /full[ -]?stack/i.test(role.title)
}
const engineeringOverrides: Record<string, string> = {
 'backend-engineer-python-distributed-systems': 'Backend',
 'backend-engineer-java-distributed-systems': 'Backend',
}
export function matchesOpportunitySpecialty(role: Role, track: string, specialty: string): boolean {
 if (!matchesOpportunityTrack(role, track) || !specialtiesForTrack(track).includes(specialty)) return false
 if (reviewedAssignments[role.id]) return reviewedAssignments[role.id][track]?.includes(specialty) || false
 const title = role.title
 const evidence = `${title} ${(role.skills || []).join(' ')} ${role.description || ''}`
 const titleRules: Record<string, RegExp> = {
  Backend: /back[ -]?end/i,
  'Frontend Engineer': /front[ -]?end|\bUI engineer/i,
  'Full Stack': /full[ -]?stack/i,
  'Mobile Engineer': /mobile|\biOS\b|android|flutter|react native/i,
  'DevOps/SRE': /devops|\bSRE\b|site reliability|infrastructure architect/i,
  'QA/SDET': /\bQA\b|\bSDET\b|quality assurance|test automation|software test/i,
  'Deployment/Solution Engineer': /deployment|solutions? engineer|solutions? architect|implementation engineer/i,
  'Security Engineer': /security|cyber|\bGRC\b|appsec/i,
  Data: /data (?:engineer|engineering|platform|infrastructure|architect)/i,
  'AI Engineer': /\bAI\b.*(?:engineer|architect)|(?:engineer|architect).*\bAI\b/i,
  'ML Engineer': /(?:\bML\b|machine learning).*engineer|engineer.*(?:\bML\b|machine learning)/i,
  'Deep Learning Engineer': /deep learning/i,
  'Applied Scientist': /applied scientist/i,
  'Data Scientist': /data scientist/i,
  'Voice AI Engineer': /voice|speech|audio/i,
  'Product Manager': /product manager/i,
  'Technical PM': /technical (?:product manager|PM)/i,
  'AI Product Manager': /\bAI\b.*product manager|product manager.*\bAI\b/i,
  'Product Designer': /product designer/i,
  'Product Analyst': /product analyst/i,
  'Product Lead': /lead product|product lead/i,
  'Founding Engineer': /founding.*engineer/i,
  'Founding AI/ML Engineer': /founding.*(?:\bAI\b|\bML\b).*engineer/i,
  'Founding Product': /founding.*product/i,
  'Founding GTM': /founding.*(?:gtm|sales|growth|marketing|business)/i,
  'Early Engineering Leader': /(?:early|founding).*(?:engineering (?:lead|manager)|CTO|VP)/i,
  'Ex-Founder / Entrepreneurial Operator': /ex[ -]founder|former founder|entrepreneurial operator/i,
  'Engineering Manager': /engineering manager|\bEM\b/i,
  'Senior EM': /senior engineering manager|senior EM/i,
  'Director of Engineering': /director.*engineering|engineering director/i,
  'VP Engineering': /\bVP\b.*engineering|vice president.*engineering/i,
  CTO: /\bCTO\b|chief technology officer/i,
  'Product Leader': /(?:head|VP|chief|director).*product|product leader/i,
  'Business Leader': /(?:head|VP|chief|director).*(?:business|commercial|sales|growth|revenue|marketing|finance|customer success|partnership)|business leader/i,
  'India/Country Head': /(?:india|country).*head|head.*(?:india|country)/i,
  'Functional Heads': /\bhead\b/i,
  'Enterprise Sales': /enterprise sales|sales|account executive/i,
  'Business Development': /business development|\bBD\b/i,
  Growth: /growth/i,
  Marketing: /marketing/i,
  'Customer Success': /customer success/i,
  Partnerships: /partnership/i,
  Strategy: /strategy|strategist/i,
  Finance: /finance|financial controller|accountant/i,
  CA: /chartered accountant|^CA$/i,
  CS: /company secretary|chartered secretary|corporate secretary|^CS$/i,
 }
 if (track === 'Engineering' && engineeringOverrides[role.id] === specialty) return true
 if (specialty === 'Computer Vision Engineer') return /computer vision/i.test(evidence)
 if (specialty === 'MLOps Engineer') return /\bMLOps\b/i.test(evidence)
 if (specialty === 'AI Evals Engineer') return /\bAI\b.*eval|eval.*\bAI\b/i.test(title)
 if (specialty === 'OCR/Document AI Engineer') return /\bOCR\b|document ai|intelligent document processing/i.test(evidence)
 return titleRules[specialty]?.test(title) || false
}
