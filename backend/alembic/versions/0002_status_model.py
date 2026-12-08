"""Canonical order status model (docs/STATUS_MODEL.md) + delivery approval columns + order indexes.

* orders.delivery_approved_at / delivery_approved_by
* collection_status: legacy display strings -> canonical codes
* delivery_status: legacy codes and flag-only rows -> canonical codes
* indexes used by the order, assignment, collection and MIS screens

Repeatable: every statement only touches rows that are not yet canonical.

Revision ID: 0002_status_model
Revises: 0001_baseline
Create Date: 2026-12-06
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from alembic_helpers import add_column_if_missing, create_index_if_missing

revision: str = "0002_status_model"
down_revision: Union[str, None] = "0001_baseline"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


COLLECTION_MAP = {
    "Pending": "DUE",
    "DELIVERED_NOT_COLLECTED": "DUE",
    "COLLECTION_IN_PROGRESS": "DUE",
    "Partially Collected": "PARTIALLY_COLLECTED",
    "Partial Collection": "PARTIALLY_COLLECTED",
    "Partial": "PARTIALLY_COLLECTED",
    "DUE_COLLECTION": "PARTIALLY_COLLECTED",
    "Fully Collected": "COLLECTED",
    "Full": "COLLECTED",
    "Postponed": "POSTPONED",
    "Credit": "CREDIT",
    "Cancelled": "CANCELLED",
    "NOT_YET_DELIVERED": "NOT_DUE",
}


def upgrade() -> None:
    add_column_if_missing("orders", sa.Column("delivery_approved_at", sa.DateTime(), nullable=True))
    add_column_if_missing(
        "orders",
        sa.Column("delivery_approved_by", sa.Integer(), sa.ForeignKey("employees.id"), nullable=True),
    )

    bind = op.get_bind()
    run = lambda sql, **params: bind.execute(sa.text(sql), params)  # noqa: E731

    # 1. Collection axis: legacy strings -> codes (blank strings count as "not set")
    run("UPDATE orders SET collection_status = NULL WHERE TRIM(collection_status) = ''")
    for legacy, code in COLLECTION_MAP.items():
        run("UPDATE orders SET collection_status = :code WHERE collection_status = :legacy", code=code, legacy=legacy)

    # 2. Delivery approval happened when the old approve-delivery wrote a collection status
    #    on a loaded order. Record it so stock is never posted twice.
    run(
        """
        UPDATE orders
           SET delivery_approved_at = COALESCE(updated_at, created_at, NOW())
         WHERE delivery_approved_at IS NULL
           AND loaded = TRUE
           AND collection_status IS NOT NULL
           AND collection_status NOT IN ('NOT_DUE', 'CANCELLED')
        """
    )

    # 3. Delivery axis
    run(
        """
        UPDATE orders SET delivery_status = 'POSTPONED'
         WHERE delivery_approved_at IS NOT NULL AND postponed = TRUE
           AND delivery_status NOT IN ('POSTPONED', 'CANCELLED')
        """
    )
    run(
        """
        UPDATE orders SET delivery_status = 'DELIVERED'
         WHERE delivery_approved_at IS NOT NULL AND COALESCE(postponed, FALSE) = FALSE
           AND delivery_status NOT IN ('DELIVERED', 'PARTIALLY_DELIVERED', 'NOT_DELIVERED', 'CANCELLED')
        """
    )
    run(
        """
        UPDATE orders SET delivery_status = 'ASSIGNED'
         WHERE delivery_approved_at IS NULL AND (loaded = TRUE OR loading_number IS NOT NULL)
           AND delivery_status IN ('ORDER_CREATED', 'VALIDATED', 'PICKING_IN_PROGRESS', 'PACKING_IN_PROGRESS',
                                   'PLANNED_FOR_DELIVERY', 'READY_TO_DISPATCH', 'MEMO_PRINTED')
        """
    )
    run(
        """
        UPDATE orders SET delivery_status = 'MEMO_PRINTED'
         WHERE printed = TRUE AND COALESCE(loaded, FALSE) = FALSE AND loading_number IS NULL
           AND delivery_status IN ('ORDER_CREATED', 'VALIDATED', 'PICKING_IN_PROGRESS', 'PACKING_IN_PROGRESS',
                                   'PLANNED_FOR_DELIVERY', 'READY_TO_DISPATCH')
        """
    )
    run(
        """
        UPDATE orders SET delivery_status = 'VALIDATED'
         WHERE validated = TRUE AND COALESCE(printed, FALSE) = FALSE AND COALESCE(loaded, FALSE) = FALSE
           AND delivery_status IN ('ORDER_CREATED', 'PICKING_IN_PROGRESS', 'PACKING_IN_PROGRESS',
                                   'PLANNED_FOR_DELIVERY', 'READY_TO_DISPATCH')
        """
    )
    run("UPDATE orders SET delivery_status = 'ORDER_CREATED' WHERE delivery_status IS NULL")
    # Orders not yet delivered owe nothing yet.
    run(
        """
        UPDATE orders SET collection_status = 'NOT_DUE'
         WHERE collection_status IS NULL AND delivery_approved_at IS NULL
        """
    )

    # 4. Indexes for the busy screens
    create_index_if_missing("ix_orders_loading_number", "orders", ["loading_number"])
    create_index_if_missing("ix_orders_route_code", "orders", ["route_code"])
    create_index_if_missing("ix_orders_delivery_date", "orders", ["delivery_date"])
    create_index_if_missing("ix_orders_customer_code", "orders", ["customer_code"])
    create_index_if_missing("ix_orders_assigned_to", "orders", ["assigned_to"])
    create_index_if_missing("ix_orders_depot_code", "orders", ["depot_code"])
    create_index_if_missing("ix_orders_collection_status", "orders", ["collection_status"])
    create_index_if_missing("ix_order_items_order_id", "order_items", ["order_id"])
    create_index_if_missing("ix_collection_transactions_order_id", "collection_transactions", ["order_id"])


def downgrade() -> None:
    pass
