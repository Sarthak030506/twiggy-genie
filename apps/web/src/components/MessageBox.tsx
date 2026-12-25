import { useState, type FormEvent, type KeyboardEvent } from 'react'

type Props = {
  /** Gives false if the message did not reach Genie. */
  onSend: (text: string) => Promise<boolean>
  disabled: boolean
}

export default function MessageBox({ onSend, disabled }: Props) {
  const [text, setText] = useState('')

  async function send() {
    const message = text.trim()
    if (!message || disabled) return
    setText('')
    const sent = await onSend(message)
    // Put it back, unless the Customer has started to write something else.
    if (!sent) setText((current) => current || message)
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    void send()
  }

  function handleKeyDown(event: KeyboardEvent) {
    // While a Hindi keyboard is still composing a word, Enter only accepts the word.
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      void send()
    }
  }

  return (
    <form onSubmit={handleSubmit} className="flex items-end gap-2">
      <label htmlFor="message" className="sr-only">
        Message to Genie
      </label>
      <textarea
        id="message"
        name="message"
        rows={1}
        autoComplete="off"
        enterKeyHint="send"
        placeholder="What do you feel like eating?"
        // field-sizing makes the box grow with its text.
        className="input max-h-36 field-sizing-content resize-none"
        value={text}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={handleKeyDown}
      />
      <button type="submit" className="button-quiet" disabled={disabled || text.trim() === ''}>
        Send
      </button>
    </form>
  )
}
