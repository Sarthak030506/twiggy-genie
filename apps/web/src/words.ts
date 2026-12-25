// The Profile's values and how the page writes them.

import type { Allergen, Diet, Profile } from './types.ts'
import { rupees } from './format.ts'

export const CITIES = ['Bengaluru', 'Chennai', 'Delhi', 'Hyderabad', 'Mumbai', 'Pune']

// `mark` is the colour of the dot, as on food packets in India.
export const DIETS: { value: Diet; label: string; meaning: string; mark: string }[] = [
  { value: 'veg', label: 'Veg', meaning: 'No meat, fish or egg', mark: 'text-veg' },
  { value: 'eggetarian', label: 'Eggetarian', meaning: 'Veg, and also egg', mark: 'text-warn' },
  { value: 'jain', label: 'Jain', meaning: 'Only Jain-friendly Dishes', mark: 'text-veg' },
  { value: 'nonveg', label: 'Non-veg', meaning: 'Everything', mark: 'text-stop' },
]

export const ALLERGENS: { value: Allergen; label: string }[] = [
  { value: 'dairy', label: 'Dairy' },
  { value: 'egg', label: 'Egg' },
  { value: 'gluten', label: 'Gluten' },
  { value: 'peanut', label: 'Peanut' },
  { value: 'shellfish', label: 'Shellfish' },
  { value: 'soy', label: 'Soy' },
  { value: 'tree_nut', label: 'Tree nut' },
]

/** One line, such as "Veg, no peanut, Budget Rs 500, Bengaluru". */
export function describeProfile({ diet, allergens, budget, address }: Profile): string {
  const parts = [DIETS.find((known) => known.value === diet)?.label ?? diet]
  for (const allergen of allergens) parts.push(`no ${allergen.replace('_', ' ')}`)
  if (budget !== null) parts.push(`Budget ${rupees(budget)}`)
  parts.push(address.city)
  return parts.join(', ')
}
