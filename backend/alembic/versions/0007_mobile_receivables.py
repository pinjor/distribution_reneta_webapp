"""Mobile field reports, chemist details, credit notes and the Rocket deposit method (Phase 5).

* orders: check-in (time + GPS) and the delivery person's field report (outcome, reason,
  cash taken, cash/credit, credit due date). The depot approves the delivery from it.
* order_items.reported_delivered_quantity: per-item quantity from the app.
* customers: owner, division, district, thana and photo for chemists created in the app.
* employees.photo_url: profile photo.
* customer_credit_notes: value of delivered goods a customer returned; reduces receivables.
* depositmethodenum gains ROCKET (deposit methods used by delivery staff: BRAC, bKash, Nagad, Rocket).

Repeatable: every statement checks before it acts.

Revision ID: 0007_mobile_receivables
Revises: 0006_stock_out_deliveries
Create Date: 2026-12-07
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from alembic_helpers import add_column_if_missing, create_index_if_missing, is_postgres, table_exists

revision: str = "0007_mobile_receivables"
down_revision: Union[str, None] = "0006_stock_out_deliveries"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if table_exists("orders"):
        for column in (
            sa.Column("checked_in_at", sa.DateTime(), nullable=True),
            sa.Column("check_in_latitude", sa.Numeric(10, 7), nullable=True),
            sa.Column("check_in_longitude", sa.Numeric(10, 7), nullable=True),
            sa.Column("field_outcome", sa.String(20), nullable=True),
            sa.Column("field_reason", sa.Text(), nullable=True),
            sa.Column("field_reported_at", sa.DateTime(), nullable=True),
            sa.Column("field_reported_by", sa.Integer(), sa.ForeignKey("employees.id"), nullable=True),
            sa.Column("field_collected_amount", sa.Numeric(15, 2), nullable=True),
            sa.Column("field_payment_mode", sa.String(10), nullable=True),
            sa.Column("credit_due_date", sa.Date(), nullable=True),
        ):
            add_column_if_missing("orders", column)
        create_index_if_missing("ix_orders_assigned_to", "orders", ["assigned_to"])

    if table_exists("order_items"):
        add_column_if_missing("order_items", sa.Column("reported_delivered_quantity", sa.Numeric(12, 2), nullable=True))

    if table_exists("customers"):
        for column in (
            sa.Column("owner_name", sa.String(255), nullable=True),
            sa.Column("division", sa.String(100), nullable=True),
            sa.Column("district", sa.String(100), nullable=True),
            sa.Column("thana", sa.String(100), nullable=True),
            sa.Column("image_url", sa.String(500), nullable=True),
        ):
            add_column_if_missing("customers", column)

    if table_exists("employees"):
        add_column_if_missing("employees", sa.Column("photo_url", sa.String(500), nullable=True))

    if not table_exists("customer_credit_notes"):
        op.create_table(
            "customer_credit_notes",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("credit_note_number", sa.String(50), nullable=False, unique=True),
            sa.Column("credit_note_date", sa.Date(), nullable=False),
            sa.Column("customer_code", sa.String(50), nullable=False),
            sa.Column("customer_name", sa.String(255)),
            sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id"), nullable=True),
            sa.Column("memo_number", sa.String(50)),
            sa.Column("receipt_id", sa.Integer(), sa.ForeignKey("product_receipts.id"), nullable=True, unique=True),
            sa.Column("amount", sa.Numeric(15, 2), nullable=False),
            sa.Column("status", sa.String(20), nullable=False, server_default="OPEN"),
            sa.Column("reason", sa.Text()),
            sa.Column("created_by", sa.Integer(), sa.ForeignKey("employees.id"), nullable=True),
            sa.Column("created_at", sa.DateTime()),
        )
    create_index_if_missing("ix_customer_credit_notes_customer_code", "customer_credit_notes", ["customer_code"])
    create_index_if_missing("ix_customer_credit_notes_order_id", "customer_credit_notes", ["order_id"])

    if is_postgres():
        # ADD VALUE cannot run inside the migration transaction on every Postgres version.
        with op.get_context().autocommit_block():
            op.execute(
                "DO $$ BEGIN "
                "IF EXISTS (SELECT 1 FROM pg_type WHERE typname = 'depositmethodenum') THEN "
                "ALTER TYPE depositmethodenum ADD VALUE IF NOT EXISTS 'ROCKET'; "
                "END IF; END $$;"
            )


def downgrade() -> None:
    # Forward-only data model; nothing is dropped.
    pass
