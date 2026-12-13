"""Platform layer: everything that differs between Linux and Windows lives here, so main.py stays portable.

Windows needs no admin rights and no extra tools for the basics:
  * ICMP      -> iphlpapi.IcmpSendEcho through ctypes (no process spawn, no raw socket)
  * ARP table -> `arp -a`
  * interfaces / gateway -> psutil + `route print`
Nmap (+Npcap) and net-snmp are optional upgrades; without them the app runs in "lite mode".
"""
from __future__ import annotations

import asyncio, ipaddress, os, re, shutil, socket, struct, subprocess, sys, time

IS_WIN = os.name == "nt"
NOWIN = 0x08000000 if IS_WIN else 0  # CREATE_NO_WINDOW: never flash a console window
DIAG: dict = {}  # last ICMP diagnostics (Win32 error / reply status), used by tests and the System tab


def oem_encoding() -> str:
    if not IS_WIN:
        return "utf-8"
    try:
        import ctypes
        return f"cp{ctypes.windll.kernel32.GetOEMCP()}"
    except Exception:
        return "cp437"


def decode(b: bytes) -> str:
    return b.decode(oem_encoding() if IS_WIN else "utf-8", errors="replace")


def find_tool(name: str) -> str | None:
    """PATH first, then the usual Windows install folders (Nmap's installer does not always touch PATH)."""
    p = shutil.which(name)
    if p or not IS_WIN:
        return p
    roots = [os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), os.environ.get("LOCALAPPDATA")]
    for sub in {"nmap": ["Nmap"], "snmpwalk": ["usr\\bin", "net-snmp\\bin"]}.get(name, []):
        for r in filter(None, roots):
            c = os.path.join(r, sub, name + ".exe")
            if os.path.isfile(c):
                return c
    return None


# ---------------------------------------------------------------- interfaces
def interfaces() -> list[dict]:
    """[{ifname, mac, addrs:[(ip, prefixlen)]}] for every up IPv4 interface (psutil; used on Windows)."""
    import psutil
    st = psutil.net_if_stats()
    out = []
    for name, addrs in psutil.net_if_addrs().items():
        if name in st and not st[name].isup:
            continue
        mac, v4 = "", []
        for a in addrs:
            if a.family == psutil.AF_LINK:
                mac = a.address.replace("-", ":").lower()
            elif a.family == socket.AF_INET and a.netmask:
                v4.append((a.address, ipaddress.IPv4Network(f"0.0.0.0/{a.netmask}").prefixlen))
        v4 = [x for x in v4 if not x[0].startswith("169.254.") and not x[0].startswith("127.")]
        if v4:
            out.append({"ifname": name, "mac": mac, "addrs": v4})
    return out


def _route_print() -> str:
    try:
        return decode(subprocess.run(["route", "print", "-4"], capture_output=True, timeout=6, creationflags=NOWIN).stdout)
    except Exception:
        return ""


def default_gateway() -> str | None:
    best = None
    for m in re.finditer(r"^\s*0\.0\.0\.0\s+0\.0\.0\.0\s+(\d+\.\d+\.\d+\.\d+)\s+\S+\s+(\d+)", _route_print(), re.M):
        if best is None or int(m[2]) < best[0]:
            best = (int(m[2]), m[1])
    return best[1] if best else None


# ---------------------------------------------------------------- ICMP (no admin, no subprocess)
def _icmp_blocking(ip: str, timeout_ms: int):
    import ctypes
    from ctypes import wintypes

    class OPT(ctypes.Structure):
        _fields_ = [("Ttl", ctypes.c_ubyte), ("Tos", ctypes.c_ubyte), ("Flags", ctypes.c_ubyte),
                    ("OptionsSize", ctypes.c_ubyte), ("OptionsData", ctypes.c_void_p)]

    class REPLY(ctypes.Structure):
        _fields_ = [("Address", wintypes.DWORD), ("Status", wintypes.DWORD), ("RoundTripTime", wintypes.DWORD),
                    ("DataSize", wintypes.WORD), ("Reserved", wintypes.WORD), ("Data", ctypes.c_void_p), ("Options", OPT)]

    lib = ctypes.WinDLL("iphlpapi", use_last_error=True)
    lib.IcmpCreateFile.restype = wintypes.HANDLE
    lib.IcmpCreateFile.argtypes = []
    lib.IcmpCloseHandle.argtypes = [wintypes.HANDLE]
    lib.IcmpSendEcho.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.WORD, ctypes.c_void_p,
                                 ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD]
    lib.IcmpSendEcho.restype = wintypes.DWORD
    DIAG.clear()
    h = lib.IcmpCreateFile()
    if h in (None, -1, ctypes.c_void_p(-1).value):
        DIAG["err"] = f"IcmpCreateFile failed: {ctypes.get_last_error()}"
        return None
    try:
        payload = b"netmap-probe-0123456789"
        buf = ctypes.create_string_buffer(ctypes.sizeof(REPLY) + len(payload) + 64)
        dest = struct.unpack("<L", socket.inet_aton(ip))[0]
        t0 = time.perf_counter()
        n = lib.IcmpSendEcho(h, dest, payload, len(payload), None, buf, len(buf), timeout_ms)
        if not n:
            DIAG["err"] = ctypes.get_last_error()  # 11010 = request timed out
            return None
        r = REPLY.from_buffer(buf)
        DIAG["status"] = r.Status
        if r.Status != 0:  # 0 = IP_SUCCESS; TTL expired / unreachable are not "alive"
            return None
        rtt = max(0.1, float(r.RoundTripTime) or (time.perf_counter() - t0) * 1000)
        return rtt, int(r.Options.Ttl)
    finally:
        lib.IcmpCloseHandle(h)


