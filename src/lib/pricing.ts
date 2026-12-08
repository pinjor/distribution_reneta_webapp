/**
 * Order money rules, mirrored from the backend (backend/app/services/pricing_service.py, SRS BR-PRICE):
 * line amount = paid quantity × unit price × (1 − discount% / 100). Free goods are never charged; no VAT.
 * Server totals are the source of truth; use these only to preview a line before it is saved.
 */
const round2 = (value: number) => Math.round((value + Number.EPSILON) * 100) / 100;

const toNumber = (value: unknown): number => {
  const num = typeof value === "number" ? value : Number(value);
  return Number.isFinite(num) ? num : 0;
};

export const clampDiscount = (discountPercent: unknown) => Math.min(Math.max(toNumber(discountPercent), 0), 100);

/** Unit price after the line discount. */
export const netUnitPrice = (unitPrice: unknown, discountPercent: unknown) =>
  Math.max(toNumber(unitPrice), 0) * (1 - clampDiscount(discountPercent) / 100);

/** Charged amount of a line: paid quantity only (free goods excluded), rounded to 2 decimals. */
export const lineAmount = (paidQuantity: unknown, unitPrice: unknown, discountPercent: unknown) =>
  round2(Math.max(toNumber(paidQuantity), 0) * netUnitPrice(unitPrice, discountPercent));
