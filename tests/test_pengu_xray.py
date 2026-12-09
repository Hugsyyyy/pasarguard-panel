"""Pengu fork: choosing a pengu Xray release (vX.Y.Z-pengu.N) in "Update Xray"."""

import pytest
from pydantic import ValidationError

from app.models.node import NodeCoreUpdate
from app.operation import OperatorType, node as node_operation_module
from app.operation.node import NodeOperation
from app.utils.pengu_xray import is_pengu_tag, to_node_version


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("v26.10.31-pengu.2", "v26.10.31002"),
        ("26.10.31-pengu.1", "v26.10.31001"),
        ("v26.11.9-pengu.12", "v26.11.9012"),
        ("v26.10.31", "v26.10.31"),
        ("latest", "latest"),
    ],
)
def test_to_node_version(version, expected):
    assert to_node_version(version) == expected


@pytest.mark.parametrize("version", ["v26.10.1000-pengu.1", "v26.10.31-pengu.0", "v26.10.31-pengu.1000"])
def test_to_node_version_refuses_numbers_that_do_not_round_trip(version):
    with pytest.raises(ValueError):
        to_node_version(version)


def test_is_pengu_tag():
    assert is_pengu_tag("v26.10.31-pengu.2")
    assert not is_pengu_tag("v26.10.31")
    assert not is_pengu_tag("v26.10.31002")


@pytest.mark.parametrize("version", ["v26.10.31-pengu.2", "26.10.31-pengu.2", "v25.8.31", "latest"])
def test_core_update_accepts_official_and_pengu_versions(version):
    assert NodeCoreUpdate(core_version=version).core_version.startswith(("v", "latest"))


@pytest.mark.parametrize("version", ["v26.10.31-pengu.0", "v26.10.31-beta", "v26.10.31-pengu.", "v26.10.31-pengu.1000"])
def test_core_update_refuses_other_suffixes(version):
    with pytest.raises(ValidationError):
        NodeCoreUpdate(core_version=version)


class _FakeResponse:
    def json(self):
        return {"detail": "ok"}


class _FakeNode:
    def __init__(self):
        self.sent = None

    async def update_core(self, payload):
        self.sent = payload
        return _FakeResponse()


@pytest.mark.parametrize(
    ("chosen", "sent"),
    [("v26.10.31-pengu.2", "v26.10.31002"), ("v26.11.9", "v26.11.9")],
)
async def test_update_core_sends_the_node_the_wire_version(monkeypatch, chosen, sent):
    fake = _FakeNode()

    async def get_node(node_id):
        return fake

    async def mark_reconnecting(self, db, node_id, node):
        return None

    monkeypatch.setattr(node_operation_module.node_manager, "get_node", get_node)
    monkeypatch.setattr(NodeOperation, "_mark_node_reconnecting_after_update", mark_reconnecting)

    result = await NodeOperation(OperatorType.API)._update_core_local(None, 1, NodeCoreUpdate(core_version=chosen))

    assert result == {"detail": "ok"}
    assert fake.sent == {"core_version": sent}
