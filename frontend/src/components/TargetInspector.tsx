import React, { useEffect, useState } from "react";
import {
  Ban,
  Check,
  Copy,
  Cpu,
  Crosshair,
  ExternalLink,
  Laptop,
  Printer,
  Radar,
  Router,
  Search,
  Shield,
  ShieldAlert,
  ShieldCheck,
  ShieldOff,
  Smartphone,
  Tv,
  WifiOff,
} from "lucide-react";
import type {
  ContainmentResult,
  DeviceType,
  LatencySamplePoint,
  RadarDevice,
  RouterHint,
  TrustStatus,
} from "../types/radar";

interface TargetInspectorProps {
  device: RadarDevice | null;
  routerHint: RouterHint;
  onUpdateDevice: (mac: string, patch: { custom_alias?: string; trust_status?: TrustStatus }) => Promise<void>;
  onDeepProbe: (mac: string) => Promise<void>;
  onContain: (mac: string, action: string) => Promise<ContainmentResult>;
  onOpenSettings: () => void;
}

function DeviceCategoryIcon({ type }: { type: DeviceType }) {
  switch (type) {
    case "router":
      return <Router className="h-4 w-4" />;
    case "computer":
      return <Laptop className="h-4 w-4" />;
    case "phone":
      return <Smartphone className="h-4 w-4" />;
    case "media":
      return <Tv className="h-4 w-4" />;
    case "printer":
      return <Printer className="h-4 w-4" />;
    case "iot":
      return <Cpu className="h-4 w-4" />;
    default:
      return <Radar className="h-4 w-4" />;
  }
}

