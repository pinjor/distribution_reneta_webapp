import { describe, expect, it } from "vitest";
import { pickPeople, pickVehicles } from "./pickers";

const staff = [
  { id: 1, role: "admin", depot_id: null, designation: "System Administrator" },
  { id: 3, role: "user", depot_id: 1, designation: "Sales Officer (PSO)" },
  { id: 6, role: "billing", depot_id: 1, designation: "Billing Officer" },
  { id: 7, role: "finance", depot_id: 1, designation: "Accounts Officer" },
  { id: 8, role: "delivery", depot_id: 1, designation: "Delivery Assistant" },
  { id: 9, role: "delivery", depot_id: 1, is_blocked: true },
  { id: 11, role: "delivery", depot_id: 2 },
  { id: 12, role: "user", depot_id: 2, designation: "Sales Officer (PSO)" },
  { id: 13, role: "user", depot_id: 1, is_active: false },
];
const ids = (list: { id: number }[]) => list.map((x) => x.id);

describe("pickers", () => {
  it("PSO list: active sales officers only, of the depot when known", () => {
    expect(ids(pickPeople(staff, "sales"))).toEqual([3, 12]);
    expect(ids(pickPeople(staff, "sales", 1))).toEqual([3]);
  });

  it("delivery list: active, unblocked delivery persons of the depot", () => {
    expect(ids(pickPeople(staff, "delivery", 1))).toEqual([8]);
    expect(ids(pickPeople(staff, "delivery"))).toEqual([8, 11]);
  });

  it("keeps the current choice listed", () => {
    expect(ids(pickPeople(staff, "sales", 1, 12))).toEqual([3, 12]);
  });

  it("vans: active, not in maintenance, of the depot", () => {
    const vans = [
      { id: 1, depot_id: 1, status: "Active" },
      { id: 2, depot_id: 1, status: "Maintenance" },
      { id: 3, depot_id: 2 },
      { id: 4, depot_id: 1, is_active: false },
    ];
    expect(ids(pickVehicles(vans, 1))).toEqual([1]);
    expect(ids(pickVehicles(vans))).toEqual([1, 3]);
  });
});
