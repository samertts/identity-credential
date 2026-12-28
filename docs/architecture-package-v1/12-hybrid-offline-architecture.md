# Document 12 — Hybrid Offline Architecture Decision

**Status:** Accepted for implementation baseline  
**Decision date:** 2026-12-28  
**Supersedes:** The V1 assumption that Windows desktop is the only client. It does not supersede the offline-first, local-data, or no-cloud constraints.

## 1. Decision

UICMP will use a hybrid, offline-first architecture:

- **Windows Desktop (PySide6):** authoritative institutional workstation for identity records, credential lifecycle, approvals, template certification, artifact generation, print queues, administration, audit, backup, and recovery.
- **Mobile companion (Android/iOS):** offline-capable capture and field-work client for authorized, limited workflows such as person pre-registration, photo capture/import, data validation, and submission of draft records. It is not an approval authority and does not print directly in the first release.
- **PWA:** not part of the first implementation milestone. It may be evaluated later for low-risk read-only or intake workflows only after security, storage, and offline behavior are proven. A PWA must not become a cloud dependency.

The desktop system remains fully usable with all network interfaces disconnected. Mobile devices also retain locally captured drafts while disconnected.

## 2. Non-negotiable constraints

1. No cloud hosting, SaaS dependency, telemetry, remote analytics, or mandatory internet access.
2. No public internet API calls in production workflows.
3. Windows Desktop remains the authoritative source for issued credentials and approvals.
4. Mobile devices may create local drafts, but cannot approve, certify templates, revoke credentials, or issue final credential artifacts.
5. Data exchange is explicit and auditable. The first supported path is a locally initiated transfer over a trusted institutional LAN; signed removable-media packages are the fallback where LAN is unavailable.
6. No automatic last-write-wins for identity, employment, or credential fields.
7. No physical deletion of business records. Corrections, archival, revocation, and superseding versions are auditable.
8. Every imported package is validated before commit; invalid packages are quarantined and never partially applied.
9. All clients use the same versioned domain contracts, validation rules, and stable identifiers.
10. The desktop remains functional if the mobile app, LAN, transfer service, or removable media is unavailable.

## 3. Authority and data ownership

| Capability | Windows Desktop | Mobile Companion |
|---|---|---|
| Search institutional records | Full, local | Limited cached records only, when authorized |
| Create person record | Full | Draft intake only |
| Capture/import photo | Yes | Yes, local draft |
| Edit authoritative identity | Yes, permission-controlled | Submit proposed changes only |
| Approve/reject credential | Yes, maker-checker | No |
| Certify/publish templates | Yes | No |
| Generate final PNG/PDF | Yes | No in initial release |
| Print/reprint | Yes, permission and reason controls | No in initial release |
| Audit and recovery | Full authority | Local activity log and transfer receipts |
| Issue/revoke credential | Yes, policy-controlled | No |

## 4. Offline transfer model

### 4.1 First release: explicit store-and-forward

The mobile client stores submissions in a local encrypted application store. Each submission receives:
- globally unique submission ID;
- source device ID and application version;
- schema and contract version;
- creation timestamp in UTC;
- payload digest;
- attachment hashes;
- actor identity and authorization context;
- monotonically increasing local sequence number.

A user explicitly initiates transfer to the institutional desktop over a trusted local network. The desktop validates authentication, authorization, package signature/integrity, schema compatibility, attachment hashes, duplicate submission IDs, and business rules before presenting an import preview.

Where a LAN is unavailable, the client may export a signed, encrypted package to approved removable media. Import on the desktop follows the same validation and preview pipeline. Exported packages must not contain private keys.

### 4.2 Conflict handling

- Duplicate submission IDs are idempotently rejected or acknowledged as already processed.
- Exact duplicate persons are flagged for human review using configured matching signals; they are never silently merged.
- Conflicting field updates create a review item with before/after values and provenance.
- The desktop's approved record remains authoritative until an authorized operator accepts a proposed change.
- Credential numbers, approval decisions, template certification, and print history are never resolved by client timestamp.
- Rejected and quarantined submissions retain a reason and audit trail.

