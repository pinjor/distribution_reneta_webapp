"""Sample/gift and export deliveries: stock out with no sale (Phase 4, WEB-01).

Creates stock_out_deliveries and stock_out_delivery_items. Repeatable: a table that already
exists is left alone.

Revision ID: 0006_stock_out_deliveries
Revises: 0005_delivery_outcomes
Create Date: 2026-12-07
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from alembic_helpers import create_index_if_missing, table_exists

revision: str = "0006_stock_out_deliveries"
down_revision: Union[str, None] = "0005_delivery_outcomes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if not table_exists("stock_out_deliveries"):
        op.create_table(
            "stock_out_deliveries",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("delivery_type", sa.String(20), nullable=False),
            sa.Column("delivery_number", sa.String(50), nullable=False, unique=True),
            sa.Column("delivery_date", sa.Date(), nullable=False),
            sa.Column("depot_id", sa.Integer(), sa.ForeignKey("depots.id"), nullable=False),
            sa.Column("status", sa.String(30), nullable=False, server_default="Pending"),
            sa.Column("recipient_name", sa.String(255)),
            sa.Column("recipient_type", sa.String(100)),
            sa.Column("recipient_address", sa.Text()),
            sa.Column("recipient_phone", sa.String(50)),
            sa.Column("recipient_email", sa.String(255)),
            sa.Column("gift_type", sa.String(100)),
            sa.Column("occasion", sa.String(255)),
            sa.Column("destination_country", sa.String(100)),
            sa.Column("port_of_loading", sa.String(100)),
            sa.Column("port_of_discharge", sa.String(100)),
            sa.Column("shipping_line", sa.String(100)),
            sa.Column("container_number", sa.String(100)),
            sa.Column("bl_number", sa.String(100)),
            sa.Column("invoice_number", sa.String(100)),
            sa.Column("lc_number", sa.String(100)),
            sa.Column("incoterms", sa.String(50)),
            sa.Column("payment_terms", sa.String(255)),
            sa.Column("remarks", sa.Text()),
            sa.Column("cancel_reason", sa.Text()),
            sa.Column("created_by", sa.Integer(), sa.ForeignKey("employees.id")),
            sa.Column("approved_by", sa.Integer(), sa.ForeignKey("employees.id")),
            sa.Column("approved_at", sa.DateTime()),
            sa.Column("delivered_by", sa.Integer(), sa.ForeignKey("employees.id")),
            sa.Column("delivered_at", sa.DateTime()),
            sa.Column("cancelled_by", sa.Integer(), sa.ForeignKey("employees.id")),
            sa.Column("cancelled_at", sa.DateTime()),
            sa.Column("created_at", sa.DateTime()),
            sa.Column("updated_at", sa.DateTime()),
        )
    create_index_if_missing("ix_stock_out_deliveries_id", "stock_out_deliveries", ["id"])
    create_index_if_missing("ix_stock_out_deliveries_delivery_type", "stock_out_deliveries", ["delivery_type"])
    create_index_if_missing("ix_stock_out_deliveries_depot_id", "stock_out_deliveries", ["depot_id"])
    create_index_if_missing("ix_stock_out_deliveries_status", "stock_out_deliveries", ["status"])

    if not table_exists("stock_out_delivery_items"):
        op.create_table(
            "stock_out_delivery_items",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "delivery_id", sa.Integer(),
                sa.ForeignKey("stock_out_deliveries.id", ondelete="CASCADE"), nullable=False,
            ),
            sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False),
            sa.Column("batch_number", sa.String(100)),
            sa.Column("expiry_date", sa.Date()),
            sa.Column("quantity", sa.Numeric(12, 2), nullable=False),
            sa.Column("unit_price", sa.Numeric(12, 2)),
            sa.Column("gift_type", sa.String(100)),
            sa.Column("hsn_code", sa.String(50)),
            sa.Column("created_at", sa.DateTime()),
        )
    create_index_if_missing("ix_stock_out_delivery_items_id", "stock_out_delivery_items", ["id"])
    create_index_if_missing("ix_stock_out_delivery_items_delivery_id", "stock_out_delivery_items", ["delivery_id"])


def downgrade() -> None:
    # Forward-only data model; nothing is dropped.
    pass
