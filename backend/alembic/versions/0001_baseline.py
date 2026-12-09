"""Baseline: create every table from the ORM models; add columns older databases lack.

Runs after the new-version chain (d4 -> f2 -> f3): adds the v1 tables and columns that database lacks.
Works on an empty database and on databases previously built by create_all at startup.

Revision ID: 0001_baseline
Revises: f3_export_draft
Create Date: 2026-12-06
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from alembic_helpers import sync_missing_columns

revision: str = "0001_baseline"
down_revision: Union[str, None] = "f3_export_draft"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    from app.database import Base
    import app.models  # noqa: F401
    import app.models_platform  # noqa: F401

    bind = op.get_bind()
    # Opening stock request tables belong to their own chain (alembic_opening_stock) and are not
    # created in production by this chain.
    tables = [t for t in Base.metadata.sorted_tables if not t.name.startswith("opening_stock_")]
    Base.metadata.create_all(bind=bind, tables=tables, checkfirst=True)
    sync_missing_columns(Base.metadata)
    # Older volumes: employees.is_blocked had a NULL default
    bind.execute(sa.text("UPDATE employees SET is_blocked = FALSE WHERE is_blocked IS NULL"))


def downgrade() -> None:
    # The baseline is not reversible.
    pass
