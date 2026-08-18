#!/usr/bin/env bash
# Build, start, migrate, and seed the complete local PostgreSQL stack.
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_dir"

command -v docker >/dev/null || { echo 'Docker is required.' >&2; exit 1; }
docker compose version >/dev/null || { echo 'Docker Compose v2 is required.' >&2; exit 1; }

if [[ ! -f backend/.env ]]; then
  cp backend/.env.example backend/.env
  echo 'Created backend/.env from the localhost template.'
fi

umask 077
mkdir -p secrets
if [[ ! -s secrets/django_secret_key ]]; then
  openssl rand -hex 48 > secrets/django_secret_key
fi
if [[ ! -s secrets/postgres_password ]]; then
  openssl rand -hex 32 > secrets/postgres_password
fi
docker compose up --build -d
docker compose exec -T backend python manage.py seed_demo_data
docker compose exec -T backend python manage.py check --deploy
curl --fail --silent --show-error http://localhost:8080/api/v1/health/
echo
echo 'AabhaStore is running at http://localhost:8080'
