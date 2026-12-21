#!/usr/bin/env bash
# Drops the databases that setup.sh created for one CODE. Same environment as setup.sh.
# The databases may not exist when setup failed halfway, so every drop is allowed to fail.
set -uo pipefail

: "${MAIN:?}" "${CODE:?}"
db=${DB_PREFIX:-eval}_${CODE}

env_get() { grep -E "^$1=" "$2" 2>/dev/null | tail -1 | cut -d= -f2- | sed -E 's/^"(.*)"$/\1/' || true; }

[ -n "${PG_BIN:-}" ] && export PATH="$PG_BIN:$PATH"
PGHOST=$(env_get DB_HOST "$MAIN/.env.testing"); PGPORT=$(env_get DB_PORT "$MAIN/.env.testing")
PGUSER=$(env_get DB_USERNAME "$MAIN/.env.testing"); PGPASSWORD=$(env_get DB_PASSWORD "$MAIN/.env.testing")
export PGHOST=${PGHOST:-127.0.0.1} PGPORT=${PGPORT:-5432} PGUSER PGPASSWORD
for d in "${db}_dev" "${db}_testing" "${db}_shared_testing"; do dropdb --if-exists "$d"; done
exit 0
