import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, CheckCircle2, ListTodo } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { apiEndpoints } from "@/lib/api";
import { useAuth } from "@/contexts/AuthContext";

type Task = { id: string; title: string; description: string; path?: string; count: number };

/** Usual starting points per permission, shown when nothing is waiting. */
const USUAL_ACTIONS: { permission: string; label: string; path: string }[] = [
  { permission: "orders.write", label: "Create an order", path: "/orders/new" },
  { permission: "orders.validate", label: "Review and validate orders", path: "/orders" },
  { permission: "orders.print", label: "Print memos and assign loadings", path: "/orders/route-wise" },
  { permission: "inventory.write", label: "Receive stock from the factory", path: "/receive/factory" },
  { permission: "billing.approve", label: "Check collection deposits", path: "/billing/deposits" },
  { permission: "reconciliation.read", label: "Reconcile loadings", path: "/distribution/reconciliation" },
  { permission: "masters.write", label: "Load data from Excel", path: "/settings/data-import" },
];

/** What is waiting for the signed-in user (GET /api/dashboard/notifications), each with an Open button. */
export function MyTasks() {
  const navigate = useNavigate();
  const { user, permissions } = useAuth();
  const { data, isLoading } = useQuery({
    queryKey: ["dashboard-notifications"],
    queryFn: async () => (await apiEndpoints.dashboard.notifications())?.items as Task[],
    enabled: !!user,
    refetchInterval: 60_000,
  });
  const tasks = data || [];
  const usual = USUAL_ACTIONS.filter((action) => permissions?.includes(action.permission)).slice(0, 3);

  return (
    <Card className="card-elevated overflow-hidden border border-[#D5E1F2] bg-white shadow-[0_16px_40px_-28px_rgba(12,76,161,0.45)]">
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-3 text-lg font-semibold">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#0C4CA1] text-white">
            <ListTodo className="h-4 w-4" />
          </span>
          <span>
            <span className="block text-[#0C4CA1]">My tasks</span>
            <span className="text-sm font-normal text-[#2C4A73]">
              {tasks.length ? "Waiting for you now. Open one to deal with it." : "Nothing is waiting for you right now."}
            </span>
          </span>
        </CardTitle>
      </CardHeader>
      <CardContent className="pt-0">
        {isLoading ? (
          <p className="text-sm text-[#5C7190]">Loading…</p>
        ) : tasks.length ? (
          <ul className="grid gap-2 md:grid-cols-2 xl:grid-cols-3">
            {tasks.map((task) => (
              <li key={task.id} className="flex items-center justify-between gap-3 rounded-xl border border-[#D5E1F2] bg-[#F7FAFE] px-3 py-2">
                <div className="min-w-0">
                  <p className="text-sm font-semibold text-[#0B1B33]">
                    {task.title} <span className="ml-1 rounded-full bg-[#0C4CA1] px-2 py-0.5 text-[11px] text-white">{task.count}</span>
                  </p>
                  <p className="truncate text-xs text-[#5C7190]">{task.description}</p>
                </div>
                {task.path && (
                  <Button size="sm" className="h-8 shrink-0 bg-[#0C4CA1] text-xs text-white hover:bg-[#08357A]" onClick={() => navigate(task.path as string)}>
                    Open <ArrowRight className="ml-1 h-3.5 w-3.5" />
                  </Button>
                )}
              </li>
            ))}
          </ul>
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
            <span className="text-sm text-[#2C4A73]">{usual.length ? "Usual next steps:" : "All clear."}</span>
            {usual.map((action) => (
              <Button
                key={action.path}
                size="sm"
                variant="outline"
                className="h-8 border-[#0C4CA1] bg-white text-xs text-[#0C4CA1] hover:bg-[#E7EEF8]"
                onClick={() => navigate(action.path)}
              >
                {action.label}
              </Button>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
