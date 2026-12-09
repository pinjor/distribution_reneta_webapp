Superseded migrations, kept for reference only (Alembic does not load this folder).

They were never applied to the existing databases (no `alembic_version` table existed;
the schema was built by `Base.metadata.create_all` at startup). They are replaced by the
single chain in `alembic/versions/`, starting at `0001_baseline`.
