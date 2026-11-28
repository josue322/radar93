"""OUI Vendor resolution, lightweight port/banner probing, device classification, and radar mapping."""

from __future__ import annotations

import asyncio
import hashlib
import math
import re

from .network_info import normalize_mac

# Curated fallback OUI prefixes so offline/fresh runs resolve key vendors immediately
_FALLBACK_OUI: dict[str, str] = {
    "00:50:56": "VMware",
    "00:0C:29": "VMware",
    "08:00:27": "Oracle VirtualBox",
    "B8:27:EB": "Raspberry Pi Foundation",
    "DC:A6:32": "Raspberry Pi Trading",
    "E4:5F:01": "Raspberry Pi Trading",
    "24:0A:C4": "Espressif Inc.",
    "30:AE:A4": "Espressif Inc.",
    "A4:CF:12": "Espressif Inc.",
    "CC:50:E3": "Espressif Inc.",
    "48:3F:DA": "Espressif Inc.",
    "00:11:32": "Synology Inc.",
    "18:E8:29": "Ubiquiti Inc.",
    "74:83:C2": "Ubiquiti Inc.",
    "FC:EC:DA": "Ubiquiti Inc.",
    "D4:CA:6D": "MikroTik",
    "CC:2D:E0": "MikroTik",
    "48:A9:8A": "MikroTik",
    "B0:95:75": "TP-Link Technologies",
    "50:C7:BF": "TP-Link Technologies",
    "C0:25:E9": "TP-Link Technologies",
    "00:E0:FC": "Huawei Technologies",
    "28:6E:D4": "Huawei Technologies",
    "48:46:FB": "Huawei Technologies",
    "70:8C:B6": "Huawei Technologies",
    "9C:28:EF": "Huawei Technologies",
    "AC:85:3D": "Huawei Technologies",
    "E4:68:A3": "Huawei Technologies",
    "F4:55:9C": "Huawei Technologies",
    "F8:4A:BF": "Huawei Technologies",
    "04:4F:4C": "Huawei Technologies",
    "54:A5:1B": "Huawei Technologies",
    "F4:F5:D8": "Google Inc.",
    "54:60:09": "Google Inc.",
    "A4:77:33": "Google Inc.",
    "00:1A:79": "Apple, Inc.",
    "3C:22:FB": "Apple, Inc.",
    "A4:83:E7": "Apple, Inc.",
    "F0:18:98": "Apple, Inc.",
    "28:CF:E9": "Apple, Inc.",
    "BC:92:6B": "Apple, Inc.",
    "00:17:88": "Philips Lighting (Hue)",
    "18:B4:30": "Nest Labs",
    "74:C2:46": "Amazon Technologies",
    "68:54:FD": "Amazon Technologies",
    "3C:5C:C4": "Amazon Technologies",
    "00:26:AB": "Seiko Epson",
    "00:1B:A9": "Brother Industries",
    "30:05:5C": "Brother Industries",
    "D8:BB:C1": "Micro-Star INTL (MSI)",
    "04:D9:F5": "ASUSTek Computer",
    "2C:FD:A1": "ASUSTek Computer",
    "70:85:C2": "ASRock Incorporation",
    "A8:5E:45": "ASUSTek Computer",
    "00:15:5D": "Microsoft Hyper-V",
}

_oui_prefixes: dict[str, str] | None = None

COMMON_SCAN_PORTS = [
    22,     # SSH
    53,     # DNS
    80,     # HTTP
    443,    # HTTPS
    445,    # SMB
    548,    # AFP (Mac)
    554,    # RTSP (IP Camera)
    631,    # IPP (Printer)
    3389,   # RDP
    5000,   # Synology / UPnP
    8008,   # Chromecast
    8080,   # Alt HTTP / Router
    8443,   # Alt HTTPS / UniFi
    9100,   # Raw Printer
    62078,  # Apple iOS Lockdown
]


