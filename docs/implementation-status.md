# Implementation status

## Milestone 1 — offline persistence foundation

Status: implementation in progress; not production-ready.

### Delivered in this branch
- Deterministic user-scoped local paths with an explicit deployment override.
- SQLite engine configured for foreign-key enforcement, WAL journaling, bounded busy timeout, and FULL synchronous durability.
- Schema V5 with additive V1/V2/V3-to-V4 migration support and preservation/backfill of legacy entity rows.
- Versioned printer profiles with immutable rows and print-job foreign-key support.
- Immutable credential-version snapshots containing card number, issue/expiry dates, source data, template version, asset hashes, rendering metadata, and a generated SHA-256 snapshot hash.
- Canonical JSON hashing and tamper verification for credential snapshots.
- Serialized append-only audit-chain writer with predecessor hashes and chain verification.
- Permission-gated print-job release with mandatory reason and an audit event.
- Print-job item records with per-card sequence and status, linked to immutable credential versions.
- Draft template versions remain editable; certification is a one-way transition to immutable state.
- Person profiles, organizations, departments, and time-bounded memberships with validated hierarchy and dates.
- Transactional Unit of Work and repository boundaries; person, organization, department, and membership creation emits audit events.
- RBAC persistence with atomic permissions and a fail-closed printing.job.release permission check.
- Append-only triggers for audit/events and immutable template, credential, and printer profile versions.
- Unit tests for V1 migration preservation, schema constraints, append-only behavior, and permission enforcement.

### Current boundaries and known gaps
- Employee/staff-specific extensions, identity search/indexing, update/archive workflows, template authoring, and credential repositories are not yet implemented.
- Credential snapshot hash generation and verification are implemented; end-to-end credential issuance and artifact rendering services remain pending.
- Permission storage and checking are implemented; user authentication, role administration workflows, and audited permission changes are pending.
- Print-job storage exists; printer discovery, rendering, queue workers, driver integration, and actual PVC/A4 printing are not yet implemented.
- Audit chain generation and verification are implemented locally. A signed external checkpoint/export is still needed to detect an attacker who can rewrite the database and recompute the entire chain.
- Backup verification and staged restore are pending.
- SQLite triggers are defense-in-depth, not protection against an administrator who can directly alter the database file.
- No mobile transfer listener, network synchronization, or cloud dependency is introduced.

### Release gate
Do not treat this milestone as complete until CI passes on the current branch head and migration rollback, transaction failure, duplicate idempotency, backup/restore, Windows filesystem, and real printer integration tests are added.
