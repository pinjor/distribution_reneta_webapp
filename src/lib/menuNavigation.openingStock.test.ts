import { describe, expect, it } from "vitest";
import { SIDEBAR_MENU } from "./menuNavigation";

describe("Stock In menu", () => {
  it("lists the receiving screens in workflow order, Opening Stock before All Receipts", () => {
    const stockIn = SIDEBAR_MENU.find((item) => item.title === "Stock In");
    const titles = (stockIn?.subItems || []).map((item) => item.title);
    expect(titles).toEqual([
      "Receive from Factory",
      "Receive from Another Depot",
      "Customer Returns",
      "Undelivered Returns",
      "Opening Stock",
      "All Receipts",
    ]);
    const opening = stockIn?.subItems?.find((item) => item.title === "Opening Stock");
    expect(opening?.path).toBe("/receive/opening-stock");
  });
});
