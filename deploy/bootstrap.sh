#!/usr/bin/env bash
# One-command AEGIS deployment bootstrap for a fresh Ubuntu/Debian server.
#
#   DOMAIN=aegis.example.com \
#   AEGIS_ADMIN_EMAIL=admin@example.com \
#   AEGIS_ADMIN_PASSWORD='at-least-12-chars' \
#   bash deploy/bootstrap.sh
#
# What it does (idempotent):
#   1. Installs Docker Engine + Compose plugin and basic tools.
#   2. Clones/updates this repository into /opt/aegis.
#   3. On first run, creates `.env` from deploy/.env.example with generated
#      secrets and the domain/admin values you supplied.
#   4. Pulls the published GHCR images (falls back to a local build) and starts
#      the full stack with `docker compose up -d`. The API container applies
#      migrations and creates the administrator on startup.
set -euo pipefail

REPO_URL="${AEGIS_REPO_URL:-https://github.com/Krushnansh22/aegis-fraud-detection-f-f-m-.git}"
APP_DIR="${AEGIS_APP_DIR:-/opt/aegis}"
DOMAIN="${DOMAIN:-}"
ADMIN_EMAIL="${AEGIS_ADMIN_EMAIL:-}"
ADMIN_PASSWORD="${AEGIS_ADMIN_PASSWORD:-}"

usage() {
  cat <<'EOF'
Usage: bash deploy/bootstrap.sh [options]
  --domain <host>       Public hostname pointing at this server (env: DOMAIN)
  --email <email>       Initial admin email (env: AEGIS_ADMIN_EMAIL)
  --password <pass>     Initial admin password, min 12 chars (env: AEGIS_ADMIN_PASSWORD)
  --dir <path>          Install directory (default: /opt/aegis)
  --repo <url>          Git repository URL
Example:
  bash deploy/bootstrap.sh --domain aegis.example.com --email admin@example.com --password 'ChangeMeNow123'
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --domain) DOMAIN="$2"; shift 2 ;;
    --email) ADMIN_EMAIL="$2"; shift 2 ;;
    --password) ADMIN_PASSWORD="$2"; shift 2 ;;
    --dir) APP_DIR="$2"; shift 2 ;;
    --repo) REPO_URL="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 1 ;;
  esac
done

if [ "$(id -u)" -ne 0 ]; then
  SUDO="sudo"
else
  SUDO=""
fi
RUN_USER="${SUDO_USER:-$USER}"
RUN_GROUP="$(id -gn "$RUN_USER" 2>/dev/null || echo "$RUN_USER")"

echo "==> Installing base packages"
if command -v apt-get >/dev/null 2>&1; then
  $SUDO apt-get update -y
  $SUDO apt-get install -y --no-install-recommends git curl openssl ca-certificates python3
fi

echo "==> Installing Docker Engine"
if ! command -v docker >/dev/null 2>&1; then
  curl -fsSL https://get.docker.com | $SUDO sh
fi
$SUDO systemctl enable --now docker >/dev/null 2>&1 || true
if [ -n "$SUDO" ]; then
  $SUDO usermod -aG docker "$USER" || true
fi
DOCKER="$SUDO docker"

echo "==> Fetching AEGIS into $APP_DIR"
if [ -d "$APP_DIR/.git" ]; then
  git -C "$APP_DIR" pull --ff-only
else
  $SUDO mkdir -p "$APP_DIR"
  $SUDO chown "$RUN_USER:$RUN_GROUP" "$APP_DIR" 2>/dev/null || true
  git clone --depth 1 "$REPO_URL" "$APP_DIR"
fi
cd "$APP_DIR"

