import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { motion, useReducedMotion } from "framer-motion";
import { Loader2, MapPinned, Navigation, Phone, RefreshCw, Store, Users, Wifi } from "lucide-react";
import { format, formatDistanceToNow } from "date-fns";
import { CircleMarker, MapContainer, Polyline, Popup, TileLayer, Tooltip, useMap } from "react-leaflet";
import type { LatLngBoundsExpression, LatLngExpression } from "leaflet";
import "leaflet/dist/leaflet.css";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ThemeScope } from "@/components/theme/ThemeScope";
import { KpiCard, fieldClass, sectionMotion } from "@/components/transport/transportUi";
import { apiEndpoints } from "@/lib/api";
import { localDateString } from "@/lib/dates";
import { cn } from "@/lib/utils";

interface Position {
  latitude: number;
  longitude: number;
  accuracy_m: number | null;
  source: "app" | "check_in" | "delivery";
  order_id: number | null;
  at: string;
}

interface LiveRow {
  employee_id: number;
  employee_code: string | null;
  name: string;
  phone: string | null;
  depot_name: string | null;
  position: Position | null;
  online: boolean;
  memos_today: number;
  memos_done: number;
}

interface Stop {
  order_id: number;
  memo_number: string | null;
  customer_name: string | null;
  latitude: number;
  longitude: number;
  checked_in_at: string;
  delivery_status: string;
  field_outcome: string | null;
}

interface Trail {
  employee_id: number;
  name: string;
  points: Position[];
  stops: Stop[];
}

// Bangladesh, before anyone has sent a position.
const DEFAULT_CENTER: LatLngExpression = [23.685, 90.3563];
const BRAND = "#0C4CA1";
const ONLINE = "#15803D";
const OFFLINE = "#64748B";
const STOP = "#B45309";

