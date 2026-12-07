import { Globe2 } from 'lucide-react'
function LinkedInIcon() {
  return <svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M5.2 8.3A1.85 1.85 0 1 0 5.2 4.6a1.85 1.85 0 0 0 0 3.7ZM3.6 9.8h3.2V20H3.6V9.8ZM9 9.8h3.1v1.5h.05c.44-.82 1.5-1.7 3.1-1.7 3.3 0 3.9 2.18 3.9 5V20H16v-4.75c0-1.13-.02-2.58-1.58-2.58-1.58 0-1.82 1.23-1.82 2.5V20H9V9.8Z" /></svg>
}

export default function CandidateFooter() {
  return <footer className="cp-footer" aria-label="Candidate footer">
    <div className="cp-footer-row">
      <img src="/enter-wordmark.svg" alt="ENTER" />
      <div className="cp-connect">
        <strong>Connect with us</strong>
        <div>
          <a className="cp-footer-icon" href="https://www.linkedin.com/company/enterrecruitment/posts/?feedView=all" target="_blank" rel="noopener noreferrer" aria-label="ENTER Recruitment on LinkedIn"><LinkedInIcon /></a>
          <a className="cp-footer-icon" href="https://www.enterrecruitment.com/" target="_blank" rel="noopener noreferrer" aria-label="ENTER Recruitment website"><Globe2 aria-hidden="true" /></a>
        </div>
      </div>
    </div>
  </footer>
}
