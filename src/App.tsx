import { lazy, Suspense } from "react";
import { Toaster } from "@/components/ui/toaster";
import { Toaster as Sonner } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Routes, Route } from "react-router-dom";
import { MainLayout, PrintLayout } from "./components/layout/MainLayout";
import { ThemeProvider } from "./contexts/ThemeContext";
import { AuthProvider } from "./contexts/AuthContext";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import Login from "./pages/Login";

// Pages load on demand (smaller first download); Login stays in the main bundle.
const Dashboard = lazy(() => import("./pages/Dashboard"));
const StockReceipt = lazy(() => import("./pages/StockReceipt"));
const StockIssuance = lazy(() => import("./pages/StockIssuance"));
const OrderEntry = lazy(() => import("./pages/orders/OrderEntry"));
const OrderListPage = lazy(() => import("./pages/orders/OrderListPage"));
const RouteWiseOrderList = lazy(() => import("./pages/orders/RouteWiseOrderList"));
const AssignedOrderList = lazy(() => import("./pages/orders/AssignedOrderList"));
const DistributionCockpit = lazy(() => import("./pages/orders/DistributionCockpit"));
const ApprovalForCollection = lazy(() => import("./pages/orders/ApprovalForCollection"));
const MISReport = lazy(() => import("./pages/orders/MISReport"));
const CollectionDeposits = lazy(() => import("./pages/billing/CollectionDeposits"));
const CollectionReports = lazy(() => import("./pages/billing/CollectionReports"));
const Receivables = lazy(() => import("./pages/billing/Receivables"));
const DataImport = lazy(() => import("./pages/settings/DataImport"));
const RemainingCashList = lazy(() => import("./pages/orders/RemainingCashList"));
const ReceiveFactory = lazy(() => import("./pages/receive/ReceiveFactory"));
const ReceiveDepot = lazy(() => import("./pages/receive/ReceiveDepot"));
const ReceiveReturn = lazy(() => import("./pages/receive/ReceiveReturn"));
const ReceiveList = lazy(() => import("./pages/receive/ReceiveList"));
const DeliveryReturns = lazy(() => import("./pages/receive/DeliveryReturns"));
const ReceiveReport = lazy(() => import("./pages/receive/ReceiveReport"));
const OrderDeliveryList = lazy(() => import("./pages/orders/OrderDeliveryList"));
const OrderDeliveryDetail = lazy(() => import("./pages/orders/OrderDeliveryDetail"));
const OrderTrackingPage = lazy(() => import("./pages/orders/OrderTrackingPage"));
const PackingBoard = lazy(() => import("./pages/orders/PackingBoard"));
const PackingReport = lazy(() => import("./pages/orders/PackingReport"));
const PickingOrdersList = lazy(() => import("./pages/orders/PickingOrdersList"));
const PickingOrderCreate = lazy(() => import("./pages/orders/PickingOrderCreate"));
const PickingOrderDetail = lazy(() => import("./pages/orders/PickingOrderDetail"));
const PickingOrderPrint = lazy(() => import("./pages/orders/PickingOrderPrint"));
const VehicleLoading = lazy(() => import("./pages/VehicleLoading"));
const StockMaintenance = lazy(() => import("./pages/StockMaintenance"));
const StockAdjustment = lazy(() => import("./pages/StockAdjustment"));
const NewAdjustment = lazy(() => import("./pages/NewAdjustment"));
const AdjustmentRequest = lazy(() => import("./pages/AdjustmentRequest"));
const Vehicles = lazy(() => import("./pages/Vehicles"));
const Drivers = lazy(() => import("./pages/Drivers"));
const RoutePlanning = lazy(() => import("./pages/RoutePlanning"));
const Reconciliation = lazy(() => import("./pages/Reconciliation"));
const Masters = lazy(() => import("./pages/Masters"));
const DepotDeliveryList = lazy(() => import("./pages/delivery/DepotDeliveryList"));
const DepotDeliveryForm = lazy(() => import("./pages/delivery/DepotDeliveryForm"));
const DepotDeliveryDetail = lazy(() => import("./pages/delivery/DepotDeliveryDetail"));
const SampleGiftDeliveryList = lazy(() => import("./pages/delivery/SampleGiftDeliveryList"));
const SampleGiftDeliveryForm = lazy(() => import("./pages/delivery/SampleGiftDeliveryForm"));
const SampleGiftDeliveryDetail = lazy(() => import("./pages/delivery/SampleGiftDeliveryDetail"));
const ExportDeliveryList = lazy(() => import("./pages/delivery/ExportDeliveryList"));
const ExportDeliveryForm = lazy(() => import("./pages/delivery/ExportDeliveryForm"));
const ExportDeliveryDetail = lazy(() => import("./pages/delivery/ExportDeliveryDetail"));
const Company = lazy(() => import("./pages/settings/Company"));
const Depot = lazy(() => import("./pages/settings/Depot"));
const Employees = lazy(() => import("./pages/settings/Employees"));
const Customers = lazy(() => import("./pages/settings/Customers"));
const Vendors = lazy(() => import("./pages/settings/Vendors"));
const Products = lazy(() => import("./pages/settings/Products"));
const ShippingPoints = lazy(() => import("./pages/settings/ShippingPoints"));
const RouteShippingPoints = lazy(() => import("./pages/settings/RouteShippingPoints"));
const UOM = lazy(() => import("./pages/settings/UOM"));
const PrimaryPackaging = lazy(() => import("./pages/settings/PrimaryPackaging"));
const PriceSetup = lazy(() => import("./pages/settings/PriceSetup"));
const RoleMaster = lazy(() => import("./pages/settings/RoleMaster"));
const ChemistShop = lazy(() => import("./pages/settings/ChemistShop"));
const Doctor = lazy(() => import("./pages/settings/Doctor"));
const NotFound = lazy(() => import("./pages/NotFound"));
const VehicleManagement = lazy(() => import("./pages/transport/VehicleManagement"));
const DriverManagement = lazy(() => import("./pages/transport/DriverManagement"));
const TripAssignment = lazy(() => import("./pages/transport/TripAssignment"));
const ExpenseManagement = lazy(() => import("./pages/transport/ExpenseManagement"));
const TransportReports = lazy(() => import("./pages/transport/TransportReports"));
const DeliveryTracking = lazy(() => import("./pages/transport/DeliveryTracking"));
const DeliveryTargets = lazy(() => import("./pages/transport/DeliveryTargets"));
const AuditLogsPage = lazy(() => import("./pages/platform/AuditLogsPage"));
const ReportCenterPage = lazy(() => import("./pages/platform/ReportCenterPage"));
const ProfilePage = lazy(() => import("./pages/ProfilePage"));

