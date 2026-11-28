"""Multi-protocol LAN hostname and service discovery (rDNS, NetBIOS, SSDP, mDNS)."""

from __future__ import annotations

import asyncio
import re
import socket
import struct
from dataclasses import dataclass, field


@dataclass(slots=True)
class ProtocolMetadata:
    """Aggregated protocol intelligence per IP address."""

    hostname: str = ""
    services: list[str] = field(default_factory=list)
    ssdp_server: str = ""
    ssdp_location: str = ""


def _build_nbstat_query() -> bytes:
    """Construct a standard NetBIOS Node Status (NBSTAT) UDP packet."""
    transaction_id = b"\x13\x37"
    flags = b"\x00\x00"
    counts = b"\x00\x01\x00\x00\x00\x00\x00\x00"
    # Encoded wildcard name '*' padded with spaces (32 half-ASCII bytes)
    encoded_name = b"\x20CKAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA\x00"
    qtype_qclass = b"\x00\x21\x00\x01"
    return transaction_id + flags + counts + encoded_name + qtype_qclass


def parse_nbstat_response(data: bytes) -> str:
    """Extract primary computer name from a NetBIOS UDP 137 NBSTAT reply."""
    if len(data) < 57:
        return ""
    try:
        num_names = data[56]
        offset = 57
        for _ in range(num_names):
            if offset + 18 > len(data):
                break
            raw_name = data[offset : offset + 15].decode("ascii", errors="ignore").strip()
            suffix = data[offset + 15]
            flags = struct.unpack(">H", data[offset + 16 : offset + 18])[0]
            is_group = bool(flags & 0x8000)
            if not is_group and suffix in (0x00, 0x20) and raw_name:
                return raw_name
            offset += 18
    except Exception:
        return ""
    return ""


def query_netbios_name(ip: str, timeout: float = 0.4) -> str:
    """Query UDP 137 NetBIOS Name Service on a single IP."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    try:
        sock.sendto(_build_nbstat_query(), (ip, 137))
        data, _ = sock.recvfrom(1024)
        return parse_nbstat_response(data)
    except OSError:
        return ""
    finally:
        sock.close()


def query_reverse_dns(ip: str) -> str:
    """Resolve PTR hostname via system/router DNS."""
    old_timeout = socket.getdefaulttimeout()
    socket.setdefaulttimeout(0.5)
    try:
        host, _, _ = socket.gethostbyaddr(ip)
        return host.rstrip(".")
    except OSError:
        return ""
    finally:
        socket.setdefaulttimeout(old_timeout)


def discover_ssdp(timeout: float = 1.4) -> dict[str, dict[str, str]]:
    """Broadcast UPnP/SSDP M-SEARCH and map responder IP -> headers."""
    msg = (
        "M-SEARCH * HTTP/1.1\r\n"
        "HOST: 239.255.255.250:1900\r\n"
        'MAN: "ssdp:discover"\r\n'
        "MX: 1\r\n"
        "ST: ssdp:all\r\n\r\n"
    ).encode("ascii")

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    sock.settimeout(timeout)
    responders: dict[str, dict[str, str]] = {}
    try:
        sock.sendto(msg, ("239.255.255.250", 1900))
        while True:
            try:
                data, addr = sock.recvfrom(4096)
            except TimeoutError:
                break
            except OSError:
                break
            ip = addr[0]
            text = data.decode("utf-8", errors="replace")
            headers: dict[str, str] = {}
            for line in text.splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    headers[k.strip().lower()] = v.strip()
            entry = responders.setdefault(ip, {})
            if "server" in headers:
                entry["server"] = headers["server"]
            if "location" in headers:
                entry["location"] = headers["location"]
            if "st" in headers:
                existing = entry.get("st", "")
                st = headers["st"]
                if st and st not in existing:
                    entry["st"] = f"{existing},{st}".strip(",")
    finally:
        sock.close()
    return responders


def discover_mdns(timeout: float = 1.6) -> dict[str, ProtocolMetadata]:
    """Browse common mDNS / Bonjour services via Zeroconf."""
    results: dict[str, ProtocolMetadata] = {}
    try:
        from zeroconf import ServiceBrowser, Zeroconf  # type: ignore[import-untyped]
    except ImportError:
        return results

    service_types = [
        "_http._tcp.local.",
        "_airplay._tcp.local.",
        "_raop._tcp.local.",
        "_googlecast._tcp.local.",
        "_hap._tcp.local.",
        "_ipp._tcp.local.",
        "_printer._tcp.local.",
        "_smb._tcp.local.",
        "_ssh._tcp.local.",
        "_companion-link._tcp.local.",
        "_spotify-connect._tcp.local.",
    ]

    zc = Zeroconf()

    class _Listener:
        def add_service(self, zc_inst: Zeroconf, stype: str, name: str) -> None:
            info = zc_inst.get_service_info(stype, name, timeout=350)
            if not info:
                return
            addrs = info.parsed_scoped_addresses()
            clean_service = stype.replace(".local.", "").strip(".")
            friendly_host = (info.server or name.split(".")[0]).rstrip(".")
            friendly_host = re.sub(r"\.local$", "", friendly_host, flags=re.IGNORECASE)
            for ip in addrs:
                if ":" in ip:
                    continue
                meta = results.setdefault(ip, ProtocolMetadata())
                if not meta.hostname and friendly_host:
                    meta.hostname = friendly_host
                if clean_service not in meta.services:
                    meta.services.append(clean_service)

        def update_service(self, zc_inst: Zeroconf, stype: str, name: str) -> None:
            self.add_service(zc_inst, stype, name)

        def remove_service(self, zc_inst: Zeroconf, stype: str, name: str) -> None:
            return None

    try:
        listener = _Listener()
        _browsers = [ServiceBrowser(zc, st, listener) for st in service_types]
        import time

        time.sleep(timeout)
    except Exception:
        pass
    finally:
        try:
            zc.close()
        except Exception:
            pass
    return results


async def enrich_protocol_metadata(ips: list[str]) -> dict[str, ProtocolMetadata]:
    """Run mDNS, SSDP, NetBIOS, and reverse DNS enrichment concurrently."""
    ssdp_task = asyncio.to_thread(discover_ssdp)
    mdns_task = asyncio.to_thread(discover_mdns)

    sem = asyncio.Semaphore(24)

    async def per_ip(ip: str) -> tuple[str, str, str]:
        async with sem:
            rdns, nbns = await asyncio.gather(
                asyncio.to_thread(query_reverse_dns, ip),
                asyncio.to_thread(query_netbios_name, ip),
            )
            return ip, rdns, nbns

    ssdp_res, mdns_res, ip_names = await asyncio.gather(
        ssdp_task,
        mdns_task,
        asyncio.gather(*(per_ip(ip) for ip in ips)),
    )

    merged: dict[str, ProtocolMetadata] = {}
    for ip in ips:
        meta = ProtocolMetadata()
        if ip in mdns_res:
            meta.hostname = mdns_res[ip].hostname
            meta.services.extend(mdns_res[ip].services)
        if ip in ssdp_res:
            meta.ssdp_server = ssdp_res[ip].get("server", "")
            meta.ssdp_location = ssdp_res[ip].get("location", "")
            if "upnp" not in meta.services:
                meta.services.append("upnp-ssdp")
        merged[ip] = meta

    for ip, rdns, nbns in ip_names:
        meta = merged[ip]
        if not meta.hostname:
            meta.hostname = nbns or rdns
        elif nbns and nbns.lower() not in meta.hostname.lower():
            meta.services.append(f"nbns:{nbns}")

    return merged
