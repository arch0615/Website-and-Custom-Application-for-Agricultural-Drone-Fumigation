#!/usr/bin/env bash
#
# Zero-downtime deploy.
#
#   ./infra/deploy.sh              deploy the current commit
#   ./infra/deploy.sh --rollback   return to the previous image tag
#
# Migrations run before the new API starts and use the expand-then-contract
# pattern, so the old and new versions can serve simultaneously during the swap.

set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

COMPOSE="docker compose -f docker-compose.yml -f infra/docker-compose.prod.yml"
STATE_DIR=".deploy"
PREVIOUS_TAG_FILE="$STATE_DIR/previous_tag"
CURRENT_TAG_FILE="$STATE_DIR/current_tag"

log()  { printf '\033[32m[deploy]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[deploy]\033[0m %s\n' "$*"; }
die()  { printf '\033[31m[deploy]\033[0m %s\n' "$*" >&2; exit 1; }

mkdir -p "$STATE_DIR"

# ------------------------------------------------------------------- checks
[[ -f .env ]] || die "Missing .env. Copy .env.example and fill it in."
command -v docker >/dev/null || die "docker is not installed."

if grep -qE '^SECRET_KEY=(change-me|insecure)' .env; then
  die "SECRET_KEY still holds its placeholder value. Generate one before deploying."
fi
if ! grep -q '^COOKIE_SECURE=true' .env; then
  warn "COOKIE_SECURE is not true. Session cookies will be sent over plain HTTP."
fi

# ----------------------------------------------------------------- rollback
if [[ "${1:-}" == "--rollback" ]]; then
  [[ -f "$PREVIOUS_TAG_FILE" ]] || die "No previous tag recorded; cannot roll back."
  TAG="$(cat "$PREVIOUS_TAG_FILE")"
  log "Rolling back to $TAG"
  export IMAGE_TAG="$TAG"
  $COMPOSE up -d --no-build
  log "Rollback complete."
  exit 0
fi

# ------------------------------------------------------------------- backup
log "Backing up the database before migrating…"
BACKUP="$STATE_DIR/backup-$(date +%Y%m%d-%H%M%S).sql.gz"
$COMPOSE exec -T db pg_dump -U "${POSTGRES_USER:-agrodron}" "${POSTGRES_DB:-agrodron}" \
  | gzip > "$BACKUP"
log "Backup written to $BACKUP"

# Keep the last 14 backups.
ls -1t "$STATE_DIR"/backup-*.sql.gz 2>/dev/null | tail -n +15 | xargs -r rm --

# -------------------------------------------------------------------- build
TAG="$(git rev-parse --short HEAD 2>/dev/null || date +%Y%m%d%H%M%S)"
[[ -f "$CURRENT_TAG_FILE" ]] && cp "$CURRENT_TAG_FILE" "$PREVIOUS_TAG_FILE"
echo "$TAG" > "$CURRENT_TAG_FILE"

log "Building images ($TAG)…"
export IMAGE_TAG="$TAG"
$COMPOSE build --pull

# ---------------------------------------------------------------- migrate
log "Applying database migrations…"
$COMPOSE run --rm api alembic upgrade head

# ------------------------------------------------------------------- swap
log "Starting services…"
$COMPOSE up -d --remove-orphans

# ------------------------------------------------------------------ verify
log "Waiting for the API to report ready…"
for attempt in {1..30}; do
  if $COMPOSE exec -T api curl -fsS http://localhost:8000/health/ready >/dev/null 2>&1; then
    log "API is ready."
    break
  fi
  [[ $attempt -eq 30 ]] && die "API did not become ready. Run: $COMPOSE logs api"
  sleep 2
done

log "Waiting for the web front end…"
for attempt in {1..30}; do
  if $COMPOSE exec -T web wget -qO- http://localhost:3000/ >/dev/null 2>&1; then
    log "Web is ready."
    break
  fi
  [[ $attempt -eq 30 ]] && die "Web did not become ready. Run: $COMPOSE logs web"
  sleep 2
done

# ----------------------------------------------------------------- cleanup
docker image prune -f --filter "until=168h" >/dev/null 2>&1 || true

log "Deploy of $TAG complete."
log "Roll back with: ./infra/deploy.sh --rollback"
