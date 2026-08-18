#!/usr/bin/env sh
set -eu

if [ "$(id -u)" = "0" ]; then
  install -d -m 700 -o appuser -g appuser /run/app-secrets
  install -m 600 -o appuser -g appuser "$DJANGO_SECRET_KEY_FILE" /run/app-secrets/django_secret_key
  install -m 600 -o appuser -g appuser "$DB_PASSWORD_FILE" /run/app-secrets/postgres_password
  export DJANGO_SECRET_KEY_FILE=/run/app-secrets/django_secret_key
  export DB_PASSWORD_FILE=/run/app-secrets/postgres_password
  exec gosu appuser "$0" "$@"
fi

python manage.py migrate --noinput
python manage.py collectstatic --noinput

exec "$@"
