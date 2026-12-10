import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { DemoLoginPanel } from "./DemoLoginPanel";
import type { DemoAccount } from "@/lib/demoUsers";

const DEMO_ACCOUNTS: DemoAccount[] = [
  {
    id: 1,
    role: "admin",
    role_label: "Administrator",
    description: "Head office · full access",
    name: "Staging Admin",
    email: "admin@staging.test",
    depot_name: null,
  },
  {
    id: 2,
    role: "manager",
    role_label: "Depot Manager",
    description: "Depot ops & approvals",
    name: "Dhaka Manager",
    email: "manager.dhaka@staging.test",
    depot_name: "Dhaka Central Depot",
  },
  {
    id: 3,
    role: "user",
    role_label: "Order Entry (PSO)",
    description: "Create & view orders",
    name: "Dhaka Order Entry",
    email: "orders.dhaka@staging.test",
    depot_name: "Dhaka Central Depot",
  },
  {
    id: 4,
    role: "warehouse",
    role_label: "Warehouse",
    description: "Stock receive & transfers",
    name: "Dhaka Warehouse",
    email: "warehouse.dhaka@staging.test",
    depot_name: "Dhaka Central Depot",
  },
  {
    id: 5,
    role: "transport",
    role_label: "Transport",
    description: "Memos, vehicles & trips",
    name: "Dhaka Transport",
    email: "transport.dhaka@staging.test",
    depot_name: "Dhaka Central Depot",
  },
  {
    id: 6,
    role: "billing",
    role_label: "Billing",
    description: "Validation & collections",
    name: "Dhaka Billing",
    email: "billing.dhaka@staging.test",
    depot_name: "Dhaka Central Depot",
  },
  {
    id: 7,
    role: "finance",
    role_label: "Finance",
    description: "Deposits & reconciliation",
    name: "Dhaka Finance",
    email: "finance.dhaka@staging.test",
    depot_name: "Dhaka Central Depot",
  },
];

describe("DemoLoginPanel", () => {
  it("renders nothing when no demo accounts are provided", () => {
    const { container } = render(<DemoLoginPanel accounts={[]} onSelect={vi.fn()} />);
    expect(container.firstChild).toBeNull();
  });

  it("renders all 7 web roles and triggers onSelect with the clicked account", () => {
    const onSelect = vi.fn();
    render(<DemoLoginPanel accounts={DEMO_ACCOUNTS} onSelect={onSelect} />);

    for (const acc of DEMO_ACCOUNTS) {
      const escaped = acc.role_label.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      expect(screen.getByRole("button", { name: new RegExp(escaped, "i") })).toBeInTheDocument();
    }

    const adminButton = screen.getByRole("button", { name: /Administrator/i });
    expect(adminButton.className).toContain("sm:col-span-2");

    fireEvent.click(screen.getByRole("button", { name: /Warehouse/i }));
    expect(onSelect).toHaveBeenCalledTimes(1);
    expect(onSelect).toHaveBeenCalledWith(DEMO_ACCOUNTS[3]);
  });

  it("disables all role buttons while a login request is in flight", () => {
    render(
      <DemoLoginPanel
        accounts={DEMO_ACCOUNTS}
        onSelect={vi.fn()}
        activeRole="billing"
        isLoading
      />,
    );

    const buttons = screen.getAllByRole("button");
    expect(buttons).toHaveLength(7);
    for (const button of buttons) {
      expect(button).toBeDisabled();
    }
  });
});
