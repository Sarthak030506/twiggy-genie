import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { ApiError, errorText, signUp } from '../api.ts'
import Field from '../components/Field.tsx'
import {
  AddressFields,
  AllergenField,
  BudgetField,
  DietField,
} from '../components/ProfileFields.tsx'
import {
  checkAddress,
  checkBudget,
  focusFirstError,
  readAddress,
  readText,
  type FieldErrors,
} from '../forms.ts'
import type { Allergen, Diet } from '../types.ts'

export default function SignupPage() {
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [allergens, setAllergens] = useState<Allergen[] | null>(null)
  const [errors, setErrors] = useState<FieldErrors>({})
  const [notice, setNotice] = useState('')

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const data = new FormData(form)
    const email = readText(data, 'email')
    const password = String(data.get('password')) // not trimmed: a space can be part of it
    const address = readAddress(data)
    const diet = data.get('diet') as Diet | null
    const budget = readText(data, 'budget')

    const found: FieldErrors = { ...checkAddress(address), ...checkBudget(budget) }
    if (!/^\S+@\S+$/.test(email)) found.email = 'Enter your email, such as asha@example.com.'
    if (password.length < 8) found.password = 'Use at least 8 characters.'
    if (!diet) found.diet = 'Choose your Diet.'
    if (!allergens) found.allergens = 'Tick your Allergens, or “None”.'
    setErrors(found)
    setNotice('')
    if (Object.keys(found).length > 0 || !diet || !allergens) {
      focusFirstError(form, found)
      return
    }

    setBusy(true)
    try {
      const budgetValue = budget === '' ? null : Number(budget)
      await signUp({ email, password, address, diet, allergens, budget: budgetValue })
      navigate('/')
    } catch (error) {
      setBusy(false)
      // The server can find problems that the checks above do not.
      const fields = error instanceof ApiError ? { ...error.fields } : {}
      if (error instanceof ApiError && error.status === 409) {
        fields.email = 'This email is already in use. Log in, or use another one.'
      }
      setErrors(fields)
      if (Object.keys(fields).length > 0) focusFirstError(form, fields)
      else setNotice(errorText(error))
    }
  }

  return (
    <main className="mx-auto max-w-xl px-4 py-10">
      <Link to="/login" className="wordmark text-xl">
        Twiggy Genie
      </Link>
      <h1 className="mt-6 text-3xl font-bold">Sign up</h1>
      <p className="mt-1">
        Already have an account?{' '}
        <Link to="/login" className="text-link">
          Log in
        </Link>
      </p>

      <form noValidate onSubmit={handleSubmit} className="mt-8 grid gap-10">
        <div className="grid gap-4">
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
            autoComplete="new-password"
            hint="At least 8 characters."
            error={errors.password}
          />
        </div>

        <section className="grid gap-4">
          <h2 className="text-xl font-bold">Where to deliver</h2>
          <AddressFields errors={errors} />
        </section>

        <section className="grid gap-6">
          <h2 className="text-xl font-bold">What you eat</h2>
          <DietField error={errors.diet} />
          <AllergenField value={allergens} onChange={setAllergens} error={errors.allergens} />
          <BudgetField error={errors.budget} />
        </section>

        <div>
          <p role="alert" className={notice ? 'notice mb-4' : ''}>
            {notice}
          </p>
          <button type="submit" className="button-main w-full" disabled={busy}>
            {busy ? 'Creating your account…' : 'Create account'}
          </button>
        </div>
      </form>
    </main>
  )
}