def load_oui_cache_sync() -> dict[str, str]:
    """Load IEEE OUI prefix dictionary synchronously from mac-vendors.txt without asyncio loops."""
    global _oui_prefixes
    if _oui_prefixes is not None:
        return _oui_prefixes
    prefixes: dict[str, str] = {}
    try:
        from mac_vendor_lookup import BaseMacLookup  # type: ignore[import-untyped]

        vendors_path = BaseMacLookup().find_vendors_list()
        if vendors_path:
            with open(vendors_path, "rb") as fh:
                for line in fh.read().splitlines():
                    if b":" not in line:
                        continue
                    prefix_b, vendor_b = line.split(b":", 1)
                    p = prefix_b.decode("ascii", errors="ignore").strip().upper()
                    v = vendor_b.decode("utf-8", errors="ignore").strip()
                    if len(p) == 6 and v:
                        prefixes[p] = v
    except Exception:
        pass
    _oui_prefixes = prefixes
    return _oui_prefixes


def reset_oui_cache() -> None:
    """Clear cached OUI map so newly downloaded vendor files are picked up."""
    global _oui_prefixes
    _oui_prefixes = None


def lookup_mac_vendor(mac: str) -> str:
    """Resolve IEEE OUI vendor offline using local IEEE cache + curated fallback."""
    norm = normalize_mac(mac)
    if len(norm) < 8:
        return "Unknown"

    # Check randomized locally-administered MAC bit (x2, x6, xA, xE)
    first_byte = int(norm[:2], 16)
    is_local_admin = bool(first_byte & 0x02)

    prefix_colon = norm[:8]
    prefix_hex = prefix_colon.replace(":", "")

    oui_map = load_oui_cache_sync()
    if prefix_hex in oui_map:
        return oui_map[prefix_hex]

    if prefix_colon in _FALLBACK_OUI:
        return _FALLBACK_OUI[prefix_colon]

    if is_local_admin:
        return "Private / Randomized MAC"
    return "Unknown"


async def probe_common_ports(ip: str, ports: list[int] | None = None, timeout: float = 0.35) -> list[int]:
    """Quickly check top common LAN TCP ports on a single target."""
    target_ports = ports or COMMON_SCAN_PORTS
    open_ports: list[int] = []

    async def check_port(port: int) -> None:
        try:
            _, writer = await asyncio.wait_for(asyncio.open_connection(ip, port), timeout=timeout)
            open_ports.append(port)
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass
        except Exception:
            pass

    await asyncio.gather(*(check_port(p) for p in target_ports))
    return sorted(open_ports)


async def grab_http_title(ip: str, port: int = 80, timeout: float = 0.8) -> str:
    """Fetch HTTP Server header or HTML <title> for router/NAS/IoT identification."""
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection(ip, port), timeout=timeout)
        req = f"GET / HTTP/1.1\r\nHost: {ip}\r\nConnection: close\r\nUser-Agent: RADAR93/1.0\r\n\r\n"
        writer.write(req.encode("ascii"))
        await writer.drain()
        raw = await asyncio.wait_for(reader.read(4096), timeout=timeout)
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass
        text = raw.decode("utf-8", errors="replace")
        title_m = re.search(r"<title[^>]*>(.*?)</title>", text, re.IGNORECASE | re.DOTALL)
        if title_m:
            title = re.sub(r"\s+", " ", title_m.group(1)).strip()
            if title:
                return title[:80]
        server_m = re.search(r"^Server:\s*(.+)$", text, re.IGNORECASE | re.MULTILINE)
        if server_m:
            return server_m.group(1).strip()[:80]
    except Exception:
        pass
    return ""


