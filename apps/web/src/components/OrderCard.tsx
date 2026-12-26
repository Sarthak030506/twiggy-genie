import { useEffect, useRef, useState } from 'react'
import { ApiError, cancelOrder, errorText, followOrder } from '../api.ts'
import { rupees } from '../format.ts'
import { orderSteps, type Step } from '../orderCard.ts'
import type { Order, OrderStatus } from '../types.ts'

const RETRY_AFTER = 3000 // milliseconds

const DOTS: Record<Step['state'], string> = {
  reached: 'bg-veg border-veg',
  current: 'bg-veg border-veg ring-4 ring-veg-soft',
  to_come: 'border-edge',
}
const CANCELLED_DOT = 'bg-stop border-stop ring-4 ring-stop-soft'

/** One placed Order, which moves by itself. Its button cancels at once, and not through Genie. */
export default function OrderCard({ orderId }: { orderId: string }) {
  const [order, setOrder] = useState<Order | null>(null) // null until the first event
  const [connected, setConnected] = useState(true)
  const [cancelling, setCancelling] = useState(false)
  const [notice, setNotice] = useState('')
  const [news, setNews] = useState('') // for screen readers
  const heading = useRef<HTMLHeadingElement>(null)
  const button = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    let seen: OrderStatus | null = null

    async function follow() {
      while (!signal.aborted) {
        try {
          for await (const event of await followOrder(orderId, signal)) {
            // An event that was already on its way must not undo a cancel.
            setOrder((shown) => (shown?.status === 'CANCELLED' ? shown : event))
            setConnected(true)
            // Not the first one, or opening an old chat would read out every Order in it.
            if (seen && event.status !== seen) setNews(currentMessage(event))
            seen = event.status
          }
        } catch (error) {
          const status = error instanceof ApiError ? error.status : 0
          if (status === 401) return // the login page is about to open
          if (status === 404) return setNotice('This Order could not be found.')
        }
        if (signal.aborted || seen === 'DELIVERED' || seen === 'CANCELLED') return
        // The connection dropped. The stream only reads, so opening it again is safe.
        setConnected(false)
        await new Promise((resolve) => setTimeout(resolve, RETRY_AFTER))
      }
    }

    void follow()
    return () => controller.abort()
  }, [orderId])

  async function cancel() {
    if (cancelling) return
    setCancelling(true)
    setNotice('')
    try {
      const cancelled = await cancelOrder(orderId)
      // The button goes now, and the keyboard would start from the top of the page. Someone who is
      // already typing elsewhere is left alone.
      if (document.activeElement === button.current) heading.current?.focus()
      setOrder(cancelled)
    } catch (error) {
      setNotice(errorText(error))
    }
    setCancelling(false)
  }

  // Not a Guardrail: the server refuses a late cancel in any case.
  const canCancel = order?.status === 'PLACED' || order?.status === 'ACCEPTED'
  // Why a cancel failed. Once the food is on its way or the Order has ended, it is out of date.
  const showNotice = !order || canCancel || order.status === 'PREPARING'

  return (
    <section
      aria-label={order ? `Your Order from ${order.restaurant_name}` : 'Your Order'}
      className="my-3 rounded-lg border-2 border-line bg-surface p-4 sm:p-5"
    >
      <div className="flex justify-between gap-3 text-sm text-ink-soft">
        <h2 ref={heading} tabIndex={-1} className="font-semibold outline-none">
          Your Order
        </h2>
        {!connected && <p>Connection lost. Trying again…</p>}
      </div>
      <p className="text-xl font-bold wrap-anywhere">{order?.restaurant_name ?? 'Loading…'}</p>

      <ol className="mt-4 grid gap-3">
        {orderSteps(order?.status ?? null).map(({ message, state }) => (
          <li
            key={message}
            aria-current={state === 'current' ? 'step' : undefined}
            className={`flex items-center gap-3 ${state === 'current' ? 'font-bold' : ''} ${state === 'to_come' ? 'text-ink-soft' : ''}`}
          >
            <span
              aria-hidden="true"
              className={`size-3 shrink-0 rounded-full border-2 ${state === 'current' && order?.status === 'CANCELLED' ? CANCELLED_DOT : DOTS[state]}`}
            />
            {message}
            {state === 'to_come' && <span className="sr-only">, still to come</span>}
          </li>
        ))}
      </ol>

      <div className="mt-4 flex items-center justify-between gap-3 border-t border-line pt-3">
        {/* As high as the button, so that the chat does not jump when the button goes. */}
        <p className="flex min-h-11 items-center font-bold tabular-nums">
          {order && `Total ${rupees(order.total)}`}
        </p>
        {canCancel && (
          // aria-disabled and not disabled, which would lose the keyboard's place.
          <button
            ref={button}
            type="button"
            className="button-quiet aria-disabled:opacity-60"
            aria-disabled={cancelling}
            onClick={() => void cancel()}
          >
            {cancelling ? 'Cancelling…' : 'Cancel Order'}
          </button>
        )}
      </div>

      <p role="alert" className={showNotice && notice ? 'notice mt-3' : ''}>
        {showNotice && notice}
      </p>
      <p role="status" className="sr-only">
        {news}
      </p>
    </section>
  )
}

function currentMessage(order: Order): string {
  const step = orderSteps(order.status).find((step) => step.state === 'current')
  return `${order.restaurant_name}: ${step?.message}`
}
