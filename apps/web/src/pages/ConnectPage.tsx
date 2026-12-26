import { useEffect, useRef, useState, type FormEvent } from 'react'
import { createToken, errorText, getToken, isTrial } from '../api.ts'
import CopyBlock from '../components/CopyBlock.tsx'
import Field from '../components/Field.tsx'
import Header from '../components/Header.tsx'
import { focusFirstError, readText, type FieldErrors } from '../forms.ts'

// The backend's own address. The site's /mcp passes through Vercel, which is not tested yet.
const MCP_URL = import.meta.env.DEV
  ? 'http://localhost:8000/mcp'
  : 'https://p01--twiggy-genie-prod--y4dppv2yyd2m.code.run/mcp'

export default function ConnectPage() {
  // A Trial Customer has no password to make another token with, so they use the website's.
  const [token, setToken] = useState(() => (isTrial() ? getToken() : null))

  return (
    <>
      <Header />
      <main className="mx-auto max-w-2xl px-4 py-8">
        <h1 className="text-3xl font-bold">Connect an assistant</h1>
        <p className="mt-1 text-pretty">
          Claude, Cursor and other MCP Clients can order for you too. They use the same Tools as
          Genie, with your Cart and your Profile, and the same rules stop them.
        </p>
        {token ? <Setups token={token} /> : <TokenForm onToken={setToken} />}
      </main>
    </>
  )
}

function TokenForm({ onToken }: { onToken: (token: string) => void }) {
  const [errors, setErrors] = useState<FieldErrors>({})
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const data = new FormData(form)
    const email = readText(data, 'email')
    const password = String(data.get('password')) // not trimmed: a space can be part of it

    const found: FieldErrors = {}
    if (!email) found.email = 'Enter your email.'
    if (!password) found.password = 'Enter your password.'
    setErrors(found)
    setNotice('')
    if (Object.keys(found).length > 0) {
      focusFirstError(form, found)
      return
    }

    setBusy(true)
    try {
      onToken(await createToken(email, password))
    } catch (error) {
      setNotice(errorText(error))
      setBusy(false)
    }
  }

  return (
    <section className="mt-8 max-w-md">
      <h2 className="text-xl font-bold">Create a Bearer Token</h2>
      <p className="mt-1 text-ink-soft">
        The assistant gets a token of its own, so it stays connected when you log out here. Enter your
        password again to create it.
      </p>
      <form noValidate onSubmit={handleSubmit} className="mt-4 grid gap-4">
        <Field
          name="email"
          label="Email"
          type="email"
          autoComplete="email"
          spellCheck={false}
          error={errors.email}
        />
        <Field
          name="password"
          label="Password"
          type="password"
          autoComplete="current-password"
          error={errors.password}
        />
        <button type="submit" className="button-main" disabled={busy}>
          {busy ? 'Creating…' : 'Create token'}
        </button>
      </form>
      <p role="alert" className={notice ? 'notice mt-4' : ''}>
        {notice}
      </p>
    </section>
  )
}

function Setups({ token }: { token: string }) {
  const warning = useRef<HTMLParagraphElement>(null)
  // The form that had the focus is gone, so a screen reader would say nothing.
  useEffect(() => warning.current?.focus(), [])

  const header = `Authorization: Bearer ${token}`
  const cursorSetup = {
    mcpServers: {
      'twiggy-genie': { url: MCP_URL, headers: { Authorization: `Bearer ${token}` } },
    },
  }

  return (
    <>
      <p
        ref={warning}
        tabIndex={-1}
        className="mt-6 rounded-md bg-warn-soft px-4 py-3 text-warn outline-none"
      >
        {isTrial()
          ? 'This is your trial’s own token. It stops working when you log out here.'
          : 'Copy the token now, because this page does not show it again. It works for 30 days.'}{' '}
        Keep it private: anyone who has it can order as you.
      </p>

      <section className="mt-8">
        <h2 className="text-xl font-bold">Claude</h2>
        <p className="mt-1">
          In{' '}
          <a
            href="https://claude.ai/customize/connectors"
            target="_blank"
            rel="noreferrer"
            className="text-link"
          >
            Claude’s connectors
          </a>
          , choose “Add”, then “Add custom connector”, and enter this URL.
        </p>
        <CopyBlock label="the URL for Claude" text={MCP_URL} />
        <p className="mt-4">
          If it asks how to sign in, do not choose OAuth. Under “Request headers”, which can be inside
          “Advanced”, add a header named <code>Authorization</code> with this value.
        </p>
        <CopyBlock label="the header value for Claude" text={`Bearer ${token}`} />
        <p className="mt-4">
          Then turn the connector on in a new chat and ask for food. Use a personal account: on a
          Team or Enterprise plan the connector is shared, so everyone would order as you.
        </p>
      </section>

      <section className="mt-8">
        <h2 className="text-xl font-bold">Cursor</h2>
        <p className="mt-1">
          Put this in <code>.cursor/mcp.json</code> in your home folder. Then turn on “twiggy-genie”
          in Cursor’s MCP settings, and ask for food in its chat.
        </p>
        <CopyBlock label="the Cursor setup" text={JSON.stringify(cursorSetup, null, 2)} />
      </section>

      <section className="mt-8">
        <h2 className="text-xl font-bold">MCP Inspector</h2>
        <p className="mt-1">
          Run this in a terminal. It needs Node.js, and opens a page where you can call each Tool.
        </p>
        <CopyBlock
          label="the MCP Inspector command"
          text={`npx @modelcontextprotocol/inspector --transport http --server-url ${MCP_URL} --header "${header}"`}
        />
      </section>

      <section className="mt-8">
        <h2 className="text-xl font-bold">Any other MCP Client</h2>
        <p className="mt-1">It must support Streamable HTTP. Give it this address and header.</p>
        <CopyBlock label="the address and header" text={`${MCP_URL}\n${header}`} />
      </section>
    </>
  )
}
