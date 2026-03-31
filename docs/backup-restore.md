# ArchLens Backup & Restore

## Table of Contents

1. [Backup Script](#backup-script)
2. [Running a Manual Backup](#running-a-manual-backup)
3. [Backup Verification](#backup-verification)
4. [Restore Procedure](#restore-procedure)
5. [Scheduling Automated Backups](#scheduling-automated-backups)
6. [Storage Guidance](#storage-guidance)

---

## Backup Script

The backup script lives at `scripts/archlens-backup.sh`. It uses `pg_dump` in **custom format**
(compressed, suitable for `pg_restore`) and automatically prunes backups older than 7 days.

**What it backs up**: The entire `archlens` PostgreSQL database — all tables including
`scan_jobs`, `scan_repo_status`, `nodes`, `edges`, `app_settings`.

**What it does NOT back up**: Docker volumes containing repo clones (`repo_work`). These are
ephemeral and recreated by the worker on the next scan.

### Script overview

```bash
# Location
scripts/archlens-backup.sh

# Usage
./scripts/archlens-backup.sh [backup_dir]

# Default backup directory: ./backups
# Output file format: archlens_YYYYMMDD_HHMMSS.dump
```

The script:
1. Creates the backup directory if it does not exist.
2. Runs `pg_dump` via `docker compose exec` into the running `db` container.
3. Validates the output file is non-empty (exits with error code 1 if empty).
4. Reports the file size.
5. Prunes any `.dump` files in the same directory older than 7 days.

---

## Running a Manual Backup

Ensure you run this from the **repo root** (same directory as `docker-compose.yml`):

```bash
# Backup to default ./backups directory
./scripts/archlens-backup.sh

# Backup to a custom directory
./scripts/archlens-backup.sh /mnt/nas/archlens-backups
```

Example output:

```
→ Starting backup: ./backups/archlens_20260115_023000.dump
→ Backup complete: ./backups/archlens_20260115_023000.dump (4.2M)
→ Old backups pruned (keeping last 7 days)
```

Make the script executable if needed:

```bash
chmod +x scripts/archlens-backup.sh
```

---

## Backup Verification

After each backup, verify it is valid and restorable:

```bash
# Check the file is non-empty
ls -lh ./backups/archlens_<TIMESTAMP>.dump

# Verify the pg_dump file structure (pg_restore --list reads the TOC without restoring)
docker compose exec -T db pg_restore \
  --list \
  --username=archlens \
  < ./backups/archlens_<TIMESTAMP>.dump | head -20
```

A healthy TOC listing looks like:

```
; Archive created at ...
; dbname: archlens
; ...
2; 2615 2200 SCHEMA - public postgres
...
```

If `pg_restore --list` exits with a non-zero code or prints nothing, the backup is corrupt.
Take a fresh backup immediately.

---

## Restore Procedure

> ⚠️ **Warning**: Restoring overwrites all existing data. Ensure you have confirmed the backup is
> valid before proceeding.

### Step 1 — Stop API and worker

Keep the database running so you can interact with it.

```bash
docker compose stop api worker
```

### Step 2 — Drop and recreate the database

```bash
docker compose exec -T db psql \
  --username=archlens \
  --dbname=postgres \
  -c "DROP DATABASE IF EXISTS archlens;" \
  -c "CREATE DATABASE archlens OWNER archlens;"
```

> Connect to `postgres` (not `archlens`) so you can drop the target database.

### Step 3 — Restore from backup

```bash
docker compose exec -T db pg_restore \
  --username=archlens \
  --dbname=archlens \
  --format=custom \
  --no-password \
  --no-owner \
  --role=archlens \
  < ./backups/archlens_<TIMESTAMP>.dump
```

### Step 4 — Restart services

```bash
docker compose up -d api worker
```

The API will skip Alembic migrations (the restored schema is already current) and start normally.

### Step 5 — Verify

```bash
# Check health
curl -s http://localhost:8000/api/v1/health/ready | jq .

# Spot-check row counts
docker compose exec -T db psql \
  --username=archlens \
  --dbname=archlens \
  --no-password \
  -c "SELECT schemaname, tablename, n_live_tup FROM pg_stat_user_tables ORDER BY n_live_tup DESC;"
```

---

## Scheduling Automated Backups

### Using cron

Edit the crontab on the host machine:

```bash
crontab -e
```

Add a daily backup at 02:00 UTC, writing to `/opt/archlens-backups`:

```cron
0 2 * * * cd /path/to/archlens && ./scripts/archlens-backup.sh /opt/archlens-backups >> /var/log/archlens-backup.log 2>&1
```

Replace `/path/to/archlens` with the absolute path to your repo root.

**Verify the cron job runs**:

```bash
# After the first scheduled run, check the log
tail -20 /var/log/archlens-backup.log

# Check backup files were created
ls -lh /opt/archlens-backups/
```

### Pre-upgrade hook

Always take a manual backup before running an upgrade:

```bash
./scripts/archlens-backup.sh
git pull origin main
docker compose build
docker compose up -d
```

---

## Storage Guidance

| Guideline | Detail |
|-----------|--------|
| **Retention** | Script prunes automatically after 7 days. Adjust `-mtime +7` in the script to change. |
| **Offsite copies** | Sync `./backups/` to an S3-compatible bucket or NAS. Use `rclone`, `aws s3 sync`, or `rsync`. |
| **Separate host** | Store backups on a different physical host/volume than the database. A disk failure that takes down the DB should not take down the backups. |
| **Encryption** | The `pg_dump` output is unencrypted. Encrypt at rest (LUKS, EBS encryption, S3 SSE) or pipe through `gpg` before storing remotely. |
| **Backup size** | A typical ArchLens database with ~500 repos scanned is 50–200 MB compressed. Monitor growth over time. |
| **Test restores** | Run a restore drill monthly to a staging environment. A backup you haven't tested is not a backup. |
