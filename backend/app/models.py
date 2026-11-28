"""SQLAlchemy ORM models for network devices, latency history, events, and settings."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


def utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class Device(Base):
    """Discovered LAN / Wi-Fi device inventory record."""

    __tablename__ = "devices"

    mac: Mapped[str] = mapped_column(String(32), primary_key=True)
    ip: Mapped[str] = mapped_column(String(64), default="", index=True)
    hostname: Mapped[str] = mapped_column(String(255), default="")
    custom_alias: Mapped[str] = mapped_column(String(255), default="")
    vendor: Mapped[str] = mapped_column(String(255), default="Unknown")
    device_type: Mapped[str] = mapped_column(String(64), default="unknown")
    trust_status: Mapped[str] = mapped_column(String(32), default="unknown")
    is_online: Mapped[bool] = mapped_column(Boolean, default=True)
    is_gateway: Mapped[bool] = mapped_column(Boolean, default=False)
    is_local_host: Mapped[bool] = mapped_column(Boolean, default=False)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    min_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    open_ports_json: Mapped[str] = mapped_column(Text, default="[]")
    services_json: Mapped[str] = mapped_column(Text, default="[]")
    os_guess: Mapped[str] = mapped_column(String(255), default="")
    discovery_sources_json: Mapped[str] = mapped_column(Text, default="[]")
    local_fw_blocked: Mapped[bool] = mapped_column(Boolean, default=False)
    router_blocked: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class LatencySample(Base):
    """Historical RTT latency sample per MAC."""

    __tablename__ = "latency_samples"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    mac: Mapped[str] = mapped_column(String(32), index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    online: Mapped[bool] = mapped_column(Boolean, default=True)


class RadarEvent(Base):
    """Chronological security and discovery event log."""

    __tablename__ = "radar_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    severity: Mapped[str] = mapped_column(String(16), default="info")
    event_type: Mapped[str] = mapped_column(String(64), default="scan")
    mac: Mapped[str] = mapped_column(String(32), default="")
    ip: Mapped[str] = mapped_column(String(64), default="")
    message: Mapped[str] = mapped_column(Text, default="")
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")


class AppSetting(Base):
    """Persisted runtime and router containment settings."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
