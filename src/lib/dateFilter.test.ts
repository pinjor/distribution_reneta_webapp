import { describe, expect, it } from "vitest";
import { addDays, countByBucket, dateBucket, dayHeading, describeDateFilter, matchesDate } from "./dateFilter";

const TODAY = "2026-12-13";

describe("dateFilter", () => {
  it("adds days across months", () => {
    expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
    expect(addDays("2026-03-01", -1)).toBe("2026-02-28");
  });

  it("puts due dates in non-overlapping buckets", () => {
    expect(dateBucket("2026-12-12", "upcoming", TODAY)).toBe("overdue");
    expect(dateBucket("2026-12-13", "upcoming", TODAY)).toBe("today");
    expect(dateBucket("2026-12-14", "upcoming", TODAY)).toBe("tomorrow");
    expect(dateBucket("2026-12-15", "upcoming", TODAY)).toBe("week_ahead");
    expect(dateBucket("2026-12-19", "upcoming", TODAY)).toBe("week_ahead");
    expect(dateBucket("2026-12-20", "upcoming", TODAY)).toBe("later");
    expect(dateBucket(null, "upcoming", TODAY)).toBeNull();
  });

  it("puts past dates in non-overlapping buckets", () => {
    expect(dateBucket("2026-12-13T08:00:00", "past", TODAY)).toBe("today");
    expect(dateBucket("2026-12-12", "past", TODAY)).toBe("yesterday");
    expect(dateBucket("2026-12-07", "past", TODAY)).toBe("week_back");
    expect(dateBucket("2026-12-06", "past", TODAY)).toBe("older");
  });

  it("counts add up to all", () => {
    const values = ["2026-12-10", "2026-12-13", "2026-12-14", "2026-12-14", "2027-01-05"];
    const c = countByBucket(values, "upcoming", TODAY);
    expect(c).toEqual({ all: 5, overdue: 1, today: 1, tomorrow: 2, later: 1 });
  });

  it("matches a preset or an inclusive range", () => {
    expect(matchesDate("2026-12-14", { preset: "tomorrow" }, "upcoming", TODAY)).toBe(true);
    expect(matchesDate("2026-12-14", { preset: "today" }, "upcoming", TODAY)).toBe(false);
    expect(matchesDate("2026-12-14", { preset: "range", from: "2026-12-14", to: "2026-12-14" }, "upcoming", TODAY)).toBe(true);
    expect(matchesDate("2026-12-15", { preset: "range", from: "2026-12-10", to: "2026-12-14" }, "upcoming", TODAY)).toBe(false);
    expect(matchesDate("2026-12-01", { preset: "range", to: "2026-12-14" }, "upcoming", TODAY)).toBe(true);
    expect(matchesDate(null, { preset: "all" }, "upcoming", TODAY)).toBe(true);
  });

  it("names days for group headings", () => {
    expect(dayHeading("2026-12-11", "upcoming", TODAY)).toMatchObject({ note: "2 days overdue", overdue: true });
    expect(dayHeading("2026-12-14", "upcoming", TODAY).note).toBe("Tomorrow");
    expect(dayHeading("2026-12-12", "past", TODAY).note).toBe("Yesterday");
    expect(dayHeading("2026-12-13", "past", TODAY).date).toContain("13 Dec 2026");
  });

  it("describes the active filter", () => {
    expect(describeDateFilter({ preset: "tomorrow" }, "upcoming")).toBe("tomorrow");
    expect(describeDateFilter({ preset: "all" }, "upcoming")).toBe("");
  });
});
