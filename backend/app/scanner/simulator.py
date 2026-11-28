"""Realistic simulated LAN environment for Demo Mode and forum screenshots."""

from __future__ import annotations

import random
from dataclasses import dataclass

from .network_info import NetworkContext


@dataclass(slots=True)
class SimulatedDeviceSpec:
    mac: str
    ip: str
    hostname: str
    vendor: str
    device_type: str
    trust_status: str
    base_latency: float
    open_ports: list[int]
    services: list[str]
    os_guess: str
    is_gateway: bool = False
    is_local_host: bool = False


DEMO_CONTEXT = NetworkContext(
    interface_name="Wi-Fi (Simulador Lab)",
    local_ip="192.168.18.24",
    local_mac="A8:5E:45:93:00:10",
    cidr="192.168.18.0/24",
    gateway_ip="192.168.18.1",
    is_wifi=True,
    ssid="RADAR93_LAB_5G",
    bssid="48:46:FB:93:81:45",
    wifi_signal_pct=92,
    wifi_channel=149,
    wifi_band="5 GHz",
    wifi_radio="802.11ax (Wi-Fi 6)",
    link_speed_mbps=866,
)

_DEMO_FLEET: list[SimulatedDeviceSpec] = [
    SimulatedDeviceSpec(
        mac="48:46:FB:93:81:45",
        ip="192.168.18.1",
        hostname="EG8145V5.home",
        vendor="Huawei Technologies",
        device_type="router",
        trust_status="trusted",
        base_latency=1.1,
        open_ports=[53, 80, 443],
        services=["upnp-ssdp", "dns"],
        os_guess="Huawei EchoLife GPON OS",
        is_gateway=True,
    ),
    SimulatedDeviceSpec(
        mac="A8:5E:45:93:00:10",
        ip="192.168.18.24",
        hostname="WORKSTATION-93",
        vendor="ASUSTek Computer",
        device_type="computer",
        trust_status="trusted",
        base_latency=0.2,
        open_ports=[22, 3389, 8093],
        services=["_http._tcp"],
        os_guess="Windows 11 Pro",
        is_local_host=True,
    ),
    SimulatedDeviceSpec(
        mac="00:11:32:AA:42:19",
        ip="192.168.18.10",
        hostname="SYNOLOGY-NAS",
        vendor="Synology Inc.",
        device_type="computer",
        trust_status="trusted",
        base_latency=2.4,
        open_ports=[22, 80, 445, 5000],
        services=["_smb._tcp", "_http._tcp"],
        os_guess="Synology DSM 7.2 (Linux)",
    ),
    SimulatedDeviceSpec(
        mac="B8:27:EB:41:89:C2",
        ip="192.168.18.18",
        hostname="pihole-dns.local",
        vendor="Raspberry Pi Foundation",
        device_type="computer",
        trust_status="trusted",
        base_latency=2.8,
        open_ports=[22, 53, 80],
        services=["_ssh._tcp", "_http._tcp"],
        os_guess="Debian GNU/Linux 12",
    ),
    SimulatedDeviceSpec(
        mac="3C:22:FB:77:12:9E",
        ip="192.168.18.31",
        hostname="MacBook-Pro-Studio",
        vendor="Apple, Inc.",
        device_type="computer",
        trust_status="trusted",
        base_latency=5.6,
        open_ports=[22, 548],
        services=["_smb._tcp", "_airplay._tcp"],
        os_guess="macOS Sonoma",
    ),
    SimulatedDeviceSpec(
        mac="A4:83:E7:55:21:08",
        ip="192.168.18.42",
        hostname="iPhone-Personal",
        vendor="Apple, Inc.",
        device_type="phone",
        trust_status="trusted",
        base_latency=11.4,
        open_ports=[62078],
        services=["_companion-link._tcp"],
        os_guess="iOS 18",
    ),
    SimulatedDeviceSpec(
        mac="F4:F5:D8:12:4A:77",
        ip="192.168.18.55",
        hostname="LivingRoom-TV",
        vendor="Google Inc.",
        device_type="media",
        trust_status="trusted",
        base_latency=14.2,
        open_ports=[8008, 8443],
        services=["_googlecast._tcp", "upnp-ssdp"],
        os_guess="Android TV / Cast",
    ),
    SimulatedDeviceSpec(
        mac="24:0A:C4:88:1F:03",
        ip="192.168.18.67",
        hostname="esp32-garage-sensor",
        vendor="Espressif Inc.",
        device_type="iot",
        trust_status="trusted",
        base_latency=24.8,
        open_ports=[80],
        services=["_http._tcp", "_hap._tcp"],
        os_guess="FreeRTOS / ESP-IDF",
    ),
    SimulatedDeviceSpec(
        mac="00:1B:A9:33:90:E4",
        ip="192.168.18.74",
        hostname="Brother-HL-L2390DW",
        vendor="Brother Industries",
        device_type="printer",
        trust_status="trusted",
        base_latency=18.5,
        open_ports=[80, 631, 9100],
        services=["_ipp._tcp", "_printer._tcp"],
        os_guess="Embedded Printer Firmware",
    ),
    SimulatedDeviceSpec(
        mac="48:3F:DA:19:7C:B1",
        ip="192.168.18.88",
        hostname="IPCAM-ENTRANCE-01",
        vendor="Espressif Inc.",
        device_type="iot",
        trust_status="watchlist",
        base_latency=36.0,
        open_ports=[80, 554],
        services=["rtsp-stream"],
        os_guess="Embedded Linux",
    ),
    SimulatedDeviceSpec(
        mac="D2:9A:44:7E:11:3B",
        ip="192.168.18.149",
        hostname="android-9f2a1c",
        vendor="Private / Randomized MAC",
        device_type="unknown",
        trust_status="unknown",
        base_latency=62.5,
        open_ports=[],
        services=[],
        os_guess="Unknown Mobile Client",
    ),
]


def generate_demo_snapshot(tick: int = 0) -> list[dict[str, object]]:
    """Return realistic simulated device telemetry with jitter and dynamic guest blip."""
    rng = random.Random(tick + 93)
    items: list[dict[str, object]] = []
    for spec in _DEMO_FLEET:
        jitter = rng.uniform(-0.18, 0.25) * spec.base_latency
        latency = round(max(0.2, spec.base_latency + jitter), 2)
        items.append(
            {
                "mac": spec.mac,
                "ip": spec.ip,
                "hostname": spec.hostname,
                "vendor": spec.vendor,
                "device_type": spec.device_type,
                "default_trust": spec.trust_status,
                "is_gateway": spec.is_gateway,
                "is_local_host": spec.is_local_host,
                "latency_ms": latency,
                "open_ports": list(spec.open_ports),
                "services": list(spec.services),
                "os_guess": spec.os_guess,
                "is_online": True,
                "sources": ["demo_simulator"],
            }
        )

    # Toggle a periodic rogue/guest device every few ticks so alerts can be demonstrated
    if tick % 4 != 3:
        items.append(
            {
                "mac": "6C:2B:59:EE:41:09",
                "ip": "192.168.18.203",
                "hostname": "UNKNOWN-LAPTOP",
                "vendor": "Unknown",
                "device_type": "unknown",
                "default_trust": "unknown",
                "is_gateway": False,
                "is_local_host": False,
                "latency_ms": round(rng.uniform(44.0, 96.0), 2),
                "open_ports": [445],
                "services": [],
                "os_guess": "Windows / SMB Client",
                "is_online": True,
                "sources": ["demo_simulator"],
            }
        )
    return items
