"""Scan control, runtime settings, and on-demand single-target Nmap probe endpoints."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..database import AsyncSessionLocal
from ..models import Device
from ..scanner.fingerprint import grab_http_title, probe_common_ports
from ..scanner.network_info import normalize_mac
from ..scanner.nmap_runner import run_nmap_probe
from ..services import radar_engine

router = APIRouter(tags=["scan"])


class SettingsUpdatePayload(BaseModel):
    demo_mode: bool | None = None
    redact_mode: bool | None = None
    radial_mode: str | None = None
    scan_interval_sec: int | None = None
    router_adapter: str | None = None
    router_host: str | None = None
    router_username: str | None = None
    router_password: str | None = None
    router_port: int | None = None
    discord_webhook_url: str | None = None
    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None


@router.get("/state")
async def get_full_state() -> dict[str, Any]:
    return await radar_engine.build_snapshot()


@router.get("/settings")
async def get_settings() -> dict[str, Any]:
    return await radar_engine.get_public_settings()


@router.put("/settings")
async def put_settings(payload: SettingsUpdatePayload) -> dict[str, Any]:
    updates = payload.model_dump(exclude_none=True)
    if "radial_mode" in updates and updates["radial_mode"] not in {"latency", "trust"}:
        raise HTTPException(status_code=400, detail="radial_mode must be 'latency' or 'trust'")
    if "scan_interval_sec" in updates:
        updates["scan_interval_sec"] = max(5, min(int(updates["scan_interval_sec"]), 300))
    updated = await radar_engine.update_settings(updates)
    await radar_engine.broadcast_snapshot()
    return updated


@router.post("/scan/trigger")
async def trigger_scan() -> dict[str, str]:
    radar_engine.trigger_scan()
    return {"status": "triggered"}


@router.post("/scan/deep/{mac}")
async def deep_probe_target(mac: str) -> dict[str, Any]:
    norm = normalize_mac(mac)
    async with AsyncSessionLocal() as session:
        dev = await session.get(Device, norm)
        if dev is None:
            raise HTTPException(status_code=404, detail="Device not found")
        target_ip = dev.ip

    if not target_ip:
        raise HTTPException(status_code=400, detail="Device has no active IPv4 address")

    runtime = await radar_engine.get_runtime_settings()
    if runtime.get("demo_mode") == "true":
        await radar_engine.log_event(
            severity="info",
            event_type="deep_probe",
            mac=norm,
            ip=target_ip,
            message=f"[DEMO] Deep Probe simulado completado en {target_ip}.",
        )
        return {
            "ip": target_ip,
            "success": True,
            "os_guess": "Simulated Target OS",
            "open_ports": [22, 80, 443],
            "port_services": [],
            "error": "",
        }

    nmap_res = await run_nmap_probe(target_ip)
    extra_ports = await probe_common_ports(target_ip)
    http_title = await grab_http_title(target_ip, 80) if (80 in extra_ports or 80 in nmap_res.open_ports) else ""

    async with AsyncSessionLocal() as session:
        dev = await session.get(Device, norm)
        if dev is not None:
            merged_ports = sorted(set(json.loads(dev.open_ports_json or "[]")) | set(extra_ports) | set(nmap_res.open_ports))
            dev.open_ports_json = json.dumps(merged_ports)
            if nmap_res.os_guess:
                dev.os_guess = nmap_res.os_guess
            svcs = set(json.loads(dev.services_json or "[]"))
            for ps in nmap_res.port_services:
                label = f"{ps['port']}/{ps['service']}" + (f" ({ps['product']})" if ps.get("product") else "")
                svcs.add(label)
            if http_title:
                svcs.add(f"http:{http_title}")
            dev.services_json = json.dumps(sorted(svcs))
            await session.commit()

    await radar_engine.log_event(
        severity="info" if nmap_res.success else "warn",
        event_type="deep_probe",
        mac=norm,
        ip=target_ip,
        message=(
            f"Deep Probe en {target_ip}: puertos={nmap_res.open_ports or extra_ports}, OS={nmap_res.os_guess or 'N/A'}"
            if nmap_res.success
            else f"Probe básico TCP en {target_ip}: puertos={extra_ports} ({nmap_res.error})"
        ),
    )
    await radar_engine.broadcast_snapshot()
    return nmap_res.to_dict()
