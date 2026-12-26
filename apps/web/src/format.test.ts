import { expect, test } from 'vitest'
import { dayAndTime, rupees, timeOfDay } from './format.ts'

test('prices are written as Genie writes them, with Indian grouping', () => {
  expect(rupees(343)).toBe('Rs 343')
  expect(rupees(2400)).toBe('Rs 2,400')
  expect(rupees(100000)).toBe('Rs 1,00,000')
})

test('a time of day has no date', () => {
  expect(timeOfDay('2026-12-27T23:52:10')).toMatch(/^11:52\spm$/)
})

test('a time from today or yesterday says so, and an older one gives the date', () => {
  // Without a time zone in the text, it is the local time, so this passes anywhere.
  const now = new Date('2027-01-01T00:10:00')

  expect(dayAndTime('2027-01-01T00:00:00', now)).toMatch(/^Today, 12:00\sam$/)
  expect(dayAndTime('2026-12-31T23:59:59', now)).toMatch(/^Yesterday, 11:59\spm$/)
  expect(dayAndTime('2026-12-31T00:00:00', now)).toMatch(/^Yesterday, 12:00\sam$/)
  expect(dayAndTime('2026-12-30T23:59:59', now)).toMatch(/^30 Dec 2026, 11:59\spm$/)
})
