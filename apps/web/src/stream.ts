import type { StreamEvent } from './types.ts'

// The server sends something at least every 15 seconds: see readBlock.
const MAX_SILENCE = 40_000

/**
 * Turns the body of a stream into events: a Turn's, or with <OrderEvent> an Order's. The browser's
 * own EventSource cannot send a POST or a Bearer Token.
 *
 * A dropped connection ends it like a normal end, so the caller must look for the last event. A
 * phone that loses its network can keep a dead connection open, so a long silence counts as dropped.
 */
export async function* readEvents<Event = StreamEvent>(
  body: ReadableStream<Uint8Array>,
): AsyncGenerator<Event> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let waiting = '' // the start of an event whose end has not arrived

  while (true) {
    let timer
    const silence = new Promise<null>((resolve) => {
      timer = setTimeout(() => resolve(null), MAX_SILENCE)
    })
    let chunk
    try {
      chunk = await Promise.race([reader.read(), silence])
    } catch {
      return
    } finally {
      clearTimeout(timer)
    }
    if (!chunk) {
      reader.cancel().catch(() => {}) // closes our end, and must not make anyone wait for it
      return
    }
    if (chunk.done) return

    // With stream: true, half a letter such as ₹ is kept until its other bytes arrive.
    waiting += decoder.decode(chunk.value, { stream: true })
    const blocks = waiting.split('\n\n') // an empty line ends an event
    waiting = blocks.pop() ?? ''
    for (const block of blocks) {
      const event = readBlock(block)
      if (event) yield event as Event
    }
  }
}

/** Null for a keep-alive, which is only a line that starts with a colon. */
function readBlock(block: string): unknown {
  const lines = block.split('\n')
  const type = lines.find((line) => line.startsWith('event: '))?.slice('event: '.length)
  const data = lines.find((line) => line.startsWith('data: '))?.slice('data: '.length)
  if (!type || !data) return null
  return { type, ...JSON.parse(data) }
}
