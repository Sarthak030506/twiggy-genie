import { rupees } from '../format.ts'
import type { CardState } from '../orderPreview.ts'
import type { OrderPreview } from '../types.ts'

type Props = {
  preview: OrderPreview
  state: CardState // from cardState, which says when each one applies
  running: boolean
  onSend: (text: string) => void
}

/** Its buttons only send a chat message, so there is one way to an Order: through Genie. */
export default function OrderPreviewCard({ preview, state, running, onSend }: Props) {
  const open = state === 'live' || state === 'ask_high_value'
  const total = rupees(preview.total)

  return (
    <section
      aria-label="Order Preview"
      className={`my-3 rounded-lg border-2 bg-surface p-4 sm:p-5 ${open ? 'border-brinjal' : 'border-line'}`}
    >
      <h2 className="text-sm font-semibold text-ink-soft">Order Preview</h2>
      <p className="text-xl font-bold wrap-anywhere">{preview.restaurant_name}</p>

      <ul className="mt-3 grid gap-2">
        {preview.items.map((item) => (
          <li key={item.dish_id} className="flex items-baseline gap-2">
            <span className="shrink-0 font-semibold tabular-nums">{item.quantity} ×</span>
            <span className="min-w-0 wrap-anywhere">{item.name}</span>
            <span aria-hidden="true" className="min-w-4 flex-1 border-b-2 border-dotted border-line" />
            <span className="shrink-0 tabular-nums">{rupees(item.unit_price)} each</span>
          </li>
        ))}
      </ul>

      <p className="mt-3 flex items-baseline justify-between border-t border-line pt-3 text-xl font-bold">
        Total <span className="tabular-nums">{total}</span>
      </p>
      <p className="mt-1 wrap-anywhere">
        To {preview.address}, in about {preview.eta_minutes} min
      </p>

      {open &&
        preview.warnings.map((warning) => (
          <p key={warning.code} className="mt-3 rounded-md bg-warn-soft px-3 py-2 text-warn">
            {warning.message}
          </p>
        ))}

      {state === 'live' && (
        <button
          type="button"
          className="button-main mt-4 w-full"
          disabled={running}
          onClick={() => onSend('Yes, place the order')}
        >
          Place order
        </button>
      )}

      {state === 'ask_high_value' && (
        <>
          <p className="mt-4">This is a high total, so Genie needs a second yes from you.</p>
          <button
            type="button"
            className="button-main mt-3 w-full"
            disabled={running}
            onClick={() => onSend(`Yes, order for ${total}`)}
          >
            Yes, order for {total}
          </button>
        </>
      )}

      {(state === 'cart_changed' || state === 'expired') && (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
          <p>
            {state === 'expired'
              ? 'This Order Preview has expired.'
              : 'The Cart changed after this Order Preview.'}
          </p>
          <button
            type="button"
            className="button-quiet"
            disabled={running}
            onClick={() => onSend('Preview the order again')}
          >
            Preview again
          </button>
        </div>
      )}
    </section>
  )
}
