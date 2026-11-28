"""Safe on-demand single-target Nmap deep probe runner."""

from __future__ import annotations

import asyncio
import ipaddress
import subprocess
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field

from ..config import detect_capabilities


@dataclass(slots=True)
class NmapProbeResult:
    """Structured result of an on-demand Nmap target probe."""

    ip: str
    success: bool
    os_guess: str = ""
    open_ports: list[int] = field(default_factory=list)
    port_services: list[dict[str, object]] = field(default_factory=list)
    error: str = ""

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def parse_nmap_xml(xml_text: str, ip: str) -> NmapProbeResult:
    """Parse `nmap -oX -` XML output safely without external XML vulnerabilities."""
    result = NmapProbeResult(ip=ip, success=False)
    if not xml_text.strip():
        result.error = "Empty Nmap XML output"
        return result
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        result.error = f"Invalid XML from Nmap: {exc}"
        return result

    host_el = root.find("host")
    if host_el is None:
        result.success = True
        return result

    os_match = host_el.find("os/osmatch")
    if os_match is not None:
        name = os_match.attrib.get("name", "")
        acc = os_match.attrib.get("accuracy", "")
        result.os_guess = f"{name} ({acc}%)" if acc else name

    ports_el = host_el.find("ports")
    if ports_el is not None:
        for port_el in ports_el.findall("port"):
            state_el = port_el.find("state")
            if state_el is None or state_el.attrib.get("state") != "open":
                continue
            port_id = int(port_el.attrib.get("portid", "0"))
            proto = port_el.attrib.get("protocol", "tcp")
            svc_el = port_el.find("service")
            svc_name = svc_el.attrib.get("name", "") if svc_el is not None else ""
            product = svc_el.attrib.get("product", "") if svc_el is not None else ""
            version = svc_el.attrib.get("version", "") if svc_el is not None else ""
            result.open_ports.append(port_id)
            result.port_services.append(
                {
                    "port": port_id,
                    "protocol": proto,
                    "service": svc_name,
                    "product": product,
                    "version": version,
                }
            )

    result.open_ports.sort()
    result.success = True
    return result


async def run_nmap_probe(ip: str, timeout: float = 45.0) -> NmapProbeResult:
    """Run an on-demand Nmap service & OS probe against a single validated LAN IP."""
    try:
        addr = ipaddress.IPv4Address(ip)
        if not (addr.is_private or addr.is_link_local):
            return NmapProbeResult(
                ip=ip,
                success=False,
                error="Deep probe restricted to private LAN IPv4 addresses.",
            )
    except ValueError:
        return NmapProbeResult(ip=ip, success=False, error="Invalid IPv4 address.")

    caps = detect_capabilities()
    if not caps.has_nmap or not caps.nmap_path:
        return NmapProbeResult(
            ip=ip,
            success=False,
            error="Nmap binary not detected on host. Install Nmap for deep OS/service probes.",
        )

    args = [caps.nmap_path, "-sV", "-Pn", "--top-ports", "100", "-T4", "-oX", "-"]
    if caps.is_admin and caps.has_npcap:
        args.insert(2, "-O")
    args.append(str(addr))

    try:
        proc = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        xml_out = stdout.decode("utf-8", errors="replace")
        if proc.returncode != 0 and not xml_out.strip():
            err_text = stderr.decode("utf-8", errors="replace").strip()
            return NmapProbeResult(ip=ip, success=False, error=err_text or "Nmap exited with error.")
        return parse_nmap_xml(xml_out, ip)
    except TimeoutError:
        return NmapProbeResult(ip=ip, success=False, error="Nmap probe timed out.")
    except Exception as exc:
        return NmapProbeResult(ip=ip, success=False, error=str(exc))
