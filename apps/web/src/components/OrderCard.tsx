import { useRef, useState } from 'react'
import { cancelOrder, errorText } from '../api.ts'
import { rupees } from '../format.ts'
import { orderSteps, type Step } from '../orderCard.ts'
import type { Order } from '../types.ts'

const DOTS: Record<Step['state'], string> = {
  reached: 'bg-veg border-veg',
  current: 'bg-veg border-veg ring-4 ring-veg-soft',
  to_come: 'border-edge',
}
const CANCELLED_DOT = 'bg-stop border-stop ring-4 ring-stop-soft'

type Props = {
  order: Order
  /** False while the page tries to open the Order's stream again. */
  connected: boolean
  onCancelled: (order: Order) => void
}

/** One placed Order. Its button cancels at once, and not through Genie. */
export default function OrderCard({ order, connected, onCancelled }: Props) {
  const [cancelling, setCancelling] = useState(false)
  const [notice, setNotice] = useState('')
  const heading = useRef<HTMLHeadingElement>(null)
  const button = useRef<HTMLButtonElement>(null)

  async function cancel() {
    if (cancelling) return
    setCancelling(true)
    setNotice('')
    try {
      const cancelled = await cancelOrder(order.order_id)
      // The button goes now, and the keyboard would start from the top of the page. Someone who is
      // already typing elsewhere is left alone.
      if (document.activeElement === button.current) heading.current?.focus()
      onCancelled(cancelled)
    } catch (error) {
      setNotice(errorText(error))
    }
    setCancelling(false)
  }

  // Not a Guardrail: the server refuses a late cancel in any case.
  const canCancel = order.status === 'PLACED' || order.status === 'ACCEPTED'
  // Why a cancel failed. Once the food is on its way or the Order has ended, it is out of date.
  const showNotice = canCancel || order.status === 'PREPARING'

  return (
    <section
      aria-label={`Your Order from ${order.restaurant_name}`}
      className="mb-5 rounded-lg border-2 border-line p-4"
    >
      <div className="flex justify-between gap-3 text-sm text-ink-soft">
        <h2 ref={heading} tabIndex={-1} className="font-semibold outline-none">
          Your Order
        </h2>
        {!connected && <p>Connection lost. Trying again…</p>}
      </div>
      <p className="text-xl font-bold wrap-anywhere">{order.restaurant_name}</p>

      <ol className="mt-4 grid gap-3">
        {orderSteps(order.status).map(({ message, state }) => (
          <li
            key={message}
            aria-current={state === 'current' ? 'step' : undefined}
            className={`flex items-center gap-3 ${state === 'current' ? 'font-bold' : ''} ${state === 'to_come' ? 'text-ink-soft' : ''}`}
          >
            <span
              aria-hidden="true"
              className={`size-3 shrink-0 rounded-full border-2 ${state === 'current' && order.status === 'CANCELLED' ? CANCELLED_DOT : DOTS[state]}`}
            />
            {message}
            {state === 'to_come' && <span className="sr-only">, still to come</span>}
          </li>
        ))}
      </ol>

      <div className="mt-4 flex items-center justify-between gap-3 border-t border-line pt-3">
        {/* As high as the button, so that the Cart below does not jump when the button goes. */}
        <p className="flex min-h-11 items-center font-bold tabular-nums">
          Total {rupees(order.total)}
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
    </section>
  )
}
