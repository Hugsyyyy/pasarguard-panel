"""unlimited basket volume: pengu_admin_baskets.data_limit NULL = unlimited (Pengu fork)

Revision ID: pengu_0003
Revises: pengu_0002
Create Date: 2026-11-30 00:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

revision = "pengu_0003"
down_revision = "pengu_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("pengu_admin_baskets") as batch_op:
        batch_op.alter_column(
            "data_limit",
            existing_type=sa.BigInteger(),
            existing_server_default="0",
            nullable=True,
        )


def downgrade() -> None:
    # An unlimited basket becomes a zero volume: its usage then goes to the shared volume, as before.
    op.execute(sa.text("UPDATE pengu_admin_baskets SET data_limit = 0 WHERE data_limit IS NULL"))
    with op.batch_alter_table("pengu_admin_baskets") as batch_op:
        batch_op.alter_column(
            "data_limit",
            existing_type=sa.BigInteger(),
            existing_server_default="0",
            nullable=False,
        )
