// Every call to the backend, and what is kept in the browser: the Bearer Token, the current
// Conversation, and whether this is a Trial Customer.

import { readEvents } from './stream.ts'
import type {
  Allergen,
  Cart,
  ChatItem,
  ConversationSummary,
  Diet,
  NewAddress,
  Order,
  OrderEvent,
  Profile,
  StreamEvent,
} from './types.ts'

const TOKEN = 'twiggy:token'
const CONVERSATION = 'twiggy:conversation'
const TRIAL = 'twiggy:trial'

// A browser can refuse localStorage, for example in a private window. Then this keeps the values
// until the page is closed.
const memory = new Map<string, string>()

function load(key: string): string | null {
  try {
    return localStorage.getItem(key) ?? memory.get(key) ?? null
  } catch {
    return memory.get(key) ?? null
  }
}

function save(key: string, value: string | null): void {
  if (value === null) memory.delete(key)
  else memory.set(key, value)
  try {
    if (value === null) localStorage.removeItem(key)
    else localStorage.setItem(key, value)
  } catch {
    // memory has it
  }
}

export const getToken = () => load(TOKEN)
export const isTrial = () => load(TRIAL) !== null
export const getConversationId = () => load(CONVERSATION)
export const saveConversationId = (id: string | null) => save(CONVERSATION, id)

function startLogin(token: string, trial: boolean): void {
  save(TOKEN, token)
  save(TRIAL, trial ? 'yes' : null)
  save(CONVERSATION, null) // it could belong to the Customer who was here before
}

function forgetLogin(): void {
  save(TOKEN, null)
  save(TRIAL, null)
  save(CONVERSATION, null)
}

/** An answer that is not a success. `status` is 0 if there was no answer at all. */
export class ApiError extends Error {
  status: number
  fields: Record<string, string> // for a 422: the field's name and what is wrong with it

  constructor(status: number, message: string, fields: Record<string, string> = {}) {
    super(message)
    this.status = status
    this.fields = fields
  }
}

/** The words to show for anything that was thrown. */
export function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : 'Something went wrong. Please try again.'
}

async function readError(response: Response): Promise<ApiError> {
  let message = 'The server could not answer. Please try again in a moment.'
  const fields: Record<string, string> = {}
  try {
    const body = await response.json()
    if (typeof body.message === 'string') message = body.message // a refusal
    if (typeof body.detail === 'string') message = body.detail
    if (Array.isArray(body.detail)) {
      message = 'Please check what you entered.'
      // loc is the path to the field, such as ["body", "address", "area"].
      for (const problem of body.detail) fields[problem.loc.at(-1)] = problem.msg
    }
  } catch {
    // Not JSON: an error page of a server in between.
  }
  return new ApiError(response.status, message, fields)
}

async function request(
  method: string,
  path: string,
  body?: unknown,
  headers: Record<string, string> = {},
  signal?: AbortSignal,
): Promise<Response> {
  let response
  try {
    response = await fetch(path, {
      method,
      headers: { 'Content-Type': 'application/json', ...headers },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    })
  } catch {
    throw new ApiError(0, 'The server could not be reached. Check your connection and try again.')
  }
  if (!response.ok) throw await readError(response)
  return response
}

/** A request with the Bearer Token. If the token is no longer valid, it goes to the login page. */
async function requestAsCustomer(
  method: string,
  path: string,
  body?: unknown,
  signal?: AbortSignal,
): Promise<Response> {
  try {
    return await request(method, path, body, { Authorization: `Bearer ${getToken()}` }, signal)
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      forgetLogin()
      // A full page load, so nothing of this Customer stays in memory.
      window.location.replace('/login?expired=1')
    }
    throw error
  }
}

// Getting in and out

export type Signup = {
  email: string
  password: string
  address: NewAddress
  diet: Diet
  allergens: Allergen[]
  budget: number | null
}

export async function signUp(signup: Signup): Promise<void> {
  const response = await request('POST', '/api/auth/signup', signup)
  startLogin((await response.json()).token, false)
}

/** Each login gives a new Bearer Token. The website's own one is not touched. */
export async function createToken(email: string, password: string): Promise<string> {
  const response = await request('POST', '/api/auth/login', { email, password })
  return (await response.json()).token
}

export async function logIn(email: string, password: string): Promise<void> {
  startLogin(await createToken(email, password), false)
}

/** Makes a Trial Customer. This Profile shows the Guardrails at work: see design decision 6. */
export async function startTrial(): Promise<void> {
  const profile = { diet: 'veg', allergens: ['peanut'], city: 'Bengaluru', budget: 500 }
  const response = await request('POST', '/api/eval/token', profile)
  startLogin((await response.json()).token, true)
}

export async function logOut(): Promise<void> {
  try {
    await requestAsCustomer('POST', '/api/auth/logout')
  } catch {
    // If the server could not be reached, this browser still forgets the token.
  }
  forgetLogin()
  window.location.assign('/login') // a full page load, which also ends a Turn that is running
}

// The Profile and the Cart

export async function getProfile(): Promise<Profile> {
  return (await requestAsCustomer('GET', '/api/profile')).json()
}

export type ProfileChanges = {
  address?: NewAddress // left out: the Address stays as it is
  diet: Diet
  allergens: Allergen[]
  budget: number | null // null clears it
}

export async function changeProfile(changes: ProfileChanges): Promise<Profile> {
  return (await requestAsCustomer('PATCH', '/api/profile', changes)).json()
}

export async function getCart(): Promise<Cart> {
  return (await requestAsCustomer('GET', '/api/cart')).json()
}

/** `quantity` is the final number of this Dish. 0 removes it. */
export async function setCartItem(dishId: string, quantity: number): Promise<Cart> {
  const path = `/api/cart/items/${encodeURIComponent(dishId)}`
  return (await requestAsCustomer('PUT', path, { quantity })).json()
}

// A placed Order

const orderPath = (orderId: string) => `/api/orders/${encodeURIComponent(orderId)}`

/** Every Order on the way, the newest first. If none is, only the latest Order. */
export async function getOrders(): Promise<Order[]> {
  return (await requestAsCustomer('GET', '/api/orders')).json()
}

/** Gives the Order now and after each new Order Status. Aborting `signal` closes the stream. */
export async function followOrder(
  orderId: string,
  signal: AbortSignal,
): Promise<AsyncGenerator<OrderEvent>> {
  const path = `${orderPath(orderId)}/events`
  const response = await requestAsCustomer('GET', path, undefined, signal)
  return readEvents<OrderEvent>(response.body!)
}

export async function cancelOrder(orderId: string): Promise<Order> {
  return (await requestAsCustomer('POST', `${orderPath(orderId)}/cancel`)).json()
}

// Genie

/** Starts a Turn. The events arrive while Genie works. Null starts a new Conversation. */
export async function sendMessage(
  message: string,
  conversationId: string | null,
): Promise<AsyncGenerator<StreamEvent>> {
  const body = { message, conversation_id: conversationId }
  const response = await requestAsCustomer('POST', '/api/chat', body)
  return readEvents(response.body!)
}

export async function getConversation(id: string): Promise<ChatItem[]> {
  const response = await requestAsCustomer('GET', `/api/conversations/${encodeURIComponent(id)}`)
  return (await response.json()).messages
}

/** The one with the latest message comes first. */
export async function listConversations(): Promise<ConversationSummary[]> {
  return (await requestAsCustomer('GET', '/api/conversations')).json()
}