if [ ! -f .env ]; then
  if [ -z "$DOMAIN" ]; then
    # No domain supplied: use free wildcard DNS that maps a hostname to this
    # server's public IP (no signup, no DNS setup; Caddy still gets a real
    # Let's Encrypt certificate). Example: aegis.203.0.113.10.sslip.io
    PUBLIC_IP="$(curl -fsS --max-time 5 https://api.ipify.org 2>/dev/null || true)"
    if printf '%s' "$PUBLIC_IP" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$'; then
      DOMAIN="aegis.${PUBLIC_IP}.sslip.io"
      echo "==> No --domain given; using free auto-DNS hostname: https://${DOMAIN}"
    elif [ -t 0 ]; then
      read -r -p "Public domain (e.g. aegis.example.com): " DOMAIN
    else
      echo "ERROR: --domain is required (could not auto-detect public IP)" >&2; exit 1
    fi
  fi
  if [ -z "$ADMIN_EMAIL" ]; then
    ADMIN_EMAIL="admin@aegis.local"
  fi
  if [ -z "$ADMIN_PASSWORD" ]; then
    if [ -t 0 ]; then
      read -r -s -p "Admin password (min 12 chars): " ADMIN_PASSWORD; echo
    else
      echo "ERROR: --password is required on first run" >&2; exit 1
    fi
  fi
  if [ "${#ADMIN_PASSWORD}" -lt 12 ]; then
    echo "ERROR: admin password must be at least 12 characters" >&2; exit 1
  fi
  if ! printf '%s' "$DOMAIN" | grep -Eq '^[A-Za-z0-9.-]+$'; then
    echo "ERROR: invalid domain: $DOMAIN" >&2; exit 1
  fi

  echo "==> Generating .env with fresh secrets"
  SECRET_KEY="$(openssl rand -hex 32)"
  PII_SALT="$(openssl rand -hex 16)"
  DB_PASSWORD="$(openssl rand -hex 24)"
  export DOMAIN ADMIN_EMAIL ADMIN_PASSWORD SECRET_KEY PII_SALT DB_PASSWORD
  python3 - <<'PY'
import os
from pathlib import Path

env = Path("deploy/.env.example")
values = {
    "DOMAIN": os.environ["DOMAIN"],
    "NEXT_PUBLIC_API_URL": f"https://{os.environ['DOMAIN']}",
    "ALLOWED_ORIGINS": f"https://{os.environ['DOMAIN']}",
    "SECRET_KEY": os.environ["SECRET_KEY"],
    "AEGIS_PII_MASK_SALT": os.environ["PII_SALT"],
    "DB_PASSWORD": os.environ["DB_PASSWORD"],
    "DATABASE_URL": f"postgresql+asyncpg://aegis:{os.environ['DB_PASSWORD']}@postgres:5432/aegis",
    "AEGIS_ADMIN_EMAIL": os.environ["ADMIN_EMAIL"],
    "AEGIS_ADMIN_PASSWORD": os.environ["ADMIN_PASSWORD"],
}
lines = []
for line in env.read_text().splitlines():
    key = line.split("=", 1)[0] if "=" in line and not line.lstrip().startswith("#") else None
    if key in values:
        line = f"{key}={values.pop(key)}"
    lines.append(line)
for key, value in values.items():
    lines.append(f"{key}={value}")
Path(".env.tmp").write_text("\n".join(lines) + "\n")
PY
  $SUDO mv .env.tmp .env
  $SUDO chown "$RUN_USER:$RUN_GROUP" .env 2>/dev/null || true
  $SUDO chmod 600 .env
else
  echo "==> Keeping existing .env"
fi

echo "==> Pulling images (falling back to local build if registry images are unavailable)"
if $DOCKER compose pull; then
  $DOCKER compose up -d --remove-orphans
else
  echo "==> Registry pull failed; building images locally"
  $DOCKER compose up -d --build --remove-orphans
fi

DOMAIN_VALUE="$($SUDO grep '^DOMAIN=' .env | cut -d= -f2-)"
echo
echo "AEGIS is starting at https://${DOMAIN_VALUE}"
echo "  Status: docker compose -f ${APP_DIR}/docker-compose.yml ps"
echo "  Logs:   docker compose -f ${APP_DIR}/docker-compose.yml logs -f"
echo "TLS certificates are issued automatically by Caddy once DNS points at this server."
