"""API tests of an unlimited basket volume (Pengu fork): «Unlimited» per basket, next to 0 = a real zero."""

from fastapi import status

from app.db.crud import pengu_baskets as crud
from tests.api import TestSession, client
from tests.api.helpers import delete_admin
from tests.api.test_pengu_baskets import GB, _admin_id, _charge, _operator, _run, _upstream_limit, _World


async def _set_limit(admin_id: int, basket_id: int, data_limit: int | None) -> None:
    async with TestSession() as db:
        await crud.set_basket_limit(db, admin_id, basket_id, data_limit)
        await db.commit()


def _by_id(body: dict) -> dict:
    return {b["basket_id"]: b for b in body["baskets"]}


def test_unlimited_basket_volume(access_token):
    world = _World(access_token)
    operator = _operator(access_token, GB)
    headers = world.headers
    try:
        world.make_baskets()
        name = operator["username"]
        base = f"/api/admin/by-username/{name}/baskets"
        client.post(f"{base}/enable", headers=headers)
        assert client.put(f"{base}/shared", headers=headers, json={"data_limit": 0}).status_code == 200

        r = client.put(f"{base}/{world.wg['id']}", headers=headers, json={"unlimited": True})
        assert r.status_code == status.HTTP_200_OK, r.text
        wg = _by_id(r.json())[world.wg["id"]]
        assert wg["data_limit"] is None
        assert wg["remaining"] is None
        assert wg["blocked"] is False

        # usage of the unlimited basket stays in it; Xray (0, shared 0) is cut, WireGuard is not
        admin_id = _run(_admin_id(name))
        _run(_charge(admin_id, {world.wg["id"]: 50 * GB}))
        state = client.get(base, headers=headers).json()
        by_id = _by_id(state)
        assert by_id[world.wg["id"]]["used_traffic"] == 50 * GB
        assert by_id[world.wg["id"]]["blocked"] is False
        assert by_id[world.xray["id"]]["blocked"] is True
        assert state["shared"]["used_traffic"] == 0

        # adding or taking back volume leaves an unlimited basket unlimited
        for amount in (5 * GB, -100 * GB):
            r = client.post(f"{base}/{world.wg['id']}/add", headers=headers, json={"bytes": amount})
            assert r.status_code == status.HTTP_200_OK, r.text
            assert _by_id(r.json())[world.wg["id"]]["data_limit"] is None

        overview = client.get("/api/pengu/baskets/admins", headers=headers).json()
        listed = next(a for a in overview["admins"] if a["username"] == name)
        assert _by_id(listed)[world.wg["id"]]["data_limit"] is None
        assert _by_id(listed)[world.wg["id"]]["remaining"] is None

        # back to a finite volume
        r = client.put(f"{base}/{world.wg['id']}", headers=headers, json={"data_limit": 500 * GB})
        wg = _by_id(r.json())[world.wg["id"]]
        assert wg["data_limit"] == 500 * GB
        assert wg["remaining"] == 450 * GB

        # older callers: a missing or null data_limit is still a zero volume for a basket
        for body in ({}, {"data_limit": None}):
            r = client.put(f"{base}/{world.wg['id']}", headers=headers, json=body)
            assert r.status_code == status.HTTP_200_OK, r.text
            wg = _by_id(r.json())[world.wg["id"]]
            assert wg["data_limit"] == 0
            assert wg["blocked"] is True  # nothing of its own and no shared volume

        # set_basket_limit itself: None = unlimited, negative refused
        _run(_set_limit(admin_id, world.xray["id"], None))
        assert _by_id(client.get(base, headers=headers).json())[world.xray["id"]]["data_limit"] is None
        r = client.put(f"{base}/{world.xray['id']}", headers=headers, json={"data_limit": -1})
        assert r.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

        # the shared volume: null is unlimited as before, and unlimited: true says the same
        r = client.put(f"{base}/shared", headers=headers, json={"data_limit": 2 * GB})
        assert r.json()["shared"]["data_limit"] == 2 * GB
        r = client.put(f"{base}/shared", headers=headers, json={"unlimited": True, "data_limit": 3 * GB})
        assert r.json()["shared"]["data_limit"] is None
        r = client.put(f"{base}/shared", headers=headers, json={"data_limit": 2 * GB})
        assert r.json()["shared"]["data_limit"] == 2 * GB

        # leaving basket mode: the unlimited Xray basket adds nothing (2 GB shared, WireGuard used up)
        r = client.delete(base, headers=headers)
        assert r.status_code == status.HTTP_200_OK, r.text
        used = client.get("/api/admins", params={"usernames": [name]}, headers=headers).json()["admins"][0][
            "used_traffic"
        ]
        assert _run(_upstream_limit(name)) == used + 2 * GB
    finally:
        delete_admin(access_token, operator["username"])
        world.cleanup(access_token)
