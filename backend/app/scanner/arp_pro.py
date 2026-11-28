"""Tier-2 Pro Layer-2 ARP Scanner & Passive Join Sniffer (Scapy + Npcap)."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable

from .arp_native import RawDiscovery, is_valid_unicast_lan_entry
from .network_info import normalize_mac


def scapy_arp_scan(cidr: str, timeout: float = 2.0) -> list[RawDiscovery]:
    """Run an active Layer-2 ARP broadcast sweep using Scapy/Npcap."""
    from scapy.all import ARP, Ether, conf, srp  # type: ignore[import-untyped]

    conf.verb = 0
    packet = Ether(dst="ff:ff:ff:ff:ff:ff") / ARP(pdst=cidr)
    start = time.perf_counter()
    answered, _ = srp(packet, timeout=timeout, retry=1, verbose=False)
    elapsed_fallback = round((time.perf_counter() - start) * 1000.0, 2)

    results: list[RawDiscovery] = []
    for sent, received in answered:
        ip = str(received.psrc)
        mac = normalize_mac(str(received.hwsrc))
        if not is_valid_unicast_lan_entry(ip, mac):
            continue
        try:
            rtt = round(max(0.2, (received.time - sent.sent_time) * 1000.0), 2)
        except Exception:
            rtt = elapsed_fallback
        results.append(
            RawDiscovery(
                ip=ip,
                mac=mac,
                latency_ms=rtt,
                source="scapy_arp_l2",
            )
        )
    return results


async def run_pro_arp_sweep(cidr: str, timeout: float = 2.0) -> list[RawDiscovery]:
    """Execute Tier-2 ARP scan in a worker thread without blocking FastAPI event loop."""
    return await asyncio.to_thread(scapy_arp_scan, cidr, timeout)


class PassiveArpSniffer:
    """Optional background ARP packet sniffer for instant device-join alerts."""

    def __init__(self, on_arp_seen: Callable[[str, str], None]) -> None:
        self._on_arp_seen = on_arp_seen
        self._sniffer = None

    def start(self) -> bool:
        """Start background Scapy AsyncSniffer if Npcap/permissions allow."""
        try:
            from scapy.all import AsyncSniffer, ARP  # type: ignore[import-untyped]

            def _handle(pkt) -> None:
                if pkt.haslayer(ARP):
                    arp_layer = pkt[ARP]
                    ip = str(arp_layer.psrc)
                    mac = normalize_mac(str(arp_layer.hwsrc))
                    if is_valid_unicast_lan_entry(ip, mac):
                        self._on_arp_seen(ip, mac)

            self._sniffer = AsyncSniffer(filter="arp", prn=_handle, store=False)
            self._sniffer.start()
            return True
        except Exception:
            self._sniffer = None
            return False

    def stop(self) -> None:
        if self._sniffer is not None:
            try:
                self._sniffer.stop()
            except Exception:
                pass
            self._sniffer = None