const queryClient = new QueryClient();

const App = () => (
  <QueryClientProvider client={queryClient}>
    <AuthProvider>
      <ThemeProvider>
        <TooltipProvider>
          <Toaster />
          <Sonner />
          <BrowserRouter>
            <Suspense
              fallback={
                <div className="flex min-h-screen items-center justify-center bg-background">
                  <LoadingSpinner size="lg" />
                </div>
              }
            >
            <Routes>
              <Route path="/login" element={<Login />} />
              {/* Accounts are created by an administrator (Master Data > Employees); no public sign-up. */}
              <Route path="/signup" element={<Navigate to="/login" replace />} />
              <Route path="/" element={<MainLayout><Dashboard /></MainLayout>} />
              <Route path="/warehouse/receipt" element={<MainLayout><StockReceipt /></MainLayout>} />
              <Route path="/warehouse/issuance" element={<MainLayout><StockIssuance /></MainLayout>} />
              <Route path="/orders/new" element={<MainLayout><OrderEntry /></MainLayout>} />
              <Route path="/orders" element={<MainLayout><OrderListPage /></MainLayout>} />
              <Route path="/orders/route-wise" element={<MainLayout><RouteWiseOrderList /></MainLayout>} />
              <Route path="/orders/assigned" element={<MainLayout><AssignedOrderList /></MainLayout>} />
              <Route path="/orders/remaining-cash-list" element={<MainLayout><RemainingCashList /></MainLayout>} />
              <Route path="/orders/collection-approval" element={<MainLayout><ApprovalForCollection /></MainLayout>} />
              <Route path="/orders/mis-report" element={<MainLayout><MISReport /></MainLayout>} />
              <Route path="/distribution/cockpit" element={<MainLayout><DistributionCockpit /></MainLayout>} />
              <Route path="/orders/distribution-cockpit" element={<MainLayout><DistributionCockpit /></MainLayout>} />
              <Route path="/orders/delivery" element={<MainLayout><OrderDeliveryList /></MainLayout>} />
              <Route path="/orders/delivery/:id" element={<MainLayout><OrderDeliveryDetail /></MainLayout>} />
              <Route path="/orders/tracking" element={<MainLayout><OrderTrackingPage /></MainLayout>} />
              <Route path="/orders/picking" element={<MainLayout><PackingBoard /></MainLayout>} />
              <Route path="/orders/picking/report" element={<PrintLayout><PackingReport /></PrintLayout>}/>
              <Route path="/orders/loading-request" element={<MainLayout><PickingOrdersList /></MainLayout>} />
              <Route path="/orders/loading-request/new" element={<MainLayout><PickingOrderCreate /></MainLayout>} />
              <Route path="/orders/loading-request/:id" element={<MainLayout><PickingOrderDetail /></MainLayout>} />
              <Route path="/orders/loading-request/:id/print" element={<PrintLayout><PickingOrderPrint /></PrintLayout>}/>
              <Route path="/orders/loading-list" element={<MainLayout><VehicleLoading /></MainLayout>} />
              <Route path="/delivery/depot" element={<MainLayout><DepotDeliveryList /></MainLayout>} />
              <Route path="/delivery/depot/new" element={<MainLayout><DepotDeliveryForm /></MainLayout>} />
              <Route path="/delivery/depot/:id" element={<MainLayout><DepotDeliveryDetail /></MainLayout>} />
              <Route path="/delivery/sample-gift" element={<MainLayout><SampleGiftDeliveryList /></MainLayout>} />
              <Route path="/delivery/sample-gift/new" element={<MainLayout><SampleGiftDeliveryForm /></MainLayout>} />
              <Route path="/delivery/sample-gift/:id" element={<MainLayout><SampleGiftDeliveryDetail /></MainLayout>} />
              <Route path="/delivery/export" element={<MainLayout><ExportDeliveryList /></MainLayout>} />
              <Route path="/delivery/export/new" element={<MainLayout><ExportDeliveryForm /></MainLayout>} />
              <Route path="/delivery/export/:id" element={<MainLayout><ExportDeliveryDetail /></MainLayout>} />
              <Route path="/receive/factory" element={<MainLayout><ReceiveFactory /></MainLayout>} />
              <Route path="/receive/depot" element={<MainLayout><ReceiveDepot /></MainLayout>} />
              <Route path="/receive/return" element={<MainLayout><ReceiveReturn /></MainLayout>} />
              <Route path="/receive/list" element={<MainLayout><ReceiveList /></MainLayout>} />
              <Route path="/receive/delivery-returns" element={<MainLayout><DeliveryReturns /></MainLayout>} />
              <Route path="/receive/report/:id" element={<PrintLayout><ReceiveReport /></PrintLayout>}/>
              <Route path="/warehouse/issuance/loading" element={<MainLayout><VehicleLoading /></MainLayout>} />
              <Route path="/warehouse/maintenance" element={<MainLayout><StockMaintenance /></MainLayout>} />
              <Route path="/warehouse/adjustment" element={<MainLayout><StockAdjustment /></MainLayout>} />
              <Route path="/warehouse/adjustment/new" element={<MainLayout><NewAdjustment /></MainLayout>} />
              <Route path="/warehouse/adjustment/request" element={<MainLayout><AdjustmentRequest /></MainLayout>} />
              <Route path="/distribution/vehicles" element={<MainLayout><Vehicles /></MainLayout>} />
              <Route path="/distribution/drivers" element={<MainLayout><Drivers /></MainLayout>} />
              <Route path="/distribution/routes" element={<MainLayout><RoutePlanning /></MainLayout>} />
              <Route path="/distribution/reconciliation" element={<MainLayout><Reconciliation /></MainLayout>} />
              <Route path="/platform/audit-logs" element={<MainLayout><AuditLogsPage /></MainLayout>} />
              <Route path="/platform/reports" element={<MainLayout><ReportCenterPage /></MainLayout>} />
              <Route path="/masters" element={<MainLayout><Masters /></MainLayout>} />
              <Route path="/settings/company" element={<MainLayout><Company /></MainLayout>} />
              <Route path="/settings/depot" element={<MainLayout><Depot /></MainLayout>} />
              <Route path="/settings/employees" element={<MainLayout><Employees /></MainLayout>} />
              <Route path="/settings/customers" element={<MainLayout><Customers /></MainLayout>} />
              <Route path="/settings/data-import" element={<MainLayout><DataImport /></MainLayout>} />
              <Route path="/settings/vendors" element={<MainLayout><Vendors /></MainLayout>} />
              <Route path="/settings/products" element={<MainLayout><Products /></MainLayout>} />
              <Route path="/settings/shipping-points" element={<MainLayout><ShippingPoints /></MainLayout>} />
              <Route path="/settings/route-shipping-points" element={<MainLayout><RouteShippingPoints /></MainLayout>} />
              <Route path="/settings/uom" element={<MainLayout><UOM /></MainLayout>} />
              <Route path="/settings/primary-packaging" element={<MainLayout><PrimaryPackaging /></MainLayout>} />
              <Route path="/settings/price-setup" element={<MainLayout><PriceSetup /></MainLayout>} />
              <Route path="/settings/role-master" element={<MainLayout><RoleMaster /></MainLayout>} />
              <Route path="/settings/chemist-shop" element={<MainLayout><ChemistShop /></MainLayout>} />
              <Route path="/settings/doctor" element={<MainLayout><Doctor /></MainLayout>} />
              <Route path="/billing/deposits" element={<MainLayout><CollectionDeposits /></MainLayout>} />
              <Route path="/billing/deposits/remaining-cash" element={<Navigate to="/billing/deposits?receive=1" replace />} />
              <Route path="/billing/reports" element={<MainLayout><CollectionReports /></MainLayout>} />
              <Route path="/billing/receivables" element={<MainLayout><Receivables /></MainLayout>} />
              <Route path="/transport/vehicles" element={<MainLayout><VehicleManagement /></MainLayout>} />
              <Route path="/transport/drivers" element={<MainLayout><DriverManagement /></MainLayout>} />
              <Route path="/transport/trips" element={<MainLayout><TripAssignment /></MainLayout>} />
              <Route path="/transport/expenses" element={<MainLayout><ExpenseManagement /></MainLayout>} />
              <Route path="/transport/reports" element={<MainLayout><TransportReports /></MainLayout>} />
              <Route path="/transport/tracking" element={<MainLayout><DeliveryTracking /></MainLayout>} />
              <Route path="/transport/targets" element={<MainLayout><DeliveryTargets /></MainLayout>} />
              <Route path="/profile" element={<MainLayout><ProfilePage /></MainLayout>} />
              <Route path="*" element={<MainLayout><NotFound /></MainLayout>} />
            </Routes>
            </Suspense>
          </BrowserRouter>
        </TooltipProvider>
      </ThemeProvider>
    </AuthProvider>
  </QueryClientProvider>
);

export default App;
