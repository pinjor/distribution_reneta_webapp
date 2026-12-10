/**
 * Who (and which van) may be picked in a form. One rule for every picker in the app:
 * only active, unblocked records of the right role, and of the right depot when the depot is known.
 */

export interface PickablePerson {
  role?: string | null;
  designation?: string | null;
  depot_id?: number | null;
  is_active?: boolean | null;
  is_blocked?: boolean | null;
}

export interface PickableVehicle {
  depot_id?: number | null;
  is_active?: boolean | null;
  status?: string | null;
}

export type PersonKind = "sales" | "delivery";

/** Not deactivated and not blocked. */
export function isAvailable(person: PickablePerson): boolean {
  return person.is_active !== false && person.is_blocked !== true;
}

/** Sales officer (PSO): the order-entry role, or a sales / PSO designation. */
export function isSalesOfficer(person: PickablePerson): boolean {
  return person.role === "user" || /\b(pso|sales)\b/i.test(person.designation || "");
}

/** Delivery person (DA): uses the delivery app. */
export function isDeliveryPerson(person: PickablePerson): boolean {
  return person.role === "delivery";
}

/** Same depot, when one is known; people without a depot (head office) are left out of a depot's list. */
export function inDepot(record: { depot_id?: number | null }, depotId: number | null | undefined): boolean {
  if (depotId == null) return true;
  return record.depot_id === depotId;
}

/**
 * People who may be picked as a sales officer or delivery person.
 * `keepId` keeps the current choice listed (e.g. an older order's PSO who has since moved).
 */
export function pickPeople<T extends PickablePerson & { id?: number | string }>(
  people: T[],
  kind: PersonKind,
  depotId?: number | null,
  keepId?: number | string | null,
): T[] {
  const ofKind = kind === "sales" ? isSalesOfficer : isDeliveryPerson;
  return people.filter(
    (person) =>
      (keepId != null && keepId !== "" && String(person.id) === String(keepId)) ||
      (isAvailable(person) && ofKind(person) && inDepot(person, depotId)),
  );
}

/** Vans that may be assigned: active, not in the workshop, of the depot when known. */
export function pickVehicles<T extends PickableVehicle & { id?: number | string }>(
  vehicles: T[],
  depotId?: number | null,
  keepId?: number | string | null,
): T[] {
  return vehicles.filter(
    (vehicle) =>
      (keepId != null && keepId !== "" && String(vehicle.id) === String(keepId)) ||
      (vehicle.is_active !== false &&
        !/maintenance|inactive|retired/i.test(vehicle.status || "") &&
        inDepot(vehicle, depotId)),
  );
}
