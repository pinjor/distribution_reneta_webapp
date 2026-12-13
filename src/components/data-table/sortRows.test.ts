import { describe, expect, it } from "vitest";
import { compareValues, nextSort, sortRows } from "./sortRows";

describe("sortRows", () => {
  it("sorts numbers, money text and natural codes", () => {
    expect(compareValues(9, 10)).toBeLessThan(0);
    expect(compareValues("1,200.50", "950")).toBeGreaterThan(0);
    expect(compareValues("R2", "R10")).toBeLessThan(0);
    expect(compareValues("2026-12-01", "2026-11-30")).toBeGreaterThan(0);
  });

  it("keeps blanks last in both directions and is stable", () => {
    const rows = [{ v: 2, id: "a" }, { v: null, id: "b" }, { v: 1, id: "c" }, { v: 2, id: "d" }];
    expect(sortRows(rows, "v", "asc").map((r) => r.id)).toEqual(["c", "a", "d", "b"]);
    expect(sortRows(rows, "v", "desc").map((r) => r.id)).toEqual(["a", "d", "c", "b"]);
  });

  it("cycles ascending, descending, off", () => {
    expect(nextSort(null, "asc", "name")).toEqual({ key: "name", order: "asc" });
    expect(nextSort("name", "asc", "name")).toEqual({ key: "name", order: "desc" });
    expect(nextSort("name", "desc", "name")).toEqual({ key: null, order: "asc" });
  });
});
