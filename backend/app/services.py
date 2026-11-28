"""Core RADAR-93 scan orchestrator, SQLite state sync, redaction, and WebSocket hub."""

from __future__ import annotations

import asyncio
import json
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any

from fastapi import WebSocket
from sqlalchemy import desc, select

from .config import detect_capabilities, settings
from .containment.router_adapters import detect_router_brand
from .containment.webhooks import send_discord_alert, send_telegram_alert
from .database import AsyncSessionLocal
from .models import AppSetting, Device, LatencySample, RadarEvent, utcnow
from .scanner.arp_native import RawDiscovery, read_os_arp_table, run_native_sweep
from .scanner.arp_pro import PassiveArpSniffer, run_pro_arp_sweep
from .scanner.fingerprint import (
    classify_device,
    compute_radar_position,
    grab_http_title,
    lookup_mac_vendor,
    probe_common_ports,
)
from .scanner.network_info import NetworkContext, get_network_context, normalize_mac
from .scanner.protocols import enrich_protocol_metadata
from .scanner.simulator import DEMO_CONTEXT, generate_demo_snapshot
from .security_vault import decrypt_secret, encrypt_secret

SECRET_KEYS = {"router_password", "discord_webhook_url", "telegram_bot_token"}

DEFAULT_RUNTIME_SETTINGS: dict[str, str] = {
    "demo_mode": "false",
    "redact_mode": "false",
    "radial_mode": "latency",
    "scan_interval_sec": str(settings.default_scan_interval_sec),
    "router_adapter": "huawei_echolife",
    "router_host": "",
    "router_username": "Epuser",
    "router_password": "",
    "router_port": "",
    "discord_webhook_url": "",
    "telegram_bot_token": "",
    "telegram_chat_id": "",
}


def redact_mac(mac: str) -> str:
    """Mask last 3 octets of a MAC address for safe forum screenshots."""
    norm = normalize_mac(mac)
    parts = norm.split(":")
    if len(parts) == 6:
        return f"{parts[0]}:{parts[1]}:{parts[2]}:**:**:{parts[5]}"
    return "**:**:**:**:**:**"


def redact_ip(ip: str) -> str:
    """Keep host octet recognizable while obscuring internal subnet prefix if desired."""
    parts = ip.split(".")
    if len(parts) == 4:
        return f"10.93.x.{parts[3]}"
    return "10.93.x.x"


def redact_text_secrets(text: str) -> str:
    """Mask any literal IPv4 or MAC addresses embedded in event log messages."""
    import re

    masked = re.sub(
        r"\b([0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5})\b",
        lambda m: redact_mac(m.group(1)),
        text,
    )
    masked = re.sub(
        r"\b(?:\d{1,3}\.){3}(\d{1,3})\b",
        lambda m: f"10.93.x.{m.group(1)}",
        masked,
    )
    return masked


