"""Automatic credit notes, performance targets and delivery tracking.

* orders.credit_note_amount: credit notes applied to the memo (not cash).
* customer_credit_notes.applied_amount + credit_note_applications: which memos each credit
  note was set against, and how much.
* performance_targets: a delivery person's monthly targets (one row per person per month).
* delivery_locations: positions sent by the delivery app (while open, at check-in and report).

Repeatable: every statement checks before it acts.

Revision ID: 0008_credit_targets_tracking
Revises: 0007_mobile_receivables
Create Date: 2026-12-07
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from alembic_helpers import add_column_if_missing, create_index_if_missing, table_exists

revision: str = "0008_credit_targets_tracking"
down_revision: Union[str, None] = "0007_mobile_receivables"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if table_exists("orders"):
        add_column_if_missing("orders", sa.Column("credit_note_amount", sa.Numeric(15, 2), nullable=True, server_default="0"))

    if table_exists("customer_credit_notes"):
        add_column_if_missing(
            "customer_credit_notes",
            sa.Column("applied_amount", sa.Numeric(15, 2), nullable=False, server_default="0"),
        )

    if not table_exists("credit_note_applications"):
        op.create_table(
            "credit_note_applications",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("credit_note_id", sa.Integer(), sa.ForeignKey("customer_credit_notes.id"), nullable=False),
            sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id"), nullable=False),
            sa.Column("amount", sa.Numeric(15, 2), nullable=False),
            sa.Column("applied_at", sa.DateTime()),
            sa.Column("applied_by", sa.Integer(), sa.ForeignKey("employees.id"), nullable=True),
        )
    create_index_if_missing("ix_credit_note_applications_credit_note_id", "credit_note_applications", ["credit_note_id"])
    create_index_if_missing("ix_credit_note_applications_order_id", "credit_note_applications", ["order_id"])

    if not table_exists("performance_targets"):
        op.create_table(
            "performance_targets",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("employee_id", sa.Integer(), sa.ForeignKey("employees.id"), nullable=False),
            sa.Column("month", sa.Date(), nullable=False),
            sa.Column("target_deliveries", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("target_collections", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("target_amount", sa.Numeric(15, 2), nullable=False, server_default="0"),
            sa.Column("notes", sa.Text()),
            sa.Column("created_by", sa.Integer(), sa.ForeignKey("employees.id"), nullable=True),
            sa.Column("created_at", sa.DateTime()),
            sa.Column("updated_by", sa.Integer(), sa.ForeignKey("employees.id"), nullable=True),
            sa.Column("updated_at", sa.DateTime()),
            sa.UniqueConstraint("employee_id", "month", name="uq_performance_targets_employee_month"),
        )
    create_index_if_missing("ix_performance_targets_employee_id", "performance_targets", ["employee_id"])

    if not table_exists("delivery_locations"):
        op.create_table(
            "delivery_locations",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("employee_id", sa.Integer(), sa.ForeignKey("employees.id"), nullable=False),
            sa.Column("latitude", sa.Numeric(10, 7), nullable=False),
            sa.Column("longitude", sa.Numeric(10, 7), nullable=False),
            sa.Column("accuracy_m", sa.Numeric(8, 1), nullable=True),
            sa.Column("source", sa.String(20), nullable=False, server_default="app"),
            sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id"), nullable=True),
            sa.Column("recorded_at", sa.DateTime(), nullable=False),
        )
    create_index_if_missing("ix_delivery_locations_employee_time", "delivery_locations", ["employee_id", "recorded_at"])


def downgrade() -> None:
    # Forward-only data model; nothing is dropped.
    pass
