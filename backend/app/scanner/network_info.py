"""Interface, gateway, CIDR, and local Wi-Fi link telemetry detection."""

from __future__ import annotations

import ipaddress
import os
import re
import socket
import subprocess
from dataclasses import asdict, dataclass

import psutil


@dataclass(slots=True)
class NetworkContext:
    """Snapshot of the active local network and Wi-Fi radio link."""

    interface_name: str
    local_ip: str
    local_mac: str
    cidr: str
    gateway_ip: str
    is_wifi: bool
    ssid: str
    bssid: str
    wifi_signal_pct: int | None
    wifi_channel: int | None
    wifi_band: str
    wifi_radio: str
    link_speed_mbps: int | None

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def normalize_mac(mac: str) -> str:
    """Normalize MAC address to uppercase colon-separated AA:BB:CC:DD:EE:FF."""
    cleaned = re.sub(r"[^0-9a-fA-F]", "", mac or "").upper()
    if len(cleaned) != 12:
        return (mac or "").strip().upper().replace("-", ":")
    return ":".join(cleaned[i : i + 2] for i in range(0, 12, 2))


def infer_wifi_band(channel: int | None, radio: str = "") -> str:
    """Infer 2.4 GHz, 5 GHz, or 6 GHz band from Wi-Fi channel number."""
    if channel is None:
        if "be" in radio.lower():
            return "Wi-Fi 7"
        if "ax" in radio.lower():
            return "Wi-Fi 6"
        return "Unknown"
    if 1 <= channel <= 14:
        return "2.4 GHz"
    if 32 <= channel <= 177:
        return "5 GHz"
    if channel > 177:
        return "6 GHz"
    return "Unknown"


def parse_netsh_wlan(output: str) -> dict[str, object]:
    """Parse `netsh wlan show interfaces` output across English/Spanish Windows."""
    data: dict[str, object] = {
        "connected": False,
        "interface": "",
        "ssid": "",
        "bssid": "",
        "signal_pct": None,
        "channel": None,
        "radio": "",
        "band": "Unknown",
        "rx_mbps": None,
    }
    if not output:
        return data

    for raw_line in output.splitlines():
        if ":" not in raw_line:
            continue
        key_part, val_part = raw_line.split(":", 1)
        key = key_part.strip().lower()
        val = val_part.strip()
        if not val:
            continue

        if key in {"name", "nombre"}:
            data["interface"] = val
        elif key in {"state", "estado"}:
            low = val.lower()
            data["connected"] = "connected" in low or "conectado" in low
        elif key == "ssid":
            data["ssid"] = val
        elif key in {"ap bssid", "bssid"}:
            data["bssid"] = normalize_mac(val)
        elif key in {"signal", "señal"}:
            m = re.search(r"(\d+)\s*%", val)
            if m:
                data["signal_pct"] = int(m.group(1))
        elif key in {"channel", "canal"}:
            m = re.search(r"(\d+)", val)
            if m:
                data["channel"] = int(m.group(1))
        elif key in {"radio type", "tipo de radio"}:
            data["radio"] = val
        elif "receive rate" in key or "velocidad de recepción" in key or "velocidad de recepcion" in key:
            m = re.search(r"(\d+(?:\.\d+)?)", val)
            if m:
                data["rx_mbps"] = int(float(m.group(1)))

    data["band"] = infer_wifi_band(data["channel"], str(data["radio"]))  # type: ignore[arg-type]
    return data


def parse_windows_route_gateway(output: str, local_ip: str = "") -> str:
    """Extract default IPv4 gateway IP from `route print -4` output."""
    best_metric = 10**9
    best_gw = ""
    for line in output.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[0] == "0.0.0.0" and parts[1] == "0.0.0.0":
            gw = parts[2]
            iface_ip = parts[3]
            try:
                ipaddress.IPv4Address(gw)
                metric = int(parts[4])
            except Exception:
                continue
            if local_ip and iface_ip == local_ip:
                return gw
            if metric < best_metric:
                best_metric = metric
                best_gw = gw
    return best_gw


def _get_primary_local_ip() -> str:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def _run_text_cmd(cmd: list[str], timeout: float = 3.0) -> str:
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return proc.stdout or ""
    except Exception:
        return ""


def get_network_context() -> NetworkContext:
    """Detect the active LAN/Wi-Fi interface, subnet CIDR, gateway, and Wi-Fi telemetry."""
    local_ip = _get_primary_local_ip()
    iface_name = "Unknown"
    local_mac = ""
    netmask = "255.255.255.0"

    addrs = psutil.net_if_addrs()
    for name, snics in addrs.items():
        ipv4_match = None
        mac_match = ""
        for snic in snics:
            if snic.family == socket.AF_INET and snic.address == local_ip:
                ipv4_match = snic
            elif getattr(psutil, "AF_LINK", None) == snic.family:
                mac_match = normalize_mac(snic.address)
        if ipv4_match is not None:
            iface_name = name
            local_mac = mac_match
            if ipv4_match.netmask:
                netmask = ipv4_match.netmask
            break

    try:
        network = ipaddress.IPv4Network(f"{local_ip}/{netmask}", strict=False)
        # Safety cap: limit active sweep subnet to /22 if larger (e.g. /16 corporate LAN)
        if network.prefixlen < 22:
            network = ipaddress.IPv4Network(f"{local_ip}/24", strict=False)
        cidr = str(network)
    except Exception:
        cidr = "192.168.1.0/24"

    gateway_ip = ""
    wifi_info: dict[str, object] = {}
    if os.name == "nt":
        route_out = _run_text_cmd(["route", "print", "-4"])
        gateway_ip = parse_windows_route_gateway(route_out, local_ip)
        wlan_out = _run_text_cmd(["netsh", "wlan", "show", "interfaces"])
        wifi_info = parse_netsh_wlan(wlan_out)
    else:
        route_out = _run_text_cmd(["ip", "route", "show", "default"])
        m = re.search(r"default via (\d+\.\d+\.\d+\.\d+)", route_out)
        if m:
            gateway_ip = m.group(1)

    if not gateway_ip and local_ip != "127.0.0.1":
        octets = local_ip.split(".")
        if len(octets) == 4:
            gateway_ip = ".".join(octets[:3] + ["1"])

    is_wifi = bool(wifi_info.get("connected")) or "wi-fi" in iface_name.lower() or "wlan" in iface_name.lower()

    return NetworkContext(
        interface_name=str(wifi_info.get("interface") or iface_name),
        local_ip=local_ip,
        local_mac=local_mac,
        cidr=cidr,
        gateway_ip=gateway_ip,
        is_wifi=is_wifi,
        ssid=str(wifi_info.get("ssid") or ""),
        bssid=str(wifi_info.get("bssid") or ""),
        wifi_signal_pct=wifi_info.get("signal_pct"),  # type: ignore[arg-type]
        wifi_channel=wifi_info.get("channel"),  # type: ignore[arg-type]
        wifi_band=str(wifi_info.get("band") or "Unknown"),
        wifi_radio=str(wifi_info.get("radio") or ""),
        link_speed_mbps=wifi_info.get("rx_mbps"),  # type: ignore[arg-type]
    )
