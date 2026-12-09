import { useState } from "react";
import { CheckCircle2, Loader2, PackageCheck, XCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useToast } from "@/hooks/use-toast";
import { useAuth } from "@/contexts/AuthContext";
import { apiEndpoints } from "@/lib/api";

type Action = "approve" | "deliver" | "cancel";

/**
 * Footer actions for a sample/gift or export delivery (stock out, no sale):
 * Pending -> Approve (stock leaves the depot) or Cancel; Dispatched/Shipped -> Mark Delivered.
 * The server enforces status, depot and permission; buttons only reflect them.
 */
export function StockOutActions({
  delivery,
  issuedStatus,
  onChanged,
}: {
  delivery: { id: number; delivery_number: string; status: string };
  issuedStatus: "Dispatched" | "Shipped";
  onChanged: (updated: any) => void;
}) {
  const { toast } = useToast();
  const { hasPermission } = useAuth();
  const [pending, setPending] = useState<Action | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);

  const canApprove = delivery.status === "Pending" && hasPermission("inventory.approve");
  const canCancel = delivery.status === "Pending" && hasPermission("inventory.write");
  const canDeliver = delivery.status === issuedStatus && hasPermission("inventory.write");

  const copy: Record<Action, { title: string; body: string; confirm: string; busy: string }> = {
    approve: {
      title: "Approve and issue stock",
      body: `Approve ${delivery.delivery_number}? The stock leaves the depot now (earliest expiry first) and this cannot be undone.`,
      confirm: "Approve",
      busy: "Approving...",
    },
    deliver: {
      title: "Mark as delivered",
      body: `Confirm ${delivery.delivery_number} reached the recipient? Stock is not changed.`,
      confirm: "Mark delivered",
      busy: "Saving...",
    },
    cancel: {
      title: "Cancel delivery",
      body: `Cancel ${delivery.delivery_number}? No stock has moved for it. This cannot be undone.`,
      confirm: "Cancel delivery",
      busy: "Cancelling...",
    },
  };

  const open = (action: Action) => {
    setReason("");
    setPending(action);
  };

  const handleConfirm = async (event: React.MouseEvent) => {
    event.preventDefault();
    if (!pending) return;
    if (pending === "cancel" && !reason.trim()) {
      toast({ title: "Reason required", description: "Enter why the delivery is cancelled.", variant: "destructive" });
      return;
    }
    setBusy(true);
    try {
      const updated =
        pending === "approve"
          ? await apiEndpoints.stockOut.approve(delivery.id)
          : pending === "deliver"
            ? await apiEndpoints.stockOut.deliver(delivery.id)
            : await apiEndpoints.stockOut.cancel(delivery.id, reason.trim());
      toast({ title: `${delivery.delivery_number} is ${updated?.status || "updated"}` });
      setPending(null);
      onChanged(updated);
    } catch (error: any) {
      toast({ title: "Action failed", description: error?.message, variant: "destructive" });
    } finally {
      setBusy(false);
    }
  };

  if (!canApprove && !canCancel && !canDeliver) return null;
  const text = pending ? copy[pending] : null;

  return (
    <>
      {canCancel ? (
        <Button type="button" variant="ntSecondary" onClick={() => open("cancel")} disabled={busy}>
          <XCircle className="h-3.5 w-3.5" />
          Cancel Delivery
        </Button>
      ) : null}
      {canDeliver ? (
        <Button type="button" variant="ntPrimary" onClick={() => open("deliver")} disabled={busy}>
          <PackageCheck className="h-3.5 w-3.5" />
          Mark Delivered
        </Button>
      ) : null}
      {canApprove ? (
        <Button type="button" variant="ntPrimary" onClick={() => open("approve")} disabled={busy}>
          <CheckCircle2 className="h-3.5 w-3.5" />
          Approve
        </Button>
      ) : null}

      <AlertDialog open={pending !== null} onOpenChange={(next) => !busy && !next && setPending(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{text?.title}</AlertDialogTitle>
            <AlertDialogDescription>{text?.body}</AlertDialogDescription>
          </AlertDialogHeader>
          {pending === "cancel" ? (
            <div className="space-y-1.5">
              <Label htmlFor="stock-out-cancel-reason" className="text-[13px] font-medium text-[#172B4D] dark:text-[#F1F5F9]">
                Reason
              </Label>
              <Textarea
                id="stock-out-cancel-reason"
                value={reason}
                onChange={(event) => setReason(event.target.value)}
                placeholder="Why is this delivery cancelled?"
                className="min-h-[72px] rounded-lg border-[#CBD5E1] text-[13px] shadow-none dark:border-[#2C3B50] dark:bg-[#151F30]"
                disabled={busy}
              />
            </div>
          ) : null}
          <AlertDialogFooter>
            <AlertDialogCancel disabled={busy}>Back</AlertDialogCancel>
            <AlertDialogAction
              onClick={handleConfirm}
              className={pending === "cancel" ? "bg-destructive text-destructive-foreground hover:bg-destructive/90" : undefined}
              disabled={busy}
            >
              {busy ? (
                <>
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                  {text?.busy}
                </>
              ) : (
                text?.confirm
              )}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  );
}
