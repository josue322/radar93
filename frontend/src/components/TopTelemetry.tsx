import React from "react";
import {
  Activity,
  Eye,
  EyeOff,
  FlaskConical,
  Pause,
  Play,
  Radar,
  RefreshCw,
  ShieldAlert,
  SlidersHorizontal,
  Volume2,
  VolumeX,
  Wifi,
} from "lucide-react";
import type {
  NetworkContextInfo,
  RadarDevice,
  RadialMode,
  RuntimeSettings,
  SystemCapabilities,
} from "../types/radar";

interface TopTelemetryProps {
  network: NetworkContextInfo;
  capabilities: SystemCapabilities;
  settings: RuntimeSettings;
  devices: RadarDevice[];
  isScanning: boolean;
  wsConnected: boolean;
  sweepPaused: boolean;
  audioEnabled: boolean;
  onTogglePause: () => void;
  onToggleAudio: () => void;
  onTriggerScan: () => void;
  onUpdateSetting: (patch: Record<string, unknown>) => void;
  onOpenSettings: () => void;
}

export const TopTelemetry: React.FC<TopTelemetryProps> = ({
  network,
  capabilities,
  settings,
  devices,
  isScanning,
  wsConnected,
  sweepPaused,
  audioEnabled,
  onTogglePause,
  onToggleAudio,
  onTriggerScan,
  onUpdateSetting,
  onOpenSettings,
}) => {
  const onlineCount = devices.filter((d) => d.is_online).length;
  const unknownCount = devices.filter((d) => d.is_online && d.trust_status === "unknown").length;
  const blockedCount = devices.filter((d) => d.trust_status === "blocked").length;

  const isProTier = capabilities.recommended_tier === "tier2_pro";

  return (
    <header className="crt-panel flex flex-wrap items-center justify-between gap-3 rounded-lg px-4 py-2.5">
      {/* Left: Brand & Link Telemetry */}
      <div className="flex flex-wrap items-center gap-4">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded border border-[#00ff55]/45 bg-[#00ff55]/10 text-[#00ff55] shadow-[0_0_12px_rgba(0,255,85,0.2)]">
            <Radar className="h-5 w-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-mono-tabular text-sm font-bold tracking-widest text-[#d9ffe4]">
                RADAR-93
              </span>
              <span
                className={`rounded px-1.5 py-0.5 font-mono-tabular text-[10px] font-semibold ${
                  isProTier
                    ? "border border-[#00ff55]/50 bg-[#00ff55]/15 text-[#7effa8]"
                    : "border border-amber-400/40 bg-amber-500/10 text-amber-300"
                }`}
              >
                {isProTier ? "TIER-2 PRO (NPCAP+NMAP)" : "TIER-1 NATIVO"}
              </span>
              <span
                title={wsConnected ? "WebSocket conectado" : "Reconectando"}
                className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 font-mono-tabular text-[10px] ${
                  wsConnected ? "text-[#00ff55]" : "text-rose-400"
                }`}
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    wsConnected ? "bg-[#00ff55] shadow-[0_0_6px_#00ff55]" : "bg-rose-500"
                  }`}
                />
                {wsConnected ? "LIVE" : "OFFLINE"}
              </span>
            </div>

            <div className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-0.5 font-mono-tabular text-[11px] text-[#7be89b]">
              <span className="inline-flex items-center gap-1">
                <Wifi className="h-3 w-3 text-[#00ff55]" />
                {network.ssid || network.interface_name}
              </span>
              {network.wifi_signal_pct != null && (
                <span>
                  {network.wifi_band} · CH {network.wifi_channel ?? "--"} · {network.wifi_signal_pct}%
                </span>
              )}
              <span>GW {network.gateway_ip || "--"}</span>
              <span>{network.cidr}</span>
            </div>
          </div>
        </div>
      </div>

      {/* Center: Tactical Counters */}
      <div className="flex items-center gap-2 font-mono-tabular text-xs">
        <div className="flex items-center gap-1.5 rounded border border-[#00ff55]/30 bg-[#021206] px-2.5 py-1">
          <Activity className="h-3.5 w-3.5 text-[#00ff55]" />
          <span className="text-[#8ef2ab]">ACTIVOS</span>
          <span className="font-bold text-[#e5ffec]">{onlineCount}</span>
        </div>
        <div
          className={`flex items-center gap-1.5 rounded border px-2.5 py-1 ${
            unknownCount > 0
              ? "border-amber-400/50 bg-amber-500/10 text-amber-300"
              : "border-[#00ff55]/25 bg-[#021206] text-[#8ef2ab]"
          }`}
        >
          <ShieldAlert className="h-3.5 w-3.5" />
          <span>DESCONOCIDOS</span>
          <span className="font-bold">{unknownCount}</span>
        </div>
        <div
          className={`flex items-center gap-1.5 rounded border px-2.5 py-1 ${
            blockedCount > 0
              ? "border-rose-500/50 bg-rose-500/10 text-rose-300"
              : "border-[#00ff55]/25 bg-[#021206] text-[#8ef2ab]"
          }`}
        >
          <span>BLOQUEADOS</span>
          <span className="font-bold">{blockedCount}</span>
        </div>
      </div>

      {/* Right: Controls */}
      <div className="flex flex-wrap items-center gap-1.5 font-mono-tabular text-xs">
        <button
          type="button"
          onClick={onTriggerScan}
          disabled={isScanning}
          className="inline-flex cursor-pointer items-center gap-1.5 rounded border border-[#00ff55]/60 bg-[#00ff55]/15 px-2.5 py-1.5 font-semibold text-[#caffda] transition hover:bg-[#00ff55]/25 disabled:opacity-50"
          title="Ejecutar barrido de red inmediato"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${isScanning ? "animate-spin" : ""}`} />
          {isScanning ? "BARRIENDO" : "ESCANEAR"}
        </button>

        <button
          type="button"
          onClick={onTogglePause}
          className="inline-flex cursor-pointer items-center gap-1 rounded border border-[#00ff55]/30 bg-[#031407] px-2 py-1.5 text-[#9effbe] transition hover:border-[#00ff55]/60"
          title={sweepPaused ? "Reanudar giro del radar" : "Pausar giro del radar"}
        >
          {sweepPaused ? <Play className="h-3.5 w-3.5" /> : <Pause className="h-3.5 w-3.5" />}
        </button>

        <button
          type="button"
          onClick={() =>
            onUpdateSetting({
              radial_mode: (settings.radial_mode === "latency" ? "trust" : "latency") as RadialMode,
            })
          }
          className="inline-flex cursor-pointer items-center gap-1 rounded border border-[#00ff55]/30 bg-[#031407] px-2.5 py-1.5 text-[#9effbe] transition hover:border-[#00ff55]/60"
          title="Cambiar escala radial del radar (Latencia ms vs Nivel de Confianza)"
        >
          MODO: {settings.radial_mode === "latency" ? "LATENCIA" : "SEGURIDAD"}
        </button>

        <button
          type="button"
          onClick={() => onUpdateSetting({ demo_mode: !settings.demo_mode })}
          className={`inline-flex cursor-pointer items-center gap-1 rounded border px-2.5 py-1.5 transition ${
            settings.demo_mode
              ? "border-amber-400/70 bg-amber-500/20 text-amber-200"
              : "border-[#00ff55]/30 bg-[#031407] text-[#9effbe] hover:border-[#00ff55]/60"
          }`}
          title="Activar/desactivar simulador de laboratorio para pruebas y demostraciones"
        >
          <FlaskConical className="h-3.5 w-3.5" />
          DEMO
        </button>

        <button
          type="button"
          onClick={() => onUpdateSetting({ redact_mode: !settings.redact_mode })}
          className={`inline-flex cursor-pointer items-center gap-1 rounded border px-2.5 py-1.5 transition ${
            settings.redact_mode
              ? "border-emerald-300/80 bg-emerald-500/25 text-white shadow-[0_0_10px_rgba(0,255,85,0.25)]"
              : "border-[#00ff55]/30 bg-[#031407] text-[#9effbe] hover:border-[#00ff55]/60"
          }`}
          title="Ocultar MACs y SSID reales para capturas de pantalla en foros"
        >
          {settings.redact_mode ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
          FORO
        </button>

        <button
          type="button"
          onClick={onToggleAudio}
          className={`inline-flex cursor-pointer items-center gap-1 rounded border px-2 py-1.5 transition ${
            audioEnabled
              ? "border-[#00ff55]/70 bg-[#00ff55]/20 text-[#d9ffe4]"
              : "border-[#00ff55]/30 bg-[#031407] text-[#9effbe]/70 hover:border-[#00ff55]/60"
          }`}
          title="Activar/silenciar ping sonar WebAudio"
        >
          {audioEnabled ? <Volume2 className="h-3.5 w-3.5" /> : <VolumeX className="h-3.5 w-3.5" />}
        </button>

        <button
          type="button"
          onClick={onOpenSettings}
          className="inline-flex cursor-pointer items-center gap-1 rounded border border-[#00ff55]/35 bg-[#031407] px-2.5 py-1.5 text-[#9effbe] transition hover:border-[#00ff55]/70"
          title="Configurar Router (Huawei/MikroTik/OpenWrt/UniFi) y Webhooks"
        >
          <SlidersHorizontal className="h-3.5 w-3.5" />
          ROUTER
        </button>
      </div>
    </header>
  );
};
