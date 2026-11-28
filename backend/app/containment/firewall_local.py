"""Host-level reversible firewall quarantine for immediate isolation of unwanted LAN IPs."""

from __future__ import annotations

import asyncio
import ipaddress
import os
import re
import subprocess
from dataclasses import asdict, dataclass

from ..config import detect_capabilities
from ..scanner.network_info import normalize_mac


@dataclass(slots=True)
class FirewallResult:
    success: bool
    blocked: bool
    message: str
    requires_admin: bool = False

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def _rule_prefix(mac: str) -> str:
    clean = re.sub(r"[^0-9A-F]", "", normalize_mac(mac))
    if len(clean) != 12:
        raise ValueError("Invalid MAC for firewall rule")
    return f"RADAR93_BLOCK_{clean}"


async def _run_netsh(args: list[str]) -> tuple[int, str, str]:
    proc = await asyncio.create_subprocess_exec(
        "netsh",
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=6.0)
    return (
        proc.returncode or 0,
        stdout.decode("utf-8", errors="replace").strip(),
        stderr.decode("utf-8", errors="replace").strip(),
    )


async def block_ip_local_firewall(mac: str, ip: str) -> FirewallResult:
    """Create inbound & outbound Windows Defender Firewall block rules for a specific LAN IP."""
    try:
        addr = ipaddress.IPv4Address(ip)
        if not (addr.is_private or addr.is_link_local):
            return FirewallResult(False, False, "Solo se permite aislar IPs privadas de LAN.")
        prefix = _rule_prefix(mac)
    except ValueError as exc:
        return FirewallResult(False, False, str(exc))

    if os.name != "nt":
        return FirewallResult(False, False, "Cuarentena local automatizada soportada en Windows Firewall.")

    caps = detect_capabilities()
    if not caps.is_admin:
        return FirewallResult(
            success=False,
            blocked=False,
            requires_admin=True,
            message="Se requieren privilegios de Administrador para modificar Windows Firewall (ejecuta start.ps1 -Admin).",
        )

    # Remove stale rules with same prefix first so IP changes update cleanly
    await unblock_ip_local_firewall(mac)

    for direction in ("in", "out"):
        code, out, err = await _run_netsh(
            [
                "advfirewall",
                "firewall",
                "add",
                "rule",
                f"name={prefix}_{direction.upper()}",
                f"dir={direction}",
                "action=block",
                f"remoteip={addr}",
                "enable=yes",
            ]
        )
        if code != 0:
            return FirewallResult(False, False, err or out or f"Error netsh dir={direction}")

    return FirewallResult(
        success=True,
        blocked=True,
        message=f"Tráfico entrante y saliente con {addr} bloqueado en Windows Firewall.",
    )


async def unblock_ip_local_firewall(mac: str) -> FirewallResult:
    """Remove RADAR-93 Windows Firewall isolation rules for a MAC."""
    try:
        prefix = _rule_prefix(mac)
    except ValueError as exc:
        return FirewallResult(False, False, str(exc))

    if os.name != "nt":
        return FirewallResult(False, False, "Cuarentena local automatizada soportada en Windows Firewall.")

    caps = detect_capabilities()
    if not caps.is_admin:
        return FirewallResult(
            success=False,
            blocked=False,
            requires_admin=True,
            message="Se requieren privilegios de Administrador para retirar reglas de Windows Firewall.",
        )

    for direction in ("IN", "OUT"):
        await _run_netsh(["advfirewall", "firewall", "delete", "rule", f"name={prefix}_{direction}"])

    return FirewallResult(
        success=True,
        blocked=False,
        message=f"Reglas de aislamiento local removidas para {normalize_mac(mac)}.",
    )
