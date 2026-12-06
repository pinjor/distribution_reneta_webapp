"""Baseline: create every table from the ORM models; add columns older databases lack.

Works on an empty database and on databases previously built by create_all at startup.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-12-06
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from alembic_helpers import sync_missing_columns

revision: str = "0001_baseline"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    from app.database import Base
    import app.models  # noqa: F401
    import app.models_platform  # noqa: F401

    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)
    sync_missing_columns(Base.metadata)
    # Older volumes: employees.is_blocked had a NULL default
    bind.execute(sa.text("UPDATE employees SET is_blocked = FALSE WHERE is_blocked IS NULL"))


def downgrade() -> None:
    # The baseline is not reversible.
    pass