async def icmp(ip: str, timeout_ms: int = 1000):
    """-> (rtt_ms, ttl) or None."""
    try:
        return await asyncio.to_thread(_icmp_blocking, ip, timeout_ms)
    except Exception as e:
        DIAG["exception"] = repr(e)
        return None


# ---------------------------------------------------------------- ARP table
def parse_arp(text: str) -> dict[str, str]:
    """`arp -a` (Windows) -> {ip: mac}. Multicast/broadcast rows are dropped."""
    out = {}
    for m in re.finditer(r"(\d+\.\d+\.\d+\.\d+)\s+([0-9a-fA-F]{2}(?:[-:][0-9a-fA-F]{2}){5})\s+(\w+)", text):
        mac = m[2].replace("-", ":").lower()
        if mac == "ff:ff:ff:ff:ff:ff" or mac.startswith("01:00:5e"):
            continue
        out[m[1]] = mac
    return out


async def arp_table() -> dict[str, str]:
    try:
        p = await asyncio.create_subprocess_exec("arp", "-a", stdout=-1, stderr=-3, creationflags=NOWIN)
        o, _ = await asyncio.wait_for(p.communicate(), 8)
        return parse_arp(decode(o))
    except Exception:
        return {}


# ---------------------------------------------------------------- lite discovery & port scan (no nmap)
async def ping_sweep(net: str, conc: int = 128) -> list[str]:
    if "/" in net:
        hosts = [str(h) for h in ipaddress.ip_network(net, strict=False).hosts()][:1024]
    else:  # "a.b.c.lo-hi"
        pre, _, rng = net.rpartition("."); lo, _, hi = rng.partition("-")
        hosts = [f"{pre}.{k}" for k in range(int(lo), int(hi or lo) + 1)]
    sem = asyncio.Semaphore(conc)

    async def one(h):
        async with sem:
            r = await icmp(h, 700)
            if r is None:  # firewalled hosts: a TCP RST/accept on a common port also proves life
                for p in (445, 80, 443, 22):
                    try:
                        _, w = await asyncio.wait_for(asyncio.open_connection(h, p), .35)
                        w.close(); return h
                    except ConnectionRefusedError:
                        return h
                    except Exception:
                        pass
                return None
            return h
    return [h for h in await asyncio.gather(*[one(h) for h in hosts]) if h]


TOP_PORTS = (21, 22, 23, 25, 53, 80, 81, 110, 111, 135, 139, 143, 161, 389, 443, 445, 515, 554, 631, 993, 1883, 1900,
             2049, 3000, 3306, 3389, 5000, 5001, 5353, 5432, 5900, 6379, 7547, 8000, 8008, 8080, 8081, 8443, 8554, 8888,
             9000, 9100, 37777, 62078)
SERVICE = {21: "ftp", 22: "ssh", 23: "telnet", 25: "smtp", 53: "domain", 80: "http", 135: "msrpc", 139: "netbios-ssn",
           161: "snmp", 389: "ldap", 443: "https", 445: "microsoft-ds", 515: "printer", 554: "rtsp", 631: "ipp",
           1883: "mqtt", 3306: "mysql", 3389: "ms-wbt-server", 5900: "vnc", 8080: "http-proxy", 8443: "https-alt",
           9100: "jetdirect", 37777: "dahua-dvr", 62078: "iphone-sync"}


async def port_scan(ip: str, ports=TOP_PORTS, timeout: float = .6, conc: int = 64) -> list[dict]:
    sem = asyncio.Semaphore(conc)

    async def one(p):
        async with sem:
            try:
                _, w = await asyncio.wait_for(asyncio.open_connection(ip, p), timeout)
                w.close(); return p
            except Exception:
                return None
    return [{"port": p, "proto": "tcp", "service": SERVICE.get(p, ""), "version": ""}
            for p in await asyncio.gather(*[one(p) for p in ports]) if p]


async def netbios_name(ip: str) -> str | None:
    """NetBIOS node-status query (UDP 137): the Windows computer name, no nmap needed."""
    q = b"\x13\x37\x00\x00\x00\x01\x00\x00\x00\x00\x00\x00\x20CKAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA\x00\x00\x21\x00\x01"

    def go():
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(1.2)
        try:
            s.sendto(q, (ip, 137)); d, _ = s.recvfrom(1024)
            if len(d) > 57 and d[56] > 0:
                return d[57:72].decode("ascii", "ignore").strip() or None
        except Exception:
            return None
        finally:
            s.close()
    return await asyncio.to_thread(go)


# ---------------------------------------------------------------- vendor from MAC (offline Wireshark OUI list)
_P = [None]


def vendor(mac: str | None) -> str | None:
    if not mac:
        return None
    try:
        if _P[0] is None:
            from manuf import manuf
            _P[0] = manuf.MacParser()
        return _P[0].get_manuf_long(mac) or _P[0].get_manuf(mac)
    except Exception:
        return None
