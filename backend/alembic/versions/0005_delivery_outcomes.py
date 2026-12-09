"""Partial / postponed delivery and verified returns (Phase 3).

* order_items.delivered_quantity: what the depot approved as handed over (None until then).
  The amount due for a partial delivery is priced from it (app/services/pricing_service.due_amount).
* one open (REQUESTED) return verification per allocation (Postgres partial unique index),
  so the same returned goods cannot be verified into stock twice.
* index for the returns list.

Repeatable: every statement checks before it acts.

Revision ID: 0005_delivery_outcomes
Revises: 0004_order_depot_backfill
Create Date: 2026-12-07
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from alembic_helpers import add_column_if_missing, create_index_if_missing, index_exists, is_postgres, table_exists

revision: str = "0005_delivery_outcomes"
down_revision: Union[str, None] = "0004_order_depot_backfill"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if table_exists("order_items"):
        add_column_if_missing("order_items", sa.Column("delivered_quantity", sa.Numeric(12, 2), nullable=True))

    if table_exists("return_verifications"):
        create_index_if_missing("ix_return_verifications_order", "return_verifications", ["order_id"])
        if is_postgres() and not index_exists("return_verifications", "uq_return_verifications_open_allocation"):
            op.create_index(
                "uq_return_verifications_open_allocation",
                "return_verifications",
                ["allocation_id"],
                unique=True,
                postgresql_where=sa.text("status = 'REQUESTED'"),
            )

    if table_exists("order_batch_allocations"):
        create_index_if_missing("ix_order_batch_allocations_status", "order_batch_allocations", ["allocation_status"])


def downgrade() -> None:
    # Forward-only data model; nothing is dropped.
    pass
