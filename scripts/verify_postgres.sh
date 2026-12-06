#!/usr/bin/env sh
# PostgreSQL 16 verification for the member-matching delivery.
#
#   1. server version and TCP connection
#   2. alembic upgrade head          (creates intel_match_manual_exclusion)
#   3. schema: unified columns, native uuid, partial unique index
#   4. alembic check                 (models and migration agree)
#   5. alembic downgrade base        (drops it again; nothing left behind)
#   6. alembic upgrade head          (rebuilds it)
#   7. full pytest suite on PostgreSQL 16 (the store tests are no longer skipped)
#
# Environment: DATABASE_URL and TEST_DATABASE_URL (postgresql+psycopg://...), ORG_ID,
# SITE_ID. PSQL may point at a psql binary that is not on PATH.
set -eu

: "${DATABASE_URL:?DATABASE_URL is required}"
: "${TEST_DATABASE_URL:?TEST_DATABASE_URL is required}"
PSQL="${PSQL:-psql}"
# psql wants a libpq URI (postgresql://), not SQLAlchemy's driver-qualified form.
PG_URI=$(python3 -c 'import os; print(os.environ["TEST_DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://", 1))')

echo
echo "== Python"
python3 -c "import sys, sqlalchemy, alembic; print(sys.version.split()[0], 'sqlalchemy', sqlalchemy.__version__, 'alembic', alembic.__version__)"

echo
echo "== PostgreSQL server"
"$PSQL" "$PG_URI" -v ON_ERROR_STOP=1 -c "select version();"
"$PSQL" "$PG_URI" -v ON_ERROR_STOP=1 -c "select inet_server_addr() as host, inet_server_port() as port, current_user;"

echo
echo "== alembic upgrade head"
python3 -m alembic upgrade head

echo
echo "== schema"
"$PSQL" "$PG_URI" -v ON_ERROR_STOP=1 -c "\d+ intel_match_manual_exclusion"

echo
echo "== alembic check (models == migration)"
python3 -m alembic check

echo
echo "== alembic downgrade base"
python3 -m alembic downgrade base
"$PSQL" "$PG_URI" -v ON_ERROR_STOP=1 -tAc \
  "select count(*) from information_schema.tables where table_name = 'intel_match_manual_exclusion';"

echo
echo "== alembic upgrade head (rebuild)"
python3 -m alembic upgrade head

echo
echo "== pytest (full suite, PostgreSQL 16 store tests included)"
python3 -m pytest -q

echo
echo "PostgreSQL verification complete."
