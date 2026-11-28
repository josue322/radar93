import React, { useState } from "react";
import { Bell, Router, ShieldCheck, X } from "lucide-react";
import type { RouterHint, RuntimeSettings, SystemCapabilities } from "../types/radar";

interface ContainmentModalProps {
  isOpen: boolean;
  settings: RuntimeSettings;
  capabilities: SystemCapabilities;
  routerHint: RouterHint;
  onClose: () => void;
  onSave: (patch: Record<string, unknown>) => Promise<void>;
}

const ADAPTER_OPTIONS = [
  { id: "huawei_echolife", label: "Huawei EchoLife ONT (EG8145V5 / HG8145V5)" },
  { id: "mikrotik", label: "MikroTik RouterOS (SSH / Access-List)" },
  { id: "openwrt", label: "OpenWrt (SSH / iw / hostapd / uci)" },
  { id: "unifi", label: "Ubiquiti UniFi Controller (REST API)" },
  { id: "generic_isp", label: "Router ISP Genérico (Asistente MAC Filter)" },
];

export const ContainmentModal: React.FC<ContainmentModalProps> = ({
  isOpen,
  settings,
  capabilities,
  routerHint,
  onClose,
  onSave,
}) => {
  const [adapter, setAdapter] = useState(settings.router_adapter || "huawei_echolife");
  const [host, setHost] = useState(settings.router_host || "");
  const [username, setUsername] = useState(settings.router_username || "Epuser");
  const [password, setPassword] = useState("");
  const [scanInterval, setScanInterval] = useState(settings.scan_interval_sec || 15);
  const [discordUrl, setDiscordUrl] = useState("");
  const [tgToken, setTgToken] = useState("");
  const [tgChat, setTgChat] = useState(settings.telegram_chat_id || "");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (!isOpen) return null;

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setStatusMsg(null);
    try {
      await onSave({
        router_adapter: adapter,
        router_host: host,
        router_username: username,
        router_password: password || undefined,
        scan_interval_sec: Number(scanInterval),
        discord_webhook_url: discordUrl || undefined,
        telegram_bot_token: tgToken || undefined,
        telegram_chat_id: tgChat || undefined,
      });
      setStatusMsg("Configuración guardada localmente (secretos cifrados con DPAPI).");
      setPassword("");
      setDiscordUrl("");
      setTgToken("");
    } finally {
      setBusy(false);
    }
  };

  const handleTestRouter = async () => {
    setBusy(true);
    setStatusMsg(null);
    try {
      const resp = await fetch("/api/contain/test-router", { method: "POST" });
      const data = (await resp.json()) as { message: string };
      setStatusMsg(data.message);
    } finally {
      setBusy(false);
    }
  };

  const handleTestWebhook = async () => {
    setBusy(true);
    setStatusMsg(null);
    try {
      const resp = await fetch("/api/contain/test-webhook", { method: "POST" });
      const data = (await resp.json()) as { results?: Record<string, string>; detail?: string };
      setStatusMsg(data.detail || JSON.stringify(data.results));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 backdrop-blur-sm">
      <div className="crt-panel crt-scroll max-h-[90vh] w-full max-w-xl overflow-y-auto rounded-lg p-5 font-mono-tabular">
        <div className="flex items-center justify-between border-b border-[#00ff55]/25 pb-3">
          <div className="flex items-center gap-2 text-sm font-bold text-[#d9ffe4]">
            <Router className="h-4 w-4 text-[#00ff55]" />
            CONFIGURACIÓN DE ROUTER, ESCÁNER Y ALERTAS
          </div>
          <button
            type="button"
            onClick={onClose}
            className="cursor-pointer rounded p-1 text-[#8ef2ab] hover:bg-[#00ff55]/15 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Capabilities Diagnostic Banner */}
        <div className="mt-3 rounded border border-[#00ff55]/25 bg-[#021006] p-3 text-[11px]">
          <div className="flex items-center justify-between text-[#caffda]">
            <span>MOTOR ACTIVO: {capabilities.recommended_tier.toUpperCase()}</span>
            <span>ADMIN: {capabilities.is_admin ? "SÍ" : "NO"}</span>
          </div>
          <div className="mt-1 flex flex-wrap gap-3 text-[10px] text-[#7de59e]">
            <span>Nmap: {capabilities.has_nmap ? "OK" : "Falta"}</span>
            <span>Npcap: {capabilities.has_npcap ? "OK" : "Falta"}</span>
            <span>Scapy: {capabilities.has_scapy ? "OK" : "Falta"}</span>
            <span>mDNS: {capabilities.has_zeroconf ? "OK" : "Falta"}</span>
          </div>
          {routerHint.model_hint && (
            <div className="mt-1.5 text-[10px] text-amber-300">
              Detección automática: {routerHint.model_hint} ({routerHint.portal_url})
            </div>
          )}
        </div>

        <form onSubmit={handleSave} className="mt-4 space-y-4 text-xs">
          {/* Router Section */}
          <div className="space-y-2.5 rounded border border-[#00ff55]/20 bg-[#010903] p-3">
            <div className="flex items-center gap-1.5 text-[11px] font-bold text-[#9effbe]">
              <ShieldCheck className="h-3.5 w-3.5" />
              CONECTOR DE EXPULSIÓN EN ROUTER
            </div>

            <div>
              <label className="mb-1 block text-[10px] text-[#75d894]">Perfil / Marca de Router</label>
              <select
                value={adapter}
                onChange={(e) => setAdapter(e.target.value)}
                className="w-full rounded border border-[#00ff55]/30 bg-[#010602] px-2.5 py-1.5 text-xs text-[#dcffe6] focus:border-[#00ff55] focus:outline-none"
              >
                {ADAPTER_OPTIONS.map((opt) => (
                  <option key={opt.id} value={opt.id}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="mb-1 block text-[10px] text-[#75d894]">IP / Gateway del Router</label>
                <input
                  type="text"
                  value={host}
                  onChange={(e) => setHost(e.target.value)}
                  placeholder="192.168.18.1"
                  className="w-full rounded border border-[#00ff55]/30 bg-[#010602] px-2.5 py-1.5 text-xs text-[#dcffe6]"
                />
              </div>
              <div>
                <label className="mb-1 block text-[10px] text-[#75d894]">Intervalo Barrido (seg)</label>
                <input
                  type="number"
                  min={5}
                  max={300}
                  value={scanInterval}
                  onChange={(e) => setScanInterval(Number(e.target.value))}
                  className="w-full rounded border border-[#00ff55]/30 bg-[#010602] px-2.5 py-1.5 text-xs text-[#dcffe6]"
                />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="mb-1 block text-[10px] text-[#75d894]">Usuario Router</label>
                <input
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="Epuser"
                  className="w-full rounded border border-[#00ff55]/30 bg-[#010602] px-2.5 py-1.5 text-xs text-[#dcffe6]"
                />
              </div>
              <div>
                <label className="mb-1 block text-[10px] text-[#75d894]">
                  Contraseña {settings.has_router_password ? "(Guardada)" : "(Opcional)"}
                </label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={settings.has_router_password ? "••••••••" : "Deja vacío para Asistente Guiado"}
                  className="w-full rounded border border-[#00ff55]/30 bg-[#010602] px-2.5 py-1.5 text-xs text-[#dcffe6]"
                />
              </div>
            </div>
          </div>

          {/* Webhooks Section */}
          <div className="space-y-2.5 rounded border border-[#00ff55]/20 bg-[#010903] p-3">
            <div className="flex items-center gap-1.5 text-[11px] font-bold text-[#9effbe]">
              <Bell className="h-3.5 w-3.5" />
              ALERTAS EXTERNAS DE INTRUSOS (OPCIONAL)
            </div>

            <div>
              <label className="mb-1 block text-[10px] text-[#75d894]">
                Discord Webhook URL {settings.has_discord_webhook ? "(Configurado)" : ""}
              </label>
              <input
                type="password"
                value={discordUrl}
                onChange={(e) => setDiscordUrl(e.target.value)}
                placeholder="https://discord.com/api/webhooks/..."
                className="w-full rounded border border-[#00ff55]/30 bg-[#010602] px-2.5 py-1.5 text-xs text-[#dcffe6]"
              />
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="mb-1 block text-[10px] text-[#75d894]">
                  Telegram Bot Token {settings.has_telegram_webhook ? "(Configurado)" : ""}
                </label>
                <input
                  type="password"
                  value={tgToken}
                  onChange={(e) => setTgToken(e.target.value)}
                  placeholder="123456:ABC..."
                  className="w-full rounded border border-[#00ff55]/30 bg-[#010602] px-2.5 py-1.5 text-xs text-[#dcffe6]"
                />
              </div>
              <div>
                <label className="mb-1 block text-[10px] text-[#75d894]">Telegram Chat ID</label>
                <input
                  type="text"
                  value={tgChat}
                  onChange={(e) => setTgChat(e.target.value)}
                  placeholder="-100..."
                  className="w-full rounded border border-[#00ff55]/30 bg-[#010602] px-2.5 py-1.5 text-xs text-[#dcffe6]"
                />
              </div>
            </div>
          </div>

          {statusMsg && (
            <div className="rounded border border-[#00ff55]/45 bg-[#00ff55]/10 px-3 py-2 text-[11px] text-[#d9ffe4]">
              {statusMsg}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
            <div className="flex gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleTestRouter()}
                className="cursor-pointer rounded border border-[#00ff55]/40 bg-[#031508] px-3 py-1.5 text-[11px] text-[#9effbe] hover:bg-[#00ff55]/15"
              >
                Probar Router
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleTestWebhook()}
                className="cursor-pointer rounded border border-[#00ff55]/40 bg-[#031508] px-3 py-1.5 text-[11px] text-[#9effbe] hover:bg-[#00ff55]/15"
              >
                Probar Webhook
              </button>
            </div>
            <button
              type="submit"
              disabled={busy}
              className="cursor-pointer rounded border border-[#00ff55]/70 bg-[#00ff55]/25 px-4 py-1.5 text-xs font-bold text-white hover:bg-[#00ff55]/35"
            >
              {busy ? "Guardando..." : "Guardar Ajustes"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
