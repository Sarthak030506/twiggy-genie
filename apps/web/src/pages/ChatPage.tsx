import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import {
  ApiError,
  errorText,
  getCart,
  getConversation,
  getConversationId,
  getProfile,
  isTrial,
  saveConversationId,
  sendMessage,
} from '../api.ts'
import CartPanel from '../components/CartPanel.tsx'
import Header from '../components/Header.tsx'
import MessageBox, { type MessageBoxHandle } from '../components/MessageBox.tsx'
import Messages from '../components/Messages.tsx'
import OrderCard from '../components/OrderCard.tsx'
import { barText } from '../orderCard.ts'
import { speak, stopSpeaking } from '../speech.ts'
import type { Cart, ChatItem, Profile, StreamEvent } from '../types.ts'
import { RETRY_AFTER, useOrders } from '../useOrders.ts'
import { describeProfile } from '../words.ts'

const EXAMPLES = [
  'Something spicy under Rs 300',
  'A light lunch that arrives quickly',
  'Biryani for two',
]

// The Turn that is running. It is kept outside the page, because it goes on when the Customer opens
// another page of the site. Stopping it could cut off an Order.
let currentTurn: Promise<boolean> | null = null

type Loaded = { profile: Profile; cart: Cart; id: string | null; items: ChatItem[] }

/** Everything the page shows, as the server has it. `id` is the Conversation, null for a new one. */
async function loadChat(id: string | null): Promise<Loaded> {
  const [profile, cart, items] = await Promise.all([getProfile(), getCart(), loadItems(id)])
  // If it no longer exists, the next message starts a new one.
  return { profile, cart, id: items ? id : null, items: items ?? [] }
}

