// The words of an Order Card and an Order Update, and which Orders have a card.

import { countDishes, rupees, timeOfDay } from './format.ts'
import type { Cart, Order, OrderStatus, OrderUpdate } from './types.ts'

const MESSAGES: Record<OrderStatus, string> = {
  PLACED: 'Order placed',
  ACCEPTED: 'The Restaurant accepted it',
  PREPARING: 'Your food is being cooked',
  OUT_FOR_DELIVERY: 'Out for delivery',
  DELIVERED: 'Delivered',
  CANCELLED: 'Order cancelled',
}

const IN_ORDER: OrderStatus[] = [
  'PLACED',
  'ACCEPTED',
  'PREPARING',
  'OUT_FOR_DELIVERY',
  'DELIVERED',
]

export type Step = { message: string; state: 'reached' | 'current' | 'to_come' }

/** One step for each Order Status. A cancelled Order shows only that it was placed and cancelled. */
export function orderSteps(status: OrderStatus): Step[] {
  const statuses: OrderStatus[] = status === 'CANCELLED' ? ['PLACED', 'CANCELLED'] : IN_ORDER
  const current = statuses.indexOf(status)
  return statuses.map((one, index) => {
    const state = index < current ? 'reached' : index === current ? 'current' : 'to_come'
    return { message: MESSAGES[one], state }
  })
}

export const isOnTheWay = (order: Order) =>
  order.status !== 'DELIVERED' && order.status !== 'CANCELLED'

/** The cards after the Orders were loaded again. One that has ended keeps its card, but gets no new one. */
export function mergeOrders(shown: Order[], loaded: Order[]): Order[] {
  const known = new Set(shown.map((order) => order.order_id))
  return [...loaded.filter((order) => isOnTheWay(order) && !known.has(order.order_id)), ...shown]
}

/** "Grill Cafe 59: Out for delivery" */
export function orderText(order: { restaurant_name: string; status: OrderStatus }): string {
  return `${order.restaurant_name}: ${MESSAGES[order.status]}`
}

/** The line of an Order Update in the chat. */
export function updateText(update: OrderUpdate): string {
  return `${orderText(update)} · ${timeOfDay(update.at)}`
}

/** The bar that opens the panel on a phone. A Cart with Dishes in it goes before an Order. */
export function barText(orders: Order[], cart: Cart): { text: string; action: string } {
  if (cart.items.length > 0) {
    return { text: `${countDishes(cart.items)}, ${rupees(cart.total)}`, action: 'Open Cart' }
  }
  const onTheWay = orders.filter(isOnTheWay)
  if (onTheWay.length === 0) return { text: 'Your Cart is empty', action: 'Open Cart' }
  if (onTheWay.length === 1) return { text: orderText(onTheWay[0]), action: 'Open Order' }
  return { text: `${onTheWay.length} Orders on the way`, action: 'Open Orders' }
}
