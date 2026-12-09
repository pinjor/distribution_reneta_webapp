"""Opening Stock request tables in the main chain (the module now posts to stock on approval).

The four opening_stock_* tables were kept in a separate chain (alembic_opening_stock) while the
module was review-only. They are created here from the models (app/models_opening_stock.py), so
a database that already has them (from that chain) is left as it is.

Repeatable: create_all with checkfirst only creates missing tables.

Revision ID: 0010_opening_stock_tables
Revises: 0009_document_stock_out
Create Date: 2026-12-09
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0010_opening_stock_tables"
down_revision: Union[str, None] = "0009_document_stock_out"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OPENING_STOCK_TABLES = (
    "opening_stock_requests",
    "opening_stock_request_items",
    "opening_stock_approval_history",
    "opening_stock_posting_references",
)


def upgrade() -> None:
    from app.database import Base
    import app.models  # noqa: F401
    import app.models_platform  # noqa: F401
    import app.models_opening_stock  # noqa: F401

    tables = [Base.metadata.tables[name] for name in OPENING_STOCK_TABLES]
    Base.metadata.create_all(bind=op.get_bind(), tables=tables, checkfirst=True)


def downgrade() -> None:
    # Opening stock requests are business records; not reversible.
    pass
