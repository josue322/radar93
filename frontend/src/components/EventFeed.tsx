import React from "react";
import { Terminal } from "lucide-react";
import type { RadarEventItem } from "../types/radar";

interface EventFeedProps {
  events: RadarEventItem[];
}

export const EventFeed: React.FC<EventFeedProps> = ({ events }) => {
  return (
    <div className="crt-panel flex h-36 flex-col rounded-lg p-3">
      <div className="mb-2 flex items-center justify-between border-b border-[#00ff55]/20 pb-1.5 font-mono-tabular text-[11px]">
        <span className="inline-flex items-center gap-1.5 font-semibold tracking-wider text-[#b8ffd0]">
          <Terminal className="h-3.5 w-3.5 text-[#00ff55]" />
          BITÁCORA TÁCTICA EN VIVO
        </span>
        <span className="text-[10px] text-[#66c283]">{events.length} EVENTOS</span>
      </div>

      <div className="crt-scroll flex-1 space-y-1 overflow-y-auto pr-1 font-mono-tabular text-[11px]">
        {events.length === 0 ? (
          <div className="py-4 text-center text-[#5cb879]/70">
            Esperando telemetría de red...
          </div>
        ) : (
          events.map((ev) => {
            const time = new Date(ev.timestamp).toLocaleTimeString([], {
              hour: "2-digit",
              minute: "2-digit",
              second: "2-digit",
            });
            const colorCls =
              ev.severity === "alert"
                ? "text-rose-300"
                : ev.severity === "warn"
                ? "text-amber-300"
                : ev.severity === "action"
                ? "text-emerald-200"
                : "text-[#80e8a1]";
            return (
              <div key={ev.id} className="flex items-start gap-2 leading-snug">
                <span className="shrink-0 text-[#4ea86a]">[{time}]</span>
                <span className={colorCls}>{ev.message}</span>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};
