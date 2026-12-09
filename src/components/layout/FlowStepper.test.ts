import { describe, expect, it } from "vitest";
import { FLOWS, flowFor } from "./FlowStepper";
import { menuItemForPath } from "@/lib/menuNavigation";

describe("flow stepper", () => {
  it("every step with a path opens a menu screen", () => {
    const broken = Object.values(FLOWS)
      .flat()
      .filter((step) => step.path && !menuItemForPath(step.path))
      .map((step) => step.path);
    expect(broken).toEqual([]);
  });

  it("finds the flow for a screen and ignores other screens", () => {
    expect(flowFor("/orders/new")?.[0]).toBe("Order to cash");
    expect(flowFor("/warehouse/maintenance/")?.[0]).toBe("Stock");
    expect(flowFor("/settings/customers")).toBeUndefined();
  });
});
