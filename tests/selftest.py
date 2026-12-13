"""Platform-independent checks that also run on the Windows CI runner."""
import asyncio, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["NETMAP_DATA"] = tempfile.mkdtemp()
import winsupport as W
import main  # noqa: F401  (opens DB, builds routes)

assert W.parse_arp("  192.168.1.1  3c-22-fb-11-22-33  dynamic\n  224.0.0.22  01-00-5e-00-00-16  static") == {"192.168.1.1": "3c:22:fb:11:22:33"}
assert "Apple" in (W.vendor("3c:22:fb:00:00:01") or "")
t, bad, total, trunc, _ = main.expand_targets("192.168.1.0/24, 10.0.0.1-20, nonsense")
assert total == 276 and bad == ["nonsense"], (total, bad)
assert main.classify("Hangzhou Hikvision Digital", "DS-2CD2143", [554, 80], "") == "camera"
assert main.classify("Synology", "", [], "") == "nas"
if W.IS_WIN:
    ifs = W.interfaces(); print("interfaces:", ifs)
    r = asyncio.run(W.icmp("127.0.0.1", 1000)); assert r and r[0] >= 0, r   # IcmpSendEcho works without admin
    print("gateway:", W.default_gateway())
print("selftest ok")
