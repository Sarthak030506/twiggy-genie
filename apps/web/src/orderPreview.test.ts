import { expect, test } from 'vitest'
import { cardState } from './orderPreview.ts'
import type { Cart, ChatItem, OrderPreview } from './types.ts'

const EXPIRES = new Date('2026-12-25T10:10:00Z')
const BEFORE = new Date('2026-12-25T10:09:59Z')

const DOSA = { dish_id: 'D0001', name: 'Masala Dosa', unit_price: 1200, quantity: 2 }

const CART: Cart = {
  restaurant_name: 'Coastal Express',
  items: [{ ...DOSA, reason_code: null }],
  total: 2400,
  eta_minutes: 35,
}

const EMPTY: Cart = { restaurant_name: null, items: [], total: 0, eta_minutes: null }

function preview(callId: string, confirmationId: string): ChatItem[] {
  const result: OrderPreview = {
    confirmation_id: confirmationId,
    expires_at: EXPIRES.toISOString(),
    restaurant_name: 'Coastal Express',
    items: [DOSA],
    address: 'Bengaluru',
    total: 2400,
    eta_minutes: 35,
    warnings: [],
  }
  return [
    { type: 'tool_call', call_id: callId, name: 'preview_order', arguments: {} },
    { type: 'tool_result', call_id: callId, result, refused: false },
  ]
}

function place(callId: string, confirmationId: string, reasonCode?: string): ChatItem[] {
  const result = reasonCode ? { reason_code: reasonCode, message: '' } : { order_id: 'o1' }
  return [
    {
      type: 'tool_call',
      call_id: callId,
      name: 'place_order',
      arguments: { confirmation_id: confirmationId },
    },
    { type: 'tool_result', call_id: callId, result, refused: Boolean(reasonCode) },
  ]
}

const say = (text: string): ChatItem => ({ type: 'customer_message', text })
const reply = (text: string): ChatItem => ({ type: 'text', text })

const ASKED = [say('two dosas'), ...preview('p1', 'c1'), reply('Shall I place the Order?')]
const HIGH = [...ASKED, say('yes'), ...place('o1', 'c1', 'HIGH_VALUE_NOT_ACKNOWLEDGED')]

test('live: the newest Order Preview, before any answer', () => {
  expect(cardState(ASKED, 'p1', CART, BEFORE)).toBe('live')
})

test('used: the Customer wrote something after it', () => {
  expect(cardState([...ASKED, say('hmm')], 'p1', CART, BEFORE)).toBe('used')
})

test('used: the Order was placed', () => {
  const items = [...ASKED, say('yes'), ...place('o1', 'c1'), reply('Done')]
  expect(cardState(items, 'p1', EMPTY, BEFORE)).toBe('used')
})

test('an older card is used, and the newer one next to it is live', () => {
  const items = [...ASKED, ...preview('p2', 'c2')]
  expect(cardState(items, 'p1', CART, BEFORE)).toBe('used')
  expect(cardState(items, 'p2', CART, BEFORE)).toBe('live')
})

test('a refused preview_order is not a newer Order Preview', () => {
  const refused: ChatItem[] = [
    { type: 'tool_call', call_id: 'p2', name: 'preview_order', arguments: {} },
    { type: 'tool_result', call_id: 'p2', result: { reason_code: 'EMPTY_CART' }, refused: true },
  ]
  expect(cardState([...ASKED, ...refused], 'p1', CART, BEFORE)).toBe('live')
  expect(cardState([...ASKED, ...refused], 'p2', CART, BEFORE)).toBe('used')
})

test('ask_high_value: the first yes was refused for the amount', () => {
  expect(cardState(HIGH, 'p1', CART, BEFORE)).toBe('ask_high_value')
  expect(cardState([...HIGH, reply('Are you sure?')], 'p1', CART, BEFORE)).toBe('ask_high_value')
})

test('ask_high_value ends with the next Customer message', () => {
  expect(cardState([...HIGH, say('wait')], 'p1', CART, BEFORE)).toBe('used')
})

test('ask_high_value needs that refusal to be the last answer', () => {
  const items = [...HIGH, ...place('o2', 'c1', 'HIGH_VALUE_NOT_ASKED')]
  expect(cardState(items, 'p1', CART, BEFORE)).toBe('used')
})

test('a refusal for another Confirmation ID, or for another reason, asks nothing', () => {
  const other = place('o1', 'c9', 'HIGH_VALUE_NOT_ACKNOWLEDGED')
  expect(cardState([...ASKED, say('yes'), ...other], 'p1', CART, BEFORE)).toBe('used')
  const changed = place('o1', 'c1', 'CART_CHANGED')
  expect(cardState([...ASKED, say('yes'), ...changed], 'p1', CART, BEFORE)).toBe('used')
})

test('a place_order stopped before the Customer answered leaves the card live', () => {
  const items = [...ASKED, ...place('o1', 'c1', 'PREVIEW_NOT_SEEN')]
  expect(cardState(items, 'p1', CART, BEFORE)).toBe('live')
})

test('cart_changed: another quantity, price or Dish, or an empty Cart', () => {
  const [item] = CART.items
  const carts: Cart[] = [
    { ...CART, items: [{ ...item, quantity: 3 }] },
    { ...CART, items: [{ ...item, unit_price: 1300 }] },
    { ...CART, items: [{ ...item, dish_id: 'D0002' }] },
    { ...CART, items: [item, { ...item, dish_id: 'D0002' }] },
    EMPTY,
  ]
  for (const cart of carts) {
    expect(cardState(ASKED, 'p1', cart, BEFORE)).toBe('cart_changed')
    expect(cardState(HIGH, 'p1', cart, BEFORE)).toBe('cart_changed')
  }
})

test('expired: from the exact moment on, as on the server', () => {
  expect(cardState(ASKED, 'p1', CART, EXPIRES)).toBe('expired')
  expect(cardState(HIGH, 'p1', CART, EXPIRES)).toBe('expired')
})

test('a refresh gives the same state', () => {
  // The stream sends a reply in pieces. A saved Conversation has it whole.
  const streamed = [...HIGH, reply('Are '), reply('you '), reply('sure?')]
  const saved = JSON.parse(JSON.stringify([...HIGH, reply('Are you sure?')]))
  expect(cardState(saved, 'p1', CART, BEFORE)).toBe(cardState(streamed, 'p1', CART, BEFORE))
})

test('results that are text or null do not crash it', () => {
  const broken: ChatItem[] = [
    { type: 'tool_call', call_id: 'x', name: 'preview_order', arguments: {} },
    { type: 'tool_result', call_id: 'x', result: 'Error', refused: false },
    { type: 'tool_call', call_id: 'y', name: 'place_order', arguments: { confirmation_id: 'c1' } },
    { type: 'tool_result', call_id: 'y', result: null, refused: false },
  ]
  expect(cardState([...ASKED, ...broken], 'p1', CART, BEFORE)).toBe('live')
  expect(cardState([...ASKED, ...broken], 'x', CART, BEFORE)).toBe('used')
})
