"""Pengu fork: an unlimited basket volume (pengu_admin_baskets.data_limit NULL) and its migration pengu_0003."""

import importlib.util
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy.exc import IntegrityError

from app.core.pengu_baskets import NO_BASKET, Volume, blocked_baskets, charge

GB = 1024**3
XRAY, WG = 1, 2

MIGRATION = Path(__file__).resolve().parents[1] / "app/db/migrations/versions/pengu_0003_unlimited_basket_volume.py"


def test_usage_of_an_unlimited_basket_never_reaches_the_shared_volume():
    own = {WG: Volume(None, 900 * GB), XRAY: Volume(GB, 0)}
    own_inc, shared_inc = charge({WG: 500 * GB, XRAY: 2 * GB, NO_BASKET: GB}, own, Volume(10 * GB, 0))
    assert own_inc == {WG: 500 * GB, XRAY: GB}
    assert shared_inc == 2 * GB  # only Xray's overflow and the usage outside every basket


def test_an_unlimited_basket_is_never_cut_even_with_the_shared_volume_empty():
    own = {WG: Volume(None, 900 * GB), XRAY: Volume(GB, GB)}
    blocked, shared_blocked = blocked_baskets([XRAY, WG], own, Volume(0, 0))
    assert blocked == {XRAY}
    assert shared_blocked is True


@pytest.fixture(scope="module")
def migration():
    spec = importlib.util.spec_from_file_location("pengu_0003_unlimited_basket_volume", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(conn, step) -> None:
    with Operations.context(MigrationContext.configure(conn)):
        step()


def test_migration_makes_the_basket_limit_nullable_and_back(migration):
    assert migration.down_revision == "pengu_0002"
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        # the table as pengu_0002 creates it (without the foreign keys)
        conn.execute(
            sa.text(
                "CREATE TABLE pengu_admin_baskets ("
                "id INTEGER NOT NULL PRIMARY KEY, admin_id BIGINT NOT NULL, basket_id BIGINT NOT NULL, "
                "data_limit BIGINT DEFAULT '0' NOT NULL, used_traffic BIGINT DEFAULT '0' NOT NULL, "
                "CONSTRAINT uq_pengu_admin_basket UNIQUE (admin_id, basket_id))"
            )
        )
        conn.execute(sa.text("INSERT INTO pengu_admin_baskets (admin_id, basket_id, data_limit) VALUES (1, 1, 5)"))

        _run(conn, migration.upgrade)
        conn.execute(sa.text("INSERT INTO pengu_admin_baskets (admin_id, basket_id, data_limit) VALUES (1, 2, NULL)"))
        conn.execute(sa.text("INSERT INTO pengu_admin_baskets (admin_id, basket_id) VALUES (1, 3)"))
        rows = dict(conn.execute(sa.text("SELECT basket_id, data_limit FROM pengu_admin_baskets")).all())
        assert rows == {1: 5, 2: None, 3: 0}  # the default is still 0

        _run(conn, migration.downgrade)
        rows = dict(conn.execute(sa.text("SELECT basket_id, data_limit FROM pengu_admin_baskets")).all())
        assert rows == {1: 5, 2: 0, 3: 0}
    with pytest.raises(IntegrityError), engine.begin() as conn:
        conn.execute(sa.text("INSERT INTO pengu_admin_baskets (admin_id, basket_id, data_limit) VALUES (2, 1, NULL)"))
