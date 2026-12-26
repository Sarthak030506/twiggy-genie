// What an Order Card shows, and under which Tool call it stands.

import type { ChatItem, OrderStatus, ToolResult } from './types.ts'

/**
 * The Order whose card stands under the place_order call `callId`. Null if there is no card there:
 * each Order has one, under the first call that returned it.
 */
export function findOrderId(items: ChatItem[], callId: string): string | null {
  const placeCalls = new Set<string>()
  const shown = new Set<string>() // the Orders that already have a card
  for (const item of items) {
    if (item.type === 'tool_call' && item.name === 'place_order') placeCalls.add(item.call_id)
    if (item.type !== 'tool_result' || !placeCalls.has(item.call_id)) continue
    const orderId = readOrderId(item)
    if (item.call_id === callId) return orderId && !shown.has(orderId) ? orderId : null
    if (orderId) shown.add(orderId)
  }
  return null
}

/** Only a placed Order and the refusal CONFIRMATION_USED carry an order_id. */
function readOrderId({ result }: ToolResult): string | null {
  if (typeof result !== 'object' || typeof result?.order_id !== 'string') return null
  return result.order_id
}

const MESSAGES: Record<OrderStatus, string> = {
  PLACED: 'Order placed',
  ACCEPTED: 'The Restaurant accepted it',
  PREPARING: 'Your food is being cooked',
  OUT_FOR_DELIVERY: 'Out for delivery',
  DELIVERED: 'Delivered. Enjoy your food!',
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

/**
 * One step for each Order Status. The server does not say how far a cancelled Order had come. With
 * null, for an Order that has not loaded, every step is still to come.
 */
export function orderSteps(status: OrderStatus | null): Step[] {
  const statuses: OrderStatus[] = status === 'CANCELLED' ? ['PLACED', 'CANCELLED'] : IN_ORDER
  const current = status ? statuses.indexOf(status) : -1
  return statuses.map((one, index) => {
    const state = index < current ? 'reached' : index === current ? 'current' : 'to_come'
    return { message: MESSAGES[one], state }
  })
}
