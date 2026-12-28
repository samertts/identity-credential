# Implementation status

## Milestone 1 — offline persistence foundation

Status: implementation in progress; not production-ready.

### Delivered in this branch
- Deterministic user-scoped local paths with an explicit deployment override.
- SQLite engine configured for foreign-key enforcement, WAL journaling, bounded busy timeout, and FULL synchronous durability.
- Schema V2 with an additive V1-to-V2 migration path.
- Versioned printer profiles with immutable rows and print-job foreign-key support.
- Immutable credential-version snapshots containing card number, issue/expiry dates, source data, template version, asset hashes, rendering metadata, and snapshot hash.
- RBAC persistence with atomic permissions and a fail-closed printing.job.release permission check.
- Append-only triggers for audit/events and immutable template, credential, and printer profile versions.
- Unit tests for V1 migration preservation, schema constraints, append-only behavior, and permission enforcement.

### Current boundaries and known gaps
- Full identity, organization, staff, template authoring, and credential repositories are not yet implemented.
- Credential snapshot hash generation/verification and issuance services are pending; snapshot hash is currently a required stored value only.
- Permission storage and checking are implemented; user authentication, role administration workflows, and audited permission changes are pending.
- Print-job storage exists; printer discovery, rendering, queue workers, driver integration, and actual PVC/A4 printing are not yet implemented.
- Hash-chain generation/verification and an application-level audit writer remain pending; hash columns alone do not provide tamper evidence.
- Backup verification and staged restore are pending.
- SQLite triggers are defense-in-depth, not protection against an administrator who can directly alter the database file.
- No mobile transfer listener, network synchronization, or cloud dependency is introduced.

### Release gate
Do not treat this milestone as complete until CI passes on the current branch head and migration rollback, transaction failure, duplicate idempotency, backup/restore, Windows filesystem, and real printer integration tests are added.
