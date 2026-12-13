import { useEffect, useMemo, useState, type ReactNode } from "react";
import { ArrowDown, ArrowUp, ArrowUpDown } from "lucide-react";
import { motion, useReducedMotion } from "framer-motion";
import { cn } from "@/lib/utils";
import { DataTableEmptyState } from "./DataTableEmptyState";
import { DataTableLoading } from "./DataTableLoading";
import { DataTablePagination } from "./DataTablePagination";
import { DataTableToolbar } from "./DataTableToolbar";
import { paginate } from "./paginate";
import { UNSORTABLE_KEY, nextSort, sortRows } from "./sortRows";
import { isLoadingMessage } from "@/components/ui/loading-skeletons";
import type { DataTableColumn, DataTableSearchProps, SortOrder } from "./types";

interface DataTableProps<T> {
  data: T[];
  columns: DataTableColumn<T>[];
  sortKey?: keyof T | null;
  sortOrder?: SortOrder;
  onSort?: (key: keyof T) => void;
  emptyMessage?: string;
  error?: string;
  loading?: boolean;
  getRowId?: (row: T, index: number) => string | number;
  title?: string;
  description?: string;
  toolbarIcon?: ReactNode;
  search?: DataTableSearchProps;
  toolbarFilters?: ReactNode;
  toolbarActions?: ReactNode;
  /** A full-width row under the toolbar, e.g. date chips (DateQuickFilter) */
  filterBar?: ReactNode;
  pageSizeOptions?: number[];
  initialPageSize?: number;
  resetPageKey?: string | number;
  className?: string;
  onRowClick?: (row: T) => void;
  getRowClassName?: (row: T) => string;
}

