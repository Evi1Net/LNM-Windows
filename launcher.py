"""NetMap desktop launcher (Windows). Starts the local server, shows a tray icon and opens the UI in an app window.

  NetMap.exe              start (or just open the window if NetMap already runs)
  NetMap.exe --background start silently (used by "Start with Windows"): tray icon only
  NetMap.exe --no-tray    server only (testing / headless)
"""
from __future__ import annotations

import json, os, socket, sys, threading, time, urllib.request, webbrowser

APP = "NetMap"
BASE = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__))
IS_WIN = os.name == "nt"
DATA = os.environ.get("NETMAP_DATA") or os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~/.config"), APP)
os.makedirs(DATA, exist_ok=True)
os.environ.update(NETMAP_DATA=DATA, NETMAP_HOST="127.0.0.1", NETMAP_STRICT_HOST="1")
PORT0 = int(os.environ.get("NETMAP_PORT", "8787"))


def _redirect_logs():
    """A windowed exe has no stdout/stderr; uvicorn and print() would crash on None."""
    try:
        if os.path.exists(DATA + "/netmap.log") and os.path.getsize(DATA + "/netmap.log") > 1_000_000:
            os.replace(DATA + "/netmap.log", DATA + "/netmap.old.log")
        f = open(DATA + "/netmap.log", "a", buffering=1, encoding="utf-8")
        sys.stdout = sys.stderr = f
    except OSError:
        pass


def running_port() -> int | None:
    """Port of an already running NetMap instance (answers /api/health with a 'devices' field)."""
    for p in range(PORT0, PORT0 + 10):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{p}/api/health", timeout=.8) as r:
                if "devices" in json.loads(r.read()):
                    return p
        except Exception:
            continue
    return None


def free_port() -> int:
    for p in range(PORT0, PORT0 + 10):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    raise SystemExit("no free port between %d and %d" % (PORT0, PORT0 + 9))


def open_ui(port: int):
    """Edge/Chrome in --app mode = a chromeless window that feels like a desktop app; default browser otherwise."""
    url = f"http://127.0.0.1:{port}/"
    if IS_WIN:
        pf = [os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")]
        for sub in ("Microsoft\\Edge\\Application\\msedge.exe", "Google\\Chrome\\Application\\chrome.exe"):
            for r in filter(None, pf):
                exe = os.path.join(r, sub)
                if os.path.isfile(exe):
                    import subprocess
                    subprocess.Popen([exe, f"--app={url}", "--window-size=1440,900"], creationflags=0x08000000)
                    return
    webbrowser.open(url)


# ---------------------------------------------------------------- autostart (HKCU, no admin)
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def autostart_enabled() -> bool:
    if not IS_WIN:
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP)
            return True
    except OSError:
        return False


def set_autostart(on: bool):
    if not IS_WIN:
        return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, APP, 0, winreg.REG_SZ, f'"{sys.executable}" --background')
        else:
            try:
                winreg.DeleteValue(k, APP)
            except OSError:
                pass


# ---------------------------------------------------------------- server
def serve(port: int):
    import uvicorn
    import main  # the FastAPI app (module-level code opens the database in DATA)
    cfg = uvicorn.Config(main.app, host="127.0.0.1", port=port, log_config=None, log_level="warning")
    uvicorn.Server(cfg).run()


def wait_ready(port: int, t: float = 25) -> bool:
    end = time.time() + t
    while time.time() < end:
        if running_port() == port:
            return True
        time.sleep(.25)
    return False


def tray(port: int):
    import pystray
    from PIL import Image
    img = Image.open(os.path.join(BASE, "assets", "netmap.png"))

    def toggle_auto(icon, item):
        set_autostart(not autostart_enabled())

    def quit_(icon, item):
        icon.stop()
        os._exit(0)  # daemon server thread dies with the process; SQLite commits after every cycle

    menu = pystray.Menu(
        pystray.MenuItem("Open NetMap", lambda i, it: open_ui(port), default=True),
        pystray.MenuItem("Start with Windows", toggle_auto, checked=lambda it: autostart_enabled(), visible=IS_WIN),
        pystray.MenuItem("Open data folder", lambda i, it: os.startfile(DATA) if IS_WIN else None),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit", quit_))
    pystray.Icon(APP, img, f"{APP} - http://127.0.0.1:{port}", menu).run()


def main():
    args = set(sys.argv[1:])
    if (p := running_port()):  # single instance: just bring a window up
        if "--background" not in args:
            open_ui(p)
        return
    _redirect_logs()
    port = free_port()
    threading.Thread(target=serve, args=(port,), daemon=True).start()
    ok = wait_ready(port)
    if not ok:
        print("server did not start; see log above", flush=True)
    elif "--background" not in args:
        open_ui(port)
    if "--no-tray" in args:
        while True:
            time.sleep(3600)
    try:
        tray(port)
    except Exception as e:  # no tray support: keep serving, the window/browser still works
        print("tray unavailable:", e, flush=True)
        while True:
            time.sleep(3600)


if __name__ == "__main__":
    main()
