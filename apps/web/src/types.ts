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

/** One thing in a Conversation. The stream and a saved Conversation both give these. */
export type ChatItem = { type: 'customer_message'; text: string } | Text | ToolCall | ToolResult

/** One row of the list of old chats. */
export type ConversationSummary = {
  conversation_id: string
  first_message: string // at most 100 characters
  last_message_at: string
}

export type StreamEvent =
  | { type: 'conversation'; conversation_id: string }
  | Text
  | ToolCall
  | ToolResult
  | { type: 'done'; input_tokens: number; output_tokens: number; seconds: number; cost: number | null }
  | { type: 'error'; message: string }
