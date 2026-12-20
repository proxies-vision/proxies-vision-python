"""Fetch a page through five German IPs. Needs PV_API_KEY and `pip install requests`."""
import requests

from proxies_vision import ProxiesVision

pv = ProxiesVision()
for proxy in pv.generate(5, country="DE", sticky_minutes=10):
    r = requests.get("https://ipinfo.io/json", proxies={"http": proxy, "https": proxy}, timeout=30)
    print(r.json()["ip"], r.json().get("city"))
