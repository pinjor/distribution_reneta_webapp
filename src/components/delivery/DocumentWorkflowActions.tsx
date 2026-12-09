import { useState } from "react";
import { CheckCircle2, Loader2, PackageCheck, Send, XCircle, Ban } from "lucide-react";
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

type Action = "submit" | "approve" | "reject" | "deliver" | "cancel";

export interface DocumentWorkflowApi {
  submit: (id: number) => Promise<any>;
  approve: (id: number) => Promise<any>;
  reject: (id: number, reason: string) => Promise<any>;
  deliver: (id: number) => Promise<any>;
  cancel: (id: number, reason: string) => Promise<any>;
}

const WORKFLOW_ROLES = new Set(["admin", "manager"]);
const NEEDS_REASON: Action[] = ["reject", "cancel"];

/**
 * Sample/Gift and Export document actions (manager's card style):
 * Draft -> Submit or Cancel; Submitted -> Approve (stock leaves the depot) or Reject; Approved -> Mark Delivered.
 * The server enforces status, depot, role and "not your own document"; the buttons only reflect them.
 */
export function DocumentWorkflowActions({
  document,
  workflow,
  onChanged,
}: {
  document: { id: number; delivery_number: string; status: string };
  workflow: DocumentWorkflowApi;
  onChanged: (updated: any) => void;
}) {
  const { toast } = useToast();
  const { user, hasPermission } = useAuth();
  const [pending, setPending] = useState<Action | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);

  const role = String(user?.role || "").toLowerCase();
  const canWork = WORKFLOW_ROLES.has(role);
  const status = document.status || "Draft";
  const allowed: Record<Action, boolean> = {
    submit: canWork && status === "Draft",
    cancel: canWork && status === "Draft",
    approve: canWork && status === "Submitted" && hasPermission("inventory.approve"),
    reject: canWork && status === "Submitted" && hasPermission("inventory.approve"),
    deliver: canWork && status === "Approved",
  };

  const copy: Record<Action, { title: string; body: string; confirm: string }> = {
    submit: {
      title: "Submit for approval",
      body: `Submit ${document.delivery_number}? It can no longer be edited; another manager or an administrator approves it.`,
      confirm: "Submit",
    },
    approve: {
      title: "Approve and issue stock",
      body: `Approve ${document.delivery_number}? The stock leaves the depot now (earliest expiry first). This cannot be undone.`,
      confirm: "Approve",
    },
    reject: {
      title: "Reject document",
      body: `Reject ${document.delivery_number}? No stock moves. The reason is kept on the document.`,
      confirm: "Reject",
    },
    deliver: {
      title: "Mark as delivered",
      body: `Confirm ${document.delivery_number} reached the recipient? Stock is not changed.`,
      confirm: "Mark delivered",
    },
    cancel: {
      title: "Cancel draft",
      body: `Cancel ${document.delivery_number}? No stock has moved for it. This cannot be undone.`,
      confirm: "Cancel draft",
    },
  };

  const open = (action: Action) => {
    setReason("");
    setPending(action);
  };

  const handleConfirm = async (event: React.MouseEvent) => {
    event.preventDefault();
    if (!pending || busy) return;
    if (NEEDS_REASON.includes(pending) && !reason.trim()) {
      toast({ title: "Reason required", description: "Enter the reason before you continue.", variant: "destructive" });
      return;
    }
    setBusy(true);
    try {
      const id = document.id;
      const updated =
        pending === "submit" ? await workflow.submit(id)
        : pending === "approve" ? await workflow.approve(id)
        : pending === "reject" ? await workflow.reject(id, reason.trim())
        : pending === "deliver" ? await workflow.deliver(id)
        : await workflow.cancel(id, reason.trim());
      toast({ title: `${document.delivery_number} is ${updated?.status || "updated"}` });
      setPending(null);
      onChanged(updated);
    } catch (error: any) {
      toast({ title: "Action failed", description: error?.message, variant: "destructive" });
    } finally {
      setBusy(false);
    }
  };

  const primary = "bg-[#0C4CA1] text-white hover:bg-[#08357A]";
  const outline = "border-[#0C4CA1] bg-white text-[#0C4CA1] hover:bg-[#E7EEF8] hover:text-[#08357A]";
  const danger = "border-red-200 bg-white text-red-600 hover:bg-red-50 hover:text-red-700";
  const text = pending ? copy[pending] : null;

  if (!Object.values(allowed).some(Boolean)) return null;

  return (
    <>
      {allowed.cancel && (
        <Button size="sm" variant="outline" className={danger} onClick={() => open("cancel")} disabled={busy}>
          <Ban className="h-4 w-4 mr-2" />
          Cancel
        </Button>
      )}
      {allowed.submit && (
        <Button size="sm" className={primary} onClick={() => open("submit")} disabled={busy}>
          <Send className="h-4 w-4 mr-2" />
          Submit
        </Button>
      )}
      {allowed.reject && (
        <Button size="sm" variant="outline" className={danger} onClick={() => open("reject")} disabled={busy}>
          <XCircle className="h-4 w-4 mr-2" />
          Reject
        </Button>
      )}
      {allowed.approve && (
        <Button size="sm" className={primary} onClick={() => open("approve")} disabled={busy}>
          <CheckCircle2 className="h-4 w-4 mr-2" />
          Approve
        </Button>
      )}
      {allowed.deliver && (
        <Button size="sm" variant="outline" className={outline} onClick={() => open("deliver")} disabled={busy}>
          <PackageCheck className="h-4 w-4 mr-2" />
          Mark Delivered
        </Button>
      )}

      <AlertDialog open={pending !== null} onOpenChange={(value) => !value && !busy && setPending(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{text?.title}</AlertDialogTitle>
            <AlertDialogDescription>{text?.body}</AlertDialogDescription>
          </AlertDialogHeader>
          {pending && NEEDS_REASON.includes(pending) && (
            <div className="space-y-1">
              <Label htmlFor="workflow-reason">Reason *</Label>
              <Textarea
                id="workflow-reason"
                value={reason}
                onChange={(event) => setReason(event.target.value)}
                placeholder="Why?"
                className="border-[#D5E1F2] bg-white"
              />
            </div>
          )}
          <AlertDialogFooter>
            <AlertDialogCancel disabled={busy}>Back</AlertDialogCancel>
            <AlertDialogAction onClick={handleConfirm} disabled={busy} className={primary}>
              {busy && <Loader2 className="h-4 w-4 mr-2 animate-spin" />}
              {text?.confirm}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  );
}
