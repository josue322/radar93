"""Device inventory CRUD, latency history, and CSV/JSON export endpoints."""

from __future__ import annotations

import csv
import io
import json

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import desc, select

from ..database import AsyncSessionLocal
from ..models import Device, LatencySample
from ..scanner.network_info import normalize_mac
from ..services import radar_engine

router = APIRouter(prefix="/devices", tags=["devices"])


class DeviceUpdatePayload(BaseModel):
    custom_alias: str | None = None
    trust_status: str | None = None
    device_type: str | None = None
    notes: str | None = None


@router.get("")
async def list_devices() -> dict[str, object]:
    snapshot = await radar_engine.build_snapshot()
    return {"devices": snapshot["devices"]}


@router.patch("/{mac}")
async def update_device(mac: str, payload: DeviceUpdatePayload) -> dict[str, object]:
    norm = normalize_mac(mac)
    allowed_trust = {"trusted", "unknown", "watchlist", "blocked"}
    allowed_types = {"router", "computer", "phone", "iot", "media", "printer", "unknown"}

    async with AsyncSessionLocal() as session:
        dev = await session.get(Device, norm)
        if dev is None:
            raise HTTPException(status_code=404, detail="Device not found")
        if payload.custom_alias is not None:
            dev.custom_alias = payload.custom_alias.strip()[:80]
        if payload.trust_status is not None:
            if payload.trust_status not in allowed_trust:
                raise HTTPException(status_code=400, detail="Invalid trust_status")
            dev.trust_status = payload.trust_status
        if payload.device_type is not None:
            if payload.device_type not in allowed_types:
                raise HTTPException(status_code=400, detail="Invalid device_type")
            dev.device_type = payload.device_type
        if payload.notes is not None:
            dev.notes = payload.notes[:500]
        await session.commit()

    await radar_engine.log_event(
        severity="info",
        event_type="device_updated",
        mac=norm,
        message=f"Perfil actualizado para {norm} (estado={payload.trust_status or 'sin cambios'}).",
    )
    await radar_engine.broadcast_snapshot()
    return {"status": "ok", "mac": norm}


@router.get("/{mac}/history")
async def get_device_latency_history(mac: str) -> dict[str, object]:
    norm = normalize_mac(mac)
    async with AsyncSessionLocal() as session:
        rows = (
            await session.execute(
                select(LatencySample)
                .where(LatencySample.mac == norm)
                .order_by(desc(LatencySample.id))
                .limit(36)
            )
        ).scalars().all()
    samples = [
        {
            "timestamp": r.timestamp.isoformat(),
            "latency_ms": r.latency_ms,
            "online": r.online,
        }
        for r in reversed(rows)
    ]
    return {"mac": norm, "samples": samples}


@router.get("/export")
async def export_devices(format: str = Query(default="json", pattern="^(json|csv)$")) -> Response:
    snapshot = await radar_engine.build_snapshot()
    devices = snapshot["devices"]

    if format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "ip",
                "mac",
                "display_name",
                "vendor",
                "device_type",
                "trust_status",
                "is_online",
                "latency_ms",
                "open_ports",
                "os_guess",
                "last_seen",
            ]
        )
        for d in devices:
            writer.writerow(
                [
                    d["ip"],
                    d["mac"],
                    d["display_name"],
                    d["vendor"],
                    d["device_type"],
                    d["trust_status"],
                    d["is_online"],
                    d["latency_ms"],
                    ";".join(str(p) for p in d["open_ports"]),
                    d["os_guess"],
                    d["last_seen"],
                ]
            )
        return Response(
            content=buf.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="radar93-inventory.csv"'},
        )

    return Response(
        content=json.dumps({"network": snapshot["network"], "devices": devices}, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="radar93-inventory.json"'},
    )
