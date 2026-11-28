import React from "react";
import { Ban, Crosshair, Search, ShieldCheck, ShieldOff, WifiOff } from "lucide-react";
import type { RadarDevice } from "../types/radar";

interface RadarContextMenuProps {
  device: RadarDevice;
  x: number;
  y: number;
  onClose: () => void;
  onInspect: () => void;
  onDeepProbe: () => void;
  onMarkTrusted: () => void;
  onAction: (action: string) => void;
}

export const RadarContextMenu: React.FC<RadarContextMenuProps> = ({
  device,
  x,
  y,
  onClose,
  onInspect,
  onDeepProbe,
  onMarkTrusted,
  onAction,
}) => {
  const canContain = !device.is_gateway && !device.is_local_host;
  const clampedX = Math.min(window.innerWidth - 230, Math.max(12, x));
  const clampedY = Math.min(window.innerHeight - 260, Math.max(12, y));

  return (
    <>
      <div className="fixed inset-0 z-40" onClick={onClose} onContextMenu={(e) => { e.preventDefault(); onClose(); }} />
      <div
        style={{ left: clampedX, top: clampedY }}
        className="crt-panel fixed z-50 w-56 rounded-md p-1.5 font-mono-tabular text-xs shadow-[0_0_24px_rgba(0,255,85,0.28)]"
      >
        <div className="border-b border-[#00ff55]/20 px-2 py-1 text-[10px] text-[#7ae09c]">
          OBJETIVO: <span className="font-bold text-white">{device.ip}</span>
        </div>

        <button
          type="button"
          onClick={() => { onInspect(); onClose(); }}
          className="mt-1 flex w-full cursor-pointer items-center gap-2 rounded px-2 py-1.5 text-left text-[#caffda] hover:bg-[#00ff55]/15"
        >
          <Crosshair className="h-3.5 w-3.5 text-[#00ff55]" />
          Inspeccionar objetivo
        </button>

        <button
          type="button"
          onClick={() => { onDeepProbe(); onClose(); }}
          className="flex w-full cursor-pointer items-center gap-2 rounded px-2 py-1.5 text-left text-[#caffda] hover:bg-[#00ff55]/15"
        >
          <Search className="h-3.5 w-3.5 text-[#00ff55]" />
          Deep Probe (Nmap)
        </button>

        <button
          type="button"
          onClick={() => { onMarkTrusted(); onClose(); }}
          className="flex w-full cursor-pointer items-center gap-2 rounded px-2 py-1.5 text-left text-[#9effbe] hover:bg-[#00ff55]/15"
        >
          <ShieldCheck className="h-3.5 w-3.5 text-[#00ff55]" />
          Marcar como Confiable
        </button>

        {canContain && (
          <div className="mt-1 border-t border-rose-500/30 pt-1">
            <button
              type="button"
              onClick={() => { onAction("kick"); onClose(); }}
              className="flex w-full cursor-pointer items-center gap-2 rounded px-2 py-1.5 text-left text-amber-200 hover:bg-amber-500/20"
            >
              <WifiOff className="h-3.5 w-3.5 text-amber-400" />
              Expulsar de Wi-Fi
            </button>
            <button
              type="button"
              onClick={() => { onAction("block_router"); onClose(); }}
              className="flex w-full cursor-pointer items-center gap-2 rounded px-2 py-1.5 text-left text-rose-200 hover:bg-rose-500/20"
            >
              <Ban className="h-3.5 w-3.5 text-rose-400" />
              Bloquear MAC en Router
            </button>
            <button
              type="button"
              onClick={() => { onAction("block_local_fw"); onClose(); }}
              className="flex w-full cursor-pointer items-center gap-2 rounded px-2 py-1.5 text-left text-orange-200 hover:bg-orange-500/20"
            >
              <ShieldOff className="h-3.5 w-3.5 text-orange-400" />
              Aislar Firewall Local
            </button>
          </div>
        )}
      </div>
    </>
  );
};
