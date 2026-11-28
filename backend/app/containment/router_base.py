"""Base abstractions for modular router containment adapters."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field


@dataclass(slots=True)
class RouterActionResult:
    """Result of an authorized router kick/block/unblock/test operation."""

    success: bool
    adapter: str
    action: str
    message: str
    manual_fallback_required: bool = False
    portal_url: str = ""
    formatted_mac: str = ""
    guided_steps: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


class RouterAdapter(ABC):
    """Contract implemented by all supported router integrations."""

    adapter_id: str = "generic"
    display_name: str = "Generic Router"

    def __init__(
        self,
        host: str,
        username: str = "",
        password: str = "",
        port: int | None = None,
        extra: dict[str, str] | None = None,
    ) -> None:
        self.host = host.strip()
        self.username = username.strip()
        self.password = password
        self.port = port
        self.extra = extra or {}

    @abstractmethod
    async def test_connection(self) -> RouterActionResult:
        """Verify credentials/reachability against the local router."""

    @abstractmethod
    async def kick_device(self, mac: str, ip: str = "") -> RouterActionResult:
        """Disconnect an active Wi-Fi client session on the router."""

    @abstractmethod
    async def block_mac(self, mac: str, ip: str = "", label: str = "") -> RouterActionResult:
        """Persistently deny or blacklist a MAC address on the router."""

    @abstractmethod
    async def unblock_mac(self, mac: str) -> RouterActionResult:
        """Remove a MAC block from the router."""
