"""Router containment adapters: Huawei EchoLife EG8145V5, MikroTik, OpenWrt, UniFi, and Generic ISP."""

from __future__ import annotations

import asyncio
import base64
import re
from urllib.parse import urljoin

import httpx

from ..scanner.network_info import normalize_mac
from .router_base import RouterActionResult, RouterAdapter


def format_mac_variants(mac: str) -> dict[str, str]:
    """Return colon, hyphen, and plain uppercase MAC notations used by different router UIs."""
    colon = normalize_mac(mac)
    return {
        "colon": colon,
        "hyphen": colon.replace(":", "-"),
        "plain": colon.replace(":", ""),
    }


def _safe_mac_arg(mac: str) -> str:
    norm = normalize_mac(mac)
    if not re.fullmatch(r"[0-9A-F]{2}(:[0-9A-F]{2}){5}", norm):
        raise ValueError(f"Invalid MAC address: {mac}")
    return norm


async def detect_router_brand(gateway_ip: str) -> dict[str, str]:
    """Fingerprint router model and web portal URL from local gateway HTTP headers/HTML."""
    if not gateway_ip:
        return {"suggested_adapter": "huawei_echolife", "model_hint": "Unknown Gateway", "portal_url": ""}

    for scheme in ("http", "https"):
        url = f"{scheme}://{gateway_ip}"
        try:
            async with httpx.AsyncClient(verify=False, timeout=2.2, follow_redirects=True) as client:
                resp = await client.get(url)
                body = resp.text[:4000]
                server = resp.headers.get("server", "")
                combined = f"{server} {body}".lower()
                if "eg8145" in combined or "hg8145" in combined or "echolife" in combined or "huawei" in combined:
                    return {
                        "suggested_adapter": "huawei_echolife",
                        "model_hint": "Huawei EchoLife ONT (EG8145V5 / V5 Series)",
                        "portal_url": str(resp.url),
                    }
                if "mikrotik" in combined or "routeros" in combined or "webfig" in combined:
                    return {
                        "suggested_adapter": "mikrotik",
                        "model_hint": "MikroTik RouterOS",
                        "portal_url": str(resp.url),
                    }
                if "luci" in combined or "openwrt" in combined:
                    return {
                        "suggested_adapter": "openwrt",
                        "model_hint": "OpenWrt (LuCI)",
                        "portal_url": str(resp.url),
                    }
                if "unifi" in combined or "ubnt" in combined:
                    return {
                        "suggested_adapter": "unifi",
                        "model_hint": "Ubiquiti UniFi",
                        "portal_url": str(resp.url),
                    }
                return {
                    "suggested_adapter": "generic_isp",
                    "model_hint": server or "Generic ISP Router",
                    "portal_url": str(resp.url),
                }
        except Exception:
            continue
    return {
        "suggested_adapter": "huawei_echolife",
        "model_hint": "Gateway Web Portal",
        "portal_url": f"http://{gateway_ip}",
    }


