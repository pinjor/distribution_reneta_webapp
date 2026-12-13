import { useMemo } from "react";
import { CalendarDays, CalendarRange, X } from "lucide-react";
import { NtDateField } from "@/components/theme/NtDateField";
import { cn } from "@/lib/utils";
import { localDateString } from "@/lib/dates";
import {
  ALL_DATES,
  DATE_PRESETS,
  addDays,
  countByBucket,
  dayHeading,
  type DateDirection,
  type DateFilterValue,
} from "@/lib/dateFilter";
import { formatTaka } from "@/lib/format";

const chipClass = (active: boolean, tone?: "red") =>
  cn(
    "flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold transition-colors",
    active
      ? "border-[#0C4CA1] bg-[#0C4CA1] text-white"
      : "border-[#D5E1F2] bg-white text-[#2C4A73] hover:bg-[#EAF2FC] dark:border-[#2C3B50] dark:bg-transparent dark:text-[#A9B8CC] dark:hover:bg-[#1B283B]",
    !active && tone === "red" && "text-[#B91C1C] dark:text-[#FCA5A5]",
  );

const countClass = (active: boolean) =>
  cn("rounded-full px-1.5 text-[11px]", active ? "bg-white/20 text-white" : "bg-[#EAF2FC] text-[#0C4CA1] dark:bg-[#1B304D] dark:text-[#70ADFF]");

/**
 * Quick date buckets with counts (Overdue · Today · Tomorrow · This week · Later, or Today · Yesterday ·
 * This week · Older) and a From–To range. Use it on every list where the user picks work by a date.
 */
export function DateQuickFilter({
  label,
  direction,
  dates,
  value,
  onChange,
  className,
}: {
  /** What the date is, e.g. "Delivery date" */
  label: string;
  direction: DateDirection;
  /** The date of every row (before this filter), for the counts */
  dates: Array<string | null | undefined>;
  value: DateFilterValue;
  onChange: (value: DateFilterValue) => void;
  className?: string;
}) {
  const today = localDateString();
  const counts = useMemo(() => countByBucket(dates, direction, today), [dates, direction, today]);
  const presets = DATE_PRESETS[direction];
  const isRange = value.preset === "range";

  return (
    <div className={cn("flex flex-wrap items-center gap-1.5", className)} role="group" aria-label={`${label} filter`}>
      <span className="mr-1 inline-flex items-center gap-1 text-xs font-medium text-[#64748B] dark:text-[#A9B8CC]">
        <CalendarDays className="h-3.5 w-3.5" />
        {label}:
      </span>
      <button type="button" className={chipClass(value.preset === "all")} aria-pressed={value.preset === "all"} onClick={() => onChange(ALL_DATES)}>
        All
        <span className={countClass(value.preset === "all")}>{counts.all || 0}</span>
      </button>
      {presets.map((preset) => {
        const n = counts[preset.key] || 0;
        const active = value.preset === preset.key;
        // Empty buckets are hidden unless chosen, to keep the row short
        if (!n && !active) return null;
        return (
          <button
            key={preset.key}
            type="button"
            className={chipClass(active, preset.key === "overdue" ? "red" : undefined)}
            aria-pressed={active}
            onClick={() => onChange(active ? ALL_DATES : { preset: preset.key })}
          >
            {preset.label}
            <span className={countClass(active)}>{n}</span>
          </button>
        );
      })}
      <button
        type="button"
        className={chipClass(isRange)}
        aria-pressed={isRange}
        onClick={() =>
          onChange(isRange ? ALL_DATES : { preset: "range", from: direction === "upcoming" ? today : addDays(today, -6), to: direction === "upcoming" ? addDays(today, 6) : today })
        }
      >
        <CalendarRange className="h-3.5 w-3.5" />
        Pick dates
      </button>
      {isRange && (
        <span className="flex flex-wrap items-center gap-1.5 text-xs text-[#64748B]">
          <NtDateField
            id={`${label}-from`}
            value={value.from || ""}
            onChange={(from) => onChange({ ...value, from, to: value.to && from && value.to < from ? from : value.to })}
            placeholder="From"
            className="w-[9.5rem]"
          />
          to
          <NtDateField
            id={`${label}-to`}
            value={value.to || ""}
            onChange={(to) => onChange({ ...value, to, from: value.from && to && value.from > to ? to : value.from })}
            placeholder="To"
            className="w-[9.5rem]"
          />
          <button
            type="button"
            onClick={() => onChange(ALL_DATES)}
            className="inline-flex items-center rounded-full p-1 text-[#64748B] hover:bg-[#F1F5F9] dark:hover:bg-[#1B283B]"
            aria-label="Clear dates"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </span>
      )}
    </div>
  );
}

/** A day heading inside a list grouped by date: "Thu 11 Dec 2026 · 2 days overdue · 3 orders · Tk 1,200.00". */
export function DateGroupHeading({
  date,
  direction,
  count,
  noun = "order",
  amount,
  action,
}: {
  date: string;
  direction: DateDirection;
  count: number;
  noun?: string;
  amount?: number;
  action?: React.ReactNode;
}) {
  const h = dayHeading(date, direction);
  return (
    <div className="flex flex-wrap items-center gap-2 px-1 pt-2 text-xs">
      <span className="font-semibold text-[#0B1B33] dark:text-[#F1F5F9]">{h.date}</span>
      {h.note && (
        <span
          className={cn(
            "rounded px-1.5 py-0.5 font-semibold",
            h.overdue ? "bg-[#FEE2E2] text-[#B91C1C]" : h.note === "Today" ? "bg-[#EAF2FC] text-[#0C4CA1]" : "bg-[#F1F5F9] text-[#475569] dark:bg-[#1B283B] dark:text-[#A9B8CC]",
          )}
        >
          {h.note}
        </span>
      )}
      <span className="text-[#64748B]">
        {count} {count === 1 ? noun : `${noun}s`}
        {amount !== undefined && ` · ${formatTaka(amount)}`}
      </span>
      <span className="h-px flex-1 bg-[#D5E1F2] dark:bg-[#2C3B50]" aria-hidden />
      {action}
    </div>
  );
}
