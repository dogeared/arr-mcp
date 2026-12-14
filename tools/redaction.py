"""Final tool output filtering. Never modify an upstream object used for a PUT."""
import os
import re
from urllib.parse import quote, quote_plus

from pydantic import BaseModel

import config


_SECRET_ENV = re.compile(r"_(API_KEY|PASSWORD|TOKEN)$")


def _secrets():
    values = {client.key for client in config.ALL_SERVICES.values() if client}
    values.add(config.MCP_AUTH_TOKEN)
    # Named instances and optional integrations read their credentials straight
    # from the environment, so mask every *_API_KEY, *_PASSWORD and *_TOKEN too.
    values.update(v.strip() for k, v in os.environ.items() if _SECRET_ENV.search(k))
    return sorted({form for value in values if value
                   for form in (value, quote(value, safe=""), quote_plus(value))}, key=len, reverse=True)


def _clean(value, secrets):
    if isinstance(value, str):
        for secret in secrets:
            if len(secret) >= 8 or value == secret:
                value = value.replace(secret, "<redacted>")
        return value
    if isinstance(value, BaseModel):
        return _clean(value.model_dump(), secrets)
    if isinstance(value, (list, tuple, set)):
        return [_clean(item, secrets) for item in value]
    if isinstance(value, dict):
        def sensitive(name):
            field = re.sub("[^a-z0-9]", "", str(name).lower())
            return field in {"apikey", "xapikey", "accesstoken", "refreshtoken", "password",
                             "authorization", "cookie", "passkey", "xembytoken", "token",
                             "secret", "apitoken", "clientsecret", "privatekey"}

        out = {}
        for key, item in value.items():
            mask = sensitive(key) or (key == "value" and sensitive(value.get("name")))
            out[_clean(key, secrets)] = "<redacted>" if mask else _clean(item, secrets)
        return out
    return value
