import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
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
import { apiEndpoints } from "@/lib/api";

/**
 * Cancel one or more orders (status event CANCEL). Their stock reservations are released by the
 * server. Used where an order can no longer be deleted (it has a memo number or history).
 */
export function CancelOrdersDialog({
  open,
  onOpenChange,
  orders,
  onCancelled,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  orders: Array<{ id: number; label: string }>;
  onCancelled: () => void;
}) {
  const { toast } = useToast();
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (open) setReason("");
  }, [open]);

  const handleConfirm = async (event: React.MouseEvent) => {
    event.preventDefault();
    const text = reason.trim();
    if (!text) {
      toast({ title: "Reason required", description: "Enter why the order is cancelled.", variant: "destructive" });
      return;
    }
    setBusy(true);
    const failed: string[] = [];
    for (const order of orders) {
      try {
        await apiEndpoints.orders.cancel(order.id, text);
      } catch (error: any) {
        failed.push(`${order.label}: ${error?.message || "failed"}`);
      }
    }
    setBusy(false);
    const done = orders.length - failed.length;
    if (done > 0) {
      toast({ title: "Order cancelled", description: `${done} order(s) cancelled; their stock is available again.` });
    }
    if (failed.length) {
      toast({ title: "Some orders were not cancelled", description: failed.join("; "), variant: "destructive" });
    }
    onOpenChange(false);
    onCancelled();
  };

  return (
    <AlertDialog open={open} onOpenChange={(next) => !busy && onOpenChange(next)}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>Cancel {orders.length === 1 ? "Order" : `${orders.length} Orders`}</AlertDialogTitle>
          <AlertDialogDescription>
            {orders.length === 1 ? (
              <>Cancel <strong>{orders[0]?.label}</strong>? </>
            ) : (
              <>Cancel {orders.map((o) => o.label).join(", ")}? </>
            )}
            The memo stays in history and its reserved stock goes back to available. This cannot be undone.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <div className="space-y-1.5">
          <Label htmlFor="cancel-reason" className="text-[13px] font-medium text-[#172B4D] dark:text-[#F1F5F9]">
            Reason
          </Label>
          <Textarea
            id="cancel-reason"
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            placeholder="Why is this order cancelled?"
            className="min-h-[72px] rounded-lg border-[#CBD5E1] text-[13px] shadow-none dark:border-[#2C3B50] dark:bg-[#151F30]"
            disabled={busy}
          />
        </div>
        <AlertDialogFooter>
          <AlertDialogCancel disabled={busy}>Keep order</AlertDialogCancel>
          <AlertDialogAction
            onClick={handleConfirm}
            className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
            disabled={busy}
          >
            {busy ? (
              <>
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                Cancelling...
              </>
            ) : (
              "Cancel order"
            )}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
