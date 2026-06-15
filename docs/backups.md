# Backups

Production on the cloud VPS is backed up nightly with restic to encrypted off-site
storage. The job dumps every database first, then backs up the dumps plus config in
one encrypted, deduplicated restic run.

## Contents

- [What is backed up](#what-is-backed-up)
- [Schedule and retention](#schedule-and-retention)
- [Restore](#restore)

## What is backed up

The nightly job runs in order:

1. **Database dumps.** `pg_dump` over each logical database in the shared Postgres
   instance (see ADR
   [`0004`](decisions/0004-shared-postgres-on-prod.md)), written to a dump
   directory on the host.
2. **restic backup.** The dump directory plus relevant config is backed up to an
   off-site repository over SFTP. The repository is encrypted; the passphrase lives
   in a root-only file on the host (`600`) and in a password manager, never in the
   repo or the backup script.

## Schedule and retention

- **Schedule:** nightly, early morning UTC, via a `cron.d` entry. Output is logged
  on the host.
- **Retention:** restic `forget --prune` runs after each backup with a
  keep-policy:

  | Keep | Count |
  |------|-------|
  | Daily | 7 |
  | Weekly | 4 |
  | Monthly | 6 |

  Pruning is automatic, so the off-site repository does not grow without bound.

The repository target is off-site cloud storage (SFTP), separate from the VPS it is
backing up - the box being backed up is not the box holding the only copy.

## Restore

restic restores are file-level: list snapshots, pick one, restore the dump
directory, then load the chosen `pg_dump` back into the target database. Because the
dumps are per-database, a single service can be restored without touching the
others - which is the upside of the per-database dump strategy on top of one shared
Postgres instance.

> Roadmap: add backup-success monitoring (alert if a nightly run is missed or the
> repository goes stale) so a silent backup failure surfaces before a restore needs
> it.
