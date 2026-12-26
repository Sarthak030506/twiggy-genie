import { expect, test } from 'vitest'
import { listenProblem, toSentences } from './speech.ts'

test('a reply is read one sentence at a time', () => {
  expect(toSentences('Here is your cart. Shall I place it?\n\nJust say yes!')).toEqual([
    'Here is your cart.',
    'Shall I place it?',
    'Just say yes!',
  ])
})

test('Markdown and emojis are not read', () => {
  expect(toSentences('## Your Cart\n- **Masala Dosa** 🌶️\n* _Idli_\n1. Vada')).toEqual([
    'Your Cart',
    'Masala Dosa',
    'Idli',
    'Vada',
  ])
})

test.each([
  ['Total: Rs 1,250', 'Total: 1,250 rupees'],
  ['Only ₹343.', 'Only 343 rupees.'],
  ['Rs 1,250, in all', '1,250 rupees, in all'],
  ['Rs. 99 each', '99 rupees each'],
  ['It takes 35 min', 'It takes 35 minutes'],
  ['It takes 35 minutes', 'It takes 35 minutes'],
  ['2 × Masala Dosa', '2 Masala Dosa'],
  ['Rated 4.5 by others', 'Rated 4.5 by others'],
])('%s is read as "%s"', (written, spoken) => {
  expect(toSentences(written)).toEqual([spoken])
})

test('an empty reply has nothing to read', () => {
  expect(toSentences(' \n\n ')).toEqual([])
})

test('each way that listening can fail says what to do', () => {
  expect(listenProblem('no-speech')).toContain('Tap the microphone')
  expect(listenProblem('not-allowed')).toContain('Allow it')
  expect(listenProblem('audio-capture')).toContain('type your message')
  expect(listenProblem('network')).toContain('type your message')
})
