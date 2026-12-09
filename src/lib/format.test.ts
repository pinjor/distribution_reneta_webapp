import { describe, expect, it } from "vitest";
import { formatTaka } from "./format";

describe("formatTaka", () => {
  it("formats with Tk, grouping and two decimals", () => {
    expect(formatTaka(1234.5)).toBe("Tk 1,234.50");
    expect(formatTaka("123456")).toBe("Tk 1,23,456.00");
    expect(formatTaka(-20)).toBe("Tk -20.00");
  });
  it("treats empty or invalid values as zero", () => {
    expect(formatTaka(null)).toBe("Tk 0.00");
    expect(formatTaka(undefined)).toBe("Tk 0.00");
    expect(formatTaka("abc")).toBe("Tk 0.00");
  });
});
