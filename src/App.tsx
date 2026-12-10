import { Toaster } from "@/components/ui/toaster";
import { Toaster as Sonner } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { MotionConfig } from "framer-motion";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createBrowserRouter, createRoutesFromElements, RouterProvider, Route, Navigate } from "react-router-dom";
import { MainLayout, PrintLayout } from "./components/layout/MainLayout";
import { ThemeProvider } from "./contexts/ThemeContext";
import { AuthProvider } from "./contexts/AuthContext";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import Receivables from "./pages/billing/Receivables";
import DataImport from "./pages/settings/DataImport";
import DeliveryReturns from "./pages/receive/DeliveryReturns";
import DeliveryTracking from "./pages/transport/DeliveryTracking";
import DeliveryTargets from "./pages/transport/DeliveryTargets";
import OrderEntry from "./pages/orders/OrderEntry";
import OrderListPage from "./pages/orders/OrderListPage";
import RouteWiseOrderList from "./pages/orders/RouteWiseOrderList";
import AssignedOrderList from "./pages/orders/AssignedOrderList";
import DistributionCockpit from "./pages/orders/DistributionCockpit";
import ApprovalForCollection from "./pages/orders/ApprovalForCollection";
import MISReport from "./pages/orders/MISReport";
import CollectionDeposits from "./pages/billing/CollectionDeposits";
import CollectionReports from "./pages/billing/CollectionReports";
import RemainingCashList from "./pages/orders/RemainingCashList";
import ReceiveFactory from "./pages/receive/ReceiveFactory";
import ReceiveDepot from "./pages/receive/ReceiveDepot";
import ReceiveReturn from "./pages/receive/ReceiveReturn";
import ReceiveList from "./pages/receive/ReceiveList";
import ReceiveReport from "./pages/receive/ReceiveReport";
import OpeningStockList from "./pages/receive/OpeningStockList";
import OpeningStockForm from "./pages/receive/OpeningStockForm";
import OpeningStockDetail from "./pages/receive/OpeningStockDetail";
import OrderDeliveryList from "./pages/orders/OrderDeliveryList";
import OrderDeliveryDetail from "./pages/orders/OrderDeliveryDetail";
import OrderTrackingPage from "./pages/orders/OrderTrackingPage";
import PackingBoard from "./pages/orders/PackingBoard";
import PackingReport from "./pages/orders/PackingReport";
import PickingOrdersList from "./pages/orders/PickingOrdersList";
import PickingOrderCreate from "./pages/orders/PickingOrderCreate";
import PickingOrderDetail from "./pages/orders/PickingOrderDetail";
import PickingOrderPrint from "./pages/orders/PickingOrderPrint";
import VehicleLoading from "./pages/VehicleLoading";
import StockMaintenance from "./pages/StockMaintenance";
import StockAdjustment from "./pages/StockAdjustment";
import NewAdjustment from "./pages/NewAdjustment";
import AdjustmentRequest from "./pages/AdjustmentRequest";
import Reconciliation from "./pages/Reconciliation";
import DepotDeliveryList from "./pages/delivery/DepotDeliveryList";
import DepotDeliveryForm from "./pages/delivery/DepotDeliveryForm";
import DepotDeliveryDetail from "./pages/delivery/DepotDeliveryDetail";
import SampleGiftDeliveryList from "./pages/delivery/SampleGiftDeliveryList";
import SampleGiftDeliveryForm from "./pages/delivery/SampleGiftDeliveryForm";
import SampleGiftDeliveryDetail from "./pages/delivery/SampleGiftDeliveryDetail";
import SampleGiftDraftPreview from "./pages/delivery/SampleGiftDraftPreview";
import ExportDeliveryList from "./pages/delivery/ExportDeliveryList";
import ExportDeliveryForm from "./pages/delivery/ExportDeliveryForm";
import ExportDeliveryDetail from "./pages/delivery/ExportDeliveryDetail";
import ExportDraftPreview from "./pages/delivery/ExportDraftPreview";
import Company from "./pages/settings/Company";
import Depot from "./pages/settings/Depot";
import Employees from "./pages/settings/Employees";
import Customers from "./pages/settings/Customers";
import Vendors from "./pages/settings/Vendors";
import Products from "./pages/settings/Products";
import ShippingPoints from "./pages/settings/ShippingPoints";
import RouteShippingPoints from "./pages/settings/RouteShippingPoints";
import UOM from "./pages/settings/UOM";
import PrimaryPackaging from "./pages/settings/PrimaryPackaging";
import PriceSetup from "./pages/settings/PriceSetup";
import RoleMaster from "./pages/settings/RoleMaster";
import ChemistShop from "./pages/settings/ChemistShop";
import Doctor from "./pages/settings/Doctor";
import NotFound from "./pages/NotFound";
import VehicleManagement from "./pages/transport/VehicleManagement";
import DriverManagement from "./pages/transport/DriverManagement";
import TripAssignment from "./pages/transport/TripAssignment";
import ExpenseManagement from "./pages/transport/ExpenseManagement";
import TransportReports from "./pages/transport/TransportReports";
import AuditLogsPage from "./pages/platform/AuditLogsPage";
import ReportCenterPage from "./pages/platform/ReportCenterPage";
import ProfilePage from "./pages/ProfilePage";

