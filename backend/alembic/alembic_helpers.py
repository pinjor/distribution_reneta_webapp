"""Idempotent schema helpers for migrations.

Every revision in this chain must be safe to run on:
  * an empty database, and
  * a database that was built earlier by ``Base.metadata.create_all`` (local/dev volumes).
So DDL checks before it acts. Data migrations must also be repeatable.
"""
from __future__ import annotations

from typing import Iterable, Optional

import sqlalchemy as sa
from alembic import op


def _inspector():
    return sa.inspect(op.get_bind())


def is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def table_exists(table: str) -> bool:
    return _inspector().has_table(table)


def column_exists(table: str, column: str) -> bool:
    if not table_exists(table):
        return False
    return any(c["name"] == column for c in _inspector().get_columns(table))


def index_exists(table: str, name: str) -> bool:
    if not table_exists(table):
        return False
    return any(ix["name"] == name for ix in _inspector().get_indexes(table))


def constraint_exists(table: str, name: str) -> bool:
    if not table_exists(table):
        return False
    insp = _inspector()
    names = {c["name"] for c in insp.get_unique_constraints(table)}
    names |= {c["name"] for c in insp.get_check_constraints(table)} if is_postgres() else set()
    return name in names


def add_column_if_missing(table: str, column: sa.Column) -> bool:
    if column_exists(table, column.name):
        return False
    op.add_column(table, column)
    return True


def create_index_if_missing(name: str, table: str, columns: Iterable[str], unique: bool = False) -> bool:
    if not table_exists(table) or index_exists(table, name):
        return False
    op.create_index(name, table, list(columns), unique=unique)
    return True


def create_unique_if_missing(name: str, table: str, columns: Iterable[str]) -> bool:
    if not table_exists(table) or constraint_exists(table, name) or index_exists(table, name):
        return False
    op.create_unique_constraint(name, table, list(columns))
    return True


def sync_missing_columns(metadata: sa.MetaData, only_tables: Optional[set[str]] = None) -> list[str]:
    """Add model columns that an older create_all database lacks (additive only, always nullable).

    Server defaults are copied when the model declares one. Python-side defaults apply to new rows.
    """
    added: list[str] = []
    for table in metadata.sorted_tables:
        if only_tables and table.name not in only_tables:
            continue
        if not table_exists(table.name):
            continue
        existing = {c["name"] for c in _inspector().get_columns(table.name)}
        for column in table.columns:
            if column.name in existing or column.primary_key:
                continue
            new_col = sa.Column(
                column.name,
                column.type,
                nullable=True,
                server_default=column.server_default.arg if column.server_default is not None else None,
            )
            op.add_column(table.name, new_col)
            added.append(f"{table.name}.{column.name}")
    return added
