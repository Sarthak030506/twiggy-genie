import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import {
  ApiError,
  errorText,
  getCart,
  getConversation,
  getConversationId,
  getProfile,
  isTrial,
  logOut,
  saveConversationId,
  sendMessage,
} from '../api.ts'
import CartPanel from '../components/CartPanel.tsx'
import MessageBox from '../components/MessageBox.tsx'
import Messages from '../components/Messages.tsx'
import { countDishes, rupees } from '../format.ts'
import type { Cart, ChatItem, Profile, StreamEvent } from '../types.ts'
import { describeProfile } from '../words.ts'

const EXAMPLES = [
  'Something spicy under Rs 300',
  'A light lunch that arrives quickly',
  'Biryani for two',
]

type Loaded = { profile: Profile; cart: Cart; items: ChatItem[] }

/** Everything the page shows, as the server has it. */
async function loadChat(): Promise<Loaded> {
  const [profile, cart, items] = await Promise.all([getProfile(), getCart(), loadItems()])
  return { profile, cart, items }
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
  const [cart, setCart] = useState<Cart | null>(null) // null until the page has loaded
  const [items, setItems] = useState<ChatItem[]>([])
  const [running, setRunning] = useState(false) // a Turn is running
  const [notice, setNotice] = useState('')
  const [loadFailed, setLoadFailed] = useState(false) // the page may not match the server
  const [now, setNow] = useState(() => new Date()) // decides when an Order Preview has expired
  const [announcement, setAnnouncement] = useState('') // for screen readers

  const cartDialog = useRef<HTMLDialogElement>(null) // the Cart on a phone
  const scroller = useRef<HTMLDivElement>(null)
  const following = useRef(true) // false once the Customer has scrolled up

  function show(chat: Loaded) {
    setProfile(chat.profile)
    setCart(chat.cart)
    setItems(chat.items)
    setLoadFailed(false)
  }

  function showLoadError(error: unknown) {
    setNotice(errorText(error))
    setLoadFailed(true)
  }

  useEffect(() => {
    let left = false // an answer that comes after the page was left is ignored
    loadChat().then(
      (chat) => !left && show(chat),
      (error) => !left && showLoadError(error),
    )
    return () => {
      left = true
    }
  }, [])

  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 10_000)
    return () => clearInterval(timer)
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
      showLoadError(error)
    }
  }

  async function refreshCart() {
    try {
      setCart(await getCart())
    } catch (error) {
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
      const status = error instanceof ApiError ? error.status : 0
      if (status === 404) await reload('This chat is no longer there. Send again to start a new one.')
      // Another tab can have a Turn running, whose messages this one does not have.
      if (status === 409) await reload('Genie is still answering. Send again in a moment.')
      setRunning(false)
      return false
    }

    let ended = false
    let reply = ''
    const changesCart = new Set<string>() // the call_ids of Tool calls that change the Cart
    for await (const event of events) {
      if (event.type === 'conversation') saveConversationId(event.conversation_id)
      else if (event.type === 'done') ended = true
      else if (event.type === 'error') {
        ended = true
        setNotice(event.message)
      } else {
        if (event.type === 'text') reply += event.text
        if (event.type === 'tool_call' && ['add_to_cart', 'place_order'].includes(event.name)) {
          changesCart.add(event.call_id)
        }
        // Before the result is shown, so that an Order Preview never meets an old Cart.
        if (event.type === 'tool_result' && changesCart.has(event.call_id)) await refreshCart()
        setItems((current) => addItem(current, event))
      }
    }
    // Never sent again by itself: an Order may already have been placed.
    if (ended) setAnnouncement(reply.replaceAll('*', ''))
    else await reload('The connection dropped. This is what Genie finished.')
    setRunning(false)
    return true
  }

  function handleCardSend(text: string) {
    // The button disappears, so the keyboard would start from the top of the page.
    scroller.current?.focus()
    void send(text)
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
          {profile && describeProfile(profile)}
          {!profile && (loadFailed ? 'Your Profile could not be loaded.' : 'Loading your Profile…')}
        </p>
      </header>

      <div className="flex min-h-0 flex-1">
        <main className="flex min-w-0 flex-1 flex-col">
          <div
            ref={scroller}
            onScroll={handleScroll}
            tabIndex={-1}
            className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 outline-none"
          >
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
              {cart && items.length === 0 && <Welcome onSend={send} disabled={running} />}
              {cart && (
                <Messages
                  items={items}
                  cart={cart}
                  now={now}
                  running={running}
                  onSend={handleCardSend}
                />
              )}
              <p role="alert" className={notice ? 'notice mt-4' : ''}>
                {notice}
              </p>
              {loadFailed && (
                <button type="button" className="button-quiet mt-3" onClick={() => void reload('')}>
                  Load the chat again
                </button>
              )}
            </div>
          </div>
          {cart && (
            <button
              type="button"
              className="flex min-h-11 items-center justify-between border-t border-line bg-shade px-4 font-semibold lg:hidden"
              onClick={() => cartDialog.current?.showModal()}
            >
              <span className="tabular-nums">
                {cart.items.length === 0
                  ? 'Your Cart is empty'
                  : `${countDishes(cart.items)}, ${rupees(cart.total)}`}
              </span>
              <span className="text-brinjal underline underline-offset-4">Open Cart</span>
            </button>
          )}
          <div className="border-t border-line px-4 py-3">
            <div className="mx-auto max-w-[65ch]">
              <MessageBox onSend={send} disabled={running || !cart} />
            </div>
          </div>
          <p aria-live="polite" className="sr-only">
            {announcement}
          </p>
        </main>

        {/* The same panel twice: beside the chat on a laptop, and in a dialog on a phone. */}
        {cart && (
          <>
            <aside className="hidden w-88 shrink-0 overflow-y-auto border-l border-line bg-surface p-5 lg:block">
              <CartPanel cart={cart} locked={running} onChange={setCart} />
            </aside>
            <dialog ref={cartDialog} aria-label="Cart" className="cart-dialog">
              <CartPanel cart={cart} locked={running} onChange={setCart} />
              <form method="dialog" className="mt-5">
                <button type="submit" className="button-quiet w-full">
                  Back to the chat
                </button>
              </form>
            </dialog>
          </>
        )}
      </div>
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
