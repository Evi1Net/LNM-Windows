# NetMap

Local network discovery and live topology map with a dark SOC-style web UI. Defensive use only.
**Windows desktop app (installer)** and **Linux server (systemd)** from one code base.

Azərbaycanca: yerli şəbəkə kəşfi və canlı topologiya xəritəsi. Windows üçün quraşdırıcı (`NetMap-Setup.exe`) və Linux üçün server variantı. Yalnız müdafiə məqsədilə.

## Windows

### Install
Run `NetMap-Setup.exe`. No admin rights needed (per-user install). Optional wizard choices: desktop shortcut,
start with Windows (tray only), open the Nmap download page. Languages: English, Türkçe, Русский.

NetMap opens in its own app window (Edge/Chrome `--app` mode), lives in the system tray, and listens on
`127.0.0.1:8787` only. Data: `%APPDATA%\NetMap` (asked on uninstall whether to delete it).

### Two modes
| | Lite (default) | Full (+ [Nmap](https://nmap.org/download.html#windows)) |
|---|---|---|
| Discovery | built-in ICMP/TCP sweep + ARP table | nmap sweep |
| Vendor | offline Wireshark OUI list | nmap + OUI |
| Open ports | TCP connect, ~45 common ports | top-100 + service versions |
| OS / model | hostname, NetBIOS name, ports, UPnP/mDNS/HTTP fingerprints | + `nmap -O` OS detection |
| LLDP / SNMP | not available | SNMP with net-snmp `snmpwalk` on PATH |

Live monitoring uses `IcmpSendEcho` (no admin, no console windows).

### Build the installer
* **GitHub (no local setup):** Actions → *Build Windows installer* → Run workflow. Download `NetMap-Setup` from the run's artifacts. Pushing a tag `v1.0.0` also attaches it to a release.
* **Locally:** install Python 3.10+ and Inno Setup 6, then run `build_windows.bat` → `dist\NetMap-Setup.exe`
  (`dist\NetMap\NetMap.exe` is the portable build).

## Linux
`chmod +x install.sh && sudo ./install.sh` — see `Uninstall_command.txt` to remove.

## Security notes
* The API has no login. The desktop app therefore binds to localhost only, rejects foreign `Host` headers (DNS rebinding) and cross-origin writes / WebSockets (CSRF). The Linux service keeps `0.0.0.0` — put it behind a firewall or VPN.
* Scanning is limited to private ranges you configure. Scan only networks you are authorised to scan.
