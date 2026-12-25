import { useEffect, useState, type FormEvent } from 'react'
import { ApiError, changeProfile, errorText, getProfile } from '../api.ts'
import Header from '../components/Header.tsx'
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
import type { Allergen, Diet, Profile } from '../types.ts'

export default function ProfilePage() {
  const [profile, setProfile] = useState<Profile | null>(null)
  const [notice, setNotice] = useState('')

  useEffect(() => {
    let left = false // an answer that comes after the page was left is ignored
    getProfile().then(
      (loaded) => !left && setProfile(loaded),
      (error) => !left && setNotice(errorText(error)),
    )
    return () => {
      left = true
    }
  }, [])

  return (
    <>
      <Header />
      <main className="mx-auto max-w-xl px-4 py-8">
        <h1 className="text-3xl font-bold">Your Profile</h1>
        <p className="mt-1 text-ink-soft">
          Genie uses this for every search. A Dish that does not fit it cannot go in your Cart.
        </p>
        {!profile && !notice && <p className="mt-8">Loading…</p>}
        <p role="alert" className={notice ? 'notice mt-8' : ''}>
          {notice}
        </p>
        {profile && <ProfileForm profile={profile} onSaved={setProfile} />}
      </main>
    </>
  )
}

type FormProps = { profile: Profile; onSaved: (profile: Profile) => void }

function ProfileForm({ profile, onSaved }: FormProps) {
  const [allergens, setAllergens] = useState<Allergen[] | null>(profile.allergens)
  // The server keeps the Address as one text, so its parts cannot be filled in here.
  const [newAddress, setNewAddress] = useState(false)
  const [errors, setErrors] = useState<FieldErrors>({})
  const [busy, setBusy] = useState(false)
  const [saved, setSaved] = useState(false)
  const [notice, setNotice] = useState('')

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const data = new FormData(form)
    const address = newAddress ? readAddress(data) : undefined
    const budget = readText(data, 'budget')

    const found: FieldErrors = { ...(address && checkAddress(address)), ...checkBudget(budget) }
    if (!allergens) found.allergens = 'Tick your Allergens, or “None”.'
    setErrors(found)
    setNotice('')
    setSaved(false)
    if (Object.keys(found).length > 0 || !allergens) {
      focusFirstError(form, found)
      return
    }

    setBusy(true)
    try {
      onSaved(
        await changeProfile({
          address,
          diet: data.get('diet') as Diet,
          allergens,
          budget: budget === '' ? null : Number(budget),
        }),
      )
      setNewAddress(false)
      setSaved(true)
    } catch (error) {
      const fields = error instanceof ApiError ? error.fields : {}
      setErrors(fields)
      if (Object.keys(fields).length > 0) focusFirstError(form, fields)
      else setNotice(errorText(error))
    }
    setBusy(false)
  }

  return (
    // Any change after saving takes the word "Saved" away again.
    <form
      noValidate
      onSubmit={handleSubmit}
      onChange={() => setSaved(false)}
      className="mt-8 grid gap-10"
    >
      <section>
        <h2 className="text-xl font-bold">Address</h2>
        <p className="mt-1 wrap-anywhere">
          {profile.address.text}, {profile.address.city}
        </p>
        <button
          type="button"
          className="button-quiet mt-3"
          aria-expanded={newAddress}
          onClick={() => setNewAddress(!newAddress)}
        >
          {newAddress ? 'Keep this address' : 'Change address'}
        </button>
        {newAddress && (
          <div className="mt-4 grid gap-4">
            <AddressFields errors={errors} />
          </div>
        )}
      </section>

      <section className="grid gap-6">
        <h2 className="text-xl font-bold">What you eat</h2>
        <DietField defaultValue={profile.diet} error={errors.diet} />
        <AllergenField value={allergens} onChange={setAllergens} error={errors.allergens} />
        <BudgetField defaultValue={profile.budget ?? undefined} error={errors.budget} />
      </section>

      <div>
        <button type="submit" className="button-main w-full" disabled={busy}>
          {busy ? 'Saving…' : 'Save changes'}
        </button>
        <p role="status" className={saved ? 'mt-3 rounded-md bg-veg-soft px-4 py-3 text-veg' : ''}>
          {saved && 'Saved. Genie uses it from your next message.'}
        </p>
        <p role="alert" className={notice ? 'notice mt-3' : ''}>
          {notice}
        </p>
      </div>
    </form>
  )
}
