# 0004 - One shared Postgres on the production VPS

## Context

The production VPS runs several FastAPI services, each owning its own logical
database. The choice was one Postgres container hosting every database, or one
Postgres container per service. The VPS is small (4 vCPU / 7.6 GB RAM).

## Decision

A single shared Postgres container holding all production databases, with one
logical database per service. The services join a shared Docker network and resolve
the database by container name; one service owns the base compose file that starts
it, and the others assume it is already up.

- **Lower overhead.** One Postgres process, one shared buffer pool, one thing to
  back up and tune. On a 7.6 GB box, N separate Postgres containers would waste
  memory on N copies of the same baseline footprint.
- **Small fleet, one owner.** A handful of services, all mine, all deployed the
  same way. The isolation a per-service database buys is mostly there already, at
  the schema/database level inside one instance.
- **Simpler backups.** One `pg_dump` pass over all databases feeds one restic run.
  See [`../backups.md`](../backups.md).

## Consequences

- **Shared blast radius.** One Postgres instance is a single point of failure for
  all production APIs, and a runaway query in one service can starve the others.
  This is the real trade-off and I accept it at this scale.
- **Startup ordering.** Because the database lives in one service's compose file and
  the others do not define it, it has to come up first after a reboot. Handled with
  restart policy and a documented start order, not magic.
- Staging is kept fully separate - its own network, its own Postgres - so test load
  and test data never touch production. The shared-instance decision is scoped to
  production services only.
- The clean upgrade path, if one service outgrows the shared instance, is to split
  just that service onto its own database. Per-database, not all-or-nothing.
