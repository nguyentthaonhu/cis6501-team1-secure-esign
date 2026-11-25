#!/usr/bin/env bash
# Start the local development environment: run migrations, start Mailpit, and start Uvicorn.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [[ ! -f ".venv/bin/activate" ]]; then
  echo "Error: .venv not found. Create it first with: python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt" >&2
  exit 1
fi

if [[ ! -f ".env" ]]; then
  echo "Error: .env not found. Copy .env.example to .env and configure APP_SECRET and database URLs." >&2
  exit 1
fi

# shellcheck disable=SC1091
source ".venv/bin/activate"

echo "Running database migrations (alembic upgrade head)..."
alembic upgrade head

MAILPIT_PID=""
cleanup() {
  if [[ -n "$MAILPIT_PID" ]] && kill -0 "$MAILPIT_PID" 2>/dev/null; then
    echo ""
    echo "Stopping Mailpit (PID $MAILPIT_PID)..."
    kill "$MAILPIT_PID" 2>/dev/null || true
    wait "$MAILPIT_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

if command -v mailpit >/dev/null 2>&1; then
  if mailpit readyz >/dev/null 2>&1; then
    echo "Mailpit is already running at http://localhost:8025 (SMTP localhost:1025)."
  else
    echo "Starting Mailpit in background..."
    mailpit >/dev/null 2>&1 &
    MAILPIT_PID=$!

    for _ in $(seq 1 20); do
      if mailpit readyz >/dev/null 2>&1; then
        break
      fi
      sleep 0.25
    done

    if mailpit readyz >/dev/null 2>&1; then
      echo "Mailpit ready at http://localhost:8025 (SMTP localhost:1025)."
    else
      echo "Warning: Mailpit started (PID $MAILPIT_PID) but readyz did not respond yet." >&2
    fi
  fi
else
  echo "Warning: 'mailpit' binary not found in PATH. Email sending will fail unless an SMTP server is running on localhost:1025." >&2
fi

echo ""
echo "Starting FastAPI server..."
echo "  API Docs (Swagger): http://localhost:8000/docs"
echo "  Health Check:       http://localhost:8000/health"
echo "  Mailpit Web Inbox:  http://localhost:8025"
echo ""

uvicorn app.main:app --reload "$@"