class HuaweiEchoLifeAdapter(RouterAdapter):
    """Adapter & Guided Workflow for Huawei EchoLife EG8145V5 / HG8145V5 GPON ONT."""

    adapter_id = "huawei_echolife"
    display_name = "Huawei EchoLife (EG8145V5 / V5)"

    def _base_url(self) -> str:
        if self.host.startswith(("http://", "https://")):
            return self.host.rstrip("/")
        return f"http://{self.host}"

    def _guided_steps(self, mac: str) -> list[str]:
        norm = normalize_mac(mac)
        return [
            f"1. Abre el portal Huawei EchoLife en {self._base_url()} e inicia sesión (ej. usuario Epuser).",
            "2. En el menú lateral izquierdo, haz clic en el icono de Engranaje (Configuración) o 'Seguridad'.",
            "3. Entra a 'Filtro MAC WLAN' (Wi-Fi MAC Filter) o 'Control de acceso / Filtro MAC'.",
            "4. Cambia el modo de filtrado a 'Lista negra' (Blacklist) si aún está desactivado.",
            f"5. Pulsa 'Nuevo', pega la MAC {norm} (ya copiada al portapapeles) y guarda con 'Aplicar'.",
            "6. Opcional: activa 'Aislamiento en Firewall Local' aquí abajo para bloquear tráfico hacia este PC al instante.",
        ]

    async def _attempt_login(self, client: httpx.AsyncClient) -> tuple[bool, str]:
        if not self.username or not self.password:
            return False, "Credenciales de router no configuradas."
        base = self._base_url()
        try:
            rand_resp = await client.post(urljoin(base + "/", "asp/GetRandCount.asp"))
            token = rand_resp.text.strip().lstrip("\ufeff")
            if rand_resp.status_code != 200 or not token or "<" in token:
                return False, "El firmware del ONT no expone token AJAX estándar GetRandCount."
            encoded_pw = base64.b64encode(self.password.encode("utf-8")).decode("ascii")
            login_payload = {
                "UserName": self.username,
                "PassWord": encoded_pw,
                "Language": "spanish",
                "x.X_HW_Token": token,
            }
            login_resp = await client.post(
                urljoin(base + "/", "login.cgi"),
                data=login_payload,
                headers={"Referer": base + "/"},
            )
            body = login_resp.text.lower()
            if login_resp.status_code == 200 and ("menu" in body or "index" in body or "frame" in body) and "err" not in body:
                return True, "Sesión autenticada en Huawei EchoLife."
            return False, "El firmware ISP rechazó login automatizado o requiere sesión web interactiva."
        except Exception as exc:
            return False, f"No se pudo conectar al portal Huawei: {exc}"

    async def test_connection(self) -> RouterActionResult:
        base = self._base_url()
        try:
            async with httpx.AsyncClient(verify=False, timeout=4.0, follow_redirects=True) as client:
                probe = await client.get(base)
                if not self.username or not self.password:
                    return RouterActionResult(
                        success=True,
                        adapter=self.adapter_id,
                        action="test_connection",
                        message=f"Portal Huawei alcanzable en {base} (HTTP {probe.status_code}). Configura usuario/contraseña o usa el Asistente Guiado.",
                        portal_url=base,
                    )
                ok, msg = await self._attempt_login(client)
                return RouterActionResult(
                    success=ok,
                    adapter=self.adapter_id,
                    action="test_connection",
                    message=msg,
                    manual_fallback_required=not ok,
                    portal_url=base,
                )
        except Exception as exc:
            return RouterActionResult(
                success=False,
                adapter=self.adapter_id,
                action="test_connection",
                message=f"No se pudo alcanzar {base}: {exc}",
                portal_url=base,
            )

    async def kick_device(self, mac: str, ip: str = "") -> RouterActionResult:
        norm = _safe_mac_arg(mac)
        # Huawei ONTs enforce client expulsion via WLAN MAC Blacklist
        return await self.block_mac(norm, ip=ip, label="RADAR93_KICK")

    async def block_mac(self, mac: str, ip: str = "", label: str = "") -> RouterActionResult:
        norm = _safe_mac_arg(mac)
        base = self._base_url()
        if self.username and self.password:
            try:
                async with httpx.AsyncClient(verify=False, timeout=5.0, follow_redirects=True) as client:
                    ok, msg = await self._attempt_login(client)
                    if ok:
                        # Attempt to fetch WLAN MAC filter page token
                        filter_page = await client.get(urljoin(base + "/", "html/bbsp/wlanmacfilter/wlanmacfilter.asp"))
                        token_match = re.search(
                            r'name=["\']onttoken["\'][^>]*value=["\']([0-9a-fA-F]+)["\']',
                            filter_page.text,
                        )
                        if filter_page.status_code == 200 and token_match:
                            ont_token = token_match.group(1)
                            add_resp = await client.post(
                                urljoin(base + "/", "html/bbsp/wlanmacfilter/add.cgi?x=InternetGatewayDevice.X_HW_Security.WLANMacFilter&RequestFile=html/bbsp/wlanmacfilter/wlanmacfilter.asp"),
                                data={
                                    "x.SSIDName": "ALL",
                                    "x.MACAddress": norm,
                                    "x.X_HW_Token": ont_token,
                                },
                                headers={"Referer": urljoin(base + "/", "html/bbsp/wlanmacfilter/wlanmacfilter.asp")},
                            )
                            if add_resp.status_code == 200 and "error" not in add_resp.text.lower():
                                return RouterActionResult(
                                    success=True,
                                    adapter=self.adapter_id,
                                    action="block_mac",
                                    message=f"MAC {norm} añadida al Filtro MAC WLAN del Huawei EchoLife.",
                                    portal_url=base,
                                    formatted_mac=norm,
                                )
                    return RouterActionResult(
                        success=False,
                        adapter=self.adapter_id,
                        action="block_mac",
                        message=f"{msg} Usa el Asistente Guiado para pegarla directamente en Filtro MAC WLAN.",
                        manual_fallback_required=True,
                        portal_url=base,
                        formatted_mac=norm,
                        guided_steps=self._guided_steps(norm),
                    )
            except Exception as exc:
                return RouterActionResult(
                    success=False,
                    adapter=self.adapter_id,
                    action="block_mac",
                    message=f"Error comunicando con Huawei ONT: {exc}",
                    manual_fallback_required=True,
                    portal_url=base,
                    formatted_mac=norm,
                    guided_steps=self._guided_steps(norm),
                )

        return RouterActionResult(
            success=False,
            adapter=self.adapter_id,
            action="block_mac",
            message="Huawei EchoLife EG8145V5 listo para bloqueo guiado en Filtro MAC WLAN.",
            manual_fallback_required=True,
            portal_url=base,
            formatted_mac=norm,
            guided_steps=self._guided_steps(norm),
        )

    async def unblock_mac(self, mac: str) -> RouterActionResult:
        norm = _safe_mac_arg(mac)
        base = self._base_url()
        return RouterActionResult(
            success=False,
            adapter=self.adapter_id,
            action="unblock_mac",
            message=f"Elimina {norm} desde Configuración -> Seguridad -> Filtro MAC WLAN en {base}.",
            manual_fallback_required=True,
            portal_url=base,
            formatted_mac=norm,
            guided_steps=[
                f"1. Abre {base} -> Configuración -> Seguridad -> Filtro MAC WLAN.",
                f"2. Selecciona la regla de {norm} y pulsa Eliminar.",
            ],
        )


