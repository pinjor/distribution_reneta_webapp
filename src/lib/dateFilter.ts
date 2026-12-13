/**
 * One date filter for every work list: quick buckets (with counts) plus a custom From–To range.
 *
 * - "upcoming" lists (work by a due date: delivery date, credit due date):
 *   Overdue · Today · Tomorrow · This week (2–6 days ahead) · Later
 * - "past" lists (records by the day they happened: loading, deposit, receipt):
 *   Today · Yesterday · This week (2–6 days ago) · Older
 * The buckets of one direction never overlap, so their counts add up to "All".
 * Dates are local business dates "YYYY-MM-DD" (see lib/dates.ts).
 */
import { dateOnly, localDateString } from "@/lib/dates";

export type DateDirection = "upcoming" | "past";
export type DatePreset =
  | "all"
  | "overdue"
  | "today"
  | "tomorrow"
  | "week_ahead"
  | "later"
  | "yesterday"
  | "week_back"
  | "older"
  | "range";

export interface DateFilterValue {
  preset: DatePreset;
  /** For "range": first and last day, both included ("" = open). */
  from?: string;
  to?: string;
}

export const ALL_DATES: DateFilterValue = { preset: "all" };

export const DATE_PRESETS: Record<DateDirection, Array<{ key: DatePreset; label: string }>> = {
  upcoming: [
    { key: "overdue", label: "Overdue" },
    { key: "today", label: "Today" },
    { key: "tomorrow", label: "Tomorrow" },
    { key: "week_ahead", label: "This week" },
    { key: "later", label: "Later" },
  ],
  past: [
    { key: "today", label: "Today" },
    { key: "yesterday", label: "Yesterday" },
    { key: "week_back", label: "This week" },
    { key: "older", label: "Older" },
  ],
};

/** "YYYY-MM-DD" n days after `iso` (negative = before). */
export function addDays(iso: string, n: number): string {
  const [y, m, d] = iso.split("-").map(Number);
  return localDateString(new Date(y, m - 1, d + n));
}

/** The bucket a date falls in (never "all" or "range"); null when there is no date. */
export function dateBucket(value: string | null | undefined, direction: DateDirection, today = localDateString()): DatePreset | null {
  const day = dateOnly(value || "");
  if (!day) return null;
  if (day === today) return "today";
  if (direction === "upcoming") {
    if (day < today) return "overdue";
    if (day === addDays(today, 1)) return "tomorrow";
    return day <= addDays(today, 6) ? "week_ahead" : "later";
  }
  if (day > today) return "later";
  if (day === addDays(today, -1)) return "yesterday";
  return day >= addDays(today, -6) ? "week_back" : "older";
}

export function matchesDate(value: string | null | undefined, filter: DateFilterValue, direction: DateDirection, today = localDateString()): boolean {
  if (filter.preset === "all") return true;
  const day = dateOnly(value || "");
  if (filter.preset === "range") {
    if (!day) return false;
    if (filter.from && day < filter.from) return false;
    if (filter.to && day > filter.to) return false;
    return true;
  }
  return dateBucket(day, direction, today) === filter.preset;
}

/** Counts per bucket, plus "all". */
export function countByBucket(values: Array<string | null | undefined>, direction: DateDirection, today = localDateString()): Record<string, number> {
  const counts: Record<string, number> = { all: values.length };
  values.forEach((value) => {
    const bucket = dateBucket(value, direction, today);
    if (bucket) counts[bucket] = (counts[bucket] || 0) + 1;
  });
  return counts;
}

/** Heading for one day of a list: "Thu 11 Dec 2026" with "Today", "Tomorrow", "2 days overdue", "Yesterday"… */
export function dayHeading(value: string, direction: DateDirection, today = localDateString()): { date: string; note: string | null; overdue: boolean } {
  const day = dateOnly(value);
  if (!day) return { date: "No date", note: null, overdue: false };
  const [y, m, d] = day.split("-").map(Number);
  const date = new Date(y, m - 1, d).toLocaleDateString("en-GB", { weekday: "short", day: "2-digit", month: "short", year: "numeric" });
  const [ty, tm, td] = today.split("-").map(Number);
  const diff = Math.round((Date.UTC(y, m - 1, d) - Date.UTC(ty, tm - 1, td)) / 86400000);
  let note: string | null = null;
  if (diff === 0) note = "Today";
  else if (diff === 1) note = "Tomorrow";
  else if (diff === -1) note = direction === "upcoming" ? "1 day overdue" : "Yesterday";
  else if (diff < 0) note = direction === "upcoming" ? `${-diff} days overdue` : `${-diff} days ago`;
  else note = `In ${diff} days`;
  return { date, note, overdue: direction === "upcoming" && diff < 0 };
}

/** Short text for the active filter, e.g. for an empty list: "for tomorrow", "from 01 Dec to 05 Dec". */
export function describeDateFilter(filter: DateFilterValue, direction: DateDirection): string {
  if (filter.preset === "all") return "";
  if (filter.preset === "range") {
    const fmt = (v?: string) => (v ? dayHeading(v, direction).date : "");
    if (filter.from && filter.to) return filter.from === filter.to ? `on ${fmt(filter.from)}` : `from ${fmt(filter.from)} to ${fmt(filter.to)}`;
    if (filter.from) return `from ${fmt(filter.from)}`;
    if (filter.to) return `up to ${fmt(filter.to)}`;
    return "";
  }
  const label = DATE_PRESETS[direction].find((p) => p.key === filter.preset)?.label || filter.preset;
  return label.toLowerCase();
}
