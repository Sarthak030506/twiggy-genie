import type { ComponentProps } from 'react'

type Props = ComponentProps<'input'> & { name: string; label: string; error?: string; hint?: string }

/** A labelled text input, with its hint and its error under it. */
export default function Field({ name, label, error, hint, ...input }: Props) {
  return (
    <div>
      <label htmlFor={name} className="mb-1 block font-semibold">
        {label}
      </label>
      <input
        id={name}
        name={name}
        className="input"
        aria-invalid={error ? true : undefined}
        aria-describedby={error || hint ? `${name}-note` : undefined}
        {...input}
      />
      <FieldNote name={name} error={error} hint={hint} />
    </div>
  )
}

/** The line under a field: what is wrong with it, or else the hint. */
export function FieldNote({ name, error, hint }: { name: string; error?: string; hint?: string }) {
  if (!error && !hint) return null
  return (
    <p id={`${name}-note`} className={`mt-1 text-sm ${error ? 'text-stop' : 'text-ink-soft'}`}>
      {error ?? hint}
    </p>
  )
}
