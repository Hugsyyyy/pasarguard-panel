"""Pengu fork: users over their data limit are limited in the usage-recording tick (app/jobs/pengu_limit_now.py)."""

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.db import base
from app.db.models import Admin, AdminRole, NextPlan, User, UserStatus
from app.jobs import pengu_limit_now, review_users
from app.node import sync as node_sync

MB = 1024 * 1024


@pytest.fixture
async def db_session():
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(base.Base.metadata.create_all)
    factory = async_sessionmaker(bind=engine, expire_on_commit=False)
    async with factory() as session:
        yield session
    await engine.dispose()


@pytest.fixture
def wired(db_session, monkeypatch):
    @asynccontextmanager
    async def get_db():
        yield db_session

    sync = AsyncMock()
    notify = AsyncMock()
    monkeypatch.setattr(pengu_limit_now, "GetDB", get_db)
    monkeypatch.setattr(node_sync, "sync_users", sync)
    monkeypatch.setattr(review_users, "_notify_status_change", notify)
    return sync, notify


async def _seed(db_session) -> dict[str, int]:
    role = AdminRole(name="r", is_owner=False, permissions={}, limits={}, features={}, access={})
    db_session.add(role)
    await db_session.flush()
    admin = Admin(username="reseller", hashed_password="x", role_id=role.id)
    db_session.add(admin)
    await db_session.flush()
    rows = {
        "over": User(username="over", status=UserStatus.active, data_limit=100 * MB, used_traffic=150 * MB),
        "exact": User(username="exact", status=UserStatus.active, data_limit=100 * MB, used_traffic=100 * MB),
        "under": User(username="under", status=UserStatus.active, data_limit=100 * MB, used_traffic=50 * MB),
        "unlimited": User(username="unlimited", status=UserStatus.active, data_limit=0, used_traffic=999 * MB),
        "no_limit": User(username="no_limit", status=UserStatus.active, data_limit=None, used_traffic=999 * MB),
        "already": User(username="already", status=UserStatus.limited, data_limit=100 * MB, used_traffic=150 * MB),
        "disabled": User(username="disabled", status=UserStatus.disabled, data_limit=100 * MB, used_traffic=150 * MB),
        "next_plan": User(username="next_plan", status=UserStatus.active, data_limit=100 * MB, used_traffic=150 * MB),
        "not_charged": User(
            username="not_charged", status=UserStatus.active, data_limit=100 * MB, used_traffic=150 * MB
        ),
    }
    db_session.add_all(rows.values())
    await db_session.flush()
    for u in rows.values():
        u.admin_id = admin.id
    db_session.add(NextPlan(user_id=rows["next_plan"].id, user_template_id=None, data_limit=10 * MB))
    await db_session.commit()
    return {name: u.id for name, u in rows.items()}


async def _status(db_session, user_id: int) -> UserStatus:
    return (await db_session.execute(select(User.status).where(User.id == user_id))).scalar_one()


async def test_limits_only_active_users_over_their_limit(db_session, wired):
    sync, notify = wired
    ids = await _seed(db_session)
    charged = [i for name, i in ids.items() if name != "not_charged"]

    assert await pengu_limit_now.limit_users_now(charged) == 2

    assert await _status(db_session, ids["over"]) == UserStatus.limited
    assert await _status(db_session, ids["exact"]) == UserStatus.limited
    for name in ("under", "unlimited", "no_limit", "next_plan", "not_charged"):
        assert await _status(db_session, ids[name]) == UserStatus.active, name
    assert await _status(db_session, ids["disabled"]) == UserStatus.disabled
    # only the users switched here go to the nodes and get a notification
    synced = {u.id for u in sync.await_args.args[0]}
    assert synced == {ids["over"], ids["exact"]}
    assert {c.args[0].id for c in notify.await_args_list} == {ids["over"], ids["exact"]}
    assert all(c.args[1] == UserStatus.limited for c in notify.await_args_list)
    last_change = (await db_session.execute(select(User.last_status_change).where(User.id == ids["over"]))).scalar_one()
    assert last_change is not None


async def test_a_second_tick_does_not_limit_or_notify_again(db_session, wired):
    sync, notify = wired
    ids = await _seed(db_session)
    assert await pengu_limit_now.limit_users_now(ids.values()) == 3  # over, exact, not_charged
    sync.reset_mock()
    notify.reset_mock()

    assert await pengu_limit_now.limit_users_now(ids.values()) == 0
    sync.assert_not_awaited()
    notify.assert_not_awaited()


async def test_nothing_to_do(db_session, wired):
    sync, notify = wired
    assert await pengu_limit_now.limit_users_now([]) == 0
    assert await pengu_limit_now.limit_users_now([123456]) == 0
    sync.assert_not_awaited()
    notify.assert_not_awaited()


async def test_large_batches_are_chunked(db_session, wired, monkeypatch):
    sync, _ = wired
    ids = await _seed(db_session)
    monkeypatch.setattr(pengu_limit_now, "CHUNK", 2)
    assert await pengu_limit_now.limit_users_now(ids.values()) == 3
    assert sum(len(c.args[0]) for c in sync.await_args_list) == 3


async def test_without_update_returning(db_session, wired, monkeypatch):
    """MySQL / MariaDB path: candidates first, then a guarded update."""
    sync, notify = wired
    ids = await _seed(db_session)
    monkeypatch.setattr(db_session.get_bind().dialect, "update_returning", False)
    charged = [i for name, i in ids.items() if name != "not_charged"]
    assert await pengu_limit_now.limit_users_now(charged) == 2
    assert {u.id for u in sync.await_args.args[0]} == {ids["over"], ids["exact"]}
    assert {c.args[0].id for c in notify.await_args_list} == {ids["over"], ids["exact"]}
    sync.reset_mock()
    notify.reset_mock()
    assert await pengu_limit_now.limit_users_now(charged) == 0
    notify.assert_not_awaited()
