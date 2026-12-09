#!/usr/bin/env bash
set -euo pipefail

DB_PATH="/var/lib/cloudpulse/cloudpulse.db"
BACKUP_DIR="/var/lib/cloudpulse/backups"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"

mkdir -p "$BACKUP_DIR"
if [ -f "$DB_PATH" ]; then
  sqlite3 "$DB_PATH" ".backup '${BACKUP_DIR}/cloudpulse-${TIMESTAMP}.db'"
  # Retain last 14 backups
  ls -1t "${BACKUP_DIR}"/cloudpulse-*.db 2>/dev/null | tail -n +15 | xargs -r rm -f
  echo "Backed up $DB_PATH to ${BACKUP_DIR}/cloudpulse-${TIMESTAMP}.db"
else
  echo "Database not found at $DB_PATH; skipping backup."
fi