export const TargetInspector: React.FC<TargetInspectorProps> = ({
  device,
  routerHint,
  onUpdateDevice,
  onDeepProbe,
  onContain,
  onOpenSettings,
}) => {
  const [aliasDraft, setAliasDraft] = useState("");
  const [history, setHistory] = useState<LatencySamplePoint[]>([]);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [containFeedback, setContainFeedback] = useState<ContainmentResult | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  useEffect(() => {
    setAliasDraft(device?.custom_alias || "");
    setContainFeedback(null);
    if (!device) {
      setHistory([]);
      return;
    }
    let active = true;
    void fetch(`/api/devices/${encodeURIComponent(device.raw_mac_id)}/history`)
      .then((r) => (r.ok ? r.json() : { samples: [] }))
      .then((data: { samples: LatencySamplePoint[] }) => {
        if (active) setHistory(data.samples || []);
      })
      .catch(() => {
        if (active) setHistory([]);
      });
    return () => {
      active = false;
    };
  }, [device?.raw_mac_id, device?.last_seen]);

  if (!device) {
    return (
      <div className="crt-panel flex h-full flex-col items-center justify-center rounded-lg p-6 text-center">
        <Crosshair className="mb-3 h-10 w-10 text-[#00ff55]/50" />
        <h2 className="font-mono-tabular text-sm font-semibold tracking-wider text-[#b8ffd0]">
          NINGÚN OBJETIVO BLOQUEADO
        </h2>
        <p className="mt-2 max-w-xs text-xs leading-relaxed text-[#78d996]/80">
          Haz clic en cualquier punto brillante del radar para inspeccionar su dirección MAC,
          fabricante, puertos abiertos, latencia y abrir la consola dinámica de expulsión/bloqueo.
        </p>
        {routerHint.model_hint && (
          <div className="mt-4 rounded border border-[#00ff55]/25 bg-[#021206] px-3 py-2 font-mono-tabular text-[11px] text-[#7effa8]">
            Router detectado: {routerHint.model_hint}
          </div>
        )}
      </div>
    );
  }

  const handleCopy = async (text: string, label: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(label);
      window.setTimeout(() => setCopiedKey(null), 1800);
    } catch {
      // Clipboard blocked in non-HTTPS contexts
    }
  };

  const runAction = async (action: string) => {
    setBusyAction(action);
    try {
      const res = await onContain(device.raw_mac_id, action);
      setContainFeedback(res);
      if (res.formatted_mac) {
        void handleCopy(res.formatted_mac, "auto");
      }
    } finally {
      setBusyAction(null);
    }
  };

  const runProbe = async () => {
    setBusyAction("probe");
    try {
      await onDeepProbe(device.raw_mac_id);
    } finally {
      setBusyAction(null);
    }
  };

  // Build SVG sparkline path for RTT latency samples
  const validSamples = history.filter((s) => s.latency_ms != null).map((s) => s.latency_ms as number);
  const maxLat = Math.max(10, ...validSamples);
  const sparkPoints = validSamples
    .map((val, idx) => {
      const x = validSamples.length > 1 ? (idx / (validSamples.length - 1)) * 220 : 110;
      const y = 34 - (val / maxLat) * 28;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");

  const canContain = !device.is_gateway && !device.is_local_host;

  return (
    <div className="crt-panel crt-scroll flex h-full flex-col gap-3 overflow-y-auto rounded-lg p-3.5">
      {/* Target Header */}
      <div className="flex items-start justify-between gap-2 border-b border-[#00ff55]/20 pb-2.5">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded border border-[#00ff55]/45 bg-[#00ff55]/10 text-[#00ff55]">
              <DeviceCategoryIcon type={device.device_type} />
            </span>
            <div className="min-w-0">
              <h3 className="truncate font-mono-tabular text-sm font-bold text-[#dcffe6]">
                {device.display_name}
              </h3>
              <p className="truncate font-mono-tabular text-[11px] text-[#6be892]">
                {device.ip} · {device.mac}
              </p>
            </div>
          </div>
        </div>
        <span
          className={`shrink-0 rounded px-2 py-0.5 font-mono-tabular text-[10px] font-bold uppercase ${
            device.trust_status === "blocked"
              ? "border border-rose-500/60 bg-rose-500/20 text-rose-200"
              : device.trust_status === "trusted"
              ? "border border-[#00ff55]/50 bg-[#00ff55]/15 text-[#9effbe]"
              : "border border-amber-400/50 bg-amber-500/15 text-amber-200"
          }`}
        >
          {device.trust_status}
        </span>
      </div>

      {/* Alias & Trust Control */}
      <div className="space-y-2 rounded border border-[#00ff55]/18 bg-[#020c05] p-2.5">
        <div className="flex gap-1.5">
          <input
            type="text"
            value={aliasDraft}
            onChange={(e) => setAliasDraft(e.target.value)}
            placeholder="Asignar alias (ej. TV Sala, Teléfono Intruso)"
            className="w-full rounded border border-[#00ff55]/25 bg-[#010702] px-2 py-1 font-mono-tabular text-xs text-[#dcffe6] placeholder:text-[#559e6b]/60 focus:border-[#00ff55] focus:outline-none"
          />
          <button
            type="button"
            onClick={() => void onUpdateDevice(device.raw_mac_id, { custom_alias: aliasDraft })}
            className="shrink-0 cursor-pointer rounded border border-[#00ff55]/45 bg-[#00ff55]/15 px-2.5 py-1 font-mono-tabular text-[11px] font-semibold text-[#caffda] hover:bg-[#00ff55]/25"
          >
            Guardar
          </button>
        </div>

        <div className="grid grid-cols-4 gap-1 font-mono-tabular text-[10px]">
          {(["trusted", "unknown", "watchlist", "blocked"] as TrustStatus[]).map((st) => (
            <button
              key={st}
              type="button"
              onClick={() => void onUpdateDevice(device.raw_mac_id, { trust_status: st })}
              className={`cursor-pointer rounded border py-1 uppercase transition ${
                device.trust_status === st
                  ? st === "blocked"
                    ? "border-rose-400 bg-rose-500/25 text-white"
                    : st === "trusted"
                    ? "border-[#00ff55] bg-[#00ff55]/25 text-white"
                    : "border-amber-400 bg-amber-500/25 text-white"
                  : "border-[#00ff55]/20 bg-[#010803] text-[#7ed99b] hover:border-[#00ff55]/50"
              }`}
            >
              {st}
            </button>
          ))}
        </div>
      </div>

      {/* Telemetry & Latency Sparkline */}
      <div className="grid grid-cols-2 gap-2 font-mono-tabular text-[11px]">
        <div className="rounded border border-[#00ff55]/18 bg-[#020c05] p-2">
          <div className="text-[10px] text-[#66c283]">FABRICANTE (OUI)</div>
          <div className="mt-0.5 truncate font-semibold text-[#d9ffe4]">{device.vendor}</div>
        </div>
        <div className="rounded border border-[#00ff55]/18 bg-[#020c05] p-2">
          <div className="text-[10px] text-[#66c283]">SISTEMA / HUELLA</div>
          <div className="mt-0.5 truncate font-semibold text-[#d9ffe4]">
            {device.os_guess || device.device_type.toUpperCase()}
          </div>
        </div>
      </div>

      <div className="rounded border border-[#00ff55]/18 bg-[#020c05] p-2.5 font-mono-tabular">
        <div className="flex items-center justify-between text-[10px] text-[#75d894]">
          <span>LATENCIA RTT EN VIVO</span>
          <span>
            {device.latency_ms != null ? `${device.latency_ms} ms` : "--"} (min{" "}
            {device.min_latency_ms ?? "--"} / max {device.max_latency_ms ?? "--"})
          </span>
        </div>
        <svg viewBox="0 0 220 38" className="mt-1.5 h-9 w-full overflow-visible">
          <line x1="0" y1="34" x2="220" y2="34" stroke="rgba(0,255,85,0.18)" strokeWidth="1" />
          {sparkPoints ? (
            <polyline
              fill="none"
              stroke="#00ff55"
              strokeWidth="1.8"
              points={sparkPoints}
            />
          ) : (
            <text x="4" y="22" fill="rgba(0,255,85,0.45)" fontSize="10">
              Recolectando muestras RTT...
            </text>
          )}
        </svg>
      </div>

      {/* Ports & Deep Probe */}
      <div className="rounded border border-[#00ff55]/18 bg-[#020c05] p-2.5 font-mono-tabular">
        <div className="flex items-center justify-between">
          <span className="text-[10px] text-[#75d894]">PUERTOS Y SERVICIOS</span>
          <button
            type="button"
            onClick={() => void runProbe()}
            disabled={busyAction !== null}
            className="inline-flex cursor-pointer items-center gap-1 rounded border border-[#00ff55]/45 bg-[#00ff55]/15 px-2 py-0.5 text-[10px] font-semibold text-[#caffda] hover:bg-[#00ff55]/25 disabled:opacity-50"
          >
            <Search className="h-3 w-3" />
            {busyAction === "probe" ? "SONDEANDO..." : "DEEP PROBE NMAP"}
          </button>
        </div>
        <div className="mt-2 flex flex-wrap gap-1">
          {device.open_ports.length > 0 ? (
            device.open_ports.map((p) => (
              <span
                key={p}
                className="rounded border border-[#00ff55]/35 bg-[#00ff55]/10 px-1.5 py-0.5 text-[10px] text-[#b8ffd0]"
              >
                TCP/{p}
              </span>
            ))
          ) : (
            <span className="text-[10px] text-[#66b87f]/70">Sin puertos TCP comunes expuestos</span>
          )}
        </div>
        {device.services.length > 0 && (
          <div className="mt-1.5 truncate text-[10px] text-[#7ae09c]">
            Servicios: {device.services.join(", ")}
          </div>
        )}
      </div>

      {/* Dynamic Containment & Expulsion Console */}
      <div className="rounded border border-rose-500/35 bg-[#120406]/80 p-3 font-mono-tabular">
        <div className="flex items-center justify-between">
          <span className="inline-flex items-center gap-1.5 text-[11px] font-bold tracking-wider text-rose-200">
            <ShieldAlert className="h-3.5 w-3.5 text-rose-400" />
            CONSOLA DE EXPULSIÓN Y BLOQUEO
          </span>
          <button
            type="button"
            onClick={onOpenSettings}
            className="cursor-pointer text-[10px] text-[#7effa8] underline hover:text-white"
          >
            Configurar Router
          </button>
        </div>

        {!canContain ? (
          <p className="mt-2 text-[11px] text-[#8ed9a6]">
            Objetivo protegido ({device.is_gateway ? "Gateway / Router" : "Host Local"}). No se
            puede auto-expulsar.
          </p>
        ) : (
          <>
            <div className="mt-2.5 grid grid-cols-2 gap-1.5 text-[11px]">
              <button
                type="button"
                disabled={busyAction !== null}
                onClick={() => void runAction("kick")}
                className="inline-flex cursor-pointer items-center justify-center gap-1.5 rounded border border-amber-400/60 bg-amber-500/15 px-2 py-1.5 font-semibold text-amber-100 transition hover:bg-amber-500/25 disabled:opacity-50"
              >
                <WifiOff className="h-3.5 w-3.5" />
                {busyAction === "kick" ? "..." : "Expulsar Wi-Fi"}
              </button>

              {!device.router_blocked ? (
                <button
                  type="button"
                  disabled={busyAction !== null}
                  onClick={() => void runAction("block_router")}
                  className="inline-flex cursor-pointer items-center justify-center gap-1.5 rounded border border-rose-500/70 bg-rose-500/20 px-2 py-1.5 font-semibold text-rose-100 transition hover:bg-rose-500/35 disabled:opacity-50"
                >
                  <Ban className="h-3.5 w-3.5" />
                  {busyAction === "block_router" ? "..." : "Bloquear MAC"}
                </button>
              ) : (
                <button
                  type="button"
                  disabled={busyAction !== null}
                  onClick={() => void runAction("unblock_router")}
                  className="inline-flex cursor-pointer items-center justify-center gap-1.5 rounded border border-[#00ff55]/60 bg-[#00ff55]/15 px-2 py-1.5 font-semibold text-[#caffda] transition hover:bg-[#00ff55]/25 disabled:opacity-50"
                >
                  <ShieldCheck className="h-3.5 w-3.5" />
                  Desbloquear MAC
                </button>
              )}

              {!device.local_fw_blocked ? (
                <button
                  type="button"
                  disabled={busyAction !== null}
                  onClick={() => void runAction("block_local_fw")}
                  className="inline-flex cursor-pointer items-center justify-center gap-1.5 rounded border border-orange-400/50 bg-orange-500/15 px-2 py-1.5 font-semibold text-orange-100 transition hover:bg-orange-500/25 disabled:opacity-50"
                >
                  <ShieldOff className="h-3.5 w-3.5" />
                  Aislar Firewall PC
                </button>
              ) : (
                <button
                  type="button"
                  disabled={busyAction !== null}
                  onClick={() => void runAction("unblock_local_fw")}
                  className="inline-flex cursor-pointer items-center justify-center gap-1.5 rounded border border-[#00ff55]/50 bg-[#00ff55]/10 px-2 py-1.5 font-semibold text-[#caffda] transition hover:bg-[#00ff55]/20 disabled:opacity-50"
                >
                  <Shield className="h-3.5 w-3.5" />
                  Quitar Firewall PC
                </button>
              )}

              <button
                type="button"
                disabled={busyAction !== null}
                onClick={() =>
                  void runAction(device.trust_status === "blocked" ? "release" : "quarantine")
                }
                className="inline-flex cursor-pointer items-center justify-center gap-1.5 rounded border border-rose-400/75 bg-rose-600/25 px-2 py-1.5 font-semibold text-white transition hover:bg-rose-600/40 disabled:opacity-50"
              >
                {device.trust_status === "blocked" ? "Liberar Cuarentena" : "Cuarentena Total"}
              </button>
            </div>

            {/* Dynamic Guided Fallback Card (e.g. Huawei EchoLife EG8145V5) */}
            {containFeedback && (
              <div className="mt-2.5 rounded border border-[#00ff55]/35 bg-[#020e05] p-2.5 text-[11px]">
                <div className="font-semibold text-[#dcffe6]">{containFeedback.message}</div>

                {containFeedback.mac_variants && (
                  <div className="mt-2 flex flex-wrap items-center gap-1.5">
                    <button
                      type="button"
                      onClick={() =>
                        void handleCopy(containFeedback.mac_variants!.colon, "colon")
                      }
                      className="inline-flex cursor-pointer items-center gap-1 rounded border border-[#00ff55]/45 bg-[#00ff55]/15 px-2 py-1 text-[10px] text-[#caffda] hover:bg-[#00ff55]/25"
                    >
                      {copiedKey === "colon" ? (
                        <Check className="h-3 w-3" />
                      ) : (
                        <Copy className="h-3 w-3" />
                      )}
                      {containFeedback.mac_variants.colon}
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        void handleCopy(containFeedback.mac_variants!.hyphen, "hyphen")
                      }
                      className="inline-flex cursor-pointer items-center gap-1 rounded border border-[#00ff55]/35 bg-[#031407] px-2 py-1 text-[10px] text-[#9effbe] hover:bg-[#00ff55]/15"
                    >
                      {copiedKey === "hyphen" ? (
                        <Check className="h-3 w-3" />
                      ) : (
                        <Copy className="h-3 w-3" />
                      )}
                      {containFeedback.mac_variants.hyphen}
                    </button>
                    {containFeedback.portal_url && (
                      <a
                        href={containFeedback.portal_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex cursor-pointer items-center gap-1 rounded border border-amber-400/60 bg-amber-500/20 px-2 py-1 text-[10px] font-semibold text-amber-100 hover:bg-amber-500/30"
                      >
                        Abrir Portal Router
                        <ExternalLink className="h-3 w-3" />
                      </a>
                    )}
                  </div>
                )}

                {containFeedback.guided_steps && containFeedback.guided_steps.length > 0 && (
                  <ol className="mt-2 space-y-1 text-[10px] leading-relaxed text-[#95ebaf]">
                    {containFeedback.guided_steps.map((step, i) => (
                      <li key={i}>{step}</li>
                    ))}
                  </ol>
                )}
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
};
