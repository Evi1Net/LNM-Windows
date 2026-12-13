# PyInstaller spec: pyinstaller --noconfirm netmap.spec   (run on Windows)
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

hidden = (collect_submodules("uvicorn") + collect_submodules("websockets") + collect_submodules("pystray")
          + ["main", "fingerprint", "topology", "winsupport", "h11", "anyio._backends._asyncio", "psutil"])
datas = [("static", "static"), ("assets/netmap.png", "assets")] + collect_data_files("manuf")

a = Analysis(["launcher.py"], pathex=["."], datas=datas, hiddenimports=hidden,
             excludes=["tkinter", "matplotlib", "numpy", "pandas", "IPython", "pytest"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="NetMap", console=False,
          icon="assets/netmap.ico", version="version_info.txt")
coll = COLLECT(exe, a.binaries, a.datas, name="NetMap")
