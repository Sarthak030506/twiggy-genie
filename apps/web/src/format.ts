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
