<div align="center">

# RADAR-93

**Radar táctico en tiempo real para detección, análisis y contención de dispositivos en red local Wi-Fi / LAN**

[![Python](https://img.shields.io/badge/Python-3.12+-00FF55?style=for-the-badge&logo=python&logoColor=white&labelColor=020C05)](https://www.python.org/)
[![React](https://img.shields.io/badge/React-19-00FF55?style=for-the-badge&logo=react&logoColor=white&labelColor=020C05)](https://react.dev/)
[![FastAPI](https://img.shields.io/badge/FastAPI-WebSockets-00FF55?style=for-the-badge&logo=fastapi&logoColor=white&labelColor=020C05)](https://fastapi.tiangolo.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-00FF55?style=for-the-badge&labelColor=020C05)](LICENSE)

*Creado y diseñado por **Josue López***

</div>

---

## Vista General

**RADAR-93** combina un motor de descubrimiento de red multicapa (**FastAPI + AsyncIO + SQLite**) con una interfaz táctica estilo monitor CRT verde fósforo a **60 FPS** sobre Canvas 2D: bisel graduado (`0°–340°`), malla polar orgánica, haz giratorio con persistencia exponencial y retículas de adquisición (`┌ ┐ └ ┘`) para vigilar en tiempo real cada dispositivo conectado a tu router Wi-Fi o red cableada.

> **Alcance Ético y Defensivo:** Diseñado exclusivamente para auditar, monitorear y administrar redes propias o autorizadas. No incluye *ARP Spoofing*, interceptación MITM ni ataques *Wi-Fi Deauth Flood*. Ver [SECURITY.md](SECURITY.md).

---

## Capturas de Pantalla

### 1. Scope Radar 60 FPS, Telemetría Wi-Fi e Inspector de Objetivos
![Vista principal de RADAR-93 en modo demostración](docs/screenshots/radar-overview.png)

### 2. Consola Dinámica de Contención y Bloqueo de Dispositivos
![Consola dinámica de bloqueo y expulsión de objetivo](docs/screenshots/radar-containment.png)

### 3. Modo Privacidad para Foros (`FORO`) + Configuración de Router y Webhooks
![Modo privacidad para foros y panel de configuración de router](docs/screenshots/radar-forum-mode.png)

---

## Características Principales

### Motor de Radar Visual (60 FPS)
- **Canvas CRT Multicapa:** Fondo negro obsidiana con viñeta radial, 5 anillos de alcance, malla polar interferométrica, marcas angulares tangenciales (`0°–340°`) y haz de barrido con decaimiento de fósforo.
- **Mapeo Polar Determinístico y Transparente:**
  - **Ángulo (`0°–360°`):** Agrupa dispositivos por categoría (*Routers*, *Computadores/NAS*, *Móviles*, *Media*, *IoT/Impresoras*, *Desconocidos*) con posición angular estable basada en hash SHA-256 de su MAC (no saltan al azar).
  - **Radio (Centro → Borde):** Alternable en un clic entre **Modo Latencia RTT** (`Gateway` en el centro, anillos logarítmicos por milisegundos) y **Modo Seguridad** (equipos confiables al centro, desconocidos/bloqueados en el perímetro exterior).
- **Audio Sonar Opcional:** Síntesis ligera mediante *Web Audio API* (silenciado por defecto, activable desde el HUD).

### Descubrimiento Dual-Tier (Con y Sin Drivers Externos)
| Capacidad | Tier 1: Nativo (Cero Drivers) | Tier 2: Pro (`Npcap` + `Nmap`) |
| --- | --- | --- |
| Descubrimiento de hosts | Barrido asíncrono TCP/ICMP + tabla ARP localizada (`es`/`en`) | Barrido ARP Broadcast Layer-2 (`Scapy`) + Sniffer pasivo instantáneo |
| Nombres y servicios | `mDNS / Zeroconf`, `UPnP / SSDP`, `NetBIOS (UDP 137)`, `rDNS`, banner HTTP | Igual + detección de SO y versiones bajo demanda (`nmap -sV -O`) |
| Fabricante (OUI) | Caché offline IEEE OUI + detección de MAC aleatoria/privada | Igual |

### Consola Dinámica de Expulsión y Contención
Al hacer clic izquierdo o derecho sobre cualquier objetivo del radar:
- **Adaptadores Modulares de Router ([`router_adapters.py`](backend/app/containment/router_adapters.py)):**
  - **Huawei EchoLife (`EG8145V5 / HG8145V5`):** Auto-detección de gateway ONT, soporte de sesión + asistente guiado exacto con copiado automático de MAC (`:` y `-`) y acceso directo al *Filtro MAC WLAN*.
  - **MikroTik RouterOS:** Desconexión y bloqueo en *Wireless Access-List* vía SSH.
  - **OpenWrt:** Expulsión inmediata (`iw` / `hostapd_cli`) y lista negra persistente UCI vía SSH.
  - **Ubiquiti UniFi Controller:** Comandos oficiales `kick-sta` y `block-sta` vía REST API.
  - **Router ISP Genérico:** Flujo guiado universal compatible con cualquier módem/router doméstico.
- **Aislamiento en Firewall Local:** Regla reversible en *Windows Defender Firewall* en 1 clic (al iniciar como Administrador).
- **Alertas Externas (Webhooks):** Notificaciones automáticas a **Discord** o **Telegram** cuando aparece un dispositivo nuevo o se reconecta una MAC bloqueada.

### Funciones Pensadas para Publicar en Foros y Demos
- **Modo Privacidad (`FORO`):** Enmascara al instante tu SSID, BSSID, prefijo de subred, MACs reales (`AA:BB:CC:**:**:FF`) y direcciones embebidas en el registro de eventos para compartir capturas sin exponer tu red real.
- **Modo Laboratorio (`DEMO`):** Simula un ecosistema doméstico realista sin tocar tu red física.
- **Exportación Instantánea:** Descarga tu inventario en **CSV** o **JSON**.

---

## Instalación y Uso Rápido (Windows)

### Requisitos
- **Python 3.12+**
- **Node.js 20+**
- *Opcional recomendado para Tier-2 Pro:* **Nmap + Npcap** (`winget install Insecure.Nmap` como Administrador).

### Opción 1: Doble Clic (Más Rápido)
Haz doble clic en **`iniciar.bat`** en la raíz del proyecto. Si es la primera vez, instalará automáticamente el entorno virtual `.venv`, las dependencias Python/Node, compilará el frontend y abrirá **`http://127.0.0.1:8093`**.

### Opción 2: Terminal PowerShell
```powershell
# 1. Instalar dependencias y compilar interfaz
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1

# 2. Iniciar RADAR-93 (http://127.0.0.1:8093)
powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1

# Opcional: iniciar con privilegios de Administrador (Firewall local + Scapy/Npcap L2)
powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1 -Admin

# Opcional: modo desarrollo con recarga en caliente (Backend :8093 + Vite :5173)
powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1 -Dev
```

---

## Estructura del Proyecto

```text
93/
├── backend/
│   ├── app/
│   │   ├── api/            # Endpoints REST (/api/state, /devices, /scan, /contain)
│   │   ├── containment/    # Conectores Huawei/MikroTik/OpenWrt/UniFi, Firewall y Webhooks
│   │   ├── scanner/        # Descubrimiento Tier 1/Tier 2, mDNS, SSDP, NBNS, OUI, Nmap, Demo
│   │   ├── models.py       # Modelos SQLite (dispositivos, latencias, eventos, ajustes)
│   │   ├── security_vault.py # Cifrado local DPAPI de credenciales y webhooks
│   │   └── main.py         # Servidor FastAPI + WebSocket /ws/radar
│   └── tests/              # Suite pytest
├── frontend/
│   └── src/
│       ├── components/     # RadarCanvas 60FPS, TopTelemetry, TargetInspector, DeviceDrawer
│       ├── hooks/          # WebSocket + Web Audio API Sonar
│       └── utils/          # Geometría polar y física de persistencia CRT
├── docs/
│   ├── ARCHITECTURE.md     # Diseño técnico detallado
│   └── screenshots/        # Capturas en modo laboratorio/privacidad
├── scripts/
│   ├── setup.ps1
│   └── start.ps1
├── iniciar.bat             # Lanzador rápido con doble clic en Windows
├── CONTRIBUTING.md
├── SECURITY.md
└── LICENSE
```

---

## Pruebas Automatizadas

```powershell
# Backend (pytest)
cd backend
.\.venv\Scripts\pytest.exe -v

# Frontend (vitest + TypeScript + Vite build)
cd ..\frontend
npm.cmd test
npm.cmd run build
```

---

## Créditos y Autoría

- **Autor e Idea Original:** **Josue López** (`josuexd123lc@gmail.com`)
- **Licencia:** Distribuido bajo licencia [MIT](LICENSE). Las contribuciones son bienvenidas siguiendo [CONTRIBUTING.md](CONTRIBUTING.md).
