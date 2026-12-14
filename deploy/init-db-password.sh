#!/bin/sh
set -eu

# Use psql's SQL literal quoting for the supplied password.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\getenv app_password RUNCODES_DB_PASSWORD
ALTER ROLE runcodes PASSWORD :'app_password';
SQL