/** Timestamps from the API are UTC without a zone. */
function utc(value: string): Date {
  return new Date(/[zZ]|[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`);
}

const SOURCE_LABEL: Record<Position["source"], string> = {
  app: "App open",
  check_in: "Checked in at shop",
  delivery: "Delivery report",
};

function FitTo({ bounds }: { bounds: LatLngBoundsExpression | null }) {
  const map = useMap();
  const key = JSON.stringify(bounds);
  useEffect(() => {
    if (bounds) map.fitBounds(bounds, { padding: [40, 40], maxZoom: 15 });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return null;
}

export default function DeliveryTracking() {
  const reduceMotion = useReducedMotion();
  const motionProps = sectionMotion(reduceMotion);
  const today = localDateString();
  const [day, setDay] = useState(today);
  const [selected, setSelected] = useState<number | null>(null);
  const isToday = day === today;

  const live = useQuery({
    queryKey: ["tracking-live", day],
    queryFn: async () => (await apiEndpoints.tracking.live({ day })) as { data: LiveRow[]; online_minutes: number },
    refetchInterval: isToday ? 60_000 : false,
  });
  const people = useMemo(() => live.data?.data || [], [live.data]);

  const trail = useQuery({
    queryKey: ["tracking-trail", selected, day],
    enabled: selected !== null,
    queryFn: async () => (await apiEndpoints.tracking.trail(selected!, { day })) as Trail,
    refetchInterval: isToday ? 60_000 : false,
  });

  const withPosition = people.filter((p) => p.position);
  const online = people.filter((p) => p.online).length;
  const memosDone = people.reduce((s, p) => s + p.memos_done, 0);
  const memosToday = people.reduce((s, p) => s + p.memos_today, 0);
  const selectedPerson = people.find((p) => p.employee_id === selected) || null;

  const bounds = useMemo<LatLngBoundsExpression | null>(() => {
    const pts: [number, number][] =
      selected !== null && trail.data
        ? [
            ...trail.data.points.map((p) => [p.latitude, p.longitude] as [number, number]),
            ...trail.data.stops.map((s) => [s.latitude, s.longitude] as [number, number]),
          ]
        : withPosition.map((p) => [p.position!.latitude, p.position!.longitude] as [number, number]);
    return pts.length ? (pts as LatLngBoundsExpression) : null;
  }, [selected, trail.data, withPosition]);

  return (
    <ThemeScope className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
      <div className="nt-page-scroll flex min-h-0 min-w-0 w-full flex-1 flex-col gap-3 overflow-y-auto">
        <motion.div {...motionProps} className="grid shrink-0 grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <KpiCard title="Delivery Persons" value={people.length} icon={Users} accent="purple" />
          <KpiCard title="Online Now" value={isToday ? online : "—"} icon={Wifi} accent="green" />
          <KpiCard title="On the Map" value={withPosition.length} icon={MapPinned} accent="blue" />
          <KpiCard title="Memos Done" value={`${memosDone} / ${memosToday}`} icon={Store} accent="green" />
        </motion.div>

        <motion.div
          {...motionProps}
          className="flex min-h-[36rem] shrink-0 flex-col overflow-hidden rounded-xl border border-[#D5E1F2] bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)] dark:border-[#2C3B50] dark:bg-[#151F30] lg:h-[40rem] lg:flex-row"
        >
          <aside className="flex min-h-0 w-full shrink-0 flex-col border-b border-[#D5E1F2] dark:border-[#2C3B50] lg:w-[320px] lg:border-b-0 lg:border-r">
            <div className="flex items-center gap-2 border-b border-[#D5E1F2] px-3 py-2.5 dark:border-[#2C3B50]">
              <Navigation className="h-4 w-4 text-[#0C4CA1] dark:text-[#70ADFF]" />
              <p className="flex-1 text-[14px] font-semibold text-[#0B1B33] dark:text-[#F1F5F9]">Delivery Tracking</p>
              <Button
                type="button"
                variant="ntSecondary"
                className="!h-8 !px-2"
                onClick={() => {
                  live.refetch();
                  if (selected !== null) trail.refetch();
                }}
                disabled={live.isFetching}
                aria-label="Refresh"
              >
                {live.isFetching ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
              </Button>
            </div>
            <div className="flex items-center gap-2 px-3 py-2">
              <Input
                type="date"
                aria-label="Day"
                value={day}
                max={today}
                onChange={(event) => event.target.value && setDay(event.target.value)}
                className={cn(fieldClass, "!h-8")}
              />
              {selected !== null ? (
                <Button type="button" variant="ntSecondary" className="!h-8 whitespace-nowrap" onClick={() => setSelected(null)}>
                  Show all
                </Button>
              ) : null}
            </div>
            <p className="px-3 pb-2 text-[11px] text-[#64748B] dark:text-[#A9B8CC]">
              Positions come from the delivery app while it is open (about every 2 minutes) and at each check-in. Online = seen in the last{" "}
              {live.data?.online_minutes ?? 10} minutes.
            </p>
            <div className="min-h-0 flex-1 overflow-y-auto px-2 pb-2">
              {live.isLoading ? (
                <div className="flex items-center justify-center py-10 text-[#64748B]">
                  <Loader2 className="h-5 w-5 animate-spin" />
                </div>
              ) : live.isError ? (
                <p className="px-2 py-6 text-center text-[13px] text-[#B91C1C]">
                  {(live.error as Error)?.message || "Unable to load positions"}
                </p>
              ) : people.length === 0 ? (
                <p className="px-2 py-6 text-center text-[13px] text-[#64748B]">No delivery persons in your depot</p>
              ) : (
                people.map((p) => {
                  const active = p.employee_id === selected;
                  return (
                    <button
                      key={p.employee_id}
                      type="button"
                      onClick={() => setSelected(active ? null : p.employee_id)}
                      className={cn(
                        "mb-1 w-full rounded-lg border px-3 py-2 text-left transition-colors",
                        active
                          ? "border-[#0C4CA1] bg-[#EFF6FF] dark:border-[#70ADFF] dark:bg-[#10223D]"
                          : "border-transparent hover:bg-[#F8FAFC] dark:hover:bg-[#1B2638]",
                      )}
                    >
                      <div className="flex items-center gap-2">
                        <span
                          className="h-2.5 w-2.5 shrink-0 rounded-full"
                          style={{ backgroundColor: p.online ? ONLINE : OFFLINE }}
                          aria-label={p.online ? "Online" : "Offline"}
                        />
                        <span className="min-w-0 flex-1 truncate text-[13px] font-medium text-[#0B1B33] dark:text-[#F1F5F9]">{p.name}</span>
                        <span className="text-[11px] tabular-nums text-[#64748B] dark:text-[#A9B8CC]">
                          {p.memos_done}/{p.memos_today}
                        </span>
                      </div>
                      <p className="mt-0.5 truncate pl-[18px] text-[11px] text-[#64748B] dark:text-[#A9B8CC]">
                        {p.position
                          ? `${SOURCE_LABEL[p.position.source]} · ${formatDistanceToNow(utc(p.position.at), { addSuffix: true })}`
                          : "No position this day"}
                      </p>
                    </button>
                  );
                })
              )}
            </div>
          </aside>

          <div className="relative isolate z-0 min-h-[28rem] flex-1">
            <MapContainer center={DEFAULT_CENTER} zoom={7} scrollWheelZoom className="h-full min-h-[28rem] w-full">
              <TileLayer
                attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
              />
              <FitTo bounds={bounds} />

              {selected === null
                ? withPosition.map((p) => (
                    <CircleMarker
                      key={p.employee_id}
                      center={[p.position!.latitude, p.position!.longitude]}
                      radius={9}
                      pathOptions={{ color: "#FFFFFF", weight: 2, fillColor: p.online ? ONLINE : OFFLINE, fillOpacity: 1 }}
                      eventHandlers={{ click: () => setSelected(p.employee_id) }}
                    >
                      <Tooltip direction="top" offset={[0, -8]}>
                        {p.name} · {p.memos_done}/{p.memos_today} memos
                      </Tooltip>
                    </CircleMarker>
                  ))
                : null}

              {selected !== null && trail.data ? (
                <>
                  {trail.data.points.length > 1 ? (
                    <Polyline
                      positions={trail.data.points.map((pt) => [pt.latitude, pt.longitude] as [number, number])}
                      pathOptions={{ color: BRAND, weight: 3, opacity: 0.7 }}
                    />
                  ) : null}
                  {trail.data.stops.map((s, i) => (
                    <CircleMarker
                      key={s.order_id}
                      center={[s.latitude, s.longitude]}
                      radius={8}
                      pathOptions={{ color: "#FFFFFF", weight: 2, fillColor: STOP, fillOpacity: 1 }}
                    >
                      <Popup>
                        <div className="text-[12px]">
                          <p className="font-semibold">
                            {i + 1}. {s.customer_name || "Shop"}
                          </p>
                          <p>Memo {s.memo_number || s.order_id}</p>
                          <p>Checked in {format(utc(s.checked_in_at), "h:mm a")}</p>
                          {s.field_outcome ? <p>Reported: {s.field_outcome.replace("_", " ").toLowerCase()}</p> : null}
                        </div>
                      </Popup>
                    </CircleMarker>
                  ))}
                  {trail.data.points.length ? (
                    <CircleMarker
                      center={[
                        trail.data.points[trail.data.points.length - 1].latitude,
                        trail.data.points[trail.data.points.length - 1].longitude,
                      ]}
                      radius={10}
                      pathOptions={{
                        color: "#FFFFFF",
                        weight: 2,
                        fillColor: selectedPerson?.online ? ONLINE : OFFLINE,
                        fillOpacity: 1,
                      }}
                    >
                      <Tooltip direction="top" offset={[0, -8]} permanent>
                        {trail.data.name} ·{" "}
                        {format(utc(trail.data.points[trail.data.points.length - 1].at), "h:mm a")}
                      </Tooltip>
                    </CircleMarker>
                  ) : null}
                </>
              ) : null}
            </MapContainer>

            {selectedPerson ? (
              <div className="pointer-events-none absolute bottom-3 left-3 z-[500] max-w-[280px] rounded-lg border border-[#D5E1F2] bg-white/95 px-3 py-2 text-[12px] shadow-md dark:border-[#2C3B50] dark:bg-[#151F30]/95">
                <p className="font-semibold text-[#0B1B33] dark:text-[#F1F5F9]">{selectedPerson.name}</p>
                {selectedPerson.phone ? (
                  <p className="flex items-center gap-1 text-[#64748B] dark:text-[#A9B8CC]">
                    <Phone className="h-3 w-3" /> {selectedPerson.phone}
                  </p>
                ) : null}
                <p className="text-[#64748B] dark:text-[#A9B8CC]">
                  {trail.isLoading
                    ? "Loading trail…"
                    : `${trail.data?.stops.length ?? 0} shop check-in(s) · ${trail.data?.points.length ?? 0} position(s)`}
                </p>
              </div>
            ) : null}
          </div>
        </motion.div>
      </div>
    </ThemeScope>
  );
}
