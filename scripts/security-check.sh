#!/usr/bin/env bash
# Run static deployment checks without printing secret values.
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_dir"

docker compose ps --status running backend | grep -q backend || {
  echo 'Backend is not running. Run scripts/deploy-localhost.sh first.' >&2
  exit 1
}

docker compose exec -T \
  -e DJANGO_DEBUG=False \
  -e DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1 \
  -e CORS_ALLOWED_ORIGINS=http://localhost:8080 \
  -e CSRF_TRUSTED_ORIGINS=http://localhost:8080 \
  -e SECURE_SSL_REDIRECT=True \
  backend python manage.py check --deploy
docker compose exec -T backend python manage.py makemigrations --check --dry-run
docker compose exec -T backend python -m pip check
cd frontend
npm audit --omit=dev