class MikroTikAdapter(RouterAdapter):
    """MikroTik RouterOS REST API / SSH containment adapter."""

    adapter_id = "mikrotik"
    display_name = "MikroTik RouterOS (REST / SSH)"

    def _ssh_exec(self, command: str) -> tuple[bool, str]:
        import paramiko

        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        try:
            client.connect(
                hostname=self.host,
                port=self.port or 22,
                username=self.username or "admin",
                password=self.password,
                timeout=5,
                allow_agent=False,
                look_for_keys=False,
            )
            _, stdout, stderr = client.exec_command(command, timeout=6)
            out = stdout.read().decode("utf-8", errors="replace").strip()
            err = stderr.read().decode("utf-8", errors="replace").strip()
            if err:
                return False, err
            return True, out or "OK"
        except Exception as exc:
            return False, str(exc)
        finally:
            client.close()

    async def test_connection(self) -> RouterActionResult:
        ok, msg = await asyncio.to_thread(self._ssh_exec, "/system identity print")
        return RouterActionResult(
            success=ok,
            adapter=self.adapter_id,
            action="test_connection",
            message=msg if ok else f"Fallo SSH MikroTik: {msg}",
            portal_url=f"http://{self.host}",
        )

    async def kick_device(self, mac: str, ip: str = "") -> RouterActionResult:
        norm = _safe_mac_arg(mac)
        cmd = f'/interface wireless registration-table remove [find mac-address="{norm}"]'
        ok, msg = await asyncio.to_thread(self._ssh_exec, cmd)
        return RouterActionResult(
            success=ok,
            adapter=self.adapter_id,
            action="kick_device",
            message=f"Cliente {norm} expulsado de MikroTik Wi-Fi." if ok else msg,
            formatted_mac=norm,
        )

    async def block_mac(self, mac: str, ip: str = "", label: str = "") -> RouterActionResult:
        norm = _safe_mac_arg(mac)
        safe_comment = re.sub(r"[^A-Za-z0-9_-]", "", label or "RADAR93")
        cmd = (
            f'/interface wireless access-list add mac-address="{norm}" '
            f'authentication=no forwarding=no comment="RADAR93_{safe_comment}"; '
            f'/interface wireless registration-table remove [find mac-address="{norm}"]'
        )
        ok, msg = await asyncio.to_thread(self._ssh_exec, cmd)
        return RouterActionResult(
            success=ok,
            adapter=self.adapter_id,
            action="block_mac",
            message=f"MAC {norm} bloqueada y desconectada en MikroTik." if ok else msg,
            formatted_mac=norm,
        )

    async def unblock_mac(self, mac: str) -> RouterActionResult:
        norm = _safe_mac_arg(mac)
        cmd = f'/interface wireless access-list remove [find mac-address="{norm}"]'
        ok, msg = await asyncio.to_thread(self._ssh_exec, cmd)
        return RouterActionResult(
            success=ok,
            adapter=self.adapter_id,
            action="unblock_mac",
            message=f"MAC {norm} desbloqueada en MikroTik." if ok else msg,
            formatted_mac=norm,
        )


