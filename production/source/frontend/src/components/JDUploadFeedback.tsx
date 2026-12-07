import { useState } from 'react'

export default function JDUploadFeedback({ message, failed }: { message: string; failed: boolean }) {
  const [dismissed, setDismissed] = useState(false)
  if (!message || dismissed) return null
  return failed ? <div className="jd-upload-popover" role="alert">
    <button type="button" aria-label="Dismiss document message" onClick={() => setDismissed(true)}>×</button>
    <p>{message}</p>
  </div> : <p className="jd-upload-feedback" role="status">{message}</p>
}
