from dataclasses import dataclass
from datetime import datetime, timedelta
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from packages.shared.upstox_config import isolated_configuration

CALLBACK = "/api/upstox/oauth/callback"
AUTH_URL = "https://api.upstox.com/v2/login/authorization/dialog"
IST = ZoneInfo("Asia/Kolkata")


class ExchangeFailed(RuntimeError):
    pass


@dataclass(frozen=True)
class OAuthConfig:
    client_id: str
    secret: str
    redirect: str

    def authorize(self, state: str) -> str:
        return AUTH_URL + "?" + urlencode({
            "client_id": self.client_id, "redirect_uri": self.redirect,
            "response_type": "code", "state": state,
        })

    def exchange(self, code: str) -> str:
        import upstox_client as sdk
        from urllib3.util import Retry

        config = isolated_configuration(sdk, sandbox=False)
        if config.host != "https://api.upstox.com" or not config.verify_ssl:
            raise ExchangeFailed
        client = sdk.ApiClient(config)
        client.rest_client.pool_manager.connection_pool_kw["retries"] = Retry(total=0, redirect=0)
        try:
            token = sdk.LoginApi(client).token(
                "2.0", code=code, client_id=self.client_id, client_secret=self.secret,
                redirect_uri=self.redirect, grant_type="authorization_code", _request_timeout=(3, 10),
            ).access_token
        except Exception:
            raise ExchangeFailed from None
        if not isinstance(token, str) or not token or any(c.isspace() for c in token):
            raise ExchangeFailed
        return token


def expiration(when: datetime) -> datetime:
    local = when.astimezone(IST)
    cutoff = local.replace(hour=3, minute=30, second=0, microsecond=0)
    return cutoff if local < cutoff else cutoff + timedelta(days=1)


class RedactCallbackQuery:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"] == CALLBACK:
            request_scope = scope.copy()
            scope["query_string"] = b""
            await self.app(request_scope, receive, send)
            return
        await self.app(scope, receive, send)

