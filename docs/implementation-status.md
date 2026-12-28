# Implementation status

## Milestone 1 — offline persistence foundation

Status: implementation in progress; not production-ready.

### Delivered in this branch
- Deterministic user-scoped local paths with an explicit deployment override.
- SQLite engine configured for foreign-key enforcement, WAL journaling, bounded busy timeout, and FULL synchronous durability.
- Initial schema version registry and append-only SQLite triggers for audit and local event records.
- Unit tests for path resolution, database initialization, WAL/FK settings, and append-only protections.

### Current boundaries and known gaps
- The schema currently contains infrastructure event tables only; identity, organization, staff, template, and credential repositories are not yet implemented.
- Hash-chain generation/verification and an application-level audit writer are pending. The current event hash columns are storage fields, not proof of tamper resistance.
- Backup verification and staged restore are pending.
- SQLite triggers are defense-in-depth, not a security boundary against an administrator who can modify the database file directly. Signed external checkpoints and restricted OS file permissions remain required for stronger tamper evidence.
- No mobile transfer listener, network synchronization, or cloud dependency is introduced.

### Release gate
Do not treat this milestone as complete until CI passes on the current branch head and migration, transaction rollback, duplicate idempotency, backup/restore, and Windows filesystem tests are added.
