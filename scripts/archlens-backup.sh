#!/usr/bin/env bash
# archlens-backup.sh — Create a pg_dump backup of the ArchLens database.
#
# Usage:
#   ./scripts/archlens-backup.sh [backup_dir]
#
# Arguments:
#   backup_dir   Directory to write the backup file (default: ./backups)
#
# Requirements:
#   - Must be run from the repo root (where docker-compose.yml lives)
#   - The db container must be running
#
# The backup file is named archlens_YYYYMMDD_HHMMSS.dump (pg_dump custom format).
# Backups older than 7 days in the backup directory are automatically removed.

set -euo pipefail

BACKUP_DIR="${1:-./backups}"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BACKUP_FILE="${BACKUP_DIR}/archlens_${TIMESTAMP}.dump"

mkdir -p "$BACKUP_DIR"

# Clean up the (possibly empty/partial) backup file on any error
cleanup() {
  local exit_code=$?
  if [ $exit_code -ne 0 ] && [ -f "$BACKUP_FILE" ]; then
    echo "ERROR: Backup failed (exit $exit_code). Removing incomplete file: $BACKUP_FILE"
    rm -f "$BACKUP_FILE"
  fi
  exit $exit_code
}
trap cleanup EXIT

echo "→ Starting backup: $BACKUP_FILE"

docker compose exec -T db pg_dump \
  --username=archlens \
  --dbname=archlens \
  --format=custom \
  --no-password \
  > "$BACKUP_FILE"

if [ ! -s "$BACKUP_FILE" ]; then
  echo "ERROR: Backup file is empty. Aborting."
  rm -f "$BACKUP_FILE"
  exit 1
fi

echo "→ Backup complete: $BACKUP_FILE ($(du -sh "$BACKUP_FILE" | cut -f1))"

# Prune backups older than 7 days
find "$BACKUP_DIR" -name "archlens_*.dump" -mtime +7 -delete
echo "→ Old backups pruned (keeping last 7 days)"
