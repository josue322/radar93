export type TrustStatus = "trusted" | "unknown" | "watchlist" | "blocked";
export type DeviceType = "router" | "computer" | "phone" | "iot" | "media" | "printer" | "unknown";
export type RadialMode = "latency" | "trust";

export interface SystemCapabilities {
  os_name: string;
  is_admin: boolean;
  has_nmap: boolean;
  nmap_path: string | null;
  has_npcap: boolean;
  has_scapy: boolean;
  has_zeroconf: boolean;
  recommended_tier: string;
}

export interface NetworkContextInfo {
  interface_name: string;
  local_ip: string;
  local_mac: string;
  cidr: string;
  gateway_ip: string;
  is_wifi: boolean;
  ssid: string;
  bssid: string;
  wifi_signal_pct: number | null;
  wifi_channel: number | null;
  wifi_band: string;
  wifi_radio: string;
  link_speed_mbps: number | null;
}

export interface RuntimeSettings {
  demo_mode: boolean;
  redact_mode: boolean;
  radial_mode: RadialMode;
  scan_interval_sec: number;
  router_adapter: string;
  router_host: string;
  router_username: string;
  router_port: number | null;
  has_router_password: boolean;
  has_discord_webhook: boolean;
  has_telegram_webhook: boolean;
  telegram_chat_id: string;
}

export interface RadarDevice {
  mac: string;
  raw_mac_id: string;
  ip: string;
  hostname: string;
  custom_alias: string;
  display_name: string;
  vendor: string;
  device_type: DeviceType;
  trust_status: TrustStatus;
  is_online: boolean;
  is_gateway: boolean;
  is_local_host: boolean;
  latency_ms: number | null;
  min_latency_ms: number | null;
  max_latency_ms: number | null;
  open_ports: number[];
  services: string[];
  os_guess: string;
  discovery_sources: string[];
  local_fw_blocked: boolean;
  router_blocked: boolean;
  notes: string;
  first_seen: string | null;
  last_seen: string | null;
  angle_deg: number;
  radius: number;
}

export interface RadarEventItem {
  id: number;
  timestamp: string;
  severity: "info" | "warn" | "alert" | "action";
  event_type: string;
  mac: string;
  ip: string;
  message: string;
}

export interface RouterHint {
  suggested_adapter?: string;
  model_hint?: string;
  portal_url?: string;
}

export interface RadarSnapshot {
  type: "radar_snapshot";
  timestamp: string;
  is_scanning: boolean;
  last_scan_at: string | null;
  capabilities: SystemCapabilities;
  network: NetworkContextInfo;
  router_hint: RouterHint;
  settings: RuntimeSettings;
  devices: RadarDevice[];
  events: RadarEventItem[];
}

export interface ContainmentResult {
  success?: boolean;
  action: string;
  message: string;
  manual_fallback_required?: boolean;
  portal_url?: string;
  formatted_mac?: string;
  guided_steps?: string[];
  requires_admin?: boolean;
  mac_variants?: {
    colon: string;
    hyphen: string;
    plain: string;
  };
  firewall?: {
    success: boolean;
    blocked: boolean;
    message: string;
    requires_admin?: boolean;
  };
}

export interface LatencySamplePoint {
  timestamp: string;
  latency_ms: number | null;
  online: boolean;
}
