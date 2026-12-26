/** 100000 becomes "Rs 1,00,000". en-IN groups the digits as India writes them. */
export function rupees(amount: number): string {
  return `Rs ${amount.toLocaleString('en-IN')}`
}

/** "1 Dish", "3 Dishes". Two of the same Dish count as two. */
export function countDishes(items: { quantity: number }[]): string {
  const count = items.reduce((sum, item) => sum + item.quantity, 0)
  return plural(count, 'Dish', 'Dishes')
}

export function plural(count: number, one: string, many: string): string {
  return `${count} ${count === 1 ? one : many}`
}

/** "1:15 pm", in the browser's time zone. */
export function timeOfDay(iso: string): string {
  return new Date(iso).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' })
}

/** "Today, 1:15 pm", "Yesterday, 1:15 pm" or "23 Dec 2026, 1:15 pm", in the browser's time zone. */
export function dayAndTime(iso: string, now: Date): string {
  const then = new Date(iso)
  const yesterday = new Date(now)
  yesterday.setDate(now.getDate() - 1) // on the 1st, this gives the last day of the month before

  let day = then.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
  if (then.toDateString() === now.toDateString()) day = 'Today'
  if (then.toDateString() === yesterday.toDateString()) day = 'Yesterday'
  return `${day}, ${timeOfDay(iso)}`
}
