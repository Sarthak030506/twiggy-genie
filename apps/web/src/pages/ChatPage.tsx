import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import {
  ApiError,
  errorText,
  getConversation,
  getConversationId,
  getProfile,
  isTrial,
  logOut,
  saveConversationId,
  sendMessage,
} from '../api.ts'
import MessageBox from '../components/MessageBox.tsx'
import Messages from '../components/Messages.tsx'
import type { ChatItem, Profile, StreamEvent } from '../types.ts'
import { describeProfile } from '../words.ts'

const EXAMPLES = [
  'Something spicy under Rs 300',
  'A light lunch that arrives quickly',
  'Biryani for two',
]

type Loaded = { profile: Profile; items: ChatItem[] }

/** Everything the page shows, as the server has it. */
async function loadChat(): Promise<Loaded> {
  const [profile, items] = await Promise.all([getProfile(), loadItems()])
  return { profile, items }
}

async function loadItems(): Promise<ChatItem[]> {
  const id = getConversationId()
  if (!id) return []
  try {
    return await getConversation(id)
  } catch (error) {
    if (!(error instanceof ApiError && error.status === 404)) throw error
    saveConversationId(null) // it no longer exists, so the next message starts a new one
    return []
  }
}

/** A piece of a reply is joined to the piece before it. Anything else is a new item. */
function addItem(items: ChatItem[], item: ChatItem): ChatItem[] {
  const last = items.at(-1)
  if (item.type === 'text' && last?.type === 'text') {
    return [...items.slice(0, -1), { type: 'text', text: last.text + item.text }]
  }
  return [...items, item]
}

export default function ChatPage() {
  const navigate = useNavigate()
  const [profile, setProfile] = useState<Profile | null>(null)
  const [items, setItems] = useState<ChatItem[]>([])
  const [loaded, setLoaded] = useState(false)
  const [running, setRunning] = useState(false) // a Turn is running
  const [notice, setNotice] = useState('')
  const [announcement, setAnnouncement] = useState('') // for screen readers

  const scroller = useRef<HTMLDivElement>(null)
  const following = useRef(true) // false once the Customer has scrolled up

  function show(chat: Loaded) {
    setProfile(chat.profile)
    setItems(chat.items)
    setLoaded(true)
  }

  useEffect(() => {
    let left = false // an answer that comes after the page was left is ignored
    loadChat().then(
      (chat) => !left && show(chat),
      (error) => !left && setNotice(errorText(error)),
    )
    return () => {
      left = true
    }
  }, [])

  // Before the browser paints, so that new text does not flicker below the edge first.
  useLayoutEffect(() => {
    if (following.current) scroller.current?.scrollTo(0, scroller.current.scrollHeight)
  }, [items, running, notice])

  function handleScroll() {
    const box = scroller.current!
    following.current = box.scrollHeight - box.scrollTop - box.clientHeight < 40
  }

  async function reload(reason: string) {
    try {
      show(await loadChat())
      setNotice(reason)
    } catch (error) {
      setLoaded(false)
      setNotice(errorText(error))
    }
  }

  /** Runs one Turn. Called only from clicks and submits: in an effect it would be sent twice. */
  async function send(text: string): Promise<boolean> {
    setRunning(true)
    setNotice('')
    following.current = true
    setItems((current) => [...current, { type: 'customer_message', text }])

    let events: AsyncGenerator<StreamEvent>
    try {
      events = await sendMessage(text, getConversationId())
    } catch (error) {
      // The Turn did not start. The message box gets its text back.
      setItems((current) => current.slice(0, -1))
      setNotice(errorText(error))
      setRunning(false)
      return false
    }

    let ended = false
    let reply = ''
    for await (const event of events) {
      if (event.type === 'conversation') saveConversationId(event.conversation_id)
      else if (event.type === 'done') ended = true
      else if (event.type === 'error') {
        ended = true
        setNotice(event.message)
      } else {
        if (event.type === 'text') reply += event.text
        setItems((current) => addItem(current, event))
      }
    }
    // Never sent again by itself: an Order may already have been placed.
    if (!ended) await reload('The connection dropped. This is what Genie finished.')
    setAnnouncement(reply.replaceAll('*', ''))
    setRunning(false)
    return true
  }

  function handleNewChat() {
    saveConversationId(null)
    setItems([])
    setNotice('')
  }

  async function handleLogOut() {
    await logOut()
    navigate('/login')
  }

  return (
    <div className="flex h-dvh flex-col">
      <header className="border-b border-line px-4 py-3">
        <div className="flex items-center justify-between gap-3">
          <h1 className="wordmark text-xl">Twiggy Genie</h1>
          <div className="flex items-center gap-3">
            <button
              type="button"
              className="button-quiet px-3"
              disabled={running || items.length === 0}
              onClick={handleNewChat}
            >
              New chat
            </button>
            <button
              type="button"
              className="min-h-11 font-semibold hover:text-brinjal"
              onClick={handleLogOut}
            >
              Log out
            </button>
          </div>
        </div>
        <p className="mt-1 text-sm text-ink-soft">
          {profile ? describeProfile(profile) : 'Loading your Profile…'}
        </p>
      </header>

      <main className="flex min-h-0 flex-1 flex-col">
        <div ref={scroller} onScroll={handleScroll} className="min-h-0 flex-1 overflow-y-auto px-4">
          <div className="mx-auto max-w-[65ch] py-6">
            {isTrial() && (
              <p className="mb-4 text-sm text-ink-soft">
                This is a trial.{' '}
                <Link to="/signup" className="text-link">
                  Sign up
                </Link>{' '}
                to use your own address and Diet.
              </p>
            )}
            {loaded && items.length === 0 && <Welcome onSend={send} disabled={running} />}
            <Messages items={items} running={running} />
            <p role="alert" className={notice ? 'notice mt-4' : ''}>
              {notice}
            </p>
          </div>
        </div>
        <div className="border-t border-line px-4 py-3">
          <div className="mx-auto max-w-[65ch]">
            <MessageBox onSend={send} disabled={running || !loaded} />
          </div>
        </div>
        <p aria-live="polite" className="sr-only">
          {announcement}
        </p>
      </main>
    </div>
  )
}

type WelcomeProps = { onSend: (text: string) => Promise<boolean>; disabled: boolean }

function Welcome({ onSend, disabled }: WelcomeProps) {
  return (
    <section>
      <h2 className="text-2xl font-bold">What do you feel like eating?</h2>
      <p className="mt-1">Say it in your own words, or start with one of these:</p>
      <ul className="mt-4 grid gap-2">
        {EXAMPLES.map((example) => (
          <li key={example}>
            <button
              type="button"
              className="min-h-11 text-left text-link"
              disabled={disabled}
              onClick={() => void onSend(example)}
            >
              {example}
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}
