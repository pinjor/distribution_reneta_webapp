import type { SortOrder } from "./types";

/** Columns that never sort (buttons, row actions). */
export const UNSORTABLE_KEY = /^(actions?|select|menu|_.*)$/i;

const isBlank = (v: unknown) => v === null || v === undefined || v === "";

/** Numbers as numbers (also "1,234.50" and "Tk 1,234"), dates and text in natural order ("R2" before "R10"); blanks last. */
export function compareValues(a: unknown, b: unknown): number {
  if (isBlank(a) && isBlank(b)) return 0;
  if (isBlank(a)) return 1;
  if (isBlank(b)) return -1;
  if (typeof a === "boolean" || typeof b === "boolean") return Number(a) - Number(b);
  const na = typeof a === "number" ? a : Number(String(a).replace(/^Tk\s*/i, "").replace(/,/g, ""));
  const nb = typeof b === "number" ? b : Number(String(b).replace(/^Tk\s*/i, "").replace(/,/g, ""));
  if (Number.isFinite(na) && Number.isFinite(nb) && String(a).trim() !== "" && String(b).trim() !== "") {
    // Codes with leading zeros stay text-like but still order the same as numbers
    return na - nb;
  }
  return String(a).localeCompare(String(b), undefined, { numeric: true, sensitivity: "base" });
}

/** A sorted copy (blanks stay last in both directions). */
export function sortRows<T>(rows: T[], key: string | number | symbol | null | undefined, order: SortOrder = "asc"): T[] {
  if (key === null || key === undefined) return rows;
  const read = (row: T) => (row as Record<string | number | symbol, unknown>)[key];
  return rows
    .map((row, index) => ({ row, index }))
    .sort((x, y) => {
      const a = read(x.row);
      const b = read(y.row);
      if (isBlank(a) !== isBlank(b)) return isBlank(a) ? 1 : -1;
      const c = compareValues(a, b);
      return (order === "desc" ? -c : c) || x.index - y.index;
    })
    .map((entry) => entry.row);
}

/** Header click cycle: ascending → descending → back to the list's own order. */
export function nextSort(currentKey: unknown, currentOrder: SortOrder, clicked: unknown): { key: unknown; order: SortOrder } {
  if (currentKey !== clicked) return { key: clicked, order: "asc" };
  if (currentOrder === "asc") return { key: clicked, order: "desc" };
  return { key: null, order: "asc" };
}
