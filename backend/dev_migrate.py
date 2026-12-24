"""Used by dev.py: brings the local test database up to date."""
import os
import sys
from pathlib import Path

import psycopg

folder = Path(__file__).parent.parent / "supabase" / "migrations"
with psycopg.connect(os.environ["DATABASE_URL"], prepare_threshold=None) as conn:
    for role in ("anon", "authenticated", "service_role"):  # Supabase has these built in
        if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone():
            conn.execute(f"CREATE ROLE {role}")
    conn.execute("CREATE TABLE IF NOT EXISTS dev_migrations (name text PRIMARY KEY)")
    done = {r[0] for r in conn.execute("SELECT name FROM dev_migrations")}
    for path in sorted(folder.glob("*.sql")):
        if path.name not in done:
            conn.execute(path.read_text(encoding="utf-8"))
            conn.execute("INSERT INTO dev_migrations VALUES (%s)", (path.name,))
sys.exit(0)
