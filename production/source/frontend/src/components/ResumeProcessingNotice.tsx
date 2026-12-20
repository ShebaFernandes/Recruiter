/** Display copy only. Published notice availability gates live wording; no AI consent is inferred. */
export const profileConfirmation = 'I confirm that I have reviewed my profile and ask ENTER to save it as submitted.'
export const processingNotice = 'Resume processing may include Gemini-assisted extraction where needed, as described in the '

export default function ResumeProcessingNotice({ text, review = false }: { text: string; review?: boolean }) {
  if (!review) return <>{text}</>
  return <>{text} {processingNotice}<a href="/privacy" target="_blank" rel="noopener noreferrer">Privacy Policy</a>.</>
}
