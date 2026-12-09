"""pengu Xray builds (github.com/Hugsyyyy/Xray-core) on PasarGuard nodes.

A pengu release is tagged ``vX.Y.Z-pengu.N``: Xray ``vX.Y.Z`` plus our patches.
The node service (``pg-node-service``) only accepts ``vX.Y.Z`` for a core update,
and the node reads the running version from ``xray version`` as ``X.Y.Z``. So a
pengu build reports ``X.Y.(Z*1000+N)`` and the panel asks a node for one with the
same number; the pengu bridge on the node (``pengu-install.sh``) maps it back to
the tag and installs that release. Official versions pass through unchanged.
"""

import re

WIRE_FACTOR = 1000

_PENGU_TAG = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)-pengu\.(\d+)$")


def is_pengu_tag(version: str) -> bool:
    return bool(_PENGU_TAG.match(version or ""))


def to_node_version(version: str) -> str:
    """The version string to send to a node for ``version``.

    ``v26.10.31-pengu.2`` -> ``v26.10.31002``; anything else is returned as is.
    """
    match = _PENGU_TAG.match(version or "")
    if not match:
        return version
    major, minor, patch, release = (int(part) for part in match.groups())
    if patch >= WIRE_FACTOR or not 1 <= release < WIRE_FACTOR:
        raise ValueError(f"pengu version out of range: {version}")
    return f"v{major}.{minor}.{patch * WIRE_FACTOR + release}"
