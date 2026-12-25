import { useState } from 'react'

/** Text to paste somewhere else, with a button that copies it. */
export default function CopyBlock({ label, text }: { label: string; text: string }) {
  const [message, setMessage] = useState('')

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(text)
      setMessage('Copied.')
    } catch {
      setMessage('Your browser did not allow this. Select the text and copy it.')
    }
  }

  return (
    <div className="mt-3">
      <pre
        aria-label={label}
        className="rounded-t-md bg-shade p-4 text-sm whitespace-pre-wrap wrap-anywhere"
      >
        {text}
      </pre>
      <div className="flex items-center gap-3 rounded-b-md border-t border-line bg-shade px-4 py-2">
        <button
          type="button"
          className="button-quiet"
          aria-label={`Copy ${label}`}
          onClick={() => void handleCopy()}
        >
          Copy
        </button>
        <p role="status" className="text-sm">
          {message}
        </p>
      </div>
    </div>
  )
}
