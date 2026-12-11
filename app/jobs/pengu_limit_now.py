"""Pengu fork: cut a user in the same tick the usage recording sees them over their data limit.

Upstream limits users only in ``limit_users_job``, every JOB_REVIEW_USERS_INTERVAL,
while usage arrives every JOB_RECORD_USER_USAGES_INTERVAL. A fast download therefore
runs on for up to both intervals past the limit (measured on production: the node
passed a 100 MB test user's limit about 24 s before the user was limited, ~110 MB
more at 5 MB/s). ``record_user_usages`` now calls ``limit_users_now`` with the users
it has just charged, so their status changes, and the node removal that closes their
connections goes out, in the same tick.

The status change is claimed in the database: only rows still ``active`` and over
their limit are switched (``UPDATE ... RETURNING`` where the database has it), and only
those get the node sync and the notification. The review job (possibly in another
process) skips users already limited here, and this skips users the review job got
first, so nobody is limited or notified twice. Users
with a next plan are left to the review job: they get the next plan, not a limit.
"""

from collections.abc import Iterable
from datetime import UTC, datetime as dt

from sqlalchemy import select, update

from app.db import GetDB
from app.db.crud.user import _explicit_ids, _review_user_select_stmt
from app.db.models import User, UserStatus
from app.utils.logger import get_logger

logger = get_logger("pengu-limit-now")

CHUNK = 2000


async def limit_users_now(user_ids: Iterable[int]) -> int:
    """Limit those of ``user_ids`` that are active, over their limit and have no next plan.

    Returns how many were limited.
    """
    ids = sorted({int(i) for i in user_ids})
    if not ids:
        return 0
    # imported here: review_users pulls in the scheduler and the operations at import time
    from app.jobs.review_users import _notify_status_change
    from app.node.sync import sync_users

    limited = 0
    async with GetDB() as db:
        returning = bool(getattr(db.get_bind().dialect, "update_returning", False))
        for start in range(0, len(ids), CHUNK):
            chunk = ids[start : start + CHUNK]
            over = (
                User.status == UserStatus.active,
                User.is_limited,
                ~User.next_plan.has(),
            )
            values = {"status": UserStatus.limited, "last_status_change": dt.now(UTC)}
            if returning:
                # PostgreSQL / SQLite: exactly the rows this statement switched
                claimed = list(
                    (
                        await db.execute(
                            update(User)
                            .where(_explicit_ids(User.id, chunk), *over)
                            .values(**values)
                            .returning(User.id)
                            .execution_options(synchronize_session=False)
                        )
                    )
                    .scalars()
                    .all()
                )
                await db.commit()
                notify_ids = set(claimed)
            else:
                # MySQL / MariaDB: no UPDATE ... RETURNING
                claimed = list(
                    (await db.execute(select(User.id).where(_explicit_ids(User.id, chunk), *over))).scalars().all()
                )
                if not claimed:
                    continue
                result = await db.execute(
                    update(User)
                    .where(_explicit_ids(User.id, claimed), User.status == UserStatus.active)
                    .values(**values)
                    .execution_options(synchronize_session=False)
                )
                await db.commit()
                # The review job may have switched some of them at the same moment. Sending a
                # limited user to the nodes twice is harmless; a second notification is not.
                notify_ids = set(claimed) if result.rowcount == len(claimed) else set()
            if not claimed:
                continue
            users = list(
                (await db.execute(_review_user_select_stmt().where(_explicit_ids(User.id, claimed))))
                .unique()
                .scalars()
                .all()
            )
            await sync_users(users)
            for db_user in users:
                if db_user.id in notify_ids:
                    await _notify_status_change(db_user, UserStatus.limited)
            limited += len(users)
    if limited:
        logger.info("Limited %s users right after usage recording", limited)
    return limited