def classify_device(
    *,
    is_gateway: bool,
    is_local_host: bool,
    vendor: str,
    hostname: str,
    open_ports: list[int],
    services: list[str],
    ssdp_server: str = "",
) -> str:
    """Classify discovered device into one of the radar sector categories."""
    if is_gateway:
        return "router"
    if is_local_host:
        return "computer"

    v = vendor.lower()
    h = hostname.lower()
    svcs = " ".join(services).lower()
    ssdp = ssdp_server.lower()

    if any(k in v or k in h or k in ssdp for k in ("huawei", "mikrotik", "ubiquiti", "tp-link", "netgear", "openwrt", "asus router", "hg8", "eg8")):
        if 53 in open_ports or 80 in open_ports or "router" in h or "gateway" in h:
            return "router"

    if 631 in open_ports or 9100 in open_ports or "_ipp" in svcs or "_printer" in svcs or any(k in v or k in h for k in ("brother", "epson", "hp inc", "canon", "xerox", "printer")):
        return "printer"

    if 62078 in open_ports or any(k in h for k in ("iphone", "ipad", "galaxy", "pixel", "redmi", "poco", "oneplus", "xiaomi", "android", "phone")):
        return "phone"

    if "_googlecast" in svcs or "_airplay" in svcs or any(k in v or k in h or k in ssdp for k in ("chromecast", "appletv", "roku", "bravia", "webos", "tizen", "samsung tv", "lg tv", "playstation", "xbox", "sonos")):
        return "media"

    if 554 in open_ports or "_hap" in svcs or any(k in v or k in h for k in ("espressif", "tuya", "shelly", "sonoff", "hikvision", "dahua", "reolink", "nest", "philips lighting", "ring", "esp32", "esp8266", "camera", "cam-")):
        return "iot"

    if 445 in open_ports or 3389 in open_ports or 22 in open_ports or 548 in open_ports or 5000 in open_ports or any(k in v or k in h for k in ("synology", "qnap", "macbook", "imac", "desktop", "laptop", "pc", "ubuntu", "debian", "intel", "asus", "msi", "asrock", "dell", "lenovo", "vmware", "virtualbox", "hyper-v", "raspberry")):
        return "computer"

    if "private / randomized" in v:
        return "phone"

    return "unknown"


# Sector angular bands (degrees, 0° = top/north, clockwise or CCW rendered cleanly)
_SECTOR_RANGES: dict[str, tuple[float, float]] = {
    "router": (345.0, 45.0),
    "computer": (48.0, 132.0),
    "phone": (135.0, 215.0),
    "media": (218.0, 268.0),
    "iot": (270.0, 315.0),
    "printer": (270.0, 315.0),
    "unknown": (318.0, 344.0),
}


def compute_radar_position(
    *,
    mac: str,
    device_type: str,
    latency_ms: float | None,
    trust_status: str,
    is_gateway: bool,
    is_local_host: bool,
    is_online: bool,
    radial_mode: str = "latency",
) -> tuple[float, float]:
    """Compute deterministic (angle_deg, normalized_radius [0..1]) for radar scope placement."""
    digest = hashlib.sha256(mac.encode("utf-8")).digest()
    frac = int.from_bytes(digest[:4], "big") / 0xFFFFFFFF

    if is_gateway:
        angle_deg = 0.0
    elif is_local_host:
        angle_deg = 180.0
    else:
        start_deg, end_deg = _SECTOR_RANGES.get(device_type, (318.0, 344.0))
        if end_deg < start_deg:
            span = (360.0 - start_deg) + end_deg
            angle_deg = (start_deg + frac * span) % 360.0
        else:
            angle_deg = start_deg + frac * (end_deg - start_deg)

    if is_gateway:
        radius = 0.06
    elif is_local_host:
        radius = 0.14
    elif radial_mode == "trust":
        trust_radii = {
            "trusted": 0.34 + 0.16 * ((digest[4] % 100) / 100.0),
            "watchlist": 0.62 + 0.12 * ((digest[4] % 100) / 100.0),
            "unknown": 0.78 + 0.12 * ((digest[4] % 100) / 100.0),
            "blocked": 0.91,
        }
        radius = trust_radii.get(trust_status, 0.8)
    else:
        if not is_online or latency_ms is None:
            radius = 0.88 + 0.05 * ((digest[5] % 100) / 100.0)
        else:
            # Logarithmic mapping across 4 concentric bands (<3ms, 3-15ms, 15-60ms, >60ms)
            clamped = max(0.3, min(latency_ms, 220.0))
            radius = 0.22 + 0.68 * (math.log1p(clamped) / math.log1p(220.0))

    return round(angle_deg, 2), round(max(0.05, min(radius, 0.94)), 3)
