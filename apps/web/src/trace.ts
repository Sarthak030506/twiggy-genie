// The Tool trace in plain words: one line for each Tool that Genie called.

import { countDishes, plural, rupees } from './format.ts'
import type { Cart, ToolCall, ToolResult } from './types.ts'

// Why something was refused. Each one fits after a colon.
const REASONS: Record<string, string> = {
  ALLERGEN_BLOCKED: 'this Dish contains an Allergen on your Profile',
  DIET_BLOCKED: 'this Dish does not fit your Diet',
  RESTAURANT_CLOSED: 'the Restaurant is closed',
  OUTSIDE_CITY: 'the Restaurant is not in your city',
  DIFFERENT_RESTAURANT: 'your Cart holds Dishes from another Restaurant',
  EMPTY_CART: 'the Cart is empty',
  CONFIRMATION_INVALID: 'there was no Order Preview to agree to',
  CONFIRMATION_USED: 'this Order Preview was already ordered',
  CONFIRMATION_EXPIRED: 'the Order Preview has expired',
  ADDRESS_CHANGED: 'your Address changed after the Order Preview',
  CART_CHANGED: 'the Cart changed after the Order Preview',
  HIGH_VALUE_NOT_ACKNOWLEDGED: 'a total above Rs 2,000 needs a second yes from you',
  TOO_LATE_TO_CANCEL: 'the Restaurant has started cooking',
  UNKNOWN_RESTAURANT: 'there is no such Restaurant',
  UNKNOWN_DISH: 'there is no such Dish',
  UNKNOWN_ORDER: 'there is no such Order',
  PREVIEW_NOT_SEEN: 'you have not answered the Order Preview yet',
  HIGH_VALUE_NOT_ASKED: 'you have not been asked about the high total yet',
}

export function reasonText(reasonCode: unknown): string {
  return REASONS[String(reasonCode)] ?? 'the server refused it'
}

const STATUSES: Record<string, string> = {
  PLACED: 'placed',
  ACCEPTED: 'accepted by the Restaurant',
  PREPARING: 'being cooked',
  OUT_FOR_DELIVERY: 'out for delivery',
  DELIVERED: 'delivered',
  CANCELLED: 'cancelled',
}

// For each Tool: while it runs, and when it was refused.
const WORDS: Record<string, { running: string; refused: string }> = {
  search_restaurants: { running: 'Searching for Dishes', refused: 'Could not search' },
  get_menu: { running: 'Reading a menu', refused: 'Could not read the menu' },
  add_to_cart: { running: 'Changing the Cart', refused: 'Dish not added' },
  view_cart: { running: 'Looking at the Cart', refused: 'Could not read the Cart' },
  preview_order: { running: 'Preparing an Order Preview', refused: 'No Order Preview' },
  place_order: { running: 'Placing the Order', refused: 'Not ordered' },
  track_order: { running: 'Checking your Orders', refused: 'Could not find the Order' },
  cancel_order: { running: 'Cancelling the Order', refused: 'Not cancelled' },
}

/** `result` is undefined while the Tool is still running. */
export function traceLine(call: ToolCall, result: ToolResult | undefined): string {
  const words = WORDS[call.name] ?? { running: 'Using a Tool', refused: 'Refused' }
  const running =
    call.name === 'search_restaurants' ? `Searching for ${describeSearch(call)}` : words.running
  if (!result) return `${running}…`
  // A mistake in the call gives only a text, or nothing at all.
  if (typeof result.result !== 'object' || result.result === null) {
    return `${running}: this did not work`
  }
  if (result.refused) return `${words.refused}: ${reasonText(result.result.reason_code)}`
  return describeResult(call, result.result) ?? running
}

function describeResult(call: ToolCall, result: Record<string, unknown>): string | null {
  switch (call.name) {
    case 'search_restaurants':
      return `Searched for ${describeSearch(call)}: ${describeMatches(result)}`
    case 'get_menu': {
      const dishes = result.dishes as unknown[]
      return `Read the menu of ${result.name}: ${plural(dishes.length, 'Dish', 'Dishes')}`
    }
    case 'add_to_cart': {
      const item = (result as Cart).items.find((item) => item.dish_id === call.arguments.dish_id)
      return item ? `Put ${item.quantity} × ${item.name} in the Cart` : 'Removed a Dish from the Cart'
    }
    case 'view_cart': {
      const cart = result as Cart
      if (cart.items.length === 0) return 'Looked at the Cart: it is empty'
      return `Looked at the Cart: ${countDishes(cart.items)}, ${rupees(cart.total)}`
    }
    case 'preview_order':
      return `Prepared an Order Preview: ${rupees(result.total as number)}`
    case 'place_order':
      return `Placed the Order: ${rupees(result.total as number)}, arriving in about ${result.eta_minutes} min`
    case 'track_order': {
      const orders = result.orders as { restaurant_name: string; status: string }[]
      if (orders.length === 0) return 'Checked your Orders: there are none yet'
      const parts = orders.map((order) => `${order.restaurant_name}, ${STATUSES[order.status]}`)
      return `Checked your Orders: ${parts.join('; ')}`
    }
    case 'cancel_order':
      return `Cancelled the Order from ${result.restaurant_name}`
    default:
      return null
  }
}

/** The filters in words, such as "spicy veg Dishes under Rs 300". */
function describeSearch({ arguments: filters }: ToolCall): string {
  const words: string[] = []
  if (Number(filters.min_spice) >= 3) words.push('spicy')
  else if (typeof filters.max_spice === 'number' && filters.max_spice <= 2) words.push('mild')
  if (filters.veg_only) words.push('veg')
  if (filters.cuisine) words.push(String(filters.cuisine))
  words.push(filters.dish_name ? `“${filters.dish_name}”` : 'Dishes')
  if (filters.restaurant_name) words.push(`at “${filters.restaurant_name}”`)
  if (typeof filters.max_price === 'number') words.push(`under ${rupees(filters.max_price)}`)
  if (filters.min_rating) words.push(`rated ${filters.min_rating} or more`)
  if (filters.max_eta_minutes) words.push(`within ${filters.max_eta_minutes} min`)
  return words.join(' ')
}

function describeMatches(result: Record<string, unknown>): string {
  const found = result.total_restaurants as number
  const text = found === 0 ? 'nothing found' : plural(found, 'Restaurant', 'Restaurants')
  // How many matching Dishes the Guardrails hid, for each Reason Code.
  const counts = Object.values(result.hidden as Record<string, number>)
  const hidden = counts.reduce((sum, count) => sum + count, 0)
  if (hidden === 0) return text
  return `${text}, without ${plural(hidden, 'Dish', 'Dishes')} you cannot order`
}
