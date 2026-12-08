"""Locked document-number sequences + stock uniqueness keys + collection indexes.

* number_sequences: one row per series (memo-26, loading-20261206, ...), see
  app/services/numbering_service.py
* unique keys so a product has one stock header per depot, one batch row per header and one
  ledger row per (product, depot, batch). A key is only added when the data has no duplicates;
  otherwise the migration prints the offending groups so they can be merged first.
* indexes for the collection/deposit lookups

Repeatable: every statement checks before it acts.

Revision ID: 0003_numbering_and_keys
Revises: 0002_status_model
Create Date: 2026-12-06
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from alembic_helpers import create_index_if_missing, index_exists, table_exists

revision: str = "0003_numbering_and_keys"
down_revision: Union[str, None] = "0002_status_model"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


UNIQUE_KEYS = [
    # (index name, table, columns, SQL expression used to find duplicates)
    ("uq_product_item_stock_product_depot", "product_item_stock", ["product_id", "depot_id"], "product_id, depot_id"),
    ("uq_stock_detail_header_batch", "product_item_stock_details", ["item_code", "batch_no"], "item_code, batch_no"),
    ("uq_stock_ledger_product_depot_batch", "stock_ledger", ["product_id", "depot_id", "batch"], "product_id, depot_id, batch"),
]


def upgrade() -> None:
    if not table_exists("number_sequences"):
        op.create_table(
            "number_sequences",
            sa.Column("key", sa.String(100), primary_key=True),
            sa.Column("last_value", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
        )

    bind = op.get_bind()
    for name, table, columns, expr in UNIQUE_KEYS:
        if not table_exists(table) or index_exists(table, name):
            continue
        duplicates = bind.execute(sa.text(
            f"SELECT {expr}, COUNT(*) AS n FROM {table} GROUP BY {expr} HAVING COUNT(*) > 1 LIMIT 20"
        )).fetchall()
        if duplicates:
            print(f"[0003] {table}: {len(duplicates)} duplicate group(s) for ({expr}); unique key {name} NOT added. "
                  f"Merge them and run 'alembic upgrade head' again. Examples: {[tuple(d) for d in duplicates[:5]]}")
            continue
        create_index_if_missing(name, table, columns, unique=True)

    create_index_if_missing("ix_collection_transactions_order_id", "collection_transactions", ["order_id"])
    create_index_if_missing("ix_collection_transactions_deposit_id", "collection_transactions", ["deposit_id"])
    create_index_if_missing(
        "ix_collection_transactions_person_deposit", "collection_transactions", ["collection_person_id", "deposit_id"],
    )
    create_index_if_missing("ix_order_batch_allocations_order_id", "order_batch_allocations", ["order_id"])


def downgrade() -> None:
    for name, table in [
        ("ix_order_batch_allocations_order_id", "order_batch_allocations"),
        ("ix_collection_transactions_person_deposit", "collection_transactions"),
        ("ix_collection_transactions_deposit_id", "collection_transactions"),
        ("ix_collection_transactions_order_id", "collection_transactions"),
    ] + [(n, t) for n, t, _, _ in UNIQUE_KEYS]:
        if index_exists(table, name):
            op.drop_index(name, table_name=table)
    if table_exists("number_sequences"):
        op.drop_table("number_sequences")
