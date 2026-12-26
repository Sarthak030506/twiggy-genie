// The shapes the backend sends. docs/design/genie.md, section 4, describes the events.

export type Diet = 'veg' | 'eggetarian' | 'jain' | 'nonveg'

export type Allergen = 'dairy' | 'gluten' | 'soy' | 'peanut' | 'tree_nut' | 'egg' | 'shellfish'

export type Profile = {
  address: { city: string; text: string }
  diet: Diet
  allergens: Allergen[]
  budget: number | null
}

/** What the Customer types. The Profile gives it back as one text. */
export type NewAddress = { city: string; area: string; street: string }

export type CartItem = {
  dish_id: string
  name: string
  unit_price: number
  quantity: number
  reason_code: string | null // set if the Dish became blocked after it was added
}

export type Cart = {
  restaurant_name: string | null
  items: CartItem[]
  total: number
  eta_minutes: number | null
}

export type OrderPreview = {
  confirmation_id: string
  expires_at: string
  restaurant_name: string
  items: { dish_id: string; name: string; unit_price: number; quantity: number }[]
  address: string
  total: number
  eta_minutes: number
  warnings: { code: string; message: string }[]
}

export type OrderStatus =
  | 'PLACED'
  | 'ACCEPTED'
  | 'PREPARING'
  | 'OUT_FOR_DELIVERY'
  | 'DELIVERED'
  | 'CANCELLED'

/** A placed Order. The server also sends its items, address, ETA and times, which the card does not show. */
export type Order = {
  order_id: string
  status: OrderStatus
  restaurant_name: string
  total: number
}

/** The only event of an Order's own stream. */
export type OrderEvent = { type: 'order' } & Order

type Text = { type: 'text'; text: string }

export type ToolCall = {
  type: 'tool_call'
  call_id: string
  name: string
  arguments: Record<string, unknown>
}

export type ToolResult = {
  type: 'tool_result'
  call_id: string
  result: Record<string, unknown> | string | null // a mistake in the call gives only a text
  refused: boolean
}

/** That an Order reached an Order Status. Only a loaded Conversation has these, not the stream. */
export type OrderUpdate = {
  type: 'order_update'
  order_id: string
  restaurant_name: string
  status: OrderStatus
  at: string
}

/** One thing in a Conversation. */
export type ChatItem =
  | { type: 'customer_message'; text: string }
  | Text
  | ToolCall
  | ToolResult
  | OrderUpdate

/** One row of the list of old chats. */
export type ConversationSummary = {
  conversation_id: string
  first_message: string // at most 100 characters
  last_message_at: string
}

/** The events of a Turn. */
export type StreamEvent =
  | { type: 'conversation'; conversation_id: string }
  | Text
  | ToolCall
  | ToolResult
  | { type: 'done'; input_tokens: number; output_tokens: number; seconds: number; cost: number | null }
  | { type: 'error'; message: string }
