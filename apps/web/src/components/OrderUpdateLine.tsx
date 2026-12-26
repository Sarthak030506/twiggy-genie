import { updateText } from '../orderCard.ts'
import type { OrderUpdate } from '../types.ts'

/** Looks like a line of the Tool trace, because Genie did not write it either. */
export default function OrderUpdateLine({ update }: { update: OrderUpdate }) {
  const dot = update.status === 'CANCELLED' ? 'bg-stop' : 'bg-veg'
  return (
    <p className="flex min-h-8 items-center gap-2 py-1 text-sm text-ink-soft">
      <span aria-hidden="true" className={`size-2 shrink-0 rounded-full ${dot}`} />
      <span className="min-w-0 wrap-anywhere">{updateText(update)}</span>
    </p>
  )
}
