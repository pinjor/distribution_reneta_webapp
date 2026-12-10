import { useEffect } from "react";
import {
  Package,
  Truck,
  FileCheck,
  TruckIcon,
  ClipboardList,
  PlusCircle,
  LayoutGrid,
  BarChart3,
  Warehouse,
  FileBarChart,
} from "lucide-react";
import { KPICard } from "@/components/dashboard/KPICard";
import { StockChart } from "@/components/dashboard/StockChart";
import { DispatchChart } from "@/components/dashboard/DispatchChart";
import { ExpiryAlerts } from "@/components/dashboard/ExpiryAlerts";
import { OrderStatusCard } from "@/components/dashboard/OrderStatusCard";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { QuickActionsGrid, QuickActionsHeading } from "@/components/navigation/QuickActionsGrid";
import { cn } from "@/lib/utils";
import { useQuery } from "@tanstack/react-query";
import { apiEndpoints } from "@/lib/api";
import { useNavigate } from "react-router-dom";
import { MyTasks } from "@/components/dashboard/MyTasks";
import { useAuth } from "@/contexts/AuthContext";

const QUICK_ACTIONS = [
  { title: "New Order", icon: PlusCircle, path: "/orders/new", description: "Create new sales orders" },
  { title: "Review & Validate", icon: ClipboardList, path: "/orders", description: "Check new orders and validate them" },
  { title: "Distribution Cockpit", icon: LayoutGrid, path: "/distribution/cockpit", description: "Open the distribution operations hub" },
  { title: "Stock Maintenance", icon: Warehouse, path: "/warehouse/maintenance", description: "Manage inventory and stock levels" },
  { title: "Collection Reports", icon: BarChart3, path: "/billing/reports", description: "View collection reports and analytics" },
  { title: "MIS Report", icon: FileBarChart, path: "/orders/mis-report", description: "View comprehensive memo lifecycle reports" },
];

const STATUS_ROUTES: Record<string, string> = {
  "Pending Validation": "/orders",
  Validated: "/orders/route-wise",
  Assigned: "/orders/assigned",
  "Fully Delivered": "/orders/remaining-cash-list?status_filter=Fully Collected",
  "Partial Delivered": "/orders/remaining-cash-list?status_filter=Partially Collected",
  Postponed: "/orders/remaining-cash-list?status_filter=Postponed",
  "Pending Collection": "/orders/remaining-cash-list?status_filter=Pending",
};