class RadarEngine:
    """Singleton orchestrator managing scans, passive ARP sniffing, DB persistence, and WS clients."""

    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()
        self._scan_task: asyncio.Task[None] | None = None
        self._sniffer: PassiveArpSniffer | None = None
        self._scan_lock = asyncio.Lock()
        self._trigger_event = asyncio.Event()
        self._stop_event = asyncio.Event()
        self._demo_tick = 0
        self._missed_sweeps: dict[str, int] = {}
        self._last_scan_at: str | None = None
        self._is_scanning = False
        self._network_context: NetworkContext | None = None
        self._router_hint: dict[str, str] = {}
        self._loop: asyncio.AbstractEventLoop | None = None

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        await self._ensure_default_settings()
        asyncio.create_task(self._bootstrap_context_and_router())

        caps = detect_capabilities()
        if caps.has_npcap and caps.has_scapy:
            self._sniffer = PassiveArpSniffer(self._handle_passive_arp)
            started = self._sniffer.start()
            if started:
                await self.log_event(
                    severity="info",
                    event_type="engine",
                    message="Tier-2 Pro Passive ARP Sniffer activo (Npcap + Scapy).",
                )

        # Warm OUI cache in background without delaying startup
        asyncio.create_task(self._warm_oui_db())
        self._scan_task = asyncio.create_task(self._scan_loop())

    async def _bootstrap_context_and_router(self) -> None:
        try:
            ctx = await asyncio.to_thread(get_network_context)
            self._network_context = ctx
            if ctx.gateway_ip:
                self._router_hint = await detect_router_brand(ctx.gateway_ip)
                await self._seed_router_host_if_empty(
                    ctx.gateway_ip,
                    self._router_hint.get("suggested_adapter", "huawei_echolife"),
                )
        except Exception:
            pass

    async def stop(self) -> None:
        self._stop_event.set()
        self._trigger_event.set()
        if self._sniffer is not None:
            self._sniffer.stop()
        if self._scan_task is not None:
            self._scan_task.cancel()
            try:
                await self._scan_task
            except asyncio.CancelledError:
                pass

    async def _warm_oui_db(self) -> None:
        try:
            from pathlib import Path
            from mac_vendor_lookup import AsyncMacLookup, BaseMacLookup  # type: ignore[import-untyped]
            from .scanner.fingerprint import reset_oui_cache

            Path(BaseMacLookup.cache_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
            ml = AsyncMacLookup()
            await ml.load_vendors()
            reset_oui_cache()
        except Exception:
            pass

    def _handle_passive_arp(self, ip: str, mac: str) -> None:
        """Schedule an async check when PassiveArpSniffer sees an ARP frame."""
        if self._loop and not self._stop_event.is_set():
            asyncio.run_coroutine_threadsafe(self._process_passive_arp(ip, mac), self._loop)

    async def _process_passive_arp(self, ip: str, mac: str) -> None:
        runtime = await self.get_runtime_settings()
        if runtime.get("demo_mode") == "true":
            return
        async with AsyncSessionLocal() as session:
            existing = await session.get(Device, mac)
            if existing is None:
                # Unknown MAC appeared on the wire — trigger immediate full sweep!
                self._trigger_event.set()
            elif existing.trust_status == "blocked" and not existing.is_online:
                existing.is_online = True
                existing.ip = ip
                existing.last_seen = utcnow()
                await session.commit()
                await self.log_event(
                    severity="alert",
                    event_type="blocked_reappeared",
                    mac=mac,
                    ip=ip,
                    message=f"ALERTA: Dispositivo bloqueado {mac} reapareció vía ARP en {ip}.",
                )
                await self._dispatch_webhooks(
                    runtime,
                    title="RADAR-93 // Dispositivo Bloqueado Reapareció",
                    description=f"MAC `{mac}` detectada nuevamente en `{ip}`.",
                    color=0xFF3B3B,
                )
                await self.broadcast_snapshot()

    async def _ensure_default_settings(self) -> None:
        async with AsyncSessionLocal() as session:
            for key, default_val in DEFAULT_RUNTIME_SETTINGS.items():
                row = await session.get(AppSetting, key)
                if row is None:
                    session.add(AppSetting(key=key, value=default_val))
            await session.commit()

    async def _seed_router_host_if_empty(self, gateway_ip: str, suggested_adapter: str) -> None:
        async with AsyncSessionLocal() as session:
            host_row = await session.get(AppSetting, "router_host")
            adapter_row = await session.get(AppSetting, "router_adapter")
            if host_row and not host_row.value:
                host_row.value = gateway_ip
            if adapter_row and not adapter_row.value:
                adapter_row.value = suggested_adapter
            await session.commit()

    async def get_runtime_settings(self) -> dict[str, str]:
        async with AsyncSessionLocal() as session:
            rows = (await session.execute(select(AppSetting))).scalars().all()
            out = dict(DEFAULT_RUNTIME_SETTINGS)
            for row in rows:
                if row.key in SECRET_KEYS:
                    out[row.key] = decrypt_secret(row.value)
                else:
                    out[row.key] = row.value
            return out

    async def get_public_settings(self) -> dict[str, Any]:
        raw = await self.get_runtime_settings()
        return {
            "demo_mode": raw.get("demo_mode") == "true",
            "redact_mode": raw.get("redact_mode") == "true",
            "radial_mode": raw.get("radial_mode", "latency"),
            "scan_interval_sec": int(raw.get("scan_interval_sec") or settings.default_scan_interval_sec),
            "router_adapter": raw.get("router_adapter", "huawei_echolife"),
            "router_host": raw.get("router_host", ""),
            "router_username": raw.get("router_username", ""),
            "router_port": int(raw["router_port"]) if raw.get("router_port", "").isdigit() else None,
            "has_router_password": bool(raw.get("router_password")),
            "has_discord_webhook": bool(raw.get("discord_webhook_url")),
            "has_telegram_webhook": bool(raw.get("telegram_bot_token") and raw.get("telegram_chat_id")),
            "telegram_chat_id": raw.get("telegram_chat_id", ""),
        }

    async def update_settings(self, updates: dict[str, Any]) -> dict[str, Any]:
        async with AsyncSessionLocal() as session:
            for key, val in updates.items():
                if val is None:
                    continue
                if key not in DEFAULT_RUNTIME_SETTINGS:
                    continue
                if key in SECRET_KEYS:
                    str_val = str(val).strip()
                    if not str_val:
                        continue
                    stored_val = encrypt_secret(str_val)
                elif isinstance(val, bool):
                    stored_val = "true" if val else "false"
                else:
                    stored_val = str(val)
                row = await session.get(AppSetting, key)
                if row is None:
                    session.add(AppSetting(key=key, value=stored_val))
                else:
                    row.value = stored_val
            await session.commit()

        if "demo_mode" in updates or "radial_mode" in updates or "redact_mode" in updates:
            self._trigger_event.set()
        return await self.get_public_settings()

    async def log_event(
        self,
        *,
        severity: str,
        event_type: str,
        message: str,
        mac: str = "",
        ip: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        async with AsyncSessionLocal() as session:
            ev = RadarEvent(
                severity=severity,
                event_type=event_type,
                mac=mac,
                ip=ip,
                message=message,
                metadata_json=json.dumps(metadata or {}),
            )
            session.add(ev)
            await session.commit()
            await session.refresh(ev)
            payload = {
                "id": ev.id,
                "timestamp": ev.timestamp.isoformat(),
                "severity": ev.severity,
                "event_type": ev.event_type,
                "mac": ev.mac,
                "ip": ev.ip,
                "message": ev.message,
            }
        await self._broadcast({"type": "event", "event": payload})
        return payload

    async def _dispatch_webhooks(
        self,
        runtime: dict[str, str],
        *,
        title: str,
        description: str,
        color: int,
    ) -> None:
        discord_url = runtime.get("discord_webhook_url", "")
        tg_token = runtime.get("telegram_bot_token", "")
        tg_chat = runtime.get("telegram_chat_id", "")
        tasks = []
        if discord_url:
            tasks.append(send_discord_alert(discord_url, title=title, description=description, color=color))
        if tg_token and tg_chat:
            tasks.append(send_telegram_alert(tg_token, tg_chat, text=f"{title}\n{description}"))
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def register_ws(self, ws: WebSocket) -> None:
        await ws.accept()
        self._clients.add(ws)
        snapshot = await self.build_snapshot()
        await ws.send_json(snapshot)

    def unregister_ws(self, ws: WebSocket) -> None:
        self._clients.discard(ws)

    async def _broadcast(self, message: dict[str, Any]) -> None:
        dead: list[WebSocket] = []
        for ws in list(self._clients):
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._clients.discard(ws)

    def trigger_scan(self) -> None:
        self._trigger_event.set()

    async def _scan_loop(self) -> None:
        # Run an initial sweep immediately on boot
        await self.run_sweep()
        while not self._stop_event.is_set():
            runtime = await self.get_runtime_settings()
            interval = max(5, min(int(runtime.get("scan_interval_sec") or 15), 300))
            self._trigger_event.clear()
            try:
                await asyncio.wait_for(self._trigger_event.wait(), timeout=interval)
            except TimeoutError:
                pass
            if self._stop_event.is_set():
                break
            await self.run_sweep()

    async def run_sweep(self) -> dict[str, Any]:
        """Execute one full network discovery cycle (Demo or Live Tier1/Tier2)."""
        async with self._scan_lock:
            self._is_scanning = True
            await self._broadcast({"type": "scan_status", "is_scanning": True})
            try:
                runtime = await self.get_runtime_settings()
                demo_mode = runtime.get("demo_mode") == "true"
                if demo_mode:
                    await self._run_demo_sweep()
                else:
                    await self._run_live_sweep(runtime)
                self._last_scan_at = datetime.now(timezone.utc).isoformat()
            finally:
                self._is_scanning = False
                await self._broadcast({"type": "scan_status", "is_scanning": False})

            snapshot = await self.build_snapshot()
            await self._broadcast(snapshot)
            return snapshot

    async def _run_demo_sweep(self) -> None:
        self._demo_tick += 1
        self._network_context = DEMO_CONTEXT
        entries = generate_demo_snapshot(self._demo_tick)
        seen_macs: set[str] = set()

        async with AsyncSessionLocal() as session:
            for item in entries:
                mac = normalize_mac(str(item["mac"]))
                seen_macs.add(mac)
                dev = await session.get(Device, mac)
                is_new = dev is None
                if dev is None:
                    dev = Device(
                        mac=mac,
                        trust_status=str(item["default_trust"]),
                    )
                    session.add(dev)
                dev.ip = str(item["ip"])
                dev.hostname = str(item["hostname"])
                dev.vendor = str(item["vendor"])
                dev.device_type = str(item["device_type"])
                dev.is_gateway = bool(item["is_gateway"])
                dev.is_local_host = bool(item["is_local_host"])
                dev.is_online = True
                lat = float(item["latency_ms"])  # type: ignore[arg-type]
                dev.latency_ms = lat
                dev.min_latency_ms = lat if dev.min_latency_ms is None else min(dev.min_latency_ms, lat)
                dev.max_latency_ms = lat if dev.max_latency_ms is None else max(dev.max_latency_ms, lat)
                dev.open_ports_json = json.dumps(item["open_ports"])
                dev.services_json = json.dumps(item["services"])
                dev.os_guess = str(item["os_guess"])
                dev.discovery_sources_json = json.dumps(item["sources"])
                dev.last_seen = utcnow()
                session.add(LatencySample(mac=mac, latency_ms=lat, online=True))

                if is_new and dev.trust_status == "unknown":
                    session.add(
                        RadarEvent(
                            severity="warn",
                            event_type="new_device",
                            mac=mac,
                            ip=dev.ip,
                            message=f"[DEMO] Nuevo objetivo detectado: {dev.ip} ({dev.hostname or dev.vendor})",
                        )
                    )

            all_devs = (await session.execute(select(Device))).scalars().all()
            for dev in all_devs:
                if dev.mac not in seen_macs and dev.mac.startswith("6C:2B:59") and dev.is_online:
                    dev.is_online = False
                    session.add(
                        RadarEvent(
                            severity="info",
                            event_type="device_offline",
                            mac=dev.mac,
                            ip=dev.ip,
                            message=f"[DEMO] Objetivo salió de alcance: {dev.ip}",
                        )
                    )
            await session.commit()

    async def _run_live_sweep(self, runtime: dict[str, str]) -> None:
        ctx = await asyncio.to_thread(get_network_context)
        self._network_context = ctx
        if ctx.gateway_ip and not self._router_hint:
            self._router_hint = await detect_router_brand(ctx.gateway_ip)

        caps = detect_capabilities()
        discovered_map: dict[str, RawDiscovery] = {}

        # Always run Tier-1 native sweep & OS ARP read; layer Tier-2 Scapy ARP if available
        native_task = run_native_sweep(
            ctx.cidr,
            ctx.local_ip,
            ctx.local_mac,
            concurrency=settings.ping_concurrency,
        )
        if caps.has_npcap and caps.has_scapy:
            try:
                pro_hits, native_hits = await asyncio.gather(
                    run_pro_arp_sweep(ctx.cidr, timeout=2.0),
                    native_task,
                )
            except Exception:
                pro_hits = []
                native_hits = await native_task
        else:
            pro_hits = []
            native_hits = await native_task

        for hit in [*native_hits, *pro_hits]:
            existing_hit = discovered_map.get(hit.mac)
            if existing_hit is None:
                discovered_map[hit.mac] = hit
            else:
                if existing_hit.latency_ms is None and hit.latency_ms is not None:
                    existing_hit.latency_ms = hit.latency_ms
                if hit.source not in existing_hit.source:
                    existing_hit.source = f"{existing_hit.source},{hit.source}"

        ips = [h.ip for h in discovered_map.values()]
        proto_meta = await enrich_protocol_metadata(ips) if ips else {}

        # Port & HTTP title probe concurrently (capped)
        port_sem = asyncio.Semaphore(16)

        async def enrich_ports_and_http(ip: str) -> tuple[str, list[int], str]:
            async with port_sem:
                ports = await probe_common_ports(ip)
                title = ""
                if 80 in ports or ip == ctx.gateway_ip:
                    title = await grab_http_title(ip, 80)
                elif 8080 in ports:
                    title = await grab_http_title(ip, 8080)
                return ip, ports, title

        port_results = await asyncio.gather(*(enrich_ports_and_http(ip) for ip in ips))
        port_by_ip = {ip: (ports, title) for ip, ports, title in port_results}

        new_alerts: list[tuple[str, str, str]] = []
        blocked_alerts: list[tuple[str, str]] = []

        async with AsyncSessionLocal() as session:
            seen_macs = set(discovered_map.keys())
            for mac, hit in discovered_map.items():
                self._missed_sweeps[mac] = 0
                dev = await session.get(Device, mac)
                is_new = dev is None
                was_offline = dev is not None and not dev.is_online

                meta = proto_meta.get(hit.ip)
                ports, http_title = port_by_ip.get(hit.ip, ([], ""))
                vendor = lookup_mac_vendor(mac)
                if http_title and ("huawei" in http_title.lower() or "eg8145" in http_title.lower()):
                    vendor = "Huawei Technologies"
                is_gw = bool(ctx.gateway_ip and hit.ip == ctx.gateway_ip)
                is_local = bool(ctx.local_ip and hit.ip == ctx.local_ip)

                hostname = (meta.hostname if meta else "") or ""
                if not hostname and is_gw and http_title:
                    hostname = http_title
                elif not hostname and is_local:
                    import socket

                    hostname = socket.gethostname()

                services = list(meta.services) if meta else []
                if http_title and f"http:{http_title}" not in services:
                    services.append(f"http:{http_title}")

                dev_type = classify_device(
                    is_gateway=is_gw,
                    is_local_host=is_local,
                    vendor=vendor,
                    hostname=hostname,
                    open_ports=ports,
                    services=services,
                    ssdp_server=meta.ssdp_server if meta else "",
                )

                if dev is None:
                    initial_trust = "trusted" if (is_gw or is_local) else "unknown"
                    dev = Device(mac=mac, trust_status=initial_trust)
                    session.add(dev)
                    if initial_trust == "unknown":
                        new_alerts.append((mac, hit.ip, hostname or vendor))

                if dev.trust_status == "blocked" and was_offline:
                    blocked_alerts.append((mac, hit.ip))

                dev.ip = hit.ip
                if hostname:
                    dev.hostname = hostname
                if vendor != "Unknown" or not dev.vendor:
                    dev.vendor = vendor
                if dev.device_type == "unknown" or dev_type != "unknown":
                    dev.device_type = dev_type
                dev.is_gateway = is_gw
                dev.is_local_host = is_local
                dev.is_online = True
                if hit.latency_ms is not None:
                    dev.latency_ms = hit.latency_ms
                    dev.min_latency_ms = (
                        hit.latency_ms if dev.min_latency_ms is None else min(dev.min_latency_ms, hit.latency_ms)
                    )
                    dev.max_latency_ms = (
                        hit.latency_ms if dev.max_latency_ms is None else max(dev.max_latency_ms, hit.latency_ms)
                    )
                if ports:
                    existing_ports = set(json.loads(dev.open_ports_json or "[]"))
                    dev.open_ports_json = json.dumps(sorted(existing_ports | set(ports)))
                if services:
                    existing_svcs = set(json.loads(dev.services_json or "[]"))
                    dev.services_json = json.dumps(sorted(existing_svcs | set(services)))
                dev.discovery_sources_json = json.dumps(hit.source.split(","))
                dev.last_seen = utcnow()

                session.add(LatencySample(mac=mac, latency_ms=hit.latency_ms, online=True))

            # Mark devices offline only after 2 consecutive missed sweeps (avoids Wi-Fi sleep flicker)
            all_devs = (await session.execute(select(Device))).scalars().all()
            for dev in all_devs:
                if dev.mac not in seen_macs and dev.is_online:
                    misses = self._missed_sweeps.get(dev.mac, 0) + 1
                    self._missed_sweeps[dev.mac] = misses
                    if misses >= 2:
                        dev.is_online = False
                        session.add(
                            RadarEvent(
                                severity="info",
                                event_type="device_offline",
                                mac=dev.mac,
                                ip=dev.ip,
                                message=f"Dispositivo desconectado / inactivo: {dev.custom_alias or dev.hostname or dev.ip}",
                            )
                        )
            await session.commit()

        for mac, ip, label in new_alerts:
            await self.log_event(
                severity="warn",
                event_type="new_device",
                mac=mac,
                ip=ip,
                message=f"Nuevo dispositivo detectado en Wi-Fi: {ip} [{mac}] ({label})",
            )
            await self._dispatch_webhooks(
                runtime,
                title="RADAR-93 // Nuevo Dispositivo Detectado",
                description=f"IP: `{ip}`\nMAC: `{mac}`\nInfo: `{label}`",
                color=0xFFB020,
            )

        for mac, ip in blocked_alerts:
            await self.log_event(
                severity="alert",
                event_type="blocked_reappeared",
                mac=mac,
                ip=ip,
                message=f"ALERTA CRÍTICA: Equipo bloqueado {mac} reconectado en {ip}",
            )
            await self._dispatch_webhooks(
                runtime,
                title="RADAR-93 // ALERTA Dispositivo Bloqueado",
                description=f"El dispositivo marcado como bloqueado `{mac}` volvió a conectarse en `{ip}`.",
                color=0xFF3B3B,
            )

    def _serialize_device(
        self,
        dev: Device,
        *,
        radial_mode: str,
        redact_mode: bool,
    ) -> dict[str, Any]:
        angle_deg, radius = compute_radar_position(
            mac=dev.mac,
            device_type=dev.device_type,
            latency_ms=dev.latency_ms,
            trust_status=dev.trust_status,
            is_gateway=dev.is_gateway,
            is_local_host=dev.is_local_host,
            is_online=dev.is_online,
            radial_mode=radial_mode,
        )
        return {
            "mac": redact_mac(dev.mac) if redact_mode else dev.mac,
            "raw_mac_id": dev.mac,  # Stable internal primary key for selection
            "ip": redact_ip(dev.ip) if redact_mode else dev.ip,
            "hostname": ("HOST-REDACTED" if redact_mode and not dev.is_gateway else dev.hostname),
            "custom_alias": dev.custom_alias,
            "display_name": (
                dev.custom_alias
                or (
                    "ROUTER-GATEWAY"
                    if redact_mode and dev.is_gateway
                    else ("HOST-LOCAL" if redact_mode and dev.is_local_host else dev.hostname)
                )
                or (redact_ip(dev.ip) if redact_mode else dev.ip)
                or (redact_mac(dev.mac) if redact_mode else dev.mac)
            ),
            "vendor": dev.vendor,
            "device_type": dev.device_type,
            "trust_status": dev.trust_status,
            "is_online": dev.is_online,
            "is_gateway": dev.is_gateway,
            "is_local_host": dev.is_local_host,
            "latency_ms": dev.latency_ms,
            "min_latency_ms": dev.min_latency_ms,
            "max_latency_ms": dev.max_latency_ms,
            "open_ports": json.loads(dev.open_ports_json or "[]"),
            "services": json.loads(dev.services_json or "[]"),
            "os_guess": dev.os_guess,
            "discovery_sources": json.loads(dev.discovery_sources_json or "[]"),
            "local_fw_blocked": dev.local_fw_blocked,
            "router_blocked": dev.router_blocked,
            "notes": "[REDACTED]" if redact_mode and dev.notes else dev.notes,
            "first_seen": dev.first_seen.isoformat() if dev.first_seen else None,
            "last_seen": dev.last_seen.isoformat() if dev.last_seen else None,
            "angle_deg": angle_deg,
            "radius": radius,
        }

    async def build_snapshot(self) -> dict[str, Any]:
        """Build complete UI state payload for REST & WebSocket clients."""
        runtime = await self.get_runtime_settings()
        public_settings = await self.get_public_settings()
        radial_mode = runtime.get("radial_mode", "latency")
        redact_mode = runtime.get("redact_mode") == "true"
        demo_mode = runtime.get("demo_mode") == "true"

        ctx = DEMO_CONTEXT if demo_mode else (self._network_context or await asyncio.to_thread(get_network_context))
        ctx_dict = ctx.to_dict()
        if redact_mode:
            ctx_dict["ssid"] = "RADAR93_WIFI_REDACTED"
            ctx_dict["bssid"] = redact_mac(str(ctx_dict.get("bssid", "")))
            ctx_dict["local_mac"] = redact_mac(str(ctx_dict.get("local_mac", "")))
            ctx_dict["local_ip"] = redact_ip(str(ctx_dict.get("local_ip", "")))
            ctx_dict["gateway_ip"] = redact_ip(str(ctx_dict.get("gateway_ip", "")))
            ctx_dict["cidr"] = "10.93.0.0/24"

        async with AsyncSessionLocal() as session:
            devices = (await session.execute(select(Device))).scalars().all()
            events = (
                await session.execute(select(RadarEvent).order_by(desc(RadarEvent.id)).limit(40))
            ).scalars().all()

        # Filter demo vs real devices cleanly so demo mode doesn't pollute real inventory when toggled off
        filtered_devices = [
            d
            for d in devices
            if (demo_mode and "demo_simulator" in (d.discovery_sources_json or ""))
            or (not demo_mode and "demo_simulator" not in (d.discovery_sources_json or ""))
        ]

        serialized_devices = [
            self._serialize_device(d, radial_mode=radial_mode, redact_mode=redact_mode)
            for d in filtered_devices
        ]
        serialized_devices.sort(key=lambda d: (not d["is_online"], not d["is_gateway"], d["ip"]))

        filtered_events = [
            e
            for e in events
            if not demo_mode
            or "[DEMO]" in (e.message or "")
            or (e.event_type or "").startswith("demo_")
        ]

        serialized_events = [
            {
                "id": e.id,
                "timestamp": e.timestamp.isoformat(),
                "severity": e.severity,
                "event_type": e.event_type,
                "mac": redact_mac(e.mac) if redact_mode and e.mac else e.mac,
                "ip": redact_ip(e.ip) if redact_mode and e.ip else e.ip,
                "message": redact_text_secrets(e.message) if redact_mode else e.message,
            }
            for e in filtered_events
        ]

        caps = asdict(detect_capabilities())

        return {
            "type": "radar_snapshot",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "is_scanning": self._is_scanning,
            "last_scan_at": self._last_scan_at,
            "capabilities": caps,
            "network": ctx_dict,
            "router_hint": self._router_hint,
            "settings": public_settings,
            "devices": serialized_devices,
            "events": serialized_events,
        }

    async def broadcast_snapshot(self) -> None:
        snapshot = await self.build_snapshot()
        await self._broadcast(snapshot)


radar_engine = RadarEngine()
