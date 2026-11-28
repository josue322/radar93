"""Dynamic device containment, router kick/block, local firewall quarantine, and webhook tests."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..containment.firewall_local import block_ip_local_firewall, unblock_ip_local_firewall
from ..containment.router_adapters import ADAPTER_REGISTRY, build_router_adapter, format_mac_variants
from ..containment.webhooks import send_discord_alert, send_telegram_alert
from ..database import AsyncSessionLocal
from ..models import Device
from ..scanner.network_info import normalize_mac
from ..services import radar_engine

router = APIRouter(prefix="/contain", tags=["containment"])


class ContainmentPayload(BaseModel):
    action: str  # kick | block_router | unblock_router | block_local_fw | unblock_local_fw | quarantine | release


@router.get("/adapters")
async def list_router_adapters() -> dict[str, object]:
    return {
        "adapters": [
            {"id": adapter_id, "name": cls.display_name}
            for adapter_id, cls in ADAPTER_REGISTRY.items()
        ]
    }


@router.post("/test-router")
async def test_router_connection() -> dict[str, Any]:
    runtime = await radar_engine.get_runtime_settings()
    adapter = build_router_adapter(
        adapter_id=runtime.get("router_adapter", "huawei_echolife"),
        host=runtime.get("router_host", ""),
        username=runtime.get("router_username", ""),
        password=runtime.get("router_password", ""),
        port=int(runtime["router_port"]) if runtime.get("router_port", "").isdigit() else None,
    )
    res = await adapter.test_connection()
    await radar_engine.log_event(
        severity="action" if res.success else "warn",
        event_type="router_test",
        message=f"[Router {adapter.display_name}] {res.message}",
    )
    return res.to_dict()


@router.post("/test-webhook")
async def test_webhooks() -> dict[str, Any]:
    runtime = await radar_engine.get_runtime_settings()
    results: dict[str, str] = {}
    if runtime.get("discord_webhook_url"):
        ok, msg = await send_discord_alert(
            runtime["discord_webhook_url"],
            title="RADAR-93 // Prueba de Conexión",
            description="El canal de alertas de tu radar Wi-Fi está operativo.",
        )
        results["discord"] = msg if ok else f"Error: {msg}"
    if runtime.get("telegram_bot_token") and runtime.get("telegram_chat_id"):
        ok, msg = await send_telegram_alert(
            runtime["telegram_bot_token"],
            runtime["telegram_chat_id"],
            text="RADAR-93 // Prueba de alerta Telegram operativa.",
        )
        results["telegram"] = msg if ok else f"Error: {msg}"
    if not results:
        raise HTTPException(status_code=400, detail="No Discord or Telegram webhook configured.")
    return {"results": results}


@router.post("/{mac}")
async def execute_containment(mac: str, payload: ContainmentPayload) -> dict[str, Any]:
    norm = normalize_mac(mac)
    action = payload.action
    allowed = {
        "kick",
        "block_router",
        "unblock_router",
        "block_local_fw",
        "unblock_local_fw",
        "quarantine",
        "release",
    }
    if action not in allowed:
        raise HTTPException(status_code=400, detail=f"Unsupported containment action: {action}")

    async with AsyncSessionLocal() as session:
        dev = await session.get(Device, norm)
        if dev is None:
            raise HTTPException(status_code=404, detail="Device not found")
        if dev.is_gateway or dev.is_local_host:
            raise HTTPException(status_code=400, detail="Cannot execute containment on Gateway or Local Host.")
        ip = dev.ip
        label = dev.custom_alias or dev.hostname or dev.vendor

    runtime = await radar_engine.get_runtime_settings()
    demo_mode = runtime.get("demo_mode") == "true"

    if demo_mode:
        async with AsyncSessionLocal() as session:
            dev = await session.get(Device, norm)
            if dev is not None:
                if action in {"kick", "block_router", "quarantine"}:
                    dev.trust_status = "blocked"
                    dev.router_blocked = True
                    dev.is_online = False if action in {"kick", "block_router"} else dev.is_online
                elif action in {"unblock_router", "release"}:
                    dev.trust_status = "unknown"
                    dev.router_blocked = False
                    dev.local_fw_blocked = False
                elif action == "block_local_fw":
                    dev.local_fw_blocked = True
                elif action == "unblock_local_fw":
                    dev.local_fw_blocked = False
                await session.commit()
        await radar_engine.log_event(
            severity="action",
            event_type=f"demo_{action}",
            mac=norm,
            ip=ip,
            message=f"[DEMO] Acción '{action}' aplicada sobre {ip} [{norm}].",
        )
        await radar_engine.broadcast_snapshot()
        return {
            "success": True,
            "action": action,
            "message": f"[DEMO] Acción '{action}' aplicada sobre {norm}.",
            "mac_variants": format_mac_variants(norm),
        }

    adapter = build_router_adapter(
        adapter_id=runtime.get("router_adapter", "huawei_echolife"),
        host=runtime.get("router_host", ""),
        username=runtime.get("router_username", ""),
        password=runtime.get("router_password", ""),
        port=int(runtime["router_port"]) if runtime.get("router_port", "").isdigit() else None,
    )

    response_data: dict[str, Any] = {
        "action": action,
        "mac_variants": format_mac_variants(norm),
    }

    if action == "kick":
        res = await adapter.kick_device(norm, ip=ip)
        response_data.update(res.to_dict())
        if res.success:
            async with AsyncSessionLocal() as session:
                dev = await session.get(Device, norm)
                if dev:
                    dev.trust_status = "watchlist"
                    await session.commit()
        await radar_engine.log_event(
            severity="action" if res.success else "warn",
            event_type="router_kick",
            mac=norm,
            ip=ip,
            message=res.message,
        )

    elif action in {"block_router", "quarantine"}:
        res = await adapter.block_mac(norm, ip=ip, label=label)
        response_data.update(res.to_dict())
        fw_res = None
        if action == "quarantine" and ip:
            fw_res = await block_ip_local_firewall(norm, ip)
            response_data["firewall"] = fw_res.to_dict()

        async with AsyncSessionLocal() as session:
            dev = await session.get(Device, norm)
            if dev:
                dev.trust_status = "blocked"
                if res.success:
                    dev.router_blocked = True
                if fw_res and fw_res.success:
                    dev.local_fw_blocked = True
                await session.commit()
        await radar_engine.log_event(
            severity="alert",
            event_type="containment_block",
            mac=norm,
            ip=ip,
            message=f"Contención activada ({norm}): {res.message}",
        )

    elif action == "unblock_router":
        res = await adapter.unblock_mac(norm)
        response_data.update(res.to_dict())
        async with AsyncSessionLocal() as session:
            dev = await session.get(Device, norm)
            if dev:
                dev.router_blocked = False
                if not dev.local_fw_blocked:
                    dev.trust_status = "unknown"
                await session.commit()
        await radar_engine.log_event(
            severity="info",
            event_type="router_unblock",
            mac=norm,
            ip=ip,
            message=res.message,
        )

    elif action == "block_local_fw":
        fw_res = await block_ip_local_firewall(norm, ip)
        response_data.update(fw_res.to_dict())
        if fw_res.success:
            async with AsyncSessionLocal() as session:
                dev = await session.get(Device, norm)
                if dev:
                    dev.local_fw_blocked = True
                    if dev.trust_status == "unknown":
                        dev.trust_status = "blocked"
                    await session.commit()
        await radar_engine.log_event(
            severity="action" if fw_res.success else "warn",
            event_type="firewall_block",
            mac=norm,
            ip=ip,
            message=fw_res.message,
        )

    elif action == "unblock_local_fw":
        fw_res = await unblock_ip_local_firewall(norm)
        response_data.update(fw_res.to_dict())
        if fw_res.success:
            async with AsyncSessionLocal() as session:
                dev = await session.get(Device, norm)
                if dev:
                    dev.local_fw_blocked = False
                    await session.commit()
        await radar_engine.log_event(
            severity="info",
            event_type="firewall_unblock",
            mac=norm,
            ip=ip,
            message=fw_res.message,
        )

    elif action == "release":
        fw_res = await unblock_ip_local_firewall(norm)
        router_res = await adapter.unblock_mac(norm)
        async with AsyncSessionLocal() as session:
            dev = await session.get(Device, norm)
            if dev:
                dev.trust_status = "unknown"
                dev.local_fw_blocked = False
                dev.router_blocked = False
                await session.commit()
        response_data["success"] = True
        response_data["message"] = "Dispositivo liberado de cuarentena."
        response_data["firewall"] = fw_res.to_dict()
        response_data["router"] = router_res.to_dict()
        await radar_engine.log_event(
            severity="info",
            event_type="containment_release",
            mac=norm,
            ip=ip,
            message=f"Cuarentena liberada para {norm} ({ip}).",
        )

    await radar_engine.broadcast_snapshot()
    return response_data
