"""One method per API endpoint. Standard library only."""
from __future__ import annotations

import json
import os
from typing import Any, Optional
from urllib.error import HTTPError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

BASE_URL = "https://proxies.vision"


class ProxiesVisionError(Exception):
    """The API refused a request. `status` is the HTTP status, `detail` the reason."""

    def __init__(self, status: int, detail: str):
        super().__init__(f"{status}: {detail}")
        self.status = status
        self.detail = detail


class _NoRedirect(HTTPRedirectHandler):
    """urllib would carry the API key along to wherever a redirect points."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


class ProxiesVision:
    """Client for one API key. Reads `PV_API_KEY` when no key is passed.

    Nothing is retried: a purchase that timed out may have gone through, so
    look at `payments()` before you send it again.
    """

    def __init__(self, api_key: Optional[str] = None, *, base_url: str = BASE_URL, timeout: float = 30):
        key = (api_key or os.environ.get("PV_API_KEY") or "").strip()
        if not key:
            raise ValueError("Pass an API key or set PV_API_KEY. Create one at https://proxies.vision/dashboard/api-keys")
        url = urlsplit(base_url)
        if url.scheme != "https" and url.hostname not in ("localhost", "127.0.0.1"):
            raise ValueError("base_url must use https")
        self._key = key
        self._base = base_url.rstrip("/")
        self._timeout = timeout
        self._opener = build_opener(_NoRedirect)
        self.reseller = Reseller(self)

    def __repr__(self) -> str:
        return f"ProxiesVision(base_url={self._base!r})"  # never the key

    # Account

    def account(self) -> dict:
        """Balance and bandwidth of the account, as the API returns it."""
        return self._request("GET", "/api/dashboard/overview")

    def gb_left(self) -> float:
        """GB you can still use."""
        a = self.account()
        return max(0.0, float(a.get("upstream_bandwidth_gb") or 0) - float(a.get("upstream_used_gb") or 0))

    def usage(self, days: int = 30) -> dict:
        """GB used per day."""
        return self._request("GET", "/api/dashboard/usage", query={"days": days})

    def credentials(self) -> dict:
        """Host, ports, username and password of your proxy login."""
        return self._request("GET", "/api/dashboard/credentials")

    # Proxies

    def locations(self) -> list:
        """Countries with their cities."""
        return self._request("GET", "/api/proxies/countries")

    def generate(
        self,
        count: int = 1,
        *,
        country: Optional[str] = None,
        city: Optional[str] = None,
        state: Optional[str] = None,
        zip_code: Optional[str] = None,
        asn: Optional[str] = None,
        sticky_minutes: Optional[int] = None,
        protocol: str = "http",
    ) -> list:
        """Ready proxy URLs. Rotating by default; `sticky_minutes` (3 to 1440)
        gives every URL its own IP for that long. Everything else needs a
        `country`; use either a city, a state or a ZIP code."""
        body: dict = {
            "count": count,
            "protocol": protocol,
            "session_type": "rotating" if sticky_minutes is None else "sticky",
        }
        if sticky_minutes is not None:
            body["session_minutes"] = sticky_minutes
        for name, value in (("country", country), ("city", city), ("state", state), ("zip", zip_code), ("asn", asn)):
            if value is not None:
                body[name] = str(value)
        return self._request("POST", "/api/proxies/generate", body)["proxies"]

    # Billing

    def buy_gb(self, gb: int, *, coupon: Optional[str] = None) -> dict:
        """Buy bandwidth from your balance at $1 per GB. Spends money."""
        return self._buy("/api/dashboard/buy-gb", gb, coupon)

    def create_topup(self, usd: float, currency: str = "USDT_TRC20") -> dict:
        """A crypto invoice that adds USD to your balance once it's paid."""
        return self._request(
            "POST", "/api/payments/invoice", {"usd_amount": usd, "currency": currency, "order_type": "balance_topup"}
        )

    def invoice(self, ref: str) -> dict:
        """One invoice; `status` is "confirmed" once it's paid."""
        return self._request("GET", f"/api/payments/invoice/{quote(str(ref), safe='')}")

    def payments(self) -> list:
        """Purchases and top-ups."""
        return self._request("GET", "/api/payments/history")

    def _buy(self, path: str, gb: int, coupon: Optional[str]) -> dict:
        body: dict = {"gb_amount": gb}
        if coupon:
            body["coupon_code"] = coupon
        return self._request("POST", path, body)

    def _request(self, method: str, path: str, body: Optional[dict] = None, query: Optional[dict] = None) -> Any:
        url = self._base + path + (f"?{urlencode(query)}" if query else "")
        headers = {
            "Authorization": f"Bearer {self._key}",
            "Accept": "application/json",
            "User-Agent": "proxies-vision-python/0.1.0",
        }
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        try:
            with self._opener.open(Request(url, data=data, headers=headers, method=method), timeout=self._timeout) as r:
                raw = r.read()
        except HTTPError as exc:
            with exc:
                raise ProxiesVisionError(exc.code, _detail(exc.read(), exc.reason)) from None
        return json.loads(raw) if raw else None


class Reseller:
    """Sub-users of a reseller account: `client.reseller`."""

    def __init__(self, client: ProxiesVision):
        self._c = client

    def pool(self) -> dict:
        """Your pool. `gb_pool_available` is what you can still hand out."""
        return self._c._request("GET", "/api/reseller/overview")

    def buy_pool_gb(self, gb: int, *, coupon: Optional[str] = None) -> dict:
        """Add GB to your pool from your balance. Spends money."""
        return self._c._buy("/api/dashboard/buy-pool-gb", gb, coupon)

    def sub_users(self) -> list:
        """All sub-users, without their passwords."""
        return self._c._request("GET", "/api/reseller/sub-users")

    def sub_user(self, sub_user_id: int) -> dict:
        """One sub-user with its password."""
        return self._c._request("GET", f"/api/reseller/sub-users/{int(sub_user_id)}")

    def create_sub_user(self, label: str, gb: float) -> dict:
        """A new proxy login with `gb` GB from your pool. They leave the pool for good."""
        return self._c._request("POST", "/api/reseller/sub-users", {"label": label, "gb_allocated": gb})

    def add_gb(self, sub_user_id: int, gb: float) -> dict:
        """Give a sub-user more GB from your pool. The login stays the same."""
        return self._c._request("POST", f"/api/reseller/sub-users/{int(sub_user_id)}/add-gb", {"gb": gb})

    def deactivate(self, sub_user_id: int) -> None:
        """Turn a sub-user's login off. Its unused GB don't come back to your pool."""
        self._c._request("DELETE", f"/api/reseller/sub-users/{int(sub_user_id)}")


def _detail(raw: bytes, fallback: str) -> str:
    try:
        detail = json.loads(raw)["detail"]
    except (ValueError, KeyError, TypeError):
        return str(fallback)
    if isinstance(detail, list):  # 422: one entry per bad field
        return "; ".join(f"{'.'.join(str(p) for p in e.get('loc', [])[1:])}: {e.get('msg')}" for e in detail)
    return str(detail)
