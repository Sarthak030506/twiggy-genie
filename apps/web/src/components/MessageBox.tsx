import {
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
  type Ref,
} from 'react'
import { canListen, listen, type Listening } from '../speech.ts'

/** What the page can ask of the message box. */
export type MessageBoxHandle = { startListening: () => void }

type Props = {
  ref: Ref<MessageBoxHandle>
  /** Gives false if the message did not reach Genie. */
  onSend: (text: string, spoken: boolean) => Promise<boolean>
  onListen: () => void
  disabled: boolean
}

export default function MessageBox({ ref, onSend, onListen, disabled }: Props) {
  const [text, setText] = useState('')
  const [listening, setListening] = useState(false)
  const [problem, setProblem] = useState('') // why the microphone did not work
  const microphone = useRef<Listening | null>(null) // set while it listens

  // A Turn can also start from a button in the chat. What was heard until then stays in the box.
  useEffect(() => {
    if (disabled) microphone.current?.cancel()
  }, [disabled])

  useEffect(() => () => microphone.current?.cancel(), []) // the page was left

  async function send(written: string, spoken: boolean) {
    const message = written.trim()
    if (!message || disabled) return
    microphone.current?.cancel()
    setProblem('')
    setText('')
    const sent = await onSend(message, spoken)
    // Put it back, unless the Customer has started to write something else.
    if (!sent) setText((current) => current || message)
  }

  function startListening() {
    if (disabled || microphone.current) return
    onListen()
    setProblem('')
    setListening(true)
    const before = text.trim() ? `${text.trim()} ` : '' // what was typed already is kept
    let heard = ''
    microphone.current = listen({
      onHeard: (words) => {
        heard = words
        setText(before + words)
      },
      onEnd: ({ problem, cancelled }) => {
        microphone.current = null
        setListening(false)
        setProblem(problem)
        if (heard && !problem && !cancelled) void send(before + heard, true)
      },
    })
  }

  // Lets the page open the microphone again after Genie's reply, through its `ref`.
  useImperativeHandle(ref, () => ({ startListening }))

  function handleMicrophone() {
    if (microphone.current) microphone.current.finish()
    else startListening()
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    void send(text, listening)
  }

  function handleKeyDown(event: KeyboardEvent) {
    // While a Hindi keyboard is still composing a word, Enter only accepts the word.
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      void send(text, listening)
    }
  }

  return (
    <form onSubmit={handleSubmit}>
      <p role="status" className={listening ? 'pb-2 text-sm text-ink-soft' : 'sr-only'}>
        {listening && 'Listening… Your message is sent when you stop talking.'}
      </p>
      <p role="alert" className={problem ? 'pb-2 text-sm font-semibold' : 'sr-only'}>
        {problem}
      </p>
      <div className="flex items-end gap-2">
        <label htmlFor="message" className="sr-only">
          Message to Genie
        </label>
        <textarea
          id="message"
          name="message"
          rows={1}
          autoComplete="off"
          enterKeyHint="send"
          placeholder="Message Genie"
          // field-sizing makes the box grow with its text.
          className="input max-h-36 field-sizing-content resize-none"
          value={text}
          onChange={(event) => {
            microphone.current?.cancel() // or the next word heard would replace what is typed
            setText(event.target.value)
          }}
          onKeyDown={handleKeyDown}
        />
        {canListen() && (
          <button
            type="button"
            className={`${listening ? 'button-main' : 'button-quiet'} w-11 shrink-0 px-0`}
            aria-label={listening ? 'Stop listening and send' : 'Speak your message'}
            disabled={disabled}
            onClick={handleMicrophone}
          >
            <MicrophoneIcon />
          </button>
        )}
        <button type="submit" className="button-quiet" disabled={disabled || text.trim() === ''}>
          Send
        </button>
      </div>
    </form>
  )
}

function MicrophoneIcon() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      className="size-5"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
    >
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
    </svg>
  )
}
