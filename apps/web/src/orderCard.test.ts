import { expect, test } from 'vitest'
import { barText, mergeOrders, orderSteps, updateText } from './orderCard.ts'
import type { Cart, Order, OrderStatus } from './types.ts'

test.each([
  ['PLACED', ['current', 'to_come', 'to_come', 'to_come', 'to_come']],
  ['ACCEPTED', ['reached', 'current', 'to_come', 'to_come', 'to_come']],
  ['PREPARING', ['reached', 'reached', 'current', 'to_come', 'to_come']],
  ['OUT_FOR_DELIVERY', ['reached', 'reached', 'reached', 'current', 'to_come']],
  ['DELIVERED', ['reached', 'reached', 'reached', 'reached', 'current']],
] as const)('the steps of an Order that is %s', (status, states) => {
  expect(orderSteps(status).map((step) => step.state)).toEqual(states)
})

test('a cancelled Order shows only that it was placed and cancelled', () => {
  expect(orderSteps('CANCELLED')).toEqual([
    { message: 'Order placed', state: 'reached' },
    { message: 'Order cancelled', state: 'current' },
  ])
})

const order = (order_id: string, status: OrderStatus = 'PLACED'): Order => ({
  order_id,
  status,
  restaurant_name: 'Udupi',
  total: 277,
})
const ids = (orders: Order[]) => orders.map((one) => one.order_id)

test('only an Order on the way gets a card, the newest first', () => {
  expect(ids(mergeOrders([], [order('new'), order('old', 'OUT_FOR_DELIVERY')]))).toEqual(['new', 'old'])
  expect(mergeOrders([], [order('o1', 'DELIVERED')])).toEqual([])
  expect(mergeOrders([], [order('o1', 'CANCELLED')])).toEqual([])
})

test('an Order that has ended keeps the card it already has', () => {
  const shown = [order('o1', 'DELIVERED')]
  expect(mergeOrders(shown, [order('o1', 'DELIVERED')])).toEqual(shown)
  expect(ids(mergeOrders(shown, [order('o2')]))).toEqual(['o2', 'o1'])
})

test('a card already shown is not replaced, because its stream is newer', () => {
  const shown = [order('o1', 'PREPARING')]
  expect(mergeOrders(shown, [order('o1', 'ACCEPTED')])).toEqual(shown)
})

test.each([
  ['ACCEPTED', 'The Restaurant accepted it'],
  ['PREPARING', 'Your food is being cooked'],
  ['OUT_FOR_DELIVERY', 'Out for delivery'],
  ['DELIVERED', 'Delivered'],
  ['CANCELLED', 'Order cancelled'],
] as const)('the Order Update for %s', (status, message) => {
  const text = updateText({
    type: 'order_update',
    order_id: 'o1',
    restaurant_name: 'Udupi',
    status,
    at: '2026-12-27T23:52:10',
  })
  expect(text).toMatch(new RegExp(`^Udupi: ${message} · 11:52\\spm$`))
})

test('the bar on a phone', () => {
  const empty: Cart = { restaurant_name: null, items: [], total: 0, eta_minutes: null }
  const dosa = { dish_id: 'D0001', name: 'Dosa', unit_price: 343, quantity: 2, reason_code: null }
  const full: Cart = { restaurant_name: 'Udupi', items: [dosa], total: 686, eta_minutes: 40 }

  expect(barText([], empty)).toEqual({ text: 'Your Cart is empty', action: 'Open Cart' })
  expect(barText([order('o1', 'DELIVERED')], empty).action).toBe('Open Cart')
  expect(barText([order('o1', 'PREPARING')], empty)).toEqual({
    text: 'Udupi: Your food is being cooked',
    action: 'Open Order',
  })
  expect(barText([order('o1'), order('o2')], empty)).toEqual({
    text: '2 Orders on the way',
    action: 'Open Orders',
  })
  expect(barText([order('o1')], full)).toEqual({ text: '2 Dishes, Rs 686', action: 'Open Cart' })
})
