# RADAR-93 Technical Architecture

## 1. Dual-Tier Network Discovery Pipeline

RADAR-93 is engineered so that cloning and launching works immediately on standard hosts (**Tier 1**), while automatically upgrading accuracy when Npcap + Nmap are present (**Tier 2**).

| Layer | Tier 1 (Zero-Driver Native) | Tier 2 (Pro: Npcap + Nmap) |
| --- | --- | --- |
| Host Discovery | Concurrent Async TCP Wake Sweep + ICMP Ping + Localized OS `arp -a` Parser | Active Layer-2 ARP Broadcast (`Scapy`) + Passive ARP Join Sniffer |
| Hostname / Services | mDNS (`zeroconf`), UPnP/SSDP (`M-SEARCH`), NetBIOS (`UDP 137`), Reverse DNS PTR | Same + On-Demand Single-Target `nmap -sV -O` |
| Vendor & Classification | Offline IEEE OUI lookup + Randomized MAC detection (`LAA` bit) + HTTP `<title>` grabber | Same |

## 2. Honest Polar Radar Mapping

A single Wi-Fi NIC cannot physically triangulate azimuth angles (0°–360°) of other LAN clients without multi-AP CSI or directional antenna arrays. RADAR-93 maps discovered hosts deterministically and meaningfully:

- **Angular Azimuth (`0°–360°`):** Grouped into semantic device sectors (`Router/Infra`, `Computers`, `Phones`, `Media`, `IoT/Printers`, `Unknown`) using a stable SHA-256 hash of each device's MAC address so blips never jump erratically across sweeps.
- **Radial Distance (`Center -> Perimeter`):**
  - **Latency Mode:** Gateway/Local Host near center; outer rings scale logarithmically by RTT latency (`<3ms`, `3–15ms`, `15–55ms`, `>55ms`).
  - **Trust/Security Mode:** Trusted assets in inner rings; unknown/watchlist/blocked devices pushed toward the outer alert perimeter.

## 3. Authorized Device Containment & Router Adapters

RADAR-93 performs containment strictly through authorized control planes:

1. **RouterAdapter Plugins (`backend/app/containment/router_adapters.py`):**
   - `HuaweiEchoLifeAdapter` (tailored for EG8145V5 / V5 ONT portals with automatic gateway detection, clipboard MAC copy, and guided WLAN MAC Filter steps when ISP firmware blocks automated AJAX).
   - `MikroTikAdapter` (RouterOS SSH wireless access-list + registration-table kick).
   - `OpenWrtAdapter` (SSH `iw` / `hostapd_cli` station kick + UCI `macfilter='deny'`).
   - `UniFiAdapter` (UniFi Controller `/api/s/{site}/cmd/stamgr` `kick-sta` / `block-sta`).
   - `GenericIspAdapter` (Universal gateway helper).
2. **Host-Level Quarantine (`firewall_local.py`):** Reversible inbound/outbound Windows Defender Firewall rules (`netsh advfirewall`).
3. **Secret Storage (`security_vault.py`):** Router passwords and Discord/Telegram webhook secrets are encrypted locally via Windows DPAPI `CryptProtectData` and masked from all HTTP GET responses.
