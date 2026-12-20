# Proxies.Vision for Python

Python client for the [Proxies.Vision](https://proxies.vision/?utm_source=github&utm_medium=sdk&utm_campaign=python) API. Build residential proxy lists, check and buy bandwidth, and run your own proxy shop with sub-users.

No dependencies. Python 3.10 or newer.

## Install

```bash
pip install git+https://github.com/proxies-vision/proxies-vision-python
```

Create an API key under [Dashboard → API keys](https://proxies.vision/dashboard/api-keys?utm_source=github&utm_medium=sdk&utm_campaign=python) (open after your first purchase, from $1) and set it:

```bash
export PV_API_KEY="pv_..."
```

## Proxy lists

```python
from proxies_vision import ProxiesVision

pv = ProxiesVision()  # reads PV_API_KEY

pv.generate(country="DE")                           # a new IP on every connection
pv.generate(10, country="US", city="New York")      # ten URLs in one city
pv.generate(5, country="US", sticky_minutes=30)     # five IPs, each kept for 30 minutes
pv.generate(country="US", state="Texas")            # one state
pv.generate(country="US", zip_code="10001")         # one ZIP code
pv.generate(country="DE", asn=3320)                 # one network
pv.generate(country="FR", protocol="socks5")
```

Every entry is a ready proxy URL:

```python
import requests

proxy = pv.generate(country="DE")[0]
requests.get("https://ipinfo.io/json", proxies={"http": proxy, "https": proxy})
```

## Bandwidth and payments

```python
pv.gb_left()            # 12.4
pv.usage(days=7)        # GB per day
pv.buy_gb(10)           # $10 from your balance

invoice = pv.create_topup(25, "BTC")
print(invoice["pay_amount"], invoice["pay_address"])
pv.invoice(invoice["ref"])["status"]   # "confirmed" once it's paid
```

## Reseller

For accounts with the [reseller portal](https://proxies.vision/reseller?utm_source=github&utm_medium=sdk&utm_campaign=python). Each sub-user is a proxy login of its own with a GB limit.

```python
pv.reseller.pool()["gb_pool_available"]

login = pv.reseller.create_sub_user("customer-1042", gb=5)
print(login["proxy_host"], login["proxy_port"], login["proxy_user"], login["proxy_pass"])

pv.reseller.add_gb(login["id"], 5)      # same login, more GB
pv.reseller.deactivate(login["id"])     # login stops working
```

GB you give to a sub-user leave your pool for good, so start small and add more when it's needed.

## Errors

```python
from proxies_vision import ProxiesVisionError

try:
    pv.buy_gb(100)
except ProxiesVisionError as e:
    print(e.status, e.detail)   # 402 Insufficient balance. ...
```

All codes are in the [docs](https://proxies.vision/docs/errors). Nothing is retried for you: if a purchase times out, look at `pv.payments()` before you send it again.

## More

[API reference](https://proxies.vision/docs/api-reference/introduction) · [Node.js client](https://github.com/proxies-vision/proxies-vision-node) · [Examples in other languages](https://github.com/proxies-vision/examples) · [proxy-probe](https://github.com/proxies-vision/proxy-probe)

MIT
