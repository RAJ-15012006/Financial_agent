export function formatMoney(amount: string | number | null | undefined, currency = "INR"): string {
  const num = Number(amount ?? 0);
  if (Number.isNaN(num)) return currency === "INR" ? "₹0.00" : `${currency} 0.00`;

  if (currency === "INR") {
    return new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency: "INR",
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(num);
  }
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: currency || "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(num);
}

export function formatShortMoney(amount: string | number | null | undefined, currency = "INR"): string {
  const num = Number(amount ?? 0);
  if (currency === "INR") {
    if (Math.abs(num) >= 10000000) return `₹${(num / 10000000).toFixed(2)} Cr`;
    if (Math.abs(num) >= 100000) return `₹${(num / 100000).toFixed(2)} L`;
    return new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency: "INR",
      maximumFractionDigits: 0,
    }).format(num);
  }
  return formatMoney(num, currency);
}

export const AGING_LABELS: Record<string, string> = {
  upcoming: "Upcoming",
  due_today: "Due Today",
  due_7d: "Due ≤ 7 Days",
  overdue_1_15: "Overdue 1–15d",
  overdue_16_30: "Overdue 16–30d",
  overdue_31_60: "Overdue 31–60d",
  overdue_60_plus: "Overdue 60+d",
  partially_paid: "Partially Paid",
  fully_paid: "Fully Paid",
  disputed: "Disputed",
};
