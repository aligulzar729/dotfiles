#!/usr/bin/env bash
# Replicate setup for a Laravel app on Postgres. ablate.py runs it with cwd = the replicate
# directory and MAIN, RUN_DIR, CODE in the environment. Each replicate gets its own databases
# and Redis prefixes so parallel runs do not share state.
# Optional: DB_PREFIX (default eval), PG_BIN (directory with createdb), COPY_DIRS.
set -euo pipefail

: "${MAIN:?}" "${RUN_DIR:?}" "${CODE:?}"
prefix=${DB_PREFIX:-eval}
db=${prefix}_${CODE}

env_get() { grep -E "^$1=" "$2" 2>/dev/null | tail -1 | cut -d= -f2- | sed -E 's/^"(.*)"$/\1/' || true; }
env_set() {
  if grep -qE "^$1=" "$3"; then
    sed -E "s|^$1=.*|$1=$2|" "$3" > "$3.tmp" && mv "$3.tmp" "$3"
  else
    printf '%s=%s\n' "$1" "$2" >> "$3"
  fi
}

cp "$MAIN/.env.testing" .env.testing
cp .env.example .env
env_set DB_DATABASE "${db}_dev" .env
env_set REDIS_PREFIX "$CODE-" .env
env_set HORIZON_PREFIX "$CODE-horizon:" .env
env_set DB_DATABASE "${db}_testing" .env.testing
env_set REDIS_PREFIX "$CODE-test-" .env.testing
shared=$(env_get SHARED_DB_DATABASE .env.testing)
[ -n "$shared" ] && env_set SHARED_DB_DATABASE "${db}_shared_testing" .env.testing

[ -n "${PG_BIN:-}" ] && export PATH="$PG_BIN:$PATH"
PGHOST=$(env_get DB_HOST .env.testing); PGPORT=$(env_get DB_PORT .env.testing)
PGUSER=$(env_get DB_USERNAME .env.testing); PGPASSWORD=$(env_get DB_PASSWORD .env.testing)
export PGHOST=${PGHOST:-127.0.0.1} PGPORT=${PGPORT:-5432} PGUSER PGPASSWORD
for d in "${db}_dev" "${db}_testing" "${db}_shared_testing"; do createdb "$d"; done

# Copy-on-write clones (APFS) make this cheap; the plain copy is the fallback.
for d in ${COPY_DIRS:-vendor node_modules public/build}; do
  if [ -d "$MAIN/$d" ] && [ ! -e "$d" ]; then
    mkdir -p "$(dirname "$d")"
    cp -cR "$MAIN/$d" "$d" 2>/dev/null || cp -R "$MAIN/$d" "$d"
  fi
done
php artisan key:generate --quiet
php artisan package:discover --quiet
