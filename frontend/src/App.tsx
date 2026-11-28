import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Check, Copy, ExternalLink, X } from "lucide-react";
import { ContainmentModal } from "./components/ContainmentModal";
import { DeviceDrawer } from "./components/DeviceDrawer";
import { EventFeed } from "./components/EventFeed";
import { RadarCanvas } from "./components/RadarCanvas";
import { RadarContextMenu } from "./components/RadarContextMenu";
import { TargetInspector } from "./components/TargetInspector";
import { TopTelemetry } from "./components/TopTelemetry";
import { useRadarSocket } from "./hooks/useRadarSocket";
import { useSonarAudio } from "./hooks/useSonarAudio";
import type { ContainmentResult, RadarDevice, TrustStatus } from "./types/radar";

export const App: React.FC = () => {
  const { snapshot, wsConnected, error, refreshState } = useRadarSocket();
  const [selectedMac, setSelectedMac] = useState<string | null>(null);
  const [sweepPaused, setSweepPaused] = useState<boolean>(() => {
    if (typeof window !== "undefined" && window.matchMedia) {
      return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    }
    return false;
  });
  const [audioEnabled, setAudioEnabled] = useState(false);
  const [showOfflineGhosts, setShowOfflineGhosts] = useState(true);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [contextMenu, setContextMenu] = useState<{
    device: RadarDevice;
    x: number;
    y: number;
  } | null>(null);
  const [toast, setToast] = useState<ContainmentResult | null>(null);
  const [copiedToast, setCopiedToast] = useState(false);
  const lastPingMapRef = useRef<Map<string, number>>(new Map());

  const { playPing } = useSonarAudio(audioEnabled);

  const devices = snapshot?.devices ?? [];
  const selectedDevice = useMemo(
    () => devices.find((d) => d.raw_mac_id === selectedMac) ?? null,
    [devices, selectedMac]
  );

  // Auto-select gateway or first unknown device on initial load if none selected
  useEffect(() => {
    if (!selectedMac && devices.length > 0) {
      const unknown = devices.find((d) => d.is_online && d.trust_status === "unknown");
      const target = unknown || devices[0];
      if (target) setSelectedMac(target.raw_mac_id);
    }
  }, [devices, selectedMac]);

  const handleBlipSwept = useCallback(
    (device: RadarDevice) => {
      if (!audioEnabled) return;
      const now = performance.now();
      const prev = lastPingMapRef.current.get(device.raw_mac_id) ?? 0;
      if (now - prev < 4500) return;
      lastPingMapRef.current.set(device.raw_mac_id, now);
      if (device.trust_status === "unknown" || device.trust_status === "blocked") {
        playPing("alert");
      } else {
        playPing("blip");
      }
    },
    [audioEnabled, playPing]
  );

  const handleTriggerScan = async () => {
    await fetch("/api/scan/trigger", { method: "POST" });
  };

  const handleUpdateSetting = async (patch: Record<string, unknown>) => {
    await fetch("/api/settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    });
    refreshState();
  };

  const handleUpdateDevice = async (
    mac: string,
    patch: { custom_alias?: string; trust_status?: TrustStatus }
  ) => {
    await fetch(`/api/devices/${encodeURIComponent(mac)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    });
    refreshState();
  };

  const handleDeepProbe = async (mac: string) => {
    await fetch(`/api/scan/deep/${encodeURIComponent(mac)}`, { method: "POST" });
    refreshState();
  };

  const handleContain = async (mac: string, action: string): Promise<ContainmentResult> => {
    const resp = await fetch(`/api/contain/${encodeURIComponent(mac)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action }),
    });
    const res = (await resp.json()) as ContainmentResult;
    setToast(res);
    playPing("action");
    if (res.formatted_mac && navigator.clipboard) {
      void navigator.clipboard.writeText(res.formatted_mac).catch(() => {});
    }
    refreshState();
    return res;
  };

  if (!snapshot) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center bg-[#010602] p-6 font-mono-tabular text-[#00ff55]">
        <div className="h-12 w-12 animate-spin rounded-full border-2 border-[#00ff55]/30 border-t-[#00ff55]" />
        <div className="mt-4 text-sm tracking-widest">INICIALIZANDO RADAR-93...</div>
        {error && (
          <div className="mt-2 rounded border border-rose-500/40 bg-rose-500/10 px-3 py-1.5 text-xs text-rose-300">
            Esperando backend en puerto 8093 ({error})
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#010602] text-[#dcffe6]">
      <div className="mx-auto flex max-w-[1600px] flex-col gap-3 p-3">
        <TopTelemetry
          network={snapshot.network}
          capabilities={snapshot.capabilities}
          settings={snapshot.settings}
          devices={devices}
          isScanning={snapshot.is_scanning}
          wsConnected={wsConnected}
          sweepPaused={sweepPaused}
          audioEnabled={audioEnabled}
          onTogglePause={() => setSweepPaused((p) => !p)}
          onToggleAudio={() => setAudioEnabled((a) => !a)}
          onTriggerScan={() => void handleTriggerScan()}
          onUpdateSetting={(patch) => void handleUpdateSetting(patch)}
          onOpenSettings={() => setSettingsOpen(true)}
        />

        {/* Floating Containment Toast Banner */}
        {toast && (
          <div className="crt-panel flex flex-wrap items-center justify-between gap-2 rounded-lg border-amber-400/50 bg-[#0d1908]/95 px-4 py-2.5 font-mono-tabular text-xs">
            <div className="flex flex-wrap items-center gap-2 text-[#e8ffef]">
              <span>{toast.message}</span>
              {toast.formatted_mac && (
                <button
                  type="button"
                  onClick={() => {
                    void navigator.clipboard.writeText(toast.formatted_mac!);
                    setCopiedToast(true);
                    window.setTimeout(() => setCopiedToast(false), 1500);
                  }}
                  className="inline-flex cursor-pointer items-center gap-1 rounded border border-[#00ff55]/45 bg-[#00ff55]/15 px-2 py-0.5 text-[11px] text-[#b8ffd0]"
                >
                  {copiedToast ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
                  {toast.formatted_mac}
                </button>
              )}
              {toast.portal_url && (
                <a
                  href={toast.portal_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex cursor-pointer items-center gap-1 rounded border border-amber-400/60 bg-amber-500/20 px-2.5 py-0.5 text-[11px] font-semibold text-amber-100 hover:bg-amber-500/30"
                >
                  Abrir Panel Router
                  <ExternalLink className="h-3 w-3" />
                </a>
              )}
            </div>
            <button
              type="button"
              onClick={() => setToast(null)}
              className="cursor-pointer rounded p-1 text-[#8ef2ab] hover:bg-[#00ff55]/15"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        )}

        {/* Primary Focal Stage: Radar Scope + Target Inspector & Live Feed */}
        <main className="grid grid-cols-1 gap-3 lg:grid-cols-12">
          <div className="h-[460px] sm:h-[560px] lg:col-span-7 lg:h-[695px] xl:col-span-8">
            <RadarCanvas
              devices={devices}
              selectedMac={selectedMac}
              onSelectDevice={(dev) => setSelectedMac(dev ? dev.raw_mac_id : null)}
              onContextAction={(device, x, y) => setContextMenu({ device, x, y })}
              sweepPaused={sweepPaused}
              sweepSpeedDegPerSec={42}
              showOfflineGhosts={showOfflineGhosts}
              radialMode={snapshot.settings.radial_mode}
              onBlipSwept={handleBlipSwept}
            />
          </div>

          <div className="flex flex-col gap-3 lg:col-span-5 lg:h-[695px] xl:col-span-4">
            <div className="min-h-0 flex-1">
              <TargetInspector
                device={selectedDevice}
                routerHint={snapshot.router_hint}
                onUpdateDevice={handleUpdateDevice}
                onDeepProbe={handleDeepProbe}
                onContain={handleContain}
                onOpenSettings={() => setSettingsOpen(true)}
              />
            </div>
            <EventFeed events={snapshot.events} />
          </div>
        </main>

        {/* Bottom Inventory Table */}
        <DeviceDrawer
          devices={devices}
          selectedMac={selectedMac}
          showOfflineGhosts={showOfflineGhosts}
          onToggleOfflineGhosts={() => setShowOfflineGhosts((v) => !v)}
          onSelectDevice={(dev) => setSelectedMac(dev.raw_mac_id)}
          onQuickKick={(mac) => void handleContain(mac, "kick")}
        />
      </div>

      {contextMenu && (
        <RadarContextMenu
          device={contextMenu.device}
          x={contextMenu.x}
          y={contextMenu.y}
          onClose={() => setContextMenu(null)}
          onInspect={() => setSelectedMac(contextMenu.device.raw_mac_id)}
          onDeepProbe={() => void handleDeepProbe(contextMenu.device.raw_mac_id)}
          onMarkTrusted={() =>
            void handleUpdateDevice(contextMenu.device.raw_mac_id, { trust_status: "trusted" })
          }
          onAction={(action) => void handleContain(contextMenu.device.raw_mac_id, action)}
        />
      )}

      <ContainmentModal
        isOpen={settingsOpen}
        settings={snapshot.settings}
        capabilities={snapshot.capabilities}
        routerHint={snapshot.router_hint}
        onClose={() => setSettingsOpen(false)}
        onSave={handleUpdateSetting}
      />
    </div>
  );
};

export default App;
