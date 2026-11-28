# Security & Acceptable Use Policy

## Intended Purpose
**RADAR-93** is a defensive local-area network (LAN / Wi-Fi) visibility, inventory, and authorized administration tool. It is designed strictly for networks you own or have explicit written authorization to monitor and manage.

## Scope & Defensive Guarantees
- **No Offensive Network Attacks:** RADAR-93 intentionally excludes ARP spoofing/poisoning, traffic interception (MITM), credential brute-forcing, and unauthorized 802.11 Wi-Fi deauthentication flooding.
- **Authorized Containment Only:** Device blocking/expulsion actions operate solely through:
  1. Authenticated administrative interfaces/APIs of your own router (e.g., Huawei EchoLife, MikroTik, OpenWrt, UniFi),
  2. Guided access to your router's official MAC filter panel, or
  3. Host-level firewall isolation (`Windows Defender Firewall`) on the machine running RADAR-93.
- **Local Secret Protection:** Router credentials and webhook URLs are stored encrypted locally (using Windows DPAPI `CryptProtectData` on Windows) and are never returned in plaintext by the backend API.

## Reporting Vulnerabilities
If you discover a security issue in RADAR-93 (for example, command injection in a scanner adapter or credential handling flaws), please open a private security advisory or contact the maintainers before public disclosure.