const queryClient = new QueryClient();

const router = createBrowserRouter(
  createRoutesFromElements(
    <>
              <Route path="/login" element={<Login />} />
              {/* Accounts are created by an administrator (Master Data > Employees); no public sign-up. */}
              <Route path="/signup" element={<Navigate to="/login" replace />} />
              <Route path="/" element={<MainLayout><Dashboard /></MainLayout>} />
              {/* Legacy screens: superseded by Stock Receive and the order delivery screens (code kept). */}
              <Route path="/warehouse/receipt" element={<Navigate to="/receive/list" replace />} />
              <Route path="/warehouse/issuance" element={<Navigate to="/orders/delivery" replace />} />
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
              <Route path="/delivery/sample-gift/:id/edit" element={<MainLayout><SampleGiftDeliveryForm /></MainLayout>} />
              <Route path="/delivery/sample-gift/:id/preview" element={<MainLayout><SampleGiftDraftPreview /></MainLayout>} />
              <Route path="/delivery/sample-gift/:id" element={<MainLayout><SampleGiftDeliveryDetail /></MainLayout>} />
              <Route path="/delivery/export" element={<MainLayout><ExportDeliveryList /></MainLayout>} />
              <Route path="/delivery/export/new" element={<MainLayout><ExportDeliveryForm /></MainLayout>} />
              <Route path="/delivery/export/:id/edit" element={<MainLayout><ExportDeliveryForm /></MainLayout>} />
              <Route path="/delivery/export/:id/preview" element={<MainLayout><ExportDraftPreview /></MainLayout>} />
              <Route path="/delivery/export/:id" element={<MainLayout><ExportDeliveryDetail /></MainLayout>} />
              <Route path="/receive/factory" element={<MainLayout><ReceiveFactory /></MainLayout>} />
              <Route path="/receive/depot" element={<MainLayout><ReceiveDepot /></MainLayout>} />
              <Route path="/receive/return" element={<MainLayout><ReceiveReturn /></MainLayout>} />
              <Route path="/receive/opening-stock" element={<MainLayout><OpeningStockList /></MainLayout>} />
              <Route path="/receive/opening-stock/new" element={<MainLayout><OpeningStockForm /></MainLayout>} />
              <Route path="/receive/opening-stock/:id/edit" element={<MainLayout><OpeningStockForm /></MainLayout>} />
              <Route path="/receive/opening-stock/:id" element={<MainLayout><OpeningStockDetail /></MainLayout>} />
              <Route path="/stock-receive/opening-stock" element={<Navigate to="/receive/opening-stock" replace />} />
              <Route path="/receive/list" element={<MainLayout><ReceiveList /></MainLayout>} />
              <Route path="/receive/delivery-returns" element={<MainLayout><DeliveryReturns /></MainLayout>} />
              <Route path="/receive/report/:id" element={<PrintLayout><ReceiveReport /></PrintLayout>}/>
              <Route path="/warehouse/issuance/loading" element={<MainLayout><VehicleLoading /></MainLayout>} />
              <Route path="/warehouse/maintenance" element={<MainLayout><StockMaintenance /></MainLayout>} />
              <Route path="/warehouse/adjustment" element={<MainLayout><StockAdjustment /></MainLayout>} />
              <Route path="/warehouse/adjustment/new" element={<MainLayout><NewAdjustment /></MainLayout>} />
              <Route path="/warehouse/adjustment/request" element={<MainLayout><AdjustmentRequest /></MainLayout>} />
              {/* Legacy duplicates of Transport and Master Data screens (code kept). */}
              <Route path="/distribution/vehicles" element={<Navigate to="/transport/vehicles" replace />} />
              <Route path="/distribution/drivers" element={<Navigate to="/transport/drivers" replace />} />
              <Route path="/distribution/routes" element={<Navigate to="/settings/route-shipping-points" replace />} />
              <Route path="/distribution/reconciliation" element={<MainLayout><Reconciliation /></MainLayout>} />
              <Route path="/platform/audit-logs" element={<MainLayout><AuditLogsPage /></MainLayout>} />
              <Route path="/platform/reports" element={<MainLayout><ReportCenterPage /></MainLayout>} />
              <Route path="/masters" element={<Navigate to="/distribution/cockpit" replace />} />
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
    </>
  )
);

const App = () => (
  <QueryClientProvider client={queryClient}>
    <AuthProvider>
      <ThemeProvider>
        <TooltipProvider>
          <Toaster />
          <Sonner />
          {/* No sliding or scaling animations: pages and cards appear in place, so screens do not jump. */}
          <MotionConfig reducedMotion="always">
            <RouterProvider router={router} />
          </MotionConfig>
        </TooltipProvider>
      </ThemeProvider>
    </AuthProvider>
  </QueryClientProvider>
);

export default App;