/** Null if there is no such Conversation. */
async function loadItems(id: string | null): Promise<ChatItem[] | null> {
  if (!id) return null
  try {
    return await getConversation(id)
  } catch (error) {
    if (!(error instanceof ApiError && error.status === 404)) throw error
    if (getConversationId() === id) saveConversationId(null)
    return null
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
  const [profile, setProfile] = useState<Profile | null>(null)
  const [cart, setCart] = useState<Cart | null>(null) // null until the page has loaded
  const [items, setItems] = useState<ChatItem[]>([])
  const [running, setRunning] = useState(false) // a Turn is running
  const [notice, setNotice] = useState('')
  const [loadFailed, setLoadFailed] = useState(false) // the page may not match the server
  const [now, setNow] = useState(() => new Date()) // decides when an Order Preview has expired
  const [announcement, setAnnouncement] = useState('') // for screen readers
  const [speaking, setSpeaking] = useState(false) // a reply is read aloud
  const { orders, lost, news, changes, loadOrders, updateOrder } = useOrders()
  const shownChanges = useRef(0) // how many of `changes` the chat already shows
  const [retries, setRetries] = useState(0) // of loading the chat again after a change

  // The Conversation on this page. The saved id only says which one to load first: all tabs share it,
  // so another tab can change it.
  const shownId = useRef<string | null>(null)
  const panelDialog = useRef<HTMLDialogElement>(null) // the Orders and the Cart on a phone
  const dialogCart = useRef<HTMLDivElement>(null) // the Cart in it
  const scroller = useRef<HTMLDivElement>(null)
  const messageBox = useRef<MessageBoxHandle>(null)
  const onPage = useRef(true) // false once the page was left, while its Turn can still be running
  const following = useRef(true) // false once the Customer has scrolled up

  function show(chat: Loaded) {
    shownId.current = chat.id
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
    Promise.resolve(currentTurn)
      .then(() => {
        shownId.current = getConversationId() // already here, so that a failed load can be repeated
        if (!left) void loadOrders()
        return loadChat(shownId.current)
      })
      .then(
        (chat) => !left && show(chat),
        (error) => !left && showLoadError(error),
      )
    return () => {
      left = true
    }
  }, [loadOrders])

  useEffect(() => {
    onPage.current = true // StrictMode runs this twice in development
    return () => {
      onPage.current = false
      stopSpeaking()
    }
  }, [])

  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 10_000)
    return () => clearInterval(timer)
  }, [])

  // An Order has a new Order Status: the chat is loaded again, now with its Order Update. During a
  // Turn this waits, and runs when `running` changes. It also waits for the first load of the page,
  // which could otherwise end later and put back an older chat.
  const loaded = cart !== null
  useEffect(() => {
    if (!loaded || running || changes === shownChanges.current) return
    let outdated = false // there is a newer change, or a Turn has started
    let timer: number | undefined
    const id = shownId.current
    loadItems(id).then(
      (newItems) => {
        // Otherwise a message that was just sent, or another chat, would be replaced.
        if (outdated || currentTurn || shownId.current !== id) return
        shownChanges.current = changes
        if (newItems) setItems(newItems)
      },
      () => {
        if (!outdated) timer = window.setTimeout(() => setRetries((n) => n + 1), RETRY_AFTER)
      },
    )
    return () => {
      outdated = true
      clearTimeout(timer)
    }
  }, [loaded, changes, running, retries])

  // Before the browser paints, so that new text does not flicker below the edge first.
  useLayoutEffect(() => {
    if (following.current) scroller.current?.scrollTo(0, scroller.current.scrollHeight)
  }, [items, running, notice])

  function handleScroll() {
    const box = scroller.current!
    following.current = box.scrollHeight - box.scrollTop - box.clientHeight < 40
  }

  async function reload(reason: string) {
    void loadOrders()
    try {
      show(await loadChat(shownId.current))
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

  /** Called only from clicks and submits: in an effect, a message would be sent twice. */
  async function send(text: string, spoken = false): Promise<boolean> {
    stopReading()
    setRunning(true)
    currentTurn = runTurn(text, spoken)
    try {
      return await currentTurn
    } finally {
      currentTurn = null
      setRunning(false)
    }
  }

  /** Gives false if the Turn did not start. */
  async function runTurn(text: string, spoken: boolean): Promise<boolean> {
    setNotice('')
    following.current = true
    setItems((current) => [...current, { type: 'customer_message', text }])

    const startedIn = shownId.current // null for a new chat
    let events: AsyncGenerator<StreamEvent>
    try {
      events = await sendMessage(text, startedIn)
    } catch (error) {
      // The Turn did not start. The message box gets its text back.
      setItems((current) => current.slice(0, -1))
      setNotice(errorText(error))
      const status = error instanceof ApiError ? error.status : 0
      if (status === 404) await reload('This chat is no longer there. Send again to start a new one.')
      // Another tab can have a Turn running, whose messages this one does not have.
      if (status === 409) await reload('Genie is still answering. Send again in a moment.')
      return false
    }

    let ended = false
    let reply = ''
    const tools = new Map<string, string>() // call_id -> the Tool's name
    for await (const event of events) {
      if (event.type === 'conversation') {
        shownId.current = event.conversation_id
        // Unless another chat was picked since, on the page "Your chats" or in another tab.
        if (getConversationId() === startedIn) saveConversationId(event.conversation_id)
      } else if (event.type === 'done') ended = true
      else if (event.type === 'error') {
        ended = true
        setNotice(event.message)
        if (spoken) reply += `\n${event.message}`
      } else {
        if (event.type === 'text') reply += event.text
        if (event.type === 'tool_call') {
          tools.set(event.call_id, event.name)
          reply += '\n' // the text before a Tool call and after it are two sentences
        }
        if (event.type === 'tool_result') {
          const tool = tools.get(event.call_id)
          if (tool === 'place_order') void loadOrders() // its card does not wait for the reply
          // Before the result is shown, so that an Order Preview never meets an old Cart.
          if (tool === 'place_order' || tool === 'add_to_cart') await refreshCart()
        }
        setItems((current) => addItem(current, event))
      }
    }
    void loadOrders() // another MCP Client may have placed one
    // Never sent again by itself: an Order may already have been placed.
    if (ended && spoken) readAloud(reply)
    else if (ended) setAnnouncement(reply.replaceAll('*', ''))
    else await reload('The connection dropped. This is what Genie finished.')
    return true
  }

  /** Reads the reply, and then listens for the next message. */
  function readAloud(reply: string) {
    if (!onPage.current) return
    setSpeaking(true)
    // Only now, or the microphone would hear Genie. If nobody answers, the browser closes it.
    speak(reply, () => {
      setSpeaking(false)
      messageBox.current?.startListening()
    })
  }

  function stopReading() {
    stopSpeaking()
    setSpeaking(false)
  }

  function handleCardSend(text: string) {
    // The button disappears, so the keyboard would start from the top of the page.
    scroller.current?.focus()
    void send(text)
  }

  function handleNewChat() {
    stopReading()
    shownId.current = null
    saveConversationId(null)
    setItems([])
    setNotice('')
  }

  function openPanel() {
    panelDialog.current?.showModal()
    // The bar said "Open Cart", and the Orders above it can fill the screen.
    if (cart && cart.items.length > 0) dialogCart.current?.scrollIntoView()
  }

  // Both are drawn twice: beside the chat on a laptop, and in a dialog on a phone.
  const orderCards = orders.map((order) => (
    <OrderCard
      key={order.order_id}
      order={order}
      connected={!lost.includes(order.order_id)}
      onCancelled={updateOrder}
    />
  ))
  const cartPanel = cart && <CartPanel cart={cart} locked={running} onChange={setCart} />
  const bar = cart && barText(orders, cart)

  return (
    <div className="flex h-dvh flex-col">
      <Header>
        <button
          type="button"
          className="button-quiet px-3"
          disabled={running || items.length === 0}
          onClick={handleNewChat}
        >
          New chat
        </button>
      </Header>

      <div className="flex min-h-0 flex-1">
        <main className="flex min-w-0 flex-1 flex-col">
          <div
            ref={scroller}
            onScroll={handleScroll}
            tabIndex={-1}
            className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 outline-none"
          >
            <div className="mx-auto max-w-[65ch] py-6">
              <h1 className="sr-only">Chat with Genie</h1>
              <p className="text-sm text-ink-soft">
                {profile && `Your Profile: ${describeProfile(profile)}.`}
                {!profile && !loadFailed && (currentTurn ? 'Genie is still answering…' : 'Loading…')}
              </p>
              {isTrial() && (
                <p className="text-sm text-ink-soft">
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
          {bar && (
            <button
              type="button"
              className="flex min-h-11 items-center justify-between gap-3 border-t border-line bg-shade px-4 text-left font-semibold lg:hidden"
              onClick={openPanel}
            >
              <span className="min-w-0 wrap-anywhere tabular-nums">{bar.text}</span>
              <span className="shrink-0 text-brinjal underline underline-offset-4">
                {bar.action}
              </span>
            </button>
          )}
          <div className="border-t border-line px-4 py-3">
            <div className="mx-auto max-w-[65ch]">
              {speaking && (
                <p className="flex items-center justify-between gap-3 pb-2 text-sm text-ink-soft">
                  Genie is speaking. Then it is your turn.
                  <button type="button" className="button-quiet" onClick={stopReading}>
                    Stop
                  </button>
                </p>
              )}
              <MessageBox
                ref={messageBox}
                onSend={send}
                onListen={stopReading}
                disabled={running || !cart}
              />
            </div>
          </div>
          <p aria-live="polite" className="sr-only">
            {announcement}
          </p>
          <p role="status" className="sr-only">
            {news}
          </p>
        </main>

        {cartPanel && (
          <>
            <aside className="hidden w-88 shrink-0 overflow-y-auto border-l border-line bg-surface p-5 lg:block">
              {orderCards}
              {cartPanel}
            </aside>
            <dialog
              ref={panelDialog}
              aria-label={orders.length > 0 ? 'Your Orders and Cart' : 'Cart'}
              className="cart-dialog"
            >
              {orderCards}
              <div ref={dialogCart}>{cartPanel}</div>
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
    <section className="mt-6">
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
