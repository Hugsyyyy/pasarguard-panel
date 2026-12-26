"""Select the outbound schema without changing the configured subscription format."""

import re

from app.models.settings import ConfigFormat

# v2rayNG 2.4.8 switched to Xray 26.12.22, which rejects settings.vnext.
_NG = re.compile(r"^v2rayNG(?:[/ -]+v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})(?![\d.]))?", re.IGNORECASE)
_CORE = re.compile(r"\bXray(?:-core)?[/ ]+v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})(?![\d.])", re.IGNORECASE)


def uses_flat_outbounds(target: ConfigFormat, user_agent: str) -> bool:
    """Only opt in on a known core or client version, preserving legacy JSON otherwise."""
    if target != ConfigFormat.xray:
        return False

    core = _CORE.search(user_agent)
    if core:
        return tuple(map(int, core.groups())) >= (26, 12, 22)

    client = _NG.match(user_agent)
    return bool(client and client.group(1) and tuple(map(int, client.groups())) >= (2, 4, 8))
