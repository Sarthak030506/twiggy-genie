import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, followOrder, getOrders } from './api.ts'
import { isOnTheWay, mergeOrders, orderText } from './orderCard.ts'
import type { Order } from './types.ts'

export const RETRY_AFTER = 3000 // milliseconds

/**
 * The Orders that have a card, which move by themselves. This is a hook and not part of the card,
 * because the panel is drawn twice, and each Order needs only one stream.
 */
export function useOrders() {
  const [orders, setOrders] = useState<Order[]>([])
  const [lost, setLost] = useState<string[]>([]) // the Orders whose connection dropped
  const [news, setNews] = useState('') // for screen readers
  const [changes, setChanges] = useState(0) // counts each new Order Status
  const [failures, setFailures] = useState(0) // how often loading the Orders failed in a row
  const streams = useRef(new Map<string, AbortController>()) // by order_id

  // useCallback, so that an effect of the page can depend on it without running again.
  const loadOrders = useCallback(async () => {
    try {
      const loaded = await getOrders()
      setOrders((shown) => mergeOrders(shown, loaded))
      setFailures(0)
    } catch {
      setFailures((count) => count + 1)
    }
  }, [])

  // The chat works without the cards, so nothing is said. They are loaded again in a moment.
  useEffect(() => {
    if (failures === 0) return
    const timer = setTimeout(() => void loadOrders(), RETRY_AFTER)
    return () => clearTimeout(timer)
  }, [failures, loadOrders])

  function updateOrder(changed: Order) {
    setOrders((shown) =>
      shown.map((order) => {
        // An event that was already on its way must not undo a cancel.
        const same = order.order_id === changed.order_id && order.status !== 'CANCELLED'
        return same ? changed : order
      }),
    )
  }

  // Starts a stream for each Order that has none yet. The others go on.
  useEffect(() => {
    async function follow(orderId: string, signal: AbortSignal) {
      let seen: Order | null = null
      while (!signal.aborted) {
        try {
          for await (const event of await followOrder(orderId, signal)) {
            updateOrder(event)
            setLost((ids) => ids.filter((id) => id !== orderId))
            // The first one counts too, unless nothing has happened yet: the chat may have been
            // loaded just before it.
            if (event.status !== (seen?.status ?? 'PLACED')) setChanges((count) => count + 1)
            // Not the first one, or opening the page would read out every Order.
            if (seen && event.status !== seen.status) setNews(orderText(event))
            seen = event
          }
        } catch (error) {
          const status = error instanceof ApiError ? error.status : 0
          // After a 401 the login page is about to open. After a 404 there is nothing to follow.
          if (status === 401 || status === 404) return
        }
        if (signal.aborted || (seen && !isOnTheWay(seen))) return
        // The connection dropped. The stream only reads, so opening it again is safe.
        setLost((ids) => (ids.includes(orderId) ? ids : [...ids, orderId]))
        await new Promise((resolve) => setTimeout(resolve, RETRY_AFTER))
      }
    }

    for (const { order_id } of orders) {
      if (streams.current.has(order_id)) continue
      const controller = new AbortController()
      streams.current.set(order_id, controller)
      void follow(order_id, controller.signal)
    }
  }, [orders])

  // Closes them all when the Customer leaves the page.
  useEffect(() => {
    const open = streams.current
    return () => {
      for (const controller of open.values()) controller.abort()
      open.clear()
    }
  }, [])

  return { orders, lost, news, changes, loadOrders, updateOrder }
}
