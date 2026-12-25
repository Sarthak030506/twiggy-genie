import type { NewAddress } from './types.ts'

/** A field's name and what is wrong with it. */
export type FieldErrors = Record<string, string>

/** Moves to the first field with an error. A group of radios or checkboxes gives its first one. */
export function focusFirstError(form: HTMLFormElement, errors: FieldErrors): void {
  for (const element of form.elements) {
    if (element instanceof HTMLElement && errors[element.getAttribute('name') ?? '']) {
      element.focus()
      return
    }
  }
}

/** The text of a field, without spaces at the ends. */
export function readText(data: FormData, name: string): string {
  return String(data.get(name) ?? '').trim()
}

export function readAddress(data: FormData): NewAddress {
  return {
    city: readText(data, 'city'),
    area: readText(data, 'area'),
    street: readText(data, 'street'),
  }
}

export function checkAddress(address: NewAddress): FieldErrors {
  const errors: FieldErrors = {}
  if (!address.city) errors.city = 'Choose your city.'
  if (!address.area) errors.area = 'Enter your area, such as Indiranagar.'
  if (!address.street) errors.street = 'Enter your flat and street.'
  return errors
}

/** An empty Budget is allowed, and means that there is none. */
export function checkBudget(budget: string): FieldErrors {
  // Up to nine digits, because the database cannot hold every number with ten.
  if (budget === '' || /^\d{1,9}$/.test(budget)) return {}
  return { budget: 'Enter whole rupees, such as 500, or leave it empty.' }
}
