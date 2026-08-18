# Production deployment

The Docker stack runs PostgreSQL, Redis, Django (Gunicorn), and the React SPA
behind Nginx. PostgreSQL and Redis are private to the Compose network; only
the frontend port is published.

## Configure

```bash
cp backend/.env.example backend/.env
```

The Docker runtime reads the Django key and PostgreSQL password from mounted
files in `secrets/`, never from `settings.py` or `backend/.env`. Run
`scripts/deploy-localhost.sh` to generate them locally. For a real deployment,
provide those files from a secrets manager or your deployment platform and set
the public `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, and
`CSRF_TRUSTED_ORIGINS` in `backend/.env`. Set `DJANGO_DEBUG=False`.

For a TLS-terminating reverse proxy, leave `SECURE_SSL_REDIRECT=True` and
ensure it sends `X-Forwarded-Proto: https`. Do not expose the Compose HTTP
port directly to the public internet without TLS.

## Start

```bash
./scripts/deploy-localhost.sh
```

The backend applies migrations and collects static files at startup. It never
seeds production data automatically. `scripts/deploy-localhost.sh` explicitly
creates the local 50-record demo fixture. The seeder is idempotent and refuses
to add demo records to a non-empty real catalog.

Verify the service through the proxy:

```bash
curl http://localhost:8080/api/v1/health/
```

Run the repeatable security checks against the live local PostgreSQL stack:

```bash
./scripts/security-check.sh
```

Back up the `postgres_data` volume before upgrades, and run the normal Django
test suite and `manage.py check --deploy` against production environment
variables in CI before releasing.
