import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { ApiError, errorText, logIn, startTrial } from '../api.ts'
import Field from '../components/Field.tsx'
import { focusFirstError, readText, type FieldErrors } from '../forms.ts'

export default function LoginPage() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const [busy, setBusy] = useState<'login' | 'trial' | null>(null)
  const [errors, setErrors] = useState<FieldErrors>({})
  const [notice, setNotice] = useState(
    // api.ts sends the Customer here with ?expired=1 after a 401.
    searchParams.has('expired') ? 'Your login has expired. Please log in again.' : '',
  )

  async function handleLogin(event: FormEvent<HTMLFormElement>) {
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

    setBusy('login')
    try {
      await logIn(email, password)
      navigate('/')
    } catch (error) {
      setNotice(errorText(error))
      setBusy(null)
    }
  }

  async function handleTrial() {
    setNotice('')
    setErrors({})
    setBusy('trial')
    try {
      await startTrial()
      navigate('/')
    } catch (error) {
      const tooMany = error instanceof ApiError && error.status === 429
      setNotice(
        tooMany
          ? 'Too many trials were started from your network. Please try later, or sign up.'
          : errorText(error),
      )
      setBusy(null)
    }
  }

  return (
    <main className="mx-auto grid max-w-4xl gap-10 px-4 py-10 md:grid-cols-2 md:gap-16 md:py-20">
      <div>
        <h1 className="wordmark text-4xl">Twiggy Genie</h1>
        <p className="mt-3 text-lg text-pretty">
          Tell Genie what you feel like eating. It searches Restaurants in your city, shows you the
          Order Preview, and orders only when you say yes.
        </p>
        <button
          type="button"
          className="button-main mt-8 w-full sm:w-auto"
          disabled={busy !== null}
          onClick={handleTrial}
        >
          {busy === 'trial' ? 'Starting your trial…' : 'Try it without signing up'}
        </button>
        <p className="mt-3 text-sm text-ink-soft">
          You start with a ready Profile: veg, with a peanut Allergen, in Bengaluru, and a Budget of
          Rs 500. No real food is ordered.
        </p>
      </div>

      <div className="border-t border-line pt-8 md:border-t-0 md:border-l md:pt-0 md:pl-16">
        <h2 className="text-2xl font-bold">Log in</h2>
        <p role="alert" className={notice ? 'notice mt-4' : ''}>
          {notice}
        </p>
        <form noValidate onSubmit={handleLogin} className="mt-4 grid gap-4">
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
          <button type="submit" className="button-quiet" disabled={busy !== null}>
            {busy === 'login' ? 'Logging in…' : 'Log in'}
          </button>
        </form>
        <p className="mt-6">
          New here?{' '}
          <Link to="/signup" className="text-link">
            Sign up
          </Link>
        </p>
      </div>
    </main>
  )
}
