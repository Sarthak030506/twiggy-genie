// What an Order Preview card may offer. This is not a Guardrail: the server checks everything again.

import type { Cart, ChatItem, OrderPreview, ToolResult } from './types.ts'

export type CardState = 'live' | 'ask_high_value' | 'used' | 'cart_changed' | 'expired'

/** The Order Preview in the answer to a preview_order call. Null if the call was refused. */
export function readPreview(name: string | undefined, result: ToolResult): OrderPreview | null {
  const value = result.result
  if (name !== 'preview_order' || typeof value !== 'object' || value === null) return null
  return 'confirmation_id' in value ? (value as OrderPreview) : null
}

/**
 * Worked out from the items each time and never stored, so it is also right after a refresh.
 * `callId` is the preview_order call whose card is drawn.
 */
export function cardState(items: ChatItem[], callId: string, cart: Cart, now: Date): CardState {
  let preview: OrderPreview | null = null
  let state: CardState = 'used'
  const names = new Map<string, string>() // call_id -> the Tool's name
  const askedToPlace = new Map<string, unknown>() // call_id -> the Confirmation ID it sent

  for (const item of items) {
    if (item.type === 'tool_call') {
      names.set(item.call_id, item.name)
      if (item.name === 'place_order') askedToPlace.set(item.call_id, item.arguments.confirmation_id)
    } else if (item.type === 'customer_message') {
      state = 'used' // the Customer has answered, or gone on to something else
    } else if (item.type === 'tool_result') {
      const found = readPreview(names.get(item.call_id), item)
      if (found && preview) return 'used' // there is a newer one
      if (found && item.call_id === callId) {
        preview = found
        state = 'live'
      }
      if (preview && askedToPlace.get(item.call_id) === preview.confirmation_id) {
        if (isHighValueRefusal(item)) state = 'ask_high_value'
        else if (state === 'ask_high_value') state = 'used'
      }
    }
  }

  if (!preview || state === 'used') return 'used'
  if (now >= new Date(preview.expires_at)) return 'expired'
  if (!matches(cart, preview)) return 'cart_changed'
  return state
}

function isHighValueRefusal({ result }: ToolResult): boolean {
  return typeof result === 'object' && result?.reason_code === 'HIGH_VALUE_NOT_ACKNOWLEDGED'
}

/** The same comparison as the server's, which refuses the Order with CART_CHANGED. */
function matches(cart: Cart, preview: OrderPreview): boolean {
  return (
    cart.items.length === preview.items.length &&
    preview.items.every((agreed) =>
      cart.items.some(
        (item) =>
          item.dish_id === agreed.dish_id &&
          item.name === agreed.name &&
          item.unit_price === agreed.unit_price &&
          item.quantity === agreed.quantity,
      ),
    )
  )
}
