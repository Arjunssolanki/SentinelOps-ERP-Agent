#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="./backups"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
mkdir -p "$BACKUP_DIR"

docker exec sentinel_mysql_erp mysqldump -u"$MYSQL_USER" -p"$MYSQL_PASSWORD" "$MYSQL_DATABASE" > "$BACKUP_DIR/sentinel_erp_$TIMESTAMP.sql"

ls -tp "$BACKUP_DIR"/sentinel_erp_*.sql | tail -n +8 | xargs -I {} rm -- {}
echo "Backup completed: $BACKUP_DIR/sentinel_erp_$TIMESTAMP.sql"
