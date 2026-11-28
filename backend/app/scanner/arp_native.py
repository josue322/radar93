"""Tier-1 Zero-Driver Native LAN Scanner (TCP/ICMP wake sweep + OS ARP table)."""

from __future__ import annotations

import asyncio
import ipaddress
import os
import re
import subprocess
import time
from dataclasses import dataclass

from .network_info import normalize_mac


@dataclass(slots=True)
class RawDiscovery:
    """Raw host observation from Layer-2/Layer-3 sweep."""

    ip: str
    mac: str
    latency_ms: float | None
    source: str


_MAC_RE = re.compile(r"([0-9a-fA-F]{2}(?:[:-][0-9a-fA-F]{2}){5})")
_IP_RE = re.compile(r"(\d{1,3}(?:\.\d{1,3}){3})")


def is_valid_unicast_lan_entry(ip: str, mac: str) -> bool:
    """Filter out broadcast, multicast, incomplete, and invalid MAC/IP pairs."""
    if not ip or not mac:
        return False
    norm_mac = normalize_mac(mac)
    if norm_mac in {"FF:FF:FF:FF:FF:FF", "00:00:00:00:00:00"}:
        return False
    first_octet = int(norm_mac.split(":")[0], 16)
    # Ignore IPv4/IPv6 multicast MACs (01:00:5e:xx, 33:33:xx, or I/G bit set)
    if first_octet & 0x01:
        return False
    try:
        ip_obj = ipaddress.IPv4Address(ip)
    except ValueError:
        return False
    if ip_obj.is_multicast or ip_obj.is_unspecified or ip_obj.is_loopback:
        return False
    if ip.endswith(".255"):
        return False
    return True


def parse_arp_table(output: str) -> dict[str, str]:
    """Parse localized Windows `arp -a` or Linux `arp -an` output into {ip: MAC}."""
    results: dict[str, str] = {}
    for line in output.splitlines():
        ip_match = _IP_RE.search(line)
        mac_match = _MAC_RE.search(line)
        if not ip_match or not mac_match:
            continue
        ip = ip_match.group(1)
        mac = normalize_mac(mac_match.group(1))
        if is_valid_unicast_lan_entry(ip, mac):
            results[ip] = mac
    return results


async def _tcp_wake_probe(ip: str, timeout: float = 0.45) -> float | None:
    """Attempt quick TCP handshakes on common LAN ports to measure RTT & populate ARP cache.

    Even a TCP RST (ConnectionRefusedError) proves host liveness and populates the OS ARP cache!
    """
    ports = (80, 443, 445, 22, 62078)
    start = time.perf_counter()
    for port in ports[:3]:
        try:
            conn = asyncio.open_connection(ip, port)
            _, writer = await asyncio.wait_for(conn, timeout=timeout)
            elapsed = (time.perf_counter() - start) * 1000.0
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass
            return round(elapsed, 2)
        except ConnectionRefusedError:
            # Host actively responded with RST — live and ARP-cached!
            return round((time.perf_counter() - start) * 1000.0, 2)
        except (TimeoutError, OSError):
            continue
    return None


async def measure_host_rtt(ip: str, timeout: float = 0.7) -> float | None:
    """Measure RTT to a known host via TCP probe with ICMP ping fallback."""
    rtt = await _tcp_wake_probe(ip, timeout=timeout * 0.65)
    if rtt is not None:
        return rtt
    cmd = (
        ["ping", "-n", "1", "-w", str(int(timeout * 1000)), ip]
        if os.name == "nt"
        else ["ping", "-c", "1", "-W", "1", ip]
    )
    start = time.perf_counter()
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout + 0.5)
        if proc.returncode == 0:
            text = stdout.decode("utf-8", errors="replace")
            m = re.search(r"(?:time|tiempo)[=<]\s*(\d+(?:\.\d+)?)\s*ms", text, re.IGNORECASE)
            if m:
                return round(float(m.group(1)), 2)
            return round((time.perf_counter() - start) * 1000.0, 2)
    except Exception:
        pass
    return None


def read_os_arp_table() -> dict[str, str]:
    """Read current OS ARP neighbor table."""
    cmd = ["arp", "-a"] if os.name == "nt" else ["arp", "-an"]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=4.0,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return parse_arp_table(proc.stdout or "")
    except Exception:
        return {}


async def run_native_sweep(
    cidr: str,
    local_ip: str,
    local_mac: str,
    concurrency: int = 64,
) -> list[RawDiscovery]:
    """Perform a fast concurrent Tier-1 LAN sweep and harvest OS ARP mappings."""
    net = ipaddress.IPv4Network(cidr, strict=False)
    hosts = [str(ip) for ip in net.hosts()]
    sem = asyncio.Semaphore(concurrency)
    rtts: dict[str, float] = {}

    async def probe(ip: str) -> None:
        if ip == local_ip:
            rtts[ip] = 0.1
            return
        async with sem:
            rtt = await _tcp_wake_probe(ip, timeout=0.45)
            if rtt is not None:
                rtts[ip] = rtt

    await asyncio.gather(*(probe(ip) for ip in hosts))
    arp_map = await asyncio.to_thread(read_os_arp_table)

    # Also measure ping RTT for hosts visible in ARP that blocked TCP ports
    async def fill_missing_rtt(ip: str) -> None:
        if ip not in rtts:
            async with sem:
                rtt = await measure_host_rtt(ip, timeout=0.6)
                if rtt is not None:
                    rtts[ip] = rtt

    await asyncio.gather(*(fill_missing_rtt(ip) for ip in arp_map if ip in hosts))

    discoveries: list[RawDiscovery] = []
    seen_ips: set[str] = set()

    if local_ip and local_mac:
        seen_ips.add(local_ip)
        discoveries.append(
            RawDiscovery(
                ip=local_ip,
                mac=normalize_mac(local_mac),
                latency_ms=0.1,
                source="local_host",
            )
        )

    for ip, mac in arp_map.items():
        if ip in seen_ips:
            continue
        # Only keep entries inside our active subnet
        try:
            if ipaddress.IPv4Address(ip) not in net:
                continue
        except ValueError:
            continue
        seen_ips.add(ip)
        discoveries.append(
            RawDiscovery(
                ip=ip,
                mac=mac,
                latency_ms=rtts.get(ip),
                source="arp_native",
            )
        )

    return discoveries
