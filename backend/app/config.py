"""Application configuration and runtime capability detection."""

from __future__ import annotations

import ctypes
import importlib.util
import os
import platform
import shutil
from dataclasses import dataclass
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    """Runtime settings configurable via environment variables or .env."""

    model_config = SettingsConfigDict(
        env_prefix="RADAR93_",
        env_file=".env",
        extra="ignore",
    )

    app_name: str = "RADAR-93"
    app_version: str = "1.0.0"
    host: str = "127.0.0.1"
    port: int = 8093
    database_url: str = f"sqlite+aiosqlite:///{(DATA_DIR / 'radar93.db').as_posix()}"
    default_scan_interval_sec: int = 15
    ping_concurrency: int = 64
    ping_timeout_sec: float = 0.65
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
        "http://localhost:8093",
        "http://127.0.0.1:8093",
    ]


@dataclass(slots=True)
class SystemCapabilities:
    """Detected host capabilities for Tier-1 vs Tier-2 scanning."""

    os_name: str
    is_admin: bool
    has_nmap: bool
    nmap_path: str | None
    has_npcap: bool
    has_scapy: bool
    has_zeroconf: bool
    recommended_tier: str


def _check_is_admin() -> bool:
    if os.name == "nt":
        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            return False
    try:
        return os.geteuid() == 0  # type: ignore[attr-defined]
    except AttributeError:
        return False


def _find_nmap() -> str | None:
    found = shutil.which("nmap")
    if found:
        return found
    if os.name == "nt":
        candidates = [
            Path(r"C:\Program Files (x86)\Nmap\nmap.exe"),
            Path(r"C:\Program Files\Nmap\nmap.exe"),
        ]
        for candidate in candidates:
            if candidate.exists():
                return str(candidate)
    return None


def _check_npcap() -> bool:
    if os.name != "nt":
        return True  # libpcap is standard on POSIX
    npcap_dir = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "Npcap"
    return (npcap_dir / "wpcap.dll").exists() or (npcap_dir / "Packet.dll").exists()


def detect_capabilities() -> SystemCapabilities:
    """Inspect host binaries and libraries without raising on missing optional tools."""
    nmap_path = _find_nmap()
    has_npcap = _check_npcap()
    has_scapy = importlib.util.find_spec("scapy") is not None
    has_zeroconf = importlib.util.find_spec("zeroconf") is not None

    recommended_tier = (
        "tier2_pro"
        if (nmap_path and has_npcap and has_scapy)
        else "tier1_native"
    )

    return SystemCapabilities(
        os_name=platform.system(),
        is_admin=_check_is_admin(),
        has_nmap=nmap_path is not None,
        nmap_path=nmap_path,
        has_npcap=has_npcap,
        has_scapy=has_scapy,
        has_zeroconf=has_zeroconf,
        recommended_tier=recommended_tier,
    )


settings = Settings()
