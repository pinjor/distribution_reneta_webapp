import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { emptyTipFor, guideFor } from "./pageGuides";
import { getNavigableMenuItems } from "./menuNavigation";

const appSource = readFileSync(resolve(__dirname, "../App.tsx"), "utf8");
const screenRoutes = [...appSource.matchAll(/<Route path="([^"]+)" element=\{<MainLayout>/g)]
  .map((match) => match[1])
  .filter((path) => path !== "*");

describe("screen guides", () => {
  it("every screen has a guide with at least one step", () => {
    const missing = screenRoutes.filter((path) => !guideFor(path.replace(/:[^/]+/g, "1"))?.steps.length);
    // Legacy aliases kept for old links only.
    const allowed = new Set(["/orders/distribution-cockpit", "/warehouse/issuance/loading"]);
    expect(missing.filter((path) => !allowed.has(path))).toEqual([]);
  });

  it("every menu screen says what it is for and who may open it", () => {
    for (const item of getNavigableMenuItems()) {
      expect(item.description, item.path).toBeTruthy();
      if (item.path !== "/" && item.path !== "/distribution/cockpit") {
        expect(item.permission, item.path).toBeTruthy();
      }
    }
  });

  it("a next step never points at a missing screen", () => {
    for (const path of screenRoutes) {
      const next = guideFor(path.replace(/:[^/]+/g, "1"))?.next;
      if (next) expect(screenRoutes.some((route) => route === next.path), `${path} -> ${next.path}`).toBe(true);
    }
  });
});

describe("empty-list tips", () => {
  it("drops the 'No … yet.' opening and keeps what to do", () => {
    expect(emptyTipFor("/delivery/sample-gift")).toBe("Create one with New Sample Gift.");
    expect(emptyTipFor("/settings/customers")).toBe("Add one with Add New, or load many at once in Data Import.");
    expect(emptyTipFor("/settings/company/")).toBe("Add one with Add New.");
    expect(emptyTipFor("/profile")).toBeUndefined();
  });
});
