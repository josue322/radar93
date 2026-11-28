"""Unit tests for device fingerprinting, radar positioning, Nmap XML parsing, and containment."""

from __future__ import annotations

import pytest

from app.containment.firewall_local import block_ip_local_firewall
from app.containment.router_adapters import HuaweiEchoLifeAdapter, format_mac_variants
from app.scanner.fingerprint import (
    classify_device,
    compute_radar_position,
    lookup_mac_vendor,
)
from app.scanner.nmap_runner import parse_nmap_xml, run_nmap_probe
from app.scanner.protocols import parse_nbstat_response
from app.security_vault import decrypt_secret, encrypt_secret


def test_vendor_and_randomized_mac_detection() -> None:
    assert "huawei" in lookup_mac_vendor("48:46:FB:93:81:45").lower()
    assert "espressif" in lookup_mac_vendor("24:0A:C4:11:22:33").lower()
    # 0xD2 has bit 1 set -> locally administered / randomized MAC
    assert lookup_mac_vendor("D2:9A:44:7E:11:3B") == "Private / Randomized MAC"


def test_classify_device_categories() -> None:
    assert (
        classify_device(
            is_gateway=True,
            is_local_host=False,
            vendor="Huawei Technologies",
            hostname="EG8145V5",
            open_ports=[80, 53],
            services=[],
        )
        == "router"
    )
    assert (
        classify_device(
            is_gateway=False,
            is_local_host=False,
            vendor="Apple, Inc.",
            hostname="iPhone-Josue",
            open_ports=[62078],
            services=[],
        )
        == "phone"
    )
    assert (
        classify_device(
            is_gateway=False,
            is_local_host=False,
            vendor="Espressif Inc.",
            hostname="esp32-relay",
            open_ports=[80],
            services=["_hap._tcp"],
        )
        == "iot"
    )


def test_compute_radar_position_deterministic_and_bounded() -> None:
    a1, r1 = compute_radar_position(
        mac="24:0A:C4:88:1F:03",
        device_type="iot",
        latency_ms=25.0,
        trust_status="trusted",
        is_gateway=False,
        is_local_host=False,
        is_online=True,
        radial_mode="latency",
    )
    a2, r2 = compute_radar_position(
        mac="24:0A:C4:88:1F:03",
        device_type="iot",
        latency_ms=25.0,
        trust_status="trusted",
        is_gateway=False,
        is_local_host=False,
        is_online=True,
        radial_mode="latency",
    )
    assert (a1, r1) == (a2, r2)
    assert 0.0 <= a1 < 360.0
    assert 0.05 <= r1 <= 0.94

    _, gw_r = compute_radar_position(
        mac="48:46:FB:93:81:45",
        device_type="router",
        latency_ms=1.0,
        trust_status="trusted",
        is_gateway=True,
        is_local_host=False,
        is_online=True,
    )
    assert gw_r == 0.06


def test_parse_nmap_xml_extracts_os_and_ports() -> None:
    xml_sample = """<?xml version="1.0"?>
    <nmaprun>
      <host>
        <os><osmatch name="Linux 5.15" accuracy="96"/></os>
        <ports>
          <port protocol="tcp" portid="22">
            <state state="open"/>
            <service name="ssh" product="OpenSSH" version="8.9p1"/>
          </port>
          <port protocol="tcp" portid="445">
            <state state="closed"/>
          </port>
          <port protocol="tcp" portid="5000">
            <state state="open"/>
            <service name="http" product="Synology DSM"/>
          </port>
        </ports>
      </host>
    </nmaprun>
    """
    res = parse_nmap_xml(xml_sample, "192.168.18.10")
    assert res.success is True
    assert res.os_guess == "Linux 5.15 (96%)"
    assert res.open_ports == [22, 5000]
    assert res.port_services[0]["product"] == "OpenSSH"


@pytest.mark.asyncio
async def test_nmap_rejects_public_ip_and_firewall_rejects_public_ip() -> None:
    res = await run_nmap_probe("8.8.8.8")
    assert res.success is False
    assert "private" in res.error.lower()

    fw = await block_ip_local_firewall("24:0A:C4:88:1F:03", "8.8.8.8")
    assert fw.success is False


@pytest.mark.asyncio
async def test_huawei_adapter_guided_fallback() -> None:
    adapter = HuaweiEchoLifeAdapter(host="192.168.18.1")
    res = await adapter.block_mac("d2-9a-44-7e-11-3b")
    assert res.manual_fallback_required is True
    assert res.formatted_mac == "D2:9A:44:7E:11:3B"
    assert res.portal_url == "http://192.168.18.1"
    assert len(res.guided_steps) >= 4
    variants = format_mac_variants("d2:9a:44:7e:11:3b")
    assert variants["hyphen"] == "D2-9A-44-7E-11-3B"


def test_secret_vault_roundtrip() -> None:
    cipher = encrypt_secret("SuperSecretRouterPass!93")
    assert cipher != "SuperSecretRouterPass!93"
    assert decrypt_secret(cipher) == "SuperSecretRouterPass!93"


def test_parse_nbstat_empty() -> None:
    assert parse_nbstat_response(b"short") == ""
