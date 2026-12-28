# Document 13 — Hybrid Implementation Roadmap

**Baseline:** UICMP Architecture Package v1.0 + Hybrid Offline Architecture Decision  
**Delivery approach:** small, independently testable milestones; no direct commits to `main`.

## Milestone 0 — Architecture and repository control

- Preserve the existing architecture package and lifecycle baseline.
- Record the hybrid decision and scope boundaries.
- Create a dedicated feature branch and reviewable pull request.
- Add CI checks for tests, formatting, type checking, dependency boundaries, and offline-policy tests.

**Exit criteria:** architecture decision reviewed; no change to the main branch; CI baseline green.

## Milestone 1 — Desktop foundation hardening

- Establish application configuration and deterministic data/asset paths.
- Add SQLAlchemy SQLite persistence, migrations, WAL, foreign keys, and busy timeout.
- Implement repository and unit-of-work boundaries.
- Persist append-only audit records and durable local event records.
- Add structured diagnostics with sensitive-data redaction.
- Establish database backup, verification, and staged restore.

**Exit criteria:** application starts without internet; data survives restart; migration and restore tests pass; UI has no direct database access.

## Milestone 2 — Identity and credential workflows

- Implement organizations, departments, people, memberships, and controlled custom fields.
- Implement users, roles, permissions, sessions, and maker-checker enforcement.
- Implement credential types, immutable versions, approvals, expiry, revocation, and archive workflows.
- Enforce certified-template requirements at application-service boundaries.

**Exit criteria:** lifecycle and authorization tests cover allowed and denied transitions; no physical-delete path exists.

## Milestone 3 — Templates, photos, and print pipeline

- Implement versioned template models and certification workflow.
- Implement local photo intake, quality checks, and original/processed history.
- Implement deterministic PNG/PDF generation and artifact fingerprints.
- Implement printer profiles, preview, queue, batch print, reprint reasons, and history.

**Exit criteria:** preview-to-print calibration is documented; generation and batch performance targets are measured; failed print items can be retried without duplicating completed items.

## Milestone 4 — Mobile companion, offline-first

- Define and version shared desktop/mobile intake contracts.
- Build mobile local encrypted draft storage and durable outbox.
- Implement person pre-registration, photo capture/import, validation, and submission history.
- Keep mobile actions limited to draft intake and proposed changes.

**Exit criteria:** airplane-mode tests pass; app restarts preserve drafts; no approval, final issue, or print capability is exposed.

## Milestone 5 — Controlled local transfer

- Implement device enrollment, pairing, revocation, and mutual authentication.
- Implement signed/encrypted packages and attachment hashing.
- Implement desktop validation, quarantine, preview, atomic import, idempotency, and conflict review.
- Add removable-media export/import using the same package format.

**Exit criteria:** replay, tampering, duplicate, interrupted transfer, invalid schema, and conflict tests pass; no internet route is used.

## Milestone 6 — Pilot, packaging, and operational readiness

- Package Windows installer and mobile builds.
- Establish supported OS/device matrix and reference hardware.
- Run load, security, recovery, accessibility, and bilingual UI checks.
- Execute a controlled institutional pilot and record defects before production release.

**Exit criteria:** all release gates in Document 12 pass; unresolved critical/high defects block release.

## Engineering quality gates

- Python 3.11+; type annotations on production code.
- Ruff formatting/linting and MyPy strict for the agreed typed scope.
- Pytest unit, integration, migration, and security regression tests.
- Dependency direction enforced by tests or static checks.
- No network dependency in desktop core tests.
- No secrets, personal photos, or identity payloads in logs.
- Every data migration has upgrade, integrity, and recovery tests.
- Pull requests must include test evidence and a risk note.

## Performance verification

The existing targets (desktop startup <5s, common search/open <1s, single generation <2s, 1,000-card batch <10min, full restore <15min) remain targets. Hybrid targets are defined in Document 12. Every benchmark must identify CPU, RAM, storage, OS, dataset size, and warm/cold cache state. No target is considered met based only on design intent.

## Current implementation status

This roadmap is a plan, not evidence that milestones have been completed. Each milestone must be closed with code, tests, CI evidence, and a reviewable pull request.
