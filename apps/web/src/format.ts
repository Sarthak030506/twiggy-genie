/** 100000 becomes "Rs 1,00,000". en-IN groups the digits as India writes them. */
export function rupees(amount: number): string {
  return `Rs ${amount.toLocaleString('en-IN')}`
}
