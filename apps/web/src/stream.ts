import type { StreamEvent } from './types.ts'

/**
 * Turns the body of POST /api/chat into events. The browser's own EventSource cannot send a POST or
 * a Bearer Token.
 *
 * A dropped connection ends it like a normal end, so the caller must look for `done` or `error`.
 */
export async function* readEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<StreamEvent> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let waiting = '' // the start of an event whose end has not arrived

  while (true) {
    let chunk
    try {
      chunk = await reader.read()
    } catch {
      return
    }
    if (chunk.done) return

    // With stream: true, half a letter such as ₹ is kept until its other bytes arrive.
    waiting += decoder.decode(chunk.value, { stream: true })
    const blocks = waiting.split('\n\n') // an empty line ends an event
    waiting = blocks.pop() ?? ''
    for (const block of blocks) {
      const event = readBlock(block)
      if (event) yield event
    }
  }
}

/** Null for a keep-alive, which is only a line that starts with a colon. */
function readBlock(block: string): StreamEvent | null {
  const lines = block.split('\n')
  const type = lines.find((line) => line.startsWith('event: '))?.slice('event: '.length)
  const data = lines.find((line) => line.startsWith('data: '))?.slice('data: '.length)
  if (!type || !data) return null
  return { type, ...JSON.parse(data) }
}