const Dashboard = () => {
  const navigate = useNavigate();
  const { hasPermission } = useAuth();

  useEffect(() => {
    document.title = "Dashboard | Renata";
  }, []);

  const { data: kpis, isLoading, isError, refetch } = useQuery({
    queryKey: ["dashboard-kpis"],
    queryFn: apiEndpoints.dashboard.kpis,
    retry: false,
  });

  const formatNumber = (num: number | undefined) => {
    if (isError) return "—";
    if (isLoading) return "...";
    return num === undefined ? "0" : num.toLocaleString();
  };

  const om = kpis?.order_management;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-end gap-2">
        <Button
          size="sm"
          className="bg-[#0C4CA1] text-white hover:bg-[#08357A]"
          onClick={() => navigate("/distribution/cockpit")}
        >
          <LayoutGrid className="h-4 w-4 mr-1.5" />
          Open Cockpit
        </Button>
        {hasPermission("orders.write") && (
          <Button
            variant="outline"
            size="sm"
            className="border-[#0C4CA1] bg-white text-[#0C4CA1] hover:bg-[#E7EEF8] hover:text-[#08357A]"
            onClick={() => navigate("/orders/new")}
          >
            <PlusCircle className="h-4 w-4 mr-1.5" />
            New Order
          </Button>
        )}
      </div>

      <MyTasks />

      {isError && (
        <Card className="border-destructive/40 p-4 flex items-center justify-between">
          <p className="text-sm text-destructive">Dashboard KPIs could not be loaded. Values below are not live.</p>
          <Button variant="outline" size="sm" onClick={() => refetch()}>
            Retry
          </Button>
        </Card>
      )}

      {/* KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KPICard
          title="Total Stock"
          value={isLoading ? "..." : formatNumber(kpis?.total_stock)}
          icon={Package}
          description="Units across all depots"
          index={0}
        />
        <KPICard
          title="Orders Today"
          value={isLoading ? "..." : formatNumber(kpis?.orders_today)}
          icon={Truck}
          description="New orders received today"
          index={1}
        />
        <KPICard
          title="Validated"
          value={isLoading ? "..." : formatNumber(kpis?.validated_today)}
          icon={FileCheck}
          description="Awaiting assignment"
          index={2}
        />
        <KPICard
          title="Assigned"
          value={isLoading ? "..." : formatNumber(kpis?.assigned_today)}
          icon={TruckIcon}
          description="Loaded & dispatched"
          index={3}
        />
      </div>

      {/* Order status grid */}
      <Card className="card-elevated border border-[#D5E1F2] bg-white shadow-[0_16px_40px_-28px_rgba(12,76,161,0.45)] overflow-hidden">
        <CardHeader className="pb-4">
          <CardTitle className="flex items-center gap-3 text-lg font-semibold">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#0C4CA1] text-white shadow-[0_8px_16px_-10px_rgba(12,76,161,0.9)]">
              <BarChart3 className="h-4 w-4" />
            </div>
            <div>
              <span className={cn("block text-[#0C4CA1]")}>Order Management Status</span>
              <span className="text-sm font-normal text-[#2C4A73]">
                Live counts across each stage of the order pipeline
              </span>
            </div>
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 2xl:grid-cols-7 gap-4">
            <OrderStatusCard
              status="Pending Validation"
              count={om?.pending_validation ?? 0}
              onClick={() => navigate(STATUS_ROUTES["Pending Validation"])}
            />
            <OrderStatusCard
              status="Validated"
              count={om?.validated ?? 0}
              onClick={() => navigate(STATUS_ROUTES["Validated"])}
            />
            <OrderStatusCard
              status="Assigned"
              count={om?.assigned ?? 0}
              onClick={() => navigate(STATUS_ROUTES["Assigned"])}
            />
            <OrderStatusCard
              status="Fully Delivered"
              count={om?.fully_delivered ?? 0}
              onClick={() => navigate(STATUS_ROUTES["Fully Delivered"])}
            />
            <OrderStatusCard
              status="Partial Delivered"
              count={om?.partially_delivered ?? 0}
              onClick={() => navigate(STATUS_ROUTES["Partial Delivered"])}
            />
            <OrderStatusCard
              status="Postponed"
              count={om?.postponed ?? 0}
              onClick={() => navigate(STATUS_ROUTES["Postponed"])}
            />
            <OrderStatusCard
              status="Pending Collection"
              count={om?.pending_collection ?? 0}
              onClick={() => navigate(STATUS_ROUTES["Pending Collection"])}
            />
          </div>
        </CardContent>
      </Card>

      {/* Quick actions */}
      <div className="rounded-2xl border border-[#D5E1F2] bg-white p-5 shadow-[0_16px_40px_-28px_rgba(12,76,161,0.45)]">
        <QuickActionsHeading className="text-[#0B1B33]" />
        <QuickActionsGrid actions={QUICK_ACTIONS} onNavigate={navigate} tone="logo" />
      </div>

      {/* Charts */}
      <div className="grid gap-6 lg:grid-cols-2">
        <StockChart data={kpis?.stock_by_depot} isLoading={isLoading} isError={isError} />
        <DispatchChart
          pending={om?.pending_validation}
          validated={om?.validated}
          assigned={om?.assigned}
          delivered={(om?.fully_delivered ?? 0) + (om?.partially_delivered ?? 0)}
        />
      </div>

      {/* Expiry alerts */}
      <ExpiryAlerts data={kpis?.expiry_alerts} isLoading={isLoading} isError={isError} />
    </div>
  );
};

export default Dashboard;
