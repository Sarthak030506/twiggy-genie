// The questions about a Customer, used at signup and on the Profile page.

import type { FieldErrors } from '../forms.ts'
import type { Allergen, Diet } from '../types.ts'
import { ALLERGENS, CITIES, DIETS } from '../words.ts'
import Field, { FieldNote } from './Field.tsx'

export function AddressFields({ errors }: { errors: FieldErrors }) {
  return (
    <>
      <div>
        <label htmlFor="city" className="mb-1 block font-semibold">
          City
        </label>
        <select
          id="city"
          name="city"
          defaultValue=""
          className="input"
          aria-invalid={errors.city ? true : undefined}
          aria-describedby={errors.city ? 'city-note' : undefined}
        >
          <option value="" disabled>
            Choose a city
          </option>
          {CITIES.map((city) => (
            <option key={city}>{city}</option>
          ))}
        </select>
        <FieldNote name="city" error={errors.city} />
      </div>
      <Field name="area" label="Area" placeholder="Indiranagar" error={errors.area} />
      <Field
        name="street"
        label="Flat and street"
        placeholder="Flat 4, 12th Main"
        autoComplete="street-address"
        error={errors.street}
      />
    </>
  )
}

export function DietField({ error, defaultValue }: { error?: string; defaultValue?: Diet }) {
  return (
    <fieldset aria-describedby={error ? 'diet-note' : undefined}>
      <legend className="mb-1 font-semibold">Diet</legend>
      <div className="grid gap-2 sm:grid-cols-2">
        {DIETS.map(({ value, label, meaning, mark }) => (
          <label key={value} className="choice">
            <input type="radio" name="diet" value={value} defaultChecked={value === defaultValue} />
            <span>
              <span className="flex items-center gap-2 font-semibold">
                {label}
                <span aria-hidden="true" className={`diet-mark ${mark}`} />
              </span>
              <span className="block text-sm text-ink-soft">{meaning}</span>
            </span>
          </label>
        ))}
      </div>
      <FieldNote name="diet" error={error} />
    </fieldset>
  )
}

type AllergenFieldProps = {
  /** Null: not answered yet. An empty list: the Customer ticked "None". */
  value: Allergen[] | null
  onChange: (value: Allergen[] | null) => void
  error?: string
}

export function AllergenField({ value, onChange, error }: AllergenFieldProps) {
  function toggle(allergen: Allergen, checked: boolean) {
    const others = (value ?? []).filter((other) => other !== allergen)
    const next = checked ? [...others, allergen] : others
    onChange(next.length > 0 ? next : null) // unticking the last one is not the same as "None"
  }

  return (
    <fieldset aria-describedby={error ? 'allergens-note' : 'allergens-hint'}>
      <legend className="font-semibold">Allergens</legend>
      <p id="allergens-hint" className="mb-2 text-sm text-ink-soft">
        Dishes with these are never added to your Cart. Tick “None” if you have no Allergens.
      </p>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {ALLERGENS.map((allergen) => (
          <label key={allergen.value} className="choice">
            <input
              type="checkbox"
              name="allergens"
              checked={value?.includes(allergen.value) ?? false}
              onChange={(event) => toggle(allergen.value, event.target.checked)}
            />
            {allergen.label}
          </label>
        ))}
        <label className="choice">
          <input
            type="checkbox"
            name="allergens"
            checked={value?.length === 0}
            onChange={(event) => onChange(event.target.checked ? [] : null)}
          />
          None
        </label>
      </div>
      <FieldNote name="allergens" error={error} />
    </fieldset>
  )
}

export function BudgetField({ error, defaultValue }: { error?: string; defaultValue?: number }) {
  return (
    <Field
      name="budget"
      label="Budget for one Order, in rupees (optional)"
      hint="Genie tells you when a total is above it. It never stops an Order."
      inputMode="numeric"
      autoComplete="off"
      placeholder="No Budget set"
      defaultValue={defaultValue}
      error={error}
    />
  )
}