export function DataTable<T>({
  data,
  columns,
  sortKey,
  sortOrder,
  onSort,
  emptyMessage = "No data available",
  error,
  loading = false,
  getRowId,
  title,
  description,
  toolbarIcon,
  search,
  toolbarFilters,
  toolbarActions,
  filterBar,
  pageSizeOptions = [10, 20, 50, 100],
  initialPageSize = 10,
  resetPageKey,
  className,
  onRowClick,
  getRowClassName,
}: DataTableProps<T>) {
  const reduceMotion = useReducedMotion();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(initialPageSize);

  useEffect(() => {
    setPage(1);
  }, [resetPageKey, pageSize]);

  // Without onSort the table sorts itself: click a header for ascending, again for descending, again to reset.
  const controlled = Boolean(onSort);
  const [ownSort, setOwnSort] = useState<{ key: keyof T | null; order: SortOrder }>({ key: null, order: "asc" });
  const activeKey = controlled ? sortKey ?? null : ownSort.key;
  const activeOrder = controlled ? sortOrder ?? "asc" : ownSort.order;
  const canSort = (column: DataTableColumn<T>) =>
    controlled ? Boolean(column.sortable) : column.sortable !== false && Boolean(column.label) && !UNSORTABLE_KEY.test(String(column.key));
  const handleSort = (key: keyof T) => {
    if (onSort) onSort(key);
    else {
      const next = nextSort(ownSort.key, ownSort.order, key);
      setOwnSort({ key: next.key as keyof T | null, order: next.order });
      setPage(1);
    }
  };
  const rows = useMemo(() => (controlled ? data : sortRows(data, ownSort.key, ownSort.order)), [controlled, data, ownSort]);

  const paged = paginate(rows, page, pageSize);

  useEffect(() => {
    if (page !== paged.page) {
      setPage(paged.page);
    }
  }, [page, paged.page]);

  const alignClass = (align?: "left" | "center" | "right") =>
    align === "right" ? "text-right" : align === "center" ? "text-center" : "text-left";

  const ariaSort = (columnKey: keyof T): "none" | "ascending" | "descending" => {
    if (activeKey !== columnKey) return "none";
    return activeOrder === "desc" ? "descending" : "ascending";
  };

  return (
    <div
      className={cn(
        "flex min-h-0 flex-col card-elevated overflow-hidden rounded-xl border border-[#D5E1F2] bg-white shadow-[0_16px_40px_-28px_rgba(12,76,161,0.45)] dark:border-[#2C3B50] dark:bg-[#151F30]",
        className,
      )}
    >
      {title || search || toolbarFilters || toolbarActions ? (
        <DataTableToolbar
          title={title}
          description={description}
          icon={toolbarIcon}
          count={title ? data.length : undefined}
          search={search}
          filters={toolbarFilters}
          actions={toolbarActions}
        />
      ) : null}
      {filterBar ? (
        <div className="shrink-0 border-b border-[#D5E1F2] px-4 py-2.5 dark:border-[#2C3B50] sm:px-5">{filterBar}</div>
      ) : null}

      <motion.div
        className={cn("nt-page-scroll min-h-0 flex-1 overflow-x-auto", loading ? "overflow-y-hidden" : "overflow-y-auto")}
        initial={reduceMotion ? false : { opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ duration: reduceMotion ? 0 : 0.16 }}
      >
        <table className="w-full min-w-[720px] caption-bottom text-sm">
          <thead className="sticky top-0 z-10 bg-[#F7FAFE] dark:bg-[#1B283B]">
            <tr className="border-b border-[#D5E1F2] dark:border-[#2C3B50]">
              {columns.map((column) => (
                <th
                  key={String(column.key)}
                  scope="col"
                  aria-sort={canSort(column) ? ariaSort(column.key) : undefined}
                  className={cn(
                    "h-11 px-4 text-left align-middle text-[11px] font-semibold uppercase tracking-wide text-[#64748B] dark:text-[#A9B8CC]",
                    alignClass(column.align),
                    column.headerClassName,
                  )}
                >
                  {canSort(column) ? (
                    <button
                      type="button"
                      onClick={() => handleSort(column.key)}
                      title={`Sort by ${column.label}`}
                      className={cn(
                        "inline-flex items-center gap-1.5 rounded-md transition-colors duration-150 hover:text-[#0C4CA1] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#0C4CA1]/30",
                        column.align === "right" && "w-full justify-end",
                        activeKey === column.key && "text-[#0C4CA1] dark:text-[#70ADFF]",
                      )}
                    >
                      {column.label}
                      <span className="text-[#94A3B8] transition-transform duration-150">
                        {activeKey !== column.key ? (
                          <ArrowUpDown className="h-3.5 w-3.5 opacity-60" />
                        ) : activeOrder === "asc" ? (
                          <ArrowUp className="h-3.5 w-3.5" />
                        ) : (
                          <ArrowDown className="h-3.5 w-3.5" />
                        )}
                      </span>
                    </button>
                  ) : (
                    column.label
                  )}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {loading || (data.length === 0 && isLoadingMessage(emptyMessage)) ? (
              <DataTableLoading columns={columns.length} />
            ) : error ? (
              <DataTableEmptyState message={error} colSpan={columns.length} />
            ) : paged.rows.length === 0 ? (
              <DataTableEmptyState message={emptyMessage} colSpan={columns.length} showTip={!search?.value} />
            ) : (
              paged.rows.map((row, index) => (
                <tr
                  key={getRowId ? String(getRowId(row, index)) : index}
                  tabIndex={onRowClick ? 0 : undefined}
                  onClick={onRowClick ? () => onRowClick(row) : undefined}
                  onKeyDown={
                    onRowClick
                      ? (event) => {
                          if (event.key === "Enter" || event.key === " ") {
                            event.preventDefault();
                            onRowClick(row);
                          }
                        }
                      : undefined
                  }
                  className={cn(
                    "border-b border-[#D5E1F2] transition-colors duration-150 last:border-0 hover:bg-[#F4F8FD] dark:border-[#2C3B50] dark:hover:bg-[#1B304D]/50",
                    onRowClick && "cursor-pointer",
                    getRowClassName?.(row),
                  )}
                >
                  {columns.map((column) => (
                    <td
                      key={String(column.key)}
                      className={cn(
                        "px-4 py-3 align-middle text-[13px] text-[#0B1B33] dark:text-[#F1F5F9]",
                        alignClass(column.align),
                        column.className,
                      )}
                    >
                      {column.render ? column.render(row[column.key], row) : String(row[column.key] ?? "")}
                    </td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </motion.div>

      <DataTablePagination
        page={paged.page}
        pageCount={paged.pageCount}
        pageSize={pageSize}
        total={paged.total}
        start={paged.start}
        end={paged.end}
        pageSizeOptions={pageSizeOptions}
        onPageChange={setPage}
        onPageSizeChange={setPageSize}
      />
    </div>
  );
}
