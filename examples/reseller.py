"""Give a customer a proxy login when they buy from you. Needs a reseller key in PV_API_KEY."""
from proxies_vision import ProxiesVision, ProxiesVisionError

pv = ProxiesVision()


def sell(customer: str, gb: float) -> dict:
    free = float(pv.reseller.pool()["gb_pool_available"])
    if gb > free:
        raise RuntimeError(f"Only {free} GB left in the pool, top it up first")
    return pv.reseller.create_sub_user(customer, gb)


try:
    login = sell("customer-1042", 5)
    print(f"{login['proxy_host']}:{login['proxy_port']}:{login['proxy_user']}:{login['proxy_pass']}")
except ProxiesVisionError as e:
    print(e.status, e.detail)
