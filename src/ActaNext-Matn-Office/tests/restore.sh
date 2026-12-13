#!/bin/sh
# On a private, disposable QA cluster only; current scripts assume a single admin and an existing ax_limited role.
set -eu
cd "$(dirname "$0")/.."
case "${PGDATABASE:-}" in *_qa) :;; *) echo 'Requires an isolated *_qa database' >&2;exit 2;; esac
[ "$PGDATABASE" = "$AX_PG_DATABASE" ] && [ "$AX_DEMO" = '1' ] || exit 2
umask 077
scratch=$(mktemp -d);target="ax_restore_$$_qa"
trap 'rm -rf "$scratch"' EXIT
php bin/verify-ledger.php >"$scratch/original.json"
pg_dump --no-owner --format=custom --exclude-table-data=ax_auth.sessions --exclude-table-data=ax_auth.throttle --file="$scratch/source.dump" "$PGDATABASE"
createdb -T template0 "$target"
# Only the new and successfully created scratch DB can be dropped by this test.
trap 'dropdb "$target"; rm -rf "$scratch"' EXIT
pg_restore --exit-on-error --no-owner --dbname="$target" "$scratch/source.dump"
AX_PG_DATABASE="$target" php bin/verify-ledger.php >"$scratch/restored.json"
[ "$(psql -XAtq -d "$target" -c 'select count(*) from ax_auth.sessions')" = '0' ]
cmp "$scratch/original.json" "$scratch/restored.json"
mkdir -p qa
printf '{"sameLedgerAndArtifacts":true,"replayedSessions":0,"sourceAndRestored":%s}\n' "$(cat "$scratch/original.json")" > qa/restore.json
cat qa/restore.json
