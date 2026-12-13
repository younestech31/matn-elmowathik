#!/bin/sh
# Empty lab database only. Use PGHOST PGPORT PGUSER PGDATABASE for setup.
set -eu
cd "$(dirname "$0")/.."
: "${PGDATABASE:?Specify an empty, isolated training DB (PGDATABASE).}"
if [ "$(psql -XAtc "SELECT COUNT(*) FROM pg_namespace WHERE nspname IN ('ax','ax_auth')")" != '0' ]; then echo 'Schema already present; refusing to overwrite.' >&2;exit 2;fi
if [ "$(psql -XAtc "select count(*) from pg_roles where rolname='ax_limited'")" = 0 ];then
 psql -X -v ON_ERROR_STOP=1 -c 'CREATE ROLE ax_limited LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;'
fi
for file in db/[0-9]*.sql;do psql -Xq -v ON_ERROR_STOP=1 -f "$file";done