class OpenWrtAdapter(RouterAdapter):
    """OpenWrt SSH (iw / hostapd / nftables) containment adapter."""

    adapter_id = "openwrt"
    display_name = "OpenWrt (SSH / ubus / nft)"

    def _ssh_exec(self, command: str) -> tuple[bool, str]:
        import paramiko

        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        try:
            client.connect(
                hostname=self.host,
                port=self.port or 22,
                username=self.username or "root",
                password=self.password,
                timeout=5,
                allow_agent=False,
                look_for_keys=False,
            )
            _, stdout, stderr = client.exec_command(command, timeout=8)
            out = stdout.read().decode("utf-8", errors="replace").strip()
            err = stderr.read().decode("utf-8", errors="replace").strip()
            if err and not out:
                return False, err
            return True, out or "OK"
        except Exception as exc:
            return False, str(exc)
        finally:
            client.close()

    async def test_connection(self) -> RouterActionResult:
        ok, msg = await asyncio.to_thread(self._ssh_exec, "uname -a")
        return RouterActionResult(
            success=ok,
            adapter=self.adapter_id,
            action="test_connection",
            message=msg if ok else f"Fallo SSH OpenWrt: {msg}",
            portal_url=f"http://{self.host}",
        )

    async def kick_device(self, mac: str, ip: str = "") -> RouterActionResult:
        norm = _safe_mac_arg(mac)
        cmd = (
            f"for iface in $(iw dev | awk '$1==\"Interface\"{{print $2}}'); do "
            f"iw dev \"$iface\" station del {norm} 2>/dev/null || true; "
            f"hostapd_cli -i \"$iface\" disassociate {norm} 2>/dev/null || true; "
            f"done"
        )
        ok, msg = await asyncio.to_thread(self._ssh_exec, cmd)
        return RouterActionResult(
            success=ok,
            adapter=self.adapter_id,
            action="kick_device",
            message=f"Desasociación Wi-Fi ejecutada para {norm} en OpenWrt." if ok else msg,
            formatted_mac=norm,
        )

    async def block_mac(self, mac: str, ip: str = "", label: str = "") -> RouterActionResult:
        norm = _safe_mac_arg(mac)
        cmd = (
            f"uci set wireless.@wifi-iface[0].macfilter='deny'; "
            f"uci add_list wireless.@wifi-iface[0].maclist='{norm}'; "
            f"uci commit wireless; wifi reload"
        )
        ok, msg = await asyncio.to_thread(self._ssh_exec, cmd)
        return RouterActionResult(
            success=ok,
            adapter=self.adapter_id,
            action="block_mac",
            message=f"MAC {norm} añadida a macfilter=deny en OpenWrt." if ok else msg,
            formatted_mac=norm,
        )

    async def unblock_mac(self, mac: str) -> RouterActionResult:
        norm = _safe_mac_arg(mac)
        cmd = (
            f"uci del_list wireless.@wifi-iface[0].maclist='{norm}'; "
            f"uci commit wireless; wifi reload"
        )
        ok, msg = await asyncio.to_thread(self._ssh_exec, cmd)
        return RouterActionResult(
            success=ok,
            adapter=self.adapter_id,
            action="unblock_mac",
            message=f"MAC {norm} removida de maclist en OpenWrt." if ok else msg,
            formatted_mac=norm,
        )


