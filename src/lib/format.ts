/** Money as shown everywhere in the app: "Tk 1,23,456.50" (Bangladeshi digit grouping, 2 decimals). */
export function formatTaka(value: number | string | null | undefined): string {
  const amount = Number(value ?? 0);
  const safe = Number.isFinite(amount) ? amount : 0;
  return `Tk ${safe.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}
