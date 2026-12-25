import { expect, test } from 'vitest'
import { readEvents } from './stream.ts'
import type { StreamEvent } from './types.ts'

const EVENTS: StreamEvent[] = [
  { type: 'conversation', conversation_id: 'c1' },
  { type: 'tool_call', call_id: 'a', name: 'view_cart', arguments: {} },
  { type: 'tool_result', call_id: 'a', result: null, refused: false },
  { type: 'text', text: 'सिर्फ ₹343\n\nठीक है?' },
  { type: 'done', input_tokens: 10, output_tokens: 2, seconds: 1.5 },
]

/** The same bytes the backend writes. */
function write(events: StreamEvent[]): Uint8Array {
  const blocks = events.map(({ type, ...data }) => `event: ${type}\ndata: ${JSON.stringify(data)}\n\n`)
  return new TextEncoder().encode(blocks.join(''))
}

function streamOf(chunks: Uint8Array[]): ReadableStream<Uint8Array> {
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(chunk)
      controller.close()
    },
  })
}

async function read(body: ReadableStream<Uint8Array>): Promise<StreamEvent[]> {
  const events: StreamEvent[] = []
  for await (const event of readEvents(body)) events.push(event)
  return events
}

test('several events in one read all arrive', async () => {
  expect(await read(streamOf([write(EVENTS)]))).toEqual(EVENTS)
})

test('a cut at any byte changes nothing, also inside a ₹ or a Hindi letter', async () => {
  const bytes = write(EVENTS)
  for (let cut = 1; cut < bytes.length; cut++) {
    const events = await read(streamOf([bytes.slice(0, cut), bytes.slice(cut)]))
    expect(events, `cut at byte ${cut}`).toEqual(EVENTS)
  }
})

test('one byte at a time gives the same events', async () => {
  const bytes = write(EVENTS)
  const chunks = Array.from(bytes, (byte) => Uint8Array.of(byte))
  expect(await read(streamOf(chunks))).toEqual(EVENTS)
})

test('keep-alive lines are ignored', async () => {
  const ping = new TextEncoder().encode(': ping\n\n')
  const chunks = [ping, write(EVENTS.slice(0, 2)), ping, ping, write(EVENTS.slice(2))]
  expect(await read(streamOf(chunks))).toEqual(EVENTS)
})

test('a stream that stops early gives only its whole events, and no done', async () => {
  const bytes = write(EVENTS)
  expect(await read(streamOf([bytes.slice(0, -5)]))).toEqual(EVENTS.slice(0, -1))
})

test('a dropped connection ends the events and does not throw', async () => {
  const chunks = [write(EVENTS.slice(0, 2))]
  const body = new ReadableStream<Uint8Array>({
    pull(controller) {
      const chunk = chunks.shift()
      if (chunk) controller.enqueue(chunk)
      else controller.error(new TypeError('network error'))
    },
  })
  expect(await read(body)).toEqual(EVENTS.slice(0, 2))
})
