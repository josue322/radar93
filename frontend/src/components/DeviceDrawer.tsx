import React, { useMemo, useState } from "react";
import { Ban, Download, Search, ShieldAlert } from "lucide-react";
import type { RadarDevice } from "../types/radar";

interface DeviceDrawerProps {
  devices: RadarDevice[];
  selectedMac: string | null;
  showOfflineGhosts: boolean;
  onToggleOfflineGhosts: () => void;
  onSelectDevice: (device: RadarDevice) => void;
  onQuickKick: (mac: string) => void;
}

export const DeviceDrawer: React.FC<DeviceDrawerProps> = ({
  devices,
  selectedMac,
  showOfflineGhosts,
  onToggleOfflineGhosts,
  onSelectDevice,
  onQuickKick,
}) => {
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<"all" | "online" | "unknown" | "blocked">("all");

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return devices.filter((d) => {
      if (filter === "online" && !d.is_online) return false;
      if (filter === "unknown" && d.trust_status !== "unknown") return false;
      if (filter === "blocked" && d.trust_status !== "blocked") return false;
      if (!q) return true;
      return (
        d.ip.toLowerCase().includes(q) ||
        d.mac.toLowerCase().includes(q) ||
        d.display_name.toLowerCase().includes(q) ||
        d.vendor.toLowerCase().includes(q)
      );
    });
  }, [devices, query, filter]);

  return (
    <section className="crt-panel rounded-lg p-3.5 font-mono-tabular">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#00ff55]/20 pb-2.5">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-xs font-bold tracking-wider text-[#d9ffe4]">
            INVENTARIO DE DISPOSITIVOS ({filtered.length})
          </h2>
          <div className="flex items-center gap-1 text-[10px]">
            {(
              [
                ["all", "TODOS"],
                ["online", "ONLINE"],
                ["unknown", "DESCONOCIDOS"],
                ["blocked", "BLOQUEADOS"],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                onClick={() => setFilter(key)}
                className={`cursor-pointer rounded border px-2 py-0.5 transition ${
                  filter === key
                    ? "border-[#00ff55] bg-[#00ff55]/20 text-white"
                    : "border-[#00ff55]/25 bg-[#020c05] text-[#7ed99b]"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-[11px]">
          <label className="inline-flex cursor-pointer items-center gap-1.5 text-[10px] text-[#8ef2ab]">
            <input
              type="checkbox"
              checked={showOfflineGhosts}
              onChange={onToggleOfflineGhosts}
              className="accent-[#00ff55]"
            />
            Mostrar Ghosts Offline en Radar
          </label>

          <div className="relative">
            <Search className="pointer-events-none absolute left-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#00ff55]/60" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Filtrar IP, MAC, Vendor..."
              className="w-56 rounded border border-[#00ff55]/30 bg-[#010702] py-1 pl-7 pr-2 text-xs text-[#dcffe6] placeholder:text-[#559e6b]/60 focus:border-[#00ff55] focus:outline-none"
            />
          </div>

          <a
            href="/api/devices/export?format=csv"
            className="inline-flex cursor-pointer items-center gap-1 rounded border border-[#00ff55]/35 bg-[#031407] px-2.5 py-1 text-[10px] text-[#b8ffd0] hover:bg-[#00ff55]/15"
          >
            <Download className="h-3 w-3" />
            CSV
          </a>
          <a
            href="/api/devices/export?format=json"
            className="inline-flex cursor-pointer items-center gap-1 rounded border border-[#00ff55]/35 bg-[#031407] px-2.5 py-1 text-[10px] text-[#b8ffd0] hover:bg-[#00ff55]/15"
          >
            <Download className="h-3 w-3" />
            JSON
          </a>
        </div>
      </div>

      <div className="crt-scroll mt-2 max-h-56 overflow-x-auto overflow-y-auto">
        <table className="w-full border-collapse text-left text-[11px]">
          <thead className="sticky top-0 bg-[#031206] text-[10px] uppercase text-[#6fd68f]">
            <tr className="border-b border-[#00ff55]/25">
              <th className="py-1.5 pr-3">Estado</th>
              <th className="py-1.5 pr-3">Nombre / Alias</th>
              <th className="py-1.5 pr-3">IP</th>
              <th className="py-1.5 pr-3">MAC</th>
              <th className="py-1.5 pr-3">Fabricante</th>
              <th className="py-1.5 pr-3">Sector</th>
              <th className="py-1.5 pr-3">RTT</th>
              <th className="py-1.5 pr-3">Puertos</th>
              <th className="py-1.5 text-right">Acción</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((dev) => {
              const isSelected = dev.raw_mac_id === selectedMac;
              return (
                <tr
                  key={dev.raw_mac_id}
                  onClick={() => onSelectDevice(dev)}
                  className={`cursor-pointer border-b border-[#00ff55]/10 transition hover:bg-[#00ff55]/10 ${
                    isSelected ? "bg-[#00ff55]/15" : ""
                  }`}
                >
                  <td className="py-1.5 pr-3">
                    <span className="inline-flex items-center gap-1.5">
                      <span
                        className={`h-2 w-2 rounded-full ${
                          dev.trust_status === "blocked"
                            ? "bg-rose-500"
                            : dev.is_online
                            ? "bg-[#00ff55] shadow-[0_0_6px_#00ff55]"
                            : "bg-zinc-600"
                        }`}
                      />
                      <span className="text-[10px] text-[#9be8b4]">
                        {dev.is_online ? "ONLINE" : "OFFLINE"}
                      </span>
                    </span>
                  </td>
                  <td className="py-1.5 pr-3 font-semibold text-[#e5ffec]">
                    {dev.display_name}
                    {dev.trust_status === "unknown" && dev.is_online && (
                      <ShieldAlert className="ml-1 inline h-3 w-3 text-amber-400" />
                    )}
                  </td>
                  <td className="py-1.5 pr-3 text-[#9effbe]">{dev.ip}</td>
                  <td className="py-1.5 pr-3 text-[#75d894]">{dev.mac}</td>
                  <td className="max-w-[160px] truncate py-1.5 pr-3 text-[#8de0a8]">{dev.vendor}</td>
                  <td className="py-1.5 pr-3 uppercase text-[#66c283]">{dev.device_type}</td>
                  <td className="py-1.5 pr-3 text-[#b8ffd0]">
                    {dev.latency_ms != null ? `${dev.latency_ms}ms` : "--"}
                  </td>
                  <td className="py-1.5 pr-3 text-[#75d894]">
                    {dev.open_ports.slice(0, 4).join(", ") || "--"}
                  </td>
                  <td className="py-1.5 text-right">
                    {!dev.is_gateway && !dev.is_local_host && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onSelectDevice(dev);
                          onQuickKick(dev.raw_mac_id);
                        }}
                        className="inline-flex cursor-pointer items-center gap-1 rounded border border-rose-500/50 bg-rose-500/15 px-2 py-0.5 text-[10px] text-rose-200 hover:bg-rose-500/30"
                      >
                        <Ban className="h-3 w-3" />
                        Expulsar
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
};
