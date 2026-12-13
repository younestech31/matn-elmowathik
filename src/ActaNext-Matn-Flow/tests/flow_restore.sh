#!/bin/sh
# New private disposable QA cluster only. Restore outside all live demo databases.
set -eu
cd "$(dirname "$0")/.."
[ "$PGDATABASE" = ax_api_qa ] && [ "$PGDATABASE" = "$AX_PG_DATABASE" ] && [ "$AX_DEMO" = 1 ] || exit 2
umask 077
out=$1
scratch=$(mktemp -d); target="flow_test_$$_qa"
trap 'rm -rf "$scratch"' EXIT
php bin/verify-ledger.php >"$scratch/original.json"
pg_dump --no-owner --format=custom --exclude-table-data=ax_auth.sessions --exclude-table-data=ax_auth.throttle --file="$scratch/sample.dump" "$PGDATABASE"
createdb -T template0 "$target"
trap 'dropdb "$target"; rm -rf "$scratch"' EXIT
pg_restore --exit-on-error --no-owner --dbname="$target" "$scratch/sample.dump"
AX_PG_DATABASE="$target" php bin/verify-ledger.php >"$scratch/new.json"
AX_PG_DATABASE="$target" php bin/verify-tracking.php "$scratch/track.json"
[ "$(psql -XAtq -d "$target" -c 'select count(*) from ax_auth.sessions')" = '0' ]
cmp "$scratch/original.json" "$scratch/new.json"
cmp "$out/db.json" "$scratch/track.json"
printf '{"sameLedgerAndArtifacts":true,"sameTracking":true,"replayedSessions":0,"ledger":%s,"flow":%s}\n' "$(cat "$scratch/new.json")" "$(cat "$scratch/track.json")" > "$out/restore.json"
echo 'PASS exact ledger and tracking restore; no sessions.'
