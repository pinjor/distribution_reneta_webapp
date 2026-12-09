import { createContext, useContext, useEffect, useState } from "react";
import { menuItemForPath } from "@/lib/menuNavigation";
import { guideFor } from "@/lib/pageGuides";

type PageTitle = { title: string; subtitle?: string };
type PageTitleStore = { current: PageTitle | null; set: (value: PageTitle | null) => void };

const PageTitleContext = createContext<PageTitleStore | null>(null);

/** Holds the title of the open page; the top bar shows it. */
export function PageTitleProvider({ children }: { children: React.ReactNode }) {
  const [current, set] = useState<PageTitle | null>(null);
  return <PageTitleContext.Provider value={{ current, set }}>{children}</PageTitleContext.Provider>;
}

/** Called by PageHeader: put this page's title in the top bar while the page is open. */
export function usePublishPageTitle(title: string, subtitle?: string) {
  const store = useContext(PageTitleContext);
  const set = store?.set;
  useEffect(() => {
    if (!set) return;
    set({ title, subtitle });
    return () => set(null);
  }, [set, title, subtitle]);
}

/** The title for the top bar: what the page published, else the menu or guide name of the route. */
export function usePageTitle(pathname: string): PageTitle | null {
  const store = useContext(PageTitleContext);
  if (store?.current) return store.current;
  const menuItem = menuItemForPath(pathname);
  if (menuItem) return { title: menuItem.title.replace(/^\d+\.\s*/, ""), subtitle: menuItem.description };
  const guide = guideFor(pathname);
  return guide?.title ? { title: guide.title, subtitle: guide.purpose } : null;
}
