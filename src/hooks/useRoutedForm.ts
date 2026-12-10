import { useCallback, useEffect, useRef } from "react";
import { useSearchParams } from "react-router-dom";

interface RoutedFormOptions<Item, Values> {
  /** Draft storage key, unique per page (e.g. "company"). */
  key: string;
  /** Whether the page's form is open right now. */
  isOpen: boolean;
  /** The rows the edit form opens from; null while still loading. */
  items: Item[] | null;
  getId: (item: Item) => string | number;
  /** Open the form empty (the page's own reset + open). */
  onOpenNew: () => void;
  /** Open the form filled from one row. */
  onOpenEdit: (item: Item) => void;
  /** Close and reset the form. */
  onClose: () => void;
  /** The form's values and setter: kept as a draft so a refresh does not lose typing. */
  values?: Values;
  setValues?: (values: Values) => void;
}

/**
 * Keeps a master-data add/edit form in the address (?form=new or ?form=edit&id=5), so a refresh or a shared
 * link opens the same form, and keeps what was typed (session storage) until Cancel or Save.
 *
 * Buttons only call openNew / openEdit / close; the page follows the address.
 */
export function useRoutedForm<Item, Values>({
  key,
  isOpen,
  items,
  getId,
  onOpenNew,
  onOpenEdit,
  onClose,
  values,
  setValues,
}: RoutedFormOptions<Item, Values>) {
  const [params, setParams] = useSearchParams();
  const mode = params.get("form");
  const editId = mode === "edit" ? params.get("id") : null;
  const wantOpen = mode === "new" || Boolean(editId);
  const draftKey = `dms.form.${key}.${editId ?? "new"}`;
  const opening = useRef(false);

  const setAddress = useCallback(
    (change: (next: URLSearchParams) => void) =>
      setParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          change(next);
          return next;
        },
        { replace: true },
      ),
    [setParams],
  );

  // Address says open, page is closed: open it (new, or the row once the list has loaded), then put back the draft.
  useEffect(() => {
    if (!wantOpen || isOpen || opening.current) return;
    if (mode === "new") {
      opening.current = true;
      onOpenNew();
    } else if (items) {
      const row = items.find((item) => String(getId(item)) === editId);
      if (!row) {
        setAddress((next) => {
          next.delete("form");
          next.delete("id");
        });
        return;
      }
      opening.current = true;
      onOpenEdit(row);
    } else {
      return;
    }
    const draft = sessionStorage.getItem(draftKey);
    if (draft && setValues) {
      try {
        setValues(JSON.parse(draft) as Values);
      } catch {
        sessionStorage.removeItem(draftKey);
      }
    }
  }, [wantOpen, isOpen, mode, editId, items, getId, onOpenNew, onOpenEdit, setValues, draftKey, setAddress]);

  useEffect(() => {
    if (isOpen) opening.current = false;
  }, [isOpen]);

  // Address says closed, page is open (Back button, link): close it.
  useEffect(() => {
    if (!wantOpen && isOpen) onClose();
  }, [wantOpen, isOpen, onClose]);

  // Keep the draft while the form is open.
  useEffect(() => {
    if (isOpen && wantOpen && values !== undefined) sessionStorage.setItem(draftKey, JSON.stringify(values));
  }, [isOpen, wantOpen, values, draftKey]);

  const openNew = useCallback(() => {
    sessionStorage.removeItem(`dms.form.${key}.new`);
    setAddress((next) => {
      next.set("form", "new");
      next.delete("id");
    });
  }, [key, setAddress]);

  const openEdit = useCallback(
    (item: Item) => {
      sessionStorage.removeItem(`dms.form.${key}.${getId(item)}`);
      setAddress((next) => {
        next.set("form", "edit");
        next.set("id", String(getId(item)));
      });
    },
    [key, getId, setAddress],
  );

  /** Cancel or saved: forget the draft and close. */
  const close = useCallback(() => {
    sessionStorage.removeItem(draftKey);
    setAddress((next) => {
      next.delete("form");
      next.delete("id");
    });
  }, [draftKey, setAddress]);

  return { openNew, openEdit, close, isEditing: Boolean(editId) };
}
