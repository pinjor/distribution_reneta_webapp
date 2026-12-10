/** Brand palette — navy family of the card style (was legacy cyan). JS constant for non-CSS usages. */
export const BRAND = {
  from: "#0C4CA1",
  to: "#0C4CA1",
  deep: "#08357A",
  hoverFrom: "#08357A",
  hoverTo: "#08357A",
  tileFrom: "#F3F7FC",
  tileVia: "#E7EEF8",
  tileTo: "#D5E1F2",
} as const;

/** Mild brand gradient for navigation & stat tile cards */
export const brandTileClasses =
  "rounded-2xl border-2 border-brand-from/20 bg-gradient-to-br from-white via-brand-tile-from to-brand-tile-via shadow-[0_4px_20px_-4px_rgba(var(--brand-glow),0.25)] transition-all duration-300 hover:border-brand-from/45 hover:shadow-[0_12px_32px_-8px_rgba(var(--brand-glow),0.45)] hover:-translate-y-1";

/** Solid brand gradient for icons, buttons, accents */
export const brandGradientClasses =
  "bg-gradient-to-r from-brand-from to-brand-to text-white";

export const brandIconBoxClasses =
  "bg-gradient-to-br from-brand-from to-brand-to text-white shadow-sm shadow-brand-from/25";

export const brandLabelClasses = "text-brand-deep";
export const brandMutedClasses = "text-brand-to/80";

/** Unified pill button — white surface, brand-deep title (matches header tabs) */
export const brandButtonClasses =
  "rounded-full bg-white text-brand-deep font-semibold border border-brand-from/35 shadow-sm hover:bg-brand-tile-from hover:border-brand-from/50 hover:shadow-md";

export const brandButtonSoftClasses =
  "rounded-full bg-brand-tile-from text-brand-deep font-semibold border border-brand-from/30 shadow-sm hover:bg-brand-tile-via hover:border-brand-from/45";
