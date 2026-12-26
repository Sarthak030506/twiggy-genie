// Speech in and out, both by the browser itself. docs/DECISIONS.md, "Voice ordering".

const LANGUAGE = 'en-IN'

// TypeScript does not know the browser's SpeechRecognition, so this is the part used here.
type Recognition = {
  lang: string
  interimResults: boolean
  onresult: (event: { results: SpeechRecognitionResultList }) => void
  onerror: (event: { error: string }) => void
  onend: () => void
  start: () => void
  stop: () => void
  abort: () => void
}
type SpeechWindow = {
  SpeechRecognition?: new () => Recognition
  webkitSpeechRecognition?: new () => Recognition // its name in Chrome, Edge and Safari
}

function findRecognition() {
  const { SpeechRecognition, webkitSpeechRecognition } = window as SpeechWindow
  return SpeechRecognition ?? webkitSpeechRecognition
}

/** False in Firefox, for example. */
export const canListen = () => findRecognition() !== undefined

type Listener = {
  onHeard: (text: string) => void // everything heard so far, again and again
  /** Always called once, also after `cancel`. `problem` is '' if nothing went wrong. */
  onEnd: (end: { problem: string; cancelled: boolean }) => void
}

export type Listening = {
  finish: () => void // ends early and keeps what was heard
  cancel: () => void // ends early, and nothing more is heard
}

/** Listens until the Customer stops talking. */
export function listen({ onHeard, onEnd }: Listener): Listening {
  const recognition = new (findRecognition()!)()
  let problem = ''
  let cancelled = false
  recognition.lang = LANGUAGE
  recognition.interimResults = true // gives the words while they are spoken, and corrects them later
  recognition.onresult = ({ results }) => {
    if (!cancelled) onHeard(Array.from(results, (result) => result[0].transcript).join(''))
  }
  recognition.onerror = ({ error }) => {
    if (!cancelled) problem = listenProblem(error) // a cancel is an error to the browser
  }
  // The browser always calls this last, also after an error.
  recognition.onend = () => onEnd({ problem, cancelled })
  recognition.start()
  return {
    finish: () => recognition.stop(),
    cancel: () => {
      cancelled = true
      recognition.abort()
    },
  }
}

/** The words for an error code of the browser's speech recognition. */
export function listenProblem(code: string): string {
  switch (code) {
    case 'no-speech':
      return 'I heard nothing, so I stopped listening. Tap the microphone to talk again.'
    case 'not-allowed':
      return 'The microphone is blocked. Allow it for this site in your browser, or type your message.'
    case 'audio-capture':
      return 'No microphone was found. You can type your message.'
    default:
      return 'Your browser could not turn speech into text. Try again, or type your message.'
  }
}

// Kept here because Chrome can forget an utterance that nothing refers to, and then never says that
// it ended.
let utterances: SpeechSynthesisUtterance[] = []

/** Reads a reply aloud. `onEnd` is called after the last word, or if the browser cannot speak. */
export function speak(reply: string, onEnd: () => void): void {
  if (!('speechSynthesis' in window)) return onEnd()
  // One utterance for each sentence: Chrome stops in the middle of a long one.
  utterances = toSentences(reply).map((sentence) => new SpeechSynthesisUtterance(sentence))
  const last = utterances.at(-1)
  if (!last) return onEnd()
  last.onend = onEnd
  last.onerror = onEnd
  for (const utterance of utterances) {
    utterance.lang = LANGUAGE
    speechSynthesis.speak(utterance) // waits for the ones before it
  }
}

export function stopSpeaking(): void {
  for (const utterance of utterances) utterance.onend = utterance.onerror = null
  utterances = []
  if ('speechSynthesis' in window) speechSynthesis.cancel()
}

/** A reply as it should sound: without Markdown, and with prices and times in words. */
export function toSentences(reply: string): string[] {
  return reply
    .replace(/^\s*(?:[-*+•]|#+|\d+\.)\s+/gm, '') // the mark of a list or a heading
    .replace(/[*_`]|\p{Extended_Pictographic}|\u{FE0F}/gu, '') // bold, italics and emojis
    .replace(/(?:Rs\.?|₹)\s*(\d+(?:,\d+)*(?:\.\d+)?)/g, '$1 rupees')
    .replace(/(\d)\s*min\b/g, '$1 minutes')
    .replace(/(\d)\s*[×x]\s/g, '$1 ')
    .split(/\n+|(?<=[.!?])\s+/)
    .map((sentence) => sentence.trim())
    .filter((sentence) => sentence !== '')
}
