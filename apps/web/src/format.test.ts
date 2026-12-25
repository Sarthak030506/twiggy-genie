import { expect, test } from 'vitest'
import { rupees } from './format.ts'

test('prices are written as Genie writes them, with Indian grouping', () => {
  expect(rupees(343)).toBe('Rs 343')
  expect(rupees(2400)).toBe('Rs 2,400')
  expect(rupees(100000)).toBe('Rs 1,00,000')
})
