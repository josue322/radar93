"""Unit tests for localized Windows network, Wi-Fi, and ARP parsing."""

from __future__ import annotations

from app.scanner.arp_native import is_valid_unicast_lan_entry, parse_arp_table
from app.scanner.network_info import (
    infer_wifi_band,
    normalize_mac,
    parse_netsh_wlan,
    parse_windows_route_gateway,
)


def test_normalize_mac_formats() -> None:
    assert normalize_mac("48-46-fb-93-81-45") == "48:46:FB:93:81:45"
    assert normalize_mac("a85e.4593.0010") == "A8:5E:45:93:00:10"


def test_parse_netsh_wlan_spanish() -> None:
    sample = """
    Hay 1 interfaz en el sistema:

        Nombre                 : Wi-Fi
        Descripción            : Intel(R) Wi-Fi 6 AX201 160MHz
        GUID                   : 12345678-1234-1234-1234-1234567890ab
        Dirección física       : a8:5e:45:93:00:10
        Estado                 : conectado
        SSID                   : HUAWEI-5G-Casa
        AP BSSID               : 48:46:fb:93:81:45
        Tipo de red            : Infraestructura
        Tipo de radio          : 802.11ax
        Autenticación          : WPA2-Personal
        Canal                  : 149
        Velocidad de recepción (Mbps) : 866.7
        Señal                  : 91%
    """
    parsed = parse_netsh_wlan(sample)
    assert parsed["connected"] is True
    assert parsed["ssid"] == "HUAWEI-5G-Casa"
    assert parsed["bssid"] == "48:46:FB:93:81:45"
    assert parsed["signal_pct"] == 91
    assert parsed["channel"] == 149
    assert parsed["band"] == "5 GHz"
    assert parsed["rx_mbps"] == 866


def test_infer_wifi_band() -> None:
    assert infer_wifi_band(6) == "2.4 GHz"
    assert infer_wifi_band(36) == "5 GHz"
    assert infer_wifi_band(195) == "6 GHz"


def test_parse_windows_route_gateway() -> None:
    sample = """
    ===========================================================================
    Rutas activas:
    Destino de red        Máscara de red          Puerta de acceso   Interfaz  Métrica
              0.0.0.0          0.0.0.0     192.168.18.1   192.168.18.24     35
    ===========================================================================
    """
    assert parse_windows_route_gateway(sample, "192.168.18.24") == "192.168.18.1"


def test_parse_arp_table_filters_multicast_and_broadcast() -> None:
    sample = """
    Interfaz: 192.168.18.24 --- 0xb
      Dirección de Internet          Dirección física      Tipo
      192.168.18.1          48-46-fb-93-81-45     dinámico
      192.168.18.42         a4-83-e7-55-21-08     dinámico
      192.168.18.255        ff-ff-ff-ff-ff-ff     estático
      224.0.0.22            01-00-5e-00-00-16     estático
      239.255.255.250       01-00-5e-7f-ff-fa     estático
      255.255.255.255       ff-ff-ff-ff-ff-ff     estático
    """
    parsed = parse_arp_table(sample)
    assert parsed == {
        "192.168.18.1": "48:46:FB:93:81:45",
        "192.168.18.42": "A4:83:E7:55:21:08",
    }
    assert is_valid_unicast_lan_entry("192.168.18.10", "00:11:32:AA:42:19") is True
    assert is_valid_unicast_lan_entry("224.0.0.1", "01:00:5E:00:00:01") is False
