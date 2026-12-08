"""Give orders saved without a depot the depot of their route.

Orders created from the web before Phase 2 had no depot, which broke depot scoping, FEFO
(allocation needs the depot) and delivery approval. The route's depot is the right one: a
route belongs to exactly one depot. Orders whose route has no depot are reported, not guessed.

Repeatable: only rows with an empty depot_code are touched.

Revision ID: 0004_order_depot_backfill
Revises: 0003_numbering_and_keys
Create Date: 2026-12-07
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from alembic_helpers import table_exists

revision: str = "0004_order_depot_backfill"
down_revision: Union[str, None] = "0003_numbering_and_keys"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if not (table_exists("orders") and table_exists("routes") and table_exists("depots")):
        return
    bind = op.get_bind()
    rows = bind.execute(sa.text(
        """
        SELECT o.id, d.code, d.name
        FROM orders o
        JOIN routes r ON r.route_id = o.route_code
        JOIN depots d ON d.id = r.depot_id
        WHERE o.depot_code IS NULL OR o.depot_code = ''
        """
    )).fetchall()
    for order_id, code, name in rows:
        bind.execute(
            sa.text("UPDATE orders SET depot_code = :code, depot_name = :name WHERE id = :id"),
            {"code": code, "name": name, "id": order_id},
        )
    left = bind.execute(sa.text(
        "SELECT COUNT(*) FROM orders WHERE depot_code IS NULL OR depot_code = ''"
    )).scalar()
    print(f"[0004] depot set on {len(rows)} order(s); {left} order(s) still without a depot (route has no depot)")


def downgrade() -> None:
    # Data backfill; nothing to undo safely.
    pass
