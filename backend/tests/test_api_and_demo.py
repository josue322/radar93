"""Integration tests for FastAPI routes, secret masking, demo sweep, and containment."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app import database
from app.main import app
from app.services import radar_engine


@pytest.fixture
async def isolated_client(tmp_path, monkeypatch):
    db_file = tmp_path / "test_radar93.db"
    test_engine = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}", future=True)
    test_session_maker = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)

    monkeypatch.setattr(database, "engine", test_engine)
    monkeypatch.setattr(database, "AsyncSessionLocal", test_session_maker)
    import app.services as services_mod
    import app.api.routes_devices as dev_mod
    import app.api.routes_scan as scan_mod
    import app.api.routes_contain as contain_mod

    monkeypatch.setattr(services_mod, "AsyncSessionLocal", test_session_maker)
    monkeypatch.setattr(dev_mod, "AsyncSessionLocal", test_session_maker)
    monkeypatch.setattr(scan_mod, "AsyncSessionLocal", test_session_maker)
    monkeypatch.setattr(contain_mod, "AsyncSessionLocal", test_session_maker)

    await database.init_db()
    await radar_engine._ensure_default_settings()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client

    await test_engine.dispose()


@pytest.mark.asyncio
async def test_health_and_secret_masking(isolated_client: AsyncClient) -> None:
    r = await isolated_client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["app"] == "RADAR-93"

    put_resp = await isolated_client.put(
        "/api/settings",
        json={
            "router_host": "192.168.18.1",
            "router_username": "Epuser",
            "router_password": "MySecretRouterPassword",
            "discord_webhook_url": "https://discord.com/api/webhooks/123/abc",
        },
    )
    assert put_resp.status_code == 200
    data = put_resp.json()
    assert data["has_router_password"] is True
    assert data["has_discord_webhook"] is True
    assert "MySecretRouterPassword" not in str(data)
    assert "discord.com/api/webhooks" not in str(data)


@pytest.mark.asyncio
async def test_demo_sweep_redact_containment_and_export(isolated_client: AsyncClient) -> None:
    await isolated_client.put("/api/settings", json={"demo_mode": True})
    snapshot = await radar_engine.run_sweep()
    assert len(snapshot["devices"]) >= 10

    # Verify unknown device can be updated and contained in demo mode
    unknown = next(d for d in snapshot["devices"] if not d["is_gateway"] and not d["is_local_host"])
    mac_id = unknown["raw_mac_id"]

    patch_resp = await isolated_client.patch(
        f"/api/devices/{mac_id}",
        json={"custom_alias": "Test Alias", "trust_status": "watchlist"},
    )
    assert patch_resp.status_code == 200

    contain_resp = await isolated_client.post(
        f"/api/contain/{mac_id}",
        json={"action": "block_router"},
    )
    assert contain_resp.status_code == 200
    assert contain_resp.json()["success"] is True

    # Enable redact mode and verify MAC masking
    await isolated_client.put("/api/settings", json={"redact_mode": True})
    state_resp = await isolated_client.get("/api/state")
    assert state_resp.status_code == 200
    state = state_resp.json()
    assert state["network"]["ssid"] == "RADAR93_WIFI_REDACTED"
    assert "**:**" in state["devices"][0]["mac"]

    csv_resp = await isolated_client.get("/api/devices/export?format=csv")
    assert csv_resp.status_code == 200
    assert "ip,mac,display_name" in csv_resp.text
