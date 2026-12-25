import { expect, test } from 'vitest'
import { traceLine } from './trace.ts'
import type { ToolCall, ToolResult } from './types.ts'

function line(
  name: string,
  args: Record<string, unknown>,
  result?: ToolResult['result'],
  refused = false,
): string {
  const call: ToolCall = { type: 'tool_call', call_id: 'a', name, arguments: args }
  if (result === undefined) return traceLine(call, undefined)
  return traceLine(call, { type: 'tool_result', call_id: 'a', result, refused })
}

const DOSA = { dish_id: 'D0001', name: 'Masala Dosa', unit_price: 100, quantity: 2 }

test('a search says what was asked for and how much was found', () => {
  const filters = { veg_only: true, min_spice: 3, max_price: 300 }
  expect(line('search_restaurants', filters)).toBe('Searching for spicy veg Dishes under Rs 300…')
  expect(line('search_restaurants', filters, { total_restaurants: 14, hidden: {} })).toBe(
    'Searched for spicy veg Dishes under Rs 300: 14 Restaurants',
  )
  expect(
    line('search_restaurants', { dish_name: 'biryani' }, {
      total_restaurants: 1,
      hidden: { DIET_BLOCKED: 20, RESTAURANT_CLOSED: 3 },
    }),
  ).toBe('Searched for “biryani”: 1 Restaurant, without 23 Dishes you cannot order')
  expect(line('search_restaurants', {}, { total_restaurants: 0, hidden: {} })).toBe(
    'Searched for Dishes: nothing found',
  )
})

test('every other filter has words too', () => {
  const filters = {
    cuisine: 'Chinese',
    max_spice: 1,
    restaurant_name: 'Wok',
    min_rating: 4,
    max_eta_minutes: 40,
  }
  expect(line('search_restaurants', filters)).toBe(
    'Searching for mild Chinese Dishes at “Wok” rated 4 or more within 40 min…',
  )
})

test('each other Tool', () => {
  const cart = { items: [DOSA], total: 200 }
  const order = { restaurant_name: 'Udupi', total: 2400, eta_minutes: 35 }
  expect(line('get_menu', {}, { name: 'Udupi', dishes: [1, 2] })).toBe(
    'Read the menu of Udupi: 2 Dishes',
  )
  expect(line('add_to_cart', { dish_id: 'D0001' }, cart)).toBe('Put 2 × Masala Dosa in the Cart')
  expect(line('add_to_cart', { dish_id: 'D0009', quantity: 0 }, cart)).toBe(
    'Removed a Dish from the Cart',
  )
  expect(line('view_cart', {}, cart)).toBe('Looked at the Cart: 2 Dishes, Rs 200')
  expect(line('view_cart', {}, { items: [], total: 0 })).toBe('Looked at the Cart: it is empty')
  expect(line('preview_order', {}, order)).toBe('Prepared an Order Preview: Rs 2,400')
  expect(line('place_order', {}, order)).toBe(
    'Placed the Order: Rs 2,400, arriving in about 35 min',
  )
  expect(line('track_order', {}, { orders: [] })).toBe('Checked your Orders: there are none yet')
  expect(
    line('track_order', {}, { orders: [{ restaurant_name: 'Udupi', status: 'OUT_FOR_DELIVERY' }] }),
  ).toBe('Checked your Orders: Udupi, out for delivery')
  expect(line('cancel_order', {}, order)).toBe('Cancelled the Order from Udupi')
})

test('a refusal says why, without its Reason Code', () => {
  expect(line('add_to_cart', {}, { reason_code: 'ALLERGEN_BLOCKED' }, true)).toBe(
    'Dish not added: this Dish contains an Allergen on your Profile',
  )
  expect(line('place_order', {}, { reason_code: 'HIGH_VALUE_NOT_ACKNOWLEDGED' }, true)).toBe(
    'Not ordered: a total above Rs 2,000 needs a second yes from you',
  )
  expect(line('place_order', {}, { reason_code: 'SOMETHING_NEW' }, true)).toBe(
    'Not ordered: the server refused it',
  )
})

test('a result that is text or null, and an unknown Tool, do not crash it', () => {
  expect(line('view_cart', {}, 'Error')).toBe('Looking at the Cart: this did not work')
  expect(line('search_restaurants', {}, null)).toBe('Searching for Dishes: this did not work')
  expect(line('new_tool', {}, {})).toBe('Using a Tool')
})

test('one search does not change the words of the next', () => {
  line('search_restaurants', { cuisine: 'Chinese' })
  expect(line('search_restaurants', {})).toBe('Searching for Dishes…')
})
