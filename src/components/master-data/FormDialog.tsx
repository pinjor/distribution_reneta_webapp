import type { FormEvent, ReactNode } from "react";
import type { LucideIcon } from "lucide-react";
import { Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { dialogContentClass } from "@/components/transport/transportUi";
import { cn } from "@/lib/utils";

interface FormDialogProps {
  open: boolean;
  /** Close (Cancel, Escape, click outside). Ignored while busy. */
  onClose: () => void;
  onSubmit: () => void;
  title: string;
  description?: string;
  icon: LucideIcon;
  submitLabel: string;
  busy?: boolean;
  canSubmit?: boolean;
  /** Left side of the footer, e.g. an Active switch when editing. */
  footerStart?: ReactNode;
  /** Wider dialog for long forms. */
  wide?: boolean;
  children: ReactNode;
}

/**
 * Add / edit form in a modal, the master-data pattern (same look as UOM, Products, Employees):
 * header with icon, title and purpose; scrolling body; footer with Cancel and the save button.
 */
export function FormDialog({
  open,
  onClose,
  onSubmit,
  title,
  description,
  icon: Icon,
  submitLabel,
  busy = false,
  canSubmit = true,
  footerStart,
  wide = false,
  children,
}: FormDialogProps) {
  const block = (event: Event) => {
    if (busy) event.preventDefault();
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!busy && canSubmit) onSubmit();
  };

  return (
    <Dialog open={open} onOpenChange={(next) => !next && !busy && onClose()}>
      <DialogContent
        className={cn(dialogContentClass, wide && "max-w-[920px]")}
        onPointerDownOutside={block}
        onInteractOutside={block}
        onEscapeKeyDown={block}
      >
        <DialogHeader className="shrink-0 space-y-0.5 border-b border-[#D5E1F2] px-5 py-3 text-left dark:border-[#2C3B50]">
          <div className="flex items-start gap-3 pr-6">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#EAF2FC] text-[#0C4CA1] dark:bg-[#1B304D] dark:text-[#70ADFF]">
              <Icon className="h-4 w-4" />
            </span>
            <div>
              <DialogTitle className="text-base font-semibold text-[#0B1B33] dark:text-[#F1F5F9]">{title}</DialogTitle>
              {description && (
                <DialogDescription className="text-sm text-[#64748B] dark:text-[#A9B8CC]">{description}</DialogDescription>
              )}
            </div>
          </div>
        </DialogHeader>
        <form onSubmit={submit} className="flex min-h-0 flex-1 flex-col">
          <div className="nt-form nt-form-compact min-h-0 flex-1 overflow-y-auto px-5 py-4">{children}</div>
          <DialogFooter className="shrink-0 gap-2 border-t border-[#D5E1F2] px-5 py-3 dark:border-[#2C3B50] sm:justify-between">
            {footerStart ?? <span />}
            <div className="flex items-center gap-2">
              <Button type="button" variant="ntSecondary" onClick={onClose} disabled={busy}>
                Cancel
              </Button>
              <Button type="submit" variant="ntPrimary" disabled={busy || !canSubmit}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                {submitLabel}
              </Button>
            </div>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
