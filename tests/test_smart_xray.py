import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.models.settings import ConfigFormat
from app.models.subscription import SubscriptionInboundData, TLSConfig, WebSocketTransportConfig
from app.subscription import config_cache, share
from app.subscription.xray import _flatten_outbound
from app.subscription.xray_client import uses_flat_outbounds


@pytest.mark.parametrize(
    ("agent", "flat"),
    [
        ("v2rayNG/1.9.46", False),
        ("v2rayNG/2.4.7", False),
        ("v2rayNG/2.4.8", True),
        ("v2rayNG/2.4.10 (Android)", True),
        ("v2rayNG/2.4.8 Xray/26.11.9", False),
        ("Happ/4.8.0", False),
        ("V2Box 10.2.1", False),
        ("InHive/2 Xray-core/v26.12.22", True),
    ],
)
def test_version_detection(agent, flat):
    assert uses_flat_outbounds(ConfigFormat.xray, agent) is flat


def test_unknown_clients_and_explicit_formats():
    for agent in ("", "v2rayNG", "v2rayNG/dev", "other"):
        assert not uses_flat_outbounds(ConfigFormat.xray, agent)
    for target in ConfigFormat:
        if target != ConfigFormat.xray:
            assert not uses_flat_outbounds(target, "v2rayNG/2.4.8")


@pytest.mark.asyncio
async def test_cached_xray_templates_are_isolated(monkeypatch):
    user = SimpleNamespace(id=703, inbounds=["tag"], status="active", data_limit=None, expire=None)
    client = {
        "USER_AGENT_TEMPLATE": None,
        "GRPC_USER_AGENT_TEMPLATE": None,
        "XRAY_SUBSCRIPTION_TEMPLATE": '{"outbounds":[]}',
    }
    override = '{"outbounds":[{"protocol":"freedom","tag":"direct"}],"dns":{"servers":["1.1.1.1"]}}'
    monkeypatch.setattr(share, "subscription_client_templates", AsyncMock(return_value=client))
    monkeypatch.setattr(share, "subscription_xray_templates", AsyncMock(return_value={6: override}))
    monkeypatch.setattr(share, "subscription_settings", AsyncMock(return_value=SimpleNamespace(custom_variables=[])))
    monkeypatch.setattr(share, "get_effective_custom_variables", lambda *_: [])
    monkeypatch.setattr(share, "setup_format_variables", lambda *_: {})
    inbound = SubscriptionInboundData(
        remark="demo",
        inbound_tag="tag",
        protocol="vless",
        address=["test.example"],
        port=[443],
        network="ws",
        tls_config=TLSConfig(tls="tls", sni=["test.example"]),
        transport_config=WebSocketTransportConfig(path="/test", host=["test.example"]),
        priority=0,
    )
    uid = "00000000-0000-4000-8000-000000000001"

    async def render(user, variables, builder, templates, **options):
        data, settings = await share.process_host(inbound, {}, ["tag"], {"vless": {"id": uid}})
        builder.add("demo", "test.example", data, settings, options["xray_template_overrides"][6])
        return builder.render()

    monkeypatch.setattr(share, "process_inbounds_and_tags", render)
    config_cache.clear_sub_config_cache()
    try:
        for fmt in ("xray", "xray_flat", "xray", "xray_flat"):
            doc = json.loads(await share.generate_subscription(user, fmt, False))[0]
            assert doc["dns"] == {"servers": ["1.1.1.1"]}
            proxy, direct = doc["outbounds"]
            assert direct["tag"] == "direct"
            assert proxy["streamSettings"]["wsSettings"]["path"] == "/test"
            settings = proxy["settings"]
            if fmt == "xray_flat":
                assert "vnext" not in settings
                assert (settings["address"], settings["port"], settings["id"]) == ("test.example", 443, uid)
            else:
                assert settings["vnext"][0]["users"][0]["id"] == uid
    finally:
        config_cache.clear_sub_config_cache()


@pytest.mark.parametrize("protocol", ["vless", "vmess", "trojan", "shadowsocks", "http", "socks"])
def test_flat_outbound_keeps_template_and_stream_settings(protocol):
    endpoint = {"address": "test.example", "port": 443}
    field = "servers"
    if protocol in ("vless", "vmess"):
        field = "vnext"
        account = {"id": "test"}
        endpoint["users"] = [{**account, "alterId": 0} if protocol == "vmess" else account]
    elif protocol in ("http", "socks"):
        account = {"user": "test", "pass": "example"}
        endpoint["users"] = [account]
    else:
        account = {"password": "example"}
        endpoint.update(account)
    original = {
        "tag": "proxy",
        "protocol": protocol,
        "settings": {field: [endpoint]},
        "streamSettings": {"network": "ws"},
    }
    snapshot = json.dumps(original)
    result = _flatten_outbound(original)
    assert result["settings"] == {"address": "test.example", "port": 443, **account}
    assert result["streamSettings"] == original["streamSettings"]
    assert json.dumps(original) == snapshot
    assert _flatten_outbound(result) == result


@pytest.mark.parametrize("protocol", ["wireguard", "hysteria", "masque", "freedom", "blackhole"])
def test_other_outbounds_unchanged(protocol):
    outbound = {"protocol": protocol, "settings": {"address": "test.example", "port": 443}}
    assert _flatten_outbound(outbound) == outbound
