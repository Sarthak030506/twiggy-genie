import { traceLine } from '../trace.ts'
import type { ToolCall, ToolResult } from '../types.ts'

/** One Tool call in plain words. Opening it shows what was really sent and received over MCP. */
export default function TraceLine({ call, result }: { call: ToolCall; result?: ToolResult }) {
  let dot = 'bg-veg'
  if (!result) dot = 'animate-pulse bg-brinjal'
  else if (result.refused) dot = 'bg-warn'

  return (
    <details className="group text-sm text-ink-soft">
      <summary className="flex min-h-8 items-center gap-2 py-1 hover:text-ink pointer-coarse:min-h-11">
        <span aria-hidden="true" className={`size-2 shrink-0 rounded-full ${dot}`} />
        <span className="min-w-0 wrap-anywhere">{traceLine(call, result)}</span>
        <span
          aria-hidden="true"
          className="text-lg/none transition-transform duration-150 group-open:rotate-90"
        >
          ›
        </span>
      </summary>
      <div className="mb-2 ml-4 max-h-72 overflow-auto rounded-md bg-shade p-3">
        <p>
          MCP Tool <code>{call.name}</code>, sent:
        </p>
        <pre className="whitespace-pre-wrap wrap-anywhere">{toText(call.arguments)}</pre>
        {result && (
          <>
            <p className="mt-2">Received:</p>
            <pre className="whitespace-pre-wrap wrap-anywhere">{toText(result.result)}</pre>
          </>
        )}
      </div>
    </details>
  )
}

function toText(value: unknown): string {
  return typeof value === 'string' ? value : JSON.stringify(value, null, 2)
}
