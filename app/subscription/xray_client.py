"""Select the VLESS JSON schema without duplicating complete subscription rules."""

import re

from app.models.settings import ConfigFormat

# v2rayNG 2.4.8 switched to Xray 26.12.22, which rejects settings.vnext.
_NG = re.compile(r"^v2rayNG(?:[/ -]+v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})(?![\d.]))?", re.IGNORECASE)
_CORE = re.compile(r"\bXray(?:-core)?[/ ]+v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})(?![\d.])", re.IGNORECASE)


def subscription_variant(target: ConfigFormat, user_agent: str, *, explicit: bool = False) -> tuple[ConfigFormat, bool]:
    """Respect panel rules. Use link fallback only for unidentifiable automatic JSON clients."""
    if target != ConfigFormat.xray:
        return target, False

    core = _CORE.search(user_agent)
    if core:
        return target, tuple(map(int, core.groups())) >= (26, 12, 22)

    client = _NG.match(user_agent)
    if client and client.group(1):
        return target, tuple(map(int, client.groups())) >= (2, 4, 8)

    # Keep configured JSON clients on their existing format unless they report a newer core.
    if explicit or user_agent.lower().startswith(("happ", "streisand", "v2box", "inhive")):
        return target, False
    return ConfigFormat.links_base64, False