class UniFiAdapter(RouterAdapter):
    """Ubiquiti UniFi Network Controller REST API adapter."""

    adapter_id = "unifi"
    display_name = "Ubiquiti UniFi Controller"

    def _base_url(self) -> str:
        if self.host.startswith(("http://", "https://")):
            return self.host.rstrip("/")
        port = self.port or 8443
        return f"https://{self.host}:{port}"

    async def _cmd(self, payload: dict[str, str]) -> tuple[bool, str]:
        base = self._base_url()
        site = self.extra.get("site", "default")
        try:
            async with httpx.AsyncClient(verify=False, timeout=5.0) as client:
                login = await client.post(
                    f"{base}/api/login",
                    json={"username": self.username, "password": self.password},
                )
                if login.status_code != 200:
                    return False, f"Login UniFi falló (HTTP {login.status_code})."
                res = await client.post(f"{base}/api/s/{site}/cmd/stamgr", json=payload)
                if res.status_code == 200:
                    return True, "Comando stamgr aplicado en UniFi."
                return False, f"UniFi stamgr devolvió HTTP {res.status_code}."
        except Exception as exc:
            return False, str(exc)

    async def test_connection(self) -> RouterActionResult:
        base = self._base_url()
        try:
            async with httpx.AsyncClient(verify=False, timeout=4.0) as client:
                login = await client.post(
                    f"{base}/api/login",
                    json={"username": self.username, "password": self.password},
                )
                ok = login.status_code == 200
                return RouterActionResult(
                    success=ok,
                    adapter=self.adapter_id,
                    action="test_connection",
                    message="Conectado al controlador UniFi." if ok else f"Auth UniFi HTTP {login.status_code}",
                    portal_url=base,
                )
        except Exception as exc:
            return RouterActionResult(
                success=False,
                adapter=self.adapter_id,
                action="test_connection",
                message=str(exc),
                portal_url=base,
            )

    async def kick_device(self, mac: str, ip: str = "") -> RouterActionResult:
        norm = _safe_mac_arg(mac)
        ok, msg = await self._cmd({"cmd": "kick-sta", "mac": norm.lower()})
        return RouterActionResult(
            success=ok,
            adapter=self.adapter_id,
            action="kick_device",
            message=f"Cliente {norm} expulsado (kick-sta)." if ok else msg,
            formatted_mac=norm,
        )

    async def block_mac(self, mac: str, ip: str = "", label: str = "") -> RouterActionResult:
        norm = _safe_mac_arg(mac)
        ok, msg = await self._cmd({"cmd": "block-sta", "mac": norm.lower()})
        return RouterActionResult(
            success=ok,
            adapter=self.adapter_id,
            action="block_mac",
            message=f"Cliente {norm} bloqueado en UniFi (block-sta)." if ok else msg,
            formatted_mac=norm,
        )

    async def unblock_mac(self, mac: str) -> RouterActionResult:
        norm = _safe_mac_arg(mac)
        ok, msg = await self._cmd({"cmd": "unblock-sta", "mac": norm.lower()})
        return RouterActionResult(
            success=ok,
            adapter=self.adapter_id,
            action="unblock_mac",
            message=f"Cliente {norm} desbloqueado en UniFi." if ok else msg,
            formatted_mac=norm,
        )


class GenericIspAdapter(RouterAdapter):
    """Guided containment helper compatible with any ISP router (TP-Link, ZTE, Movistar, Claro)."""

    adapter_id = "generic_isp"
    display_name = "Asistente Universal Router ISP"

    async def test_connection(self) -> RouterActionResult:
        url = f"http://{self.host}"
        return RouterActionResult(
            success=True,
            adapter=self.adapter_id,
            action="test_connection",
            message=f"Portal web del gateway configurado en {url}.",
            portal_url=url,
        )

    async def kick_device(self, mac: str, ip: str = "") -> RouterActionResult:
        return await self.block_mac(mac, ip=ip)

    async def block_mac(self, mac: str, ip: str = "", label: str = "") -> RouterActionResult:
        norm = _safe_mac_arg(mac)
        url = f"http://{self.host}"
        return RouterActionResult(
            success=False,
            adapter=self.adapter_id,
            action="block_mac",
            message="Asistente de bloqueo manual listo para tu router ISP.",
            manual_fallback_required=True,
            portal_url=url,
            formatted_mac=norm,
            guided_steps=[
                f"1. Abre el panel del router en {url}.",
                "2. Ve a Seguridad / Control de Acceso / Filtrado MAC Wi-Fi.",
                f"3. Pega la MAC {norm} (o {norm.replace(':', '-')}) en la Lista Negra.",
                "4. Aplica cambios para expulsar el dispositivo de la red.",
            ],
        )

    async def unblock_mac(self, mac: str) -> RouterActionResult:
        norm = _safe_mac_arg(mac)
        url = f"http://{self.host}"
        return RouterActionResult(
            success=False,
            adapter=self.adapter_id,
            action="unblock_mac",
            message=f"Retira {norm} de la Lista Negra en {url}.",
            manual_fallback_required=True,
            portal_url=url,
            formatted_mac=norm,
        )


ADAPTER_REGISTRY: dict[str, type[RouterAdapter]] = {
    "huawei_echolife": HuaweiEchoLifeAdapter,
    "mikrotik": MikroTikAdapter,
    "openwrt": OpenWrtAdapter,
    "unifi": UniFiAdapter,
    "generic_isp": GenericIspAdapter,
}


def build_router_adapter(
    adapter_id: str,
    host: str,
    username: str = "",
    password: str = "",
    port: int | None = None,
    extra: dict[str, str] | None = None,
) -> RouterAdapter:
    """Instantiate the requested RouterAdapter safely."""
    cls = ADAPTER_REGISTRY.get(adapter_id, GenericIspAdapter)
    return cls(host=host, username=username, password=password, port=port, extra=extra)
