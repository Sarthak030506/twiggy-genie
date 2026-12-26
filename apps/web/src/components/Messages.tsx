import { Fragment } from 'react'
import Markdown from 'react-markdown'
import { findOrderId } from '../orderCard.ts'
import { cardState, readPreview } from '../orderPreview.ts'
import type { Cart, ChatItem, ToolResult } from '../types.ts'
import OrderCard from './OrderCard.tsx'
import OrderPreviewCard from './OrderPreviewCard.tsx'
import TraceLine from './TraceLine.tsx'

// Everything else, such as a link or an image, is shown as its plain text. A Restaurant's
// Description can carry instructions, and a model could repeat a link from one.
const ALLOWED = ['p', 'strong', 'em', 'ul', 'ol', 'li', 'br']

type Props = {
  items: ChatItem[]
  cart: Cart
  now: Date
  running: boolean
  onSend: (text: string) => void
}

export default function Messages({ items, cart, now, running, onSend }: Props) {
  const results = new Map<string, ToolResult>()
  for (const item of items) if (item.type === 'tool_result') results.set(item.call_id, item)

  // While text arrives or a Tool runs, the page already shows that Genie is working.
  const last = items.at(-1)
  const thinking = running && last?.type !== 'text' && last?.type !== 'tool_call'

  return (
    <div className="flex flex-col">
      {items.map((item, index) => {
        // Items are only ever added at the end, so the index is a safe key.
        switch (item.type) {
          case 'customer_message':
            return (
              <p
                key={index}
                className="mt-6 mb-3 max-w-[85%] self-end rounded-lg bg-shade px-4 py-2 whitespace-pre-wrap wrap-anywhere"
              >
                <span className="sr-only">You: </span>
                {item.text}
              </p>
            )
          case 'text':
            return (
              <div key={index} className="reply my-3">
                <Markdown allowedElements={ALLOWED} unwrapDisallowed>
                  {item.text}
                </Markdown>
              </div>
            )
          case 'tool_call': {
            // Once the Turn is over, a call without a result will never get one.
            const unfinished: ToolResult = { ...item, type: 'tool_result', result: null, refused: false }
            const result = results.get(item.call_id) ?? (running ? undefined : unfinished)
            const preview = result ? readPreview(item.name, result) : null
            const orderId = findOrderId(items, item.call_id)
            return (
              <Fragment key={index}>
                <TraceLine call={item} result={result} />
                {preview && (
                  <OrderPreviewCard
                    preview={preview}
                    state={cardState(items, item.call_id, cart, now)}
                    running={running}
                    onSend={onSend}
                  />
                )}
                {/* The key gives another Order a new card, and not the old one with its last state. */}
                {orderId && <OrderCard key={orderId} orderId={orderId} />}
              </Fragment>
            )
          }
          case 'tool_result':
            return null // shown with its call
          case 'order_update':
            return null
        }
      })}
      {thinking && <p className="animate-pulse py-1 text-sm text-ink-soft">Genie is thinking…</p>}
    </div>
  )
}
