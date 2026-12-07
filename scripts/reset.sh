#!/usr/bin/env bash
# Reset the local development database (esign_db), re-run migrations, and clear local PDF storage.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

RECREATE_DB=false
AUTO_CONFIRM=false

for arg in "$@"; do
  case "$arg" in
    --recreate-db)
      RECREATE_DB=true
      ;;
    -y|--yes)
      AUTO_CONFIRM=true
      ;;
    -h|--help)
      echo "Usage: scripts/reset.sh [--recreate-db] [-y|--yes]"
      echo "  --recreate-db  Drop and recreate esign_db via postgres superuser (uses sudo)"
      echo "  -y, --yes      Skip interactive confirmation prompt"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      echo "Usage: scripts/reset.sh [--recreate-db] [-y|--yes]" >&2
      exit 1
      ;;
  esac
done

if [[ ! -f ".venv/bin/activate" ]]; then
  echo "Error: .venv not found. Create it first with: python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt" >&2
  exit 1
fi

if [[ ! -f ".env" ]]; then
  echo "Error: .env not found. Copy .env.example to .env first." >&2
  exit 1
fi

echo "WARNING: This will permanently wipe local development data:"
if [[ "$RECREATE_DB" == "true" ]]; then
  echo "  1. Drop and recreate PostgreSQL database 'esign_db' (via sudo -u postgres)."
else
  echo "  1. Drop and recreate the 'public' schema in DATABASE_URL (esign_db), deleting all workflows, approvers, and tokens."
fi
echo "  2. Re-apply all Alembic migrations (alembic upgrade head)."
echo "  3. Delete all locally uploaded and generated PDF files under storage/."
echo "  (Note: 'esign_test_db' will NOT be modified.)"
echo ""

if [[ "$AUTO_CONFIRM" != "true" ]]; then
  read -r -p "Are you sure you want to continue? [y/N]: " reply || true
  case "${reply,,}" in
    y|yes)
      ;;
    *)
      echo "Reset cancelled. No changes were made."
      exit 0
      ;;
  esac
fi

# shellcheck disable=SC1091
source ".venv/bin/activate"

if [[ "$RECREATE_DB" == "true" ]]; then
  echo "Dropping and recreating esign_db via postgres superuser..."
  sudo -u postgres psql -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS esign_db WITH (FORCE);"
  sudo -u postgres psql -v ON_ERROR_STOP=1 -c "CREATE DATABASE esign_db OWNER esign_user;"
else
  echo "Resetting schema in DATABASE_URL (esign_db)..."
  python3 - <<'PY'
import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

load_dotenv(".env")
db_url = os.environ.get("DATABASE_URL", "")
if not db_url:
    raise SystemExit("DATABASE_URL is not set in .env")

parsed = make_url(db_url)
if parsed.database == "esign_test_db":
    raise SystemExit("Refusing to reset esign_test_db via reset.sh")

engine = create_engine(db_url)
with engine.begin() as conn:
    conn.execute(text("DROP SCHEMA public CASCADE"))
    conn.execute(text("CREATE SCHEMA public"))
engine.dispose()
print(f"Schema reset complete for database '{parsed.database}'.")
PY
fi

echo "Applying Alembic migrations (alembic upgrade head)..."
alembic upgrade head

echo "Clearing local uploaded and generated PDFs under storage/..."
python3 - <<'PY'
import os
import shutil
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(".env")
repo_root = Path.cwd().resolve()
storage_root = (repo_root / "storage").resolve()
upload_dir = Path(os.getenv("UPLOAD_DIR", "storage/uploads"))
if not upload_dir.is_absolute():
    upload_dir = (repo_root / upload_dir).resolve()

dirs_to_clear = {storage_root / "uploads", storage_root / "finalized", storage_root / "generated"}
if storage_root in upload_dir.parents or upload_dir == storage_root:
    dirs_to_clear.add(upload_dir)

for target in sorted(dirs_to_clear):
    if target.exists() and target.is_dir():
        for entry in target.iterdir():
            if entry.name == ".gitkeep":
                continue
            if entry.is_dir():
                shutil.rmtree(entry)
            else:
                entry.unlink()
        print(f"Cleared {target.relative_to(repo_root)}/")
PY

echo "Local development environment reset complete."
