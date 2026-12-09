/**
 * Business dates are local (Asia/Dhaka for every user). A date-only value must come from the
 * local calendar date, never from `toISOString()` (UTC), which is the previous day before 6 am.
 */

/** YYYY-MM-DD for the local calendar date of `value` (default: now). */
export const localDateString = (value: Date | string | number = new Date()): string => {
  const date = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  const offset = date.getTimezoneOffset();
  const local = new Date(date.getTime() - offset * 60 * 1000);
  return local.toISOString().split("T")[0];
};

/** Date part of an API value: plain "YYYY-MM-DD" strings are returned as is; timestamps become local dates. */
export const dateOnly = (value?: string | null): string => {
  if (!value) return "";
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value;
  return localDateString(value);
};
