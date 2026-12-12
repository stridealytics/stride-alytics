# Builds a throwaway local Postgres (Docker) with a copy of the production data.
#
#   $env:PROD_DB_URL = Read-Host "Supabase session pooler URL (port 5432)"
#   .\database\scripts\replicate_prod_local.ps1
#
# Production is only read, by pg_dump. Every write goes to the container, which is replaced on
# each run. The schema comes from database/migrations, so new migrations are tested too.

$ErrorActionPreference = "Stop"
$name = "stride-local"
$port = 55433
$database = Split-Path $PSScriptRoot -Parent

if (-not $env:PROD_DB_URL) { throw "Set PROD_DB_URL first (see the top of this script)." }

function Invoke-Docker {
    & docker @args
    if ($LASTEXITCODE -ne 0) { throw "docker $($args[0]) failed" }
}

if (docker ps -aq --filter "name=^$name`$") { Invoke-Docker rm -f $name | Out-Null }
# Listens on this PC only.
Invoke-Docker run -d --name $name -e POSTGRES_PASSWORD=local -e POSTGRES_DB=stride `
    -p "127.0.0.1:${port}:5432" postgres:17-alpine | Out-Null

# Runs inside the container, so no local Postgres tools or PowerShell quoting are involved.
$load = @'
set -e
until pg_isready -q -h 127.0.0.1 -U postgres; do sleep 1; done
run() { psql -U postgres -d stride -v ON_ERROR_STOP=1 -q "$@"; }
run -f /db/scripts/local_supabase_shim.sql
for f in $(ls /db/migrations/[0-9]*.sql | grep -v _down | sort); do run -f "$f"; done
pg_dump "$PROD_DB_URL" --data-only --schema=public \
    --exclude-table=public.schema_migrations --no-owner --no-privileges -f /tmp/data.sql
tables=$(psql -U postgres -d stride -tA -c \
    "select string_agg(format('public.%I', tablename), ', ') from pg_tables where schemaname='public'")
# replica mode skips foreign keys and the delete guards while loading, in this local copy only
{ echo "SET session_replication_role = replica;"; echo "TRUNCATE $tables CASCADE;"; cat /tmp/data.sql; } > /tmp/load.sql
run --single-transaction -f /tmp/load.sql >/dev/null
rm /tmp/data.sql /tmp/load.sql
'@
$file = Join-Path $env:TEMP "stride_replicate.sh"
[IO.File]::WriteAllText($file, ($load -replace "`r", ""), (New-Object Text.UTF8Encoding $false))

Invoke-Docker cp "$database" "${name}:/db" | Out-Null
Invoke-Docker cp $file "${name}:/tmp/replicate.sh" | Out-Null
Invoke-Docker exec -e PROD_DB_URL $name sh /tmp/replicate.sh

Write-Host "`nLocal copy ready: postgresql://postgres:local@localhost:$port/stride"
Write-Host "Stop and delete it with: docker rm -f $name"
