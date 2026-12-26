import { expect, test } from 'vitest'
import { findOrderId, orderSteps } from './orderCard.ts'
import type { ChatItem, ToolResult } from './types.ts'

function call(callId: string, name: string, result: ToolResult['result'], refused = false): ChatItem[] {
  return [
    { type: 'tool_call', call_id: callId, name, arguments: {} },
    { type: 'tool_result', call_id: callId, result, refused },
  ]
}

const place = (callId: string, orderId: string) =>
  call(callId, 'place_order', { order_id: orderId, status: 'PLACED' })

const used = (callId: string, orderId: string) =>
  call(callId, 'place_order', { reason_code: 'CONFIRMATION_USED', order_id: orderId }, true)

test('a placed Order gives its id', () => {
  expect(findOrderId(place('a', 'o1'), 'a')).toBe('o1')
})

test('CONFIRMATION_USED gives the id it carries, if the first answer was lost', () => {
  expect(findOrderId(used('a', 'o1'), 'a')).toBe('o1')
})

test('only the first call that returned an Order gives its id', () => {
  const items = [...place('a', 'o1'), ...used('b', 'o1'), ...place('c', 'o2')]
  expect(findOrderId(items, 'a')).toBe('o1')
  expect(findOrderId(items, 'b')).toBeNull()
  expect(findOrderId(items, 'c')).toBe('o2')
})

test('a refusal, a mistake in the call and a call without a result give none', () => {
  const items: ChatItem[] = [
    ...call('a', 'place_order', { reason_code: 'CART_CHANGED', message: '' }, true),
    ...call('b', 'place_order', 'confirmation_id is missing'),
    ...call('c', 'place_order', null),
    { type: 'tool_call', call_id: 'd', name: 'place_order', arguments: {} },
  ]
  for (const callId of ['a', 'b', 'c', 'd']) expect(findOrderId(items, callId)).toBeNull()
})

test('another Tool that returns an Order has no card, and does not take the place of one', () => {
  const items = [...call('a', 'cancel_order', { order_id: 'o1' }), ...place('b', 'o1')]
  expect(findOrderId(items, 'a')).toBeNull()
  expect(findOrderId(items, 'b')).toBe('o1')
})

test.each([
  ['PLACED', ['current', 'to_come', 'to_come', 'to_come', 'to_come']],
  ['ACCEPTED', ['reached', 'current', 'to_come', 'to_come', 'to_come']],
  ['PREPARING', ['reached', 'reached', 'current', 'to_come', 'to_come']],
  ['OUT_FOR_DELIVERY', ['reached', 'reached', 'reached', 'current', 'to_come']],
  ['DELIVERED', ['reached', 'reached', 'reached', 'reached', 'current']],
] as const)('the steps of an Order that is %s', (status, states) => {
  expect(orderSteps(status).map((step) => step.state)).toEqual(states)
})

test('before the Order has loaded, every step is still to come', () => {
  expect(orderSteps(null).map((step) => step.state)).toEqual(Array(5).fill('to_come'))
})

test('a cancelled Order shows only that it was placed and cancelled', () => {
  expect(orderSteps('CANCELLED')).toEqual([
    { message: 'Order placed', state: 'reached' },
    { message: 'Order cancelled', state: 'current' },
  ])
})
