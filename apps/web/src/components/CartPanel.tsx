import { useRef, useState } from 'react'
import { errorText, setCartItem } from '../api.ts'
import { rupees } from '../format.ts'
import { reasonText } from '../trace.ts'
import type { Cart, CartItem } from '../types.ts'

const MAX_QUANTITY = 50 // of one Dish; the server refuses more

type Props = {
  cart: Cart
  /** True while Genie answers. It could otherwise preview a Cart that is changing. */
  locked: boolean
  onChange: (cart: Cart) => void
}

export default function CartPanel({ cart, locked, onChange }: Props) {
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const heading = useRef<HTMLHeadingElement>(null)

  async function setQuantity(item: CartItem, quantity: number) {
    if (busy || locked) return
    setBusy(true)
    setNotice('')
    try {
      onChange(await setCartItem(item.dish_id, quantity))
      // The button that was pressed is gone, so the keyboard would start from the top of the page.
      if (quantity === 0) heading.current?.focus()
    } catch (error) {
      setNotice(errorText(error))
    }
    setBusy(false)
  }

  return (
    <section>
      <h2 ref={heading} tabIndex={-1} className="text-xl font-bold outline-none">
        Cart
      </h2>
      {cart.items.length === 0 ? (
        <p className="mt-2 text-ink-soft">
          Nothing here yet. Tell Genie what you feel like eating, and it adds Dishes for you.
        </p>
      ) : (
        <>
          <p className="text-ink-soft">from {cart.restaurant_name}</p>
          <ul className="mt-3 divide-y divide-line border-y border-line">
            {cart.items.map((item) => (
              <CartRow
                key={item.dish_id}
                item={item}
                locked={busy || locked}
                onQuantity={(quantity) => void setQuantity(item, quantity)}
              />
            ))}
          </ul>
          <p className="mt-3 flex items-baseline justify-between text-lg font-bold">
            Total <span className="tabular-nums">{rupees(cart.total)}</span>
          </p>
          <p className="text-sm text-ink-soft">Arrives in about {cart.eta_minutes} min</p>
        </>
      )}
      <p className="mt-3 text-sm text-ink-soft">
        {locked && cart.items.length > 0 && 'You can change the Cart when Genie has answered.'}
      </p>
      <p role="alert" className={notice ? 'notice mt-3' : ''}>
        {notice}
      </p>
    </section>
  )
}

type RowProps = { item: CartItem; locked: boolean; onQuantity: (quantity: number) => void }

// aria-disabled and not disabled: a disabled button would lose the keyboard's place each time the
// Cart is saved. setQuantity ignores the clicks.
function CartRow({ item, locked, onQuantity }: RowProps) {
  return (
    <li className="py-3">
      <div className="flex justify-between gap-3">
        <span className="min-w-0 wrap-anywhere">{item.name}</span>
        <span className="shrink-0 text-ink-soft tabular-nums">{rupees(item.unit_price)} each</span>
      </div>
      {item.reason_code && (
        <p className="mt-1 text-sm text-stop">
          Cannot be ordered: {reasonText(item.reason_code)}. Remove it to go on.
        </p>
      )}
      <div className="mt-2 flex items-center justify-between">
        {item.reason_code ? (
          <span>{item.quantity} in the Cart</span>
        ) : (
          <div className="flex items-center">
            <button
              type="button"
              className="button-step"
              aria-label={`One less ${item.name}`}
              aria-disabled={locked}
              disabled={item.quantity === 1}
              onClick={() => onQuantity(item.quantity - 1)}
            >
              −
            </button>
            <span className="w-10 text-center font-semibold tabular-nums">{item.quantity}</span>
            <button
              type="button"
              className="button-step"
              aria-label={`One more ${item.name}`}
              aria-disabled={locked}
              disabled={item.quantity === MAX_QUANTITY}
              onClick={() => onQuantity(item.quantity + 1)}
            >
              +
            </button>
          </div>
        )}
        <button
          type="button"
          className="min-h-11 px-2 font-semibold hover:text-stop aria-disabled:opacity-60"
          aria-label={`Remove ${item.name}`}
          aria-disabled={locked}
          onClick={() => onQuantity(0)}
        >
          Remove
        </button>
      </div>
    </li>
  )
}
