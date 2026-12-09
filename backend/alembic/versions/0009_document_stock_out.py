"""Sample/Gift and Export documents: workflow columns and issued batches.

* sample_gift_deliveries / export_deliveries: submitted, approved, delivered and closed
  (rejected or cancelled) by and at, plus the close reason.
* document_stock_allocations: the batches that left the depot when a document was approved.

Repeatable: every statement checks before it acts.

Revision ID: 0009_document_stock_out
Revises: 0008_credit_targets_tracking
Create Date: 2026-12-09
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from alembic_helpers import add_column_if_missing, create_index_if_missing, table_exists

revision: str = "0009_document_stock_out"
down_revision: Union[str, None] = "0008_credit_targets_tracking"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DOCUMENT_TABLES = ("sample_gift_deliveries", "export_deliveries")


def _workflow_columns() -> list[sa.Column]:
    return [
        sa.Column("submitted_by", sa.Integer(), sa.ForeignKey("employees.id"), nullable=True),
        sa.Column("submitted_at", sa.DateTime(), nullable=True),
        sa.Column("approved_by", sa.Integer(), sa.ForeignKey("employees.id"), nullable=True),
        sa.Column("approved_at", sa.DateTime(), nullable=True),
        sa.Column("delivered_by", sa.Integer(), sa.ForeignKey("employees.id"), nullable=True),
        sa.Column("delivered_at", sa.DateTime(), nullable=True),
        sa.Column("closed_by", sa.Integer(), sa.ForeignKey("employees.id"), nullable=True),
        sa.Column("closed_at", sa.DateTime(), nullable=True),
        sa.Column("close_reason", sa.Text(), nullable=True),
    ]


def upgrade() -> None:
    for table in DOCUMENT_TABLES:
        if table_exists(table):
            for column in _workflow_columns():
                add_column_if_missing(table, column)

    if not table_exists("document_stock_allocations"):
        op.create_table(
            "document_stock_allocations",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("document_type", sa.String(20), nullable=False),
            sa.Column("document_id", sa.Integer(), nullable=False),
            sa.Column("item_id", sa.Integer(), nullable=False),
            sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False),
            sa.Column("depot_id", sa.Integer(), sa.ForeignKey("depots.id"), nullable=False),
            sa.Column("batch_number", sa.String(100), nullable=False),
            sa.Column("expiry_date", sa.Date(), nullable=True),
            sa.Column("quantity", sa.Numeric(12, 2), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.CheckConstraint("quantity > 0", name="ck_document_stock_allocation_quantity_positive"),
        )
    create_index_if_missing(
        "ix_document_stock_allocations_document", "document_stock_allocations", ["document_type", "document_id"]
    )


def downgrade() -> None:
    # Issued batches are stock history; not reversible.
    pass