### 4.3 Network boundary

The transfer listener is disabled by default and starts only through an authorized local action. It binds only to an explicitly selected private interface, never to a public interface by default. The protocol uses mutual device authentication, encrypted transport, short-lived pairing credentials, replay protection, request size limits, and rate limits. No UPnP, port forwarding, or internet relay is permitted.

## 5. Local storage and security

- Desktop: SQLite with WAL, foreign keys, migrations, local managed asset storage, and verified backups.
- Mobile: encrypted local database and protected OS key storage; no credentials or secrets in plain preferences or logs.
- Device enrollment and revocation are administrator-controlled.
- Lost or retired devices can be revoked at the desktop. Revocation blocks future transfers; already exported packages remain subject to cryptographic and policy validation.
- Sensitive photos and identity data are excluded from diagnostic logs.
- Package encryption and signing keys are distinct. Key rotation and recovery procedures must be documented before production rollout.
- The application must not claim remote wipe when a device is offline.

## 6. Performance and reliability targets

Retain the approved desktop targets:
- cold startup under 5 seconds on the declared reference workstation;
- common identity search/open under 1 second for the agreed pilot dataset;
- single credential generation under 2 seconds after assets are cached;
- batch generation of 1,000 credentials under 10 minutes;
- full restore under 15 minutes for the declared reference dataset and storage device.

New hybrid targets to verify during pilot:
- mobile cold start under 3 seconds on the declared reference phone;
- draft save acknowledgement under 300 ms at p95, excluding camera capture;
- local transfer resumes safely after interruption and never duplicates committed records;
- imported package validation is atomic: either all accepted records commit, or none do;
- no loss of a locally saved draft after process termination or device restart.

Targets are testable acceptance criteria, not claims of achieved performance.

## 7. Failure behavior

| Failure | Required behavior |
|---|---|
| Internet unavailable | No impact; internet is not used |
| LAN unavailable | Mobile drafts remain queued locally |
| Desktop unavailable | Mobile drafts remain queued locally |
| Transfer interrupted | Resume/retry by submission ID; no duplicate commit |
| Schema version unsupported | Quarantine and show upgrade requirement |
| Signature/hash invalid | Reject package and write security event |
| Disk space low | Stop before commit; preserve source package and report |
| Device revoked | Reject new transfer; preserve local data for authorized export/recovery policy |
| Conflicting person data | Create review task; do not overwrite |
| Mobile app crashes | Recover durable local drafts on next launch |

## 8. Architecture boundaries

The existing Clean Architecture remains:
- Domain: framework-independent entities, policies, and lifecycle rules.
- Application: use cases, authorization, validation, import orchestration, and ports.
- Infrastructure: desktop persistence, mobile persistence adapters, cryptography, image handling, transfer adapters, and printing.
- Presentation: PySide6 desktop and a separately packaged mobile client.

Mobile and desktop must not maintain separate business-rule implementations. Contracts and validation rules are shared or generated from a single versioned source. The mobile client communicates through application-level contracts, never by directly accessing the desktop SQLite database.

## 9. Release gates

The hybrid feature is not production-ready until:
1. Threat model and device enrollment/revocation are reviewed.
2. Package signing, encryption, replay protection, and key lifecycle tests pass.
3. Interrupted-transfer and duplicate-submission tests pass.
4. Conflict review and atomic import tests pass.
5. Offline operation is verified with all network interfaces disabled.
6. Backup/restore includes transfer receipts and required local assets.
7. Privacy review confirms that photos and personal data do not leak to logs.
8. Pilot performance targets are measured on declared reference devices.

## 10. Explicitly deferred

- Cloud synchronization or hosting.
- Public internet APIs and push notification services.
- Automatic background synchronization.
- Mobile approval, final credential generation, and printing.
- PWA implementation.
- Multi-master replication or automatic conflict-free merging of authoritative identity records.
- RFID/NFC unless separately approved through a documented decision.

These exclusions prevent a mobile companion from weakening the existing offline security model.
