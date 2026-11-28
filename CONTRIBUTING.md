# Contributing to RADAR-93

Thanks for helping improve **RADAR-93**! Community contributions are especially welcome for new **Router Containment Adapters** and **Device Fingerprinting Rules**.

## Adding a New `RouterAdapter`

1. Open `backend/app/containment/router_adapters.py`.
2. Subclass `RouterAdapter` from `router_base.py` and implement:
   - `test_connection()`
   - `kick_device(mac, ip="")`
   - `block_mac(mac, ip="", label="")`
   - `unblock_mac(mac)`
3. Register your adapter inside `ADAPTER_REGISTRY` and add it to `ADAPTER_OPTIONS` in `frontend/src/components/ContainmentModal.tsx`.
4. Add unit tests under `backend/tests/` (never commit real router credentials or personal MAC addresses).

## Ethical Contribution Rule

Pull requests containing ARP spoofing/poisoning, MITM interception, credential brute-forcing, or unauthorized 802.11 deauth flooding will be rejected. See [SECURITY.md](SECURITY.md).
