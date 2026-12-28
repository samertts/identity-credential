# Universal Identity & Credential Management Platform (UICMP)

UICMP is an offline-first identity and credential lifecycle platform for institutional use. The Windows desktop application remains the authoritative system for approvals, credential generation, printing, administration, audit, backup, and recovery. A separately secured mobile companion is planned for offline draft intake and photo capture.

## Architecture Package

1. [System Architecture Specification](docs/architecture-package-v1/01-system-architecture-specification.md)
2. [Domain Model Specification](docs/architecture-package-v1/02-domain-model-specification.md)
3. [Database Specification](docs/architecture-package-v1/03-database-specification.md)
4. [Template Engine Specification](docs/architecture-package-v1/04-template-engine-specification.md)
5. [Printing Engine Specification](docs/architecture-package-v1/05-printing-engine-specification.md)
6. [Photo Intelligence Specification](docs/architecture-package-v1/06-photo-intelligence-specification.md)
7. [Security & Audit Specification](docs/architecture-package-v1/07-security-audit-specification.md)
8. [Backup & Recovery Specification](docs/architecture-package-v1/08-backup-recovery-specification.md)
9. [UI/UX Blueprint](docs/architecture-package-v1/09-ui-ux-blueprint.md)
10. [Development Standards Specification](docs/architecture-package-v1/10-development-standards-specification.md)
11. [Architecture Review Register](docs/architecture-package-v1/11-review-register.md)
12. [Hybrid Offline Architecture Decision](docs/architecture-package-v1/12-hybrid-offline-architecture.md)
13. [Hybrid Implementation Roadmap](docs/architecture-package-v1/13-hybrid-implementation-roadmap.md)

## Non-negotiable constraints

- Desktop and mobile workflows must remain usable without internet.
- No cloud hosting, SaaS dependency, telemetry, or public internet synchronization.
- Windows desktop is authoritative for credential approvals, template certification, final generation, and printing.
- Mobile companion is limited to offline draft intake and photo capture in the initial release.
- Data exchange is explicit, authenticated, encrypted, signed, validated, auditable, and idempotent.
- Conflicts are reviewed by an authorized operator; no last-write-wins for authoritative identity or credential data.
- SQLite is the desktop V1 database, behind repository and unit-of-work boundaries for future migration.
- Clean Architecture, versioned records, append-only audit, and no physical deletion are mandatory.
- Template certification and credential approval are production gates.

## Technology baseline

- Desktop: Python 3.11+, PySide6, SQLite, SQLAlchemy.
- Local document/artifact generation: ReportLab, Pillow, QR tooling.
- Image quality/capture assistance: OpenCV where justified and benchmarked.
- Mobile: implementation choice is deferred until shared contracts, threat model, and offline storage requirements are validated.
- Testing: pytest, Ruff, and strict typing for production modules.

## Delivery policy

Development occurs on feature branches. `main` remains protected by review and CI. A milestone is not complete until its implementation, tests, and evidence are present in a pull request.
