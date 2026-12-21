# name-ledger

Tamper-evident naming provenance ledger with SHA-256 manifests, owner GPG attestations, and OpenTimestamps evidence.

Candidate invented names are screened against public evidence before the owner adopts any of them. Every screening cycle produces classifications and dispositions that are recorded in immutable ledger batches. Each batch is covered by a SHA-256 manifest, the manifest is submitted to OpenTimestamps calendars for Bitcoin anchoring, and the owner attests the batch with a GPG detached signature.

**Current status** — no candidate has been approved for publication. Batch 001 records eight rejections and fourteen holds, plus the owner-declared retirements of names already used. The OpenTimestamps receipt for manifest 001 is Bitcoin-confirmed at block 981085, and the batch carries the owner's GPG detached attestation verified against the pinned fingerprint in `keys/owner-fingerprint.txt`; the provenance chain for batch 001 is complete.

## Layout

| Path | Contents |
| --- | --- |
| `ledger/` | Immutable batch records and SHA-256 manifests |
| `ots/` | OpenTimestamps receipts for the manifests |
| `screening/` | Screening evidence: reviews, API observations, search extracts |
| `internal/` | Owner-declared known names excluded from new batches |
| `keys/` | Pinned owner GPG fingerprint and public key used for attestation verification |
| `scripts/` | Screening, integrity guard, markdown lint, mutation tests |
| `gates/` | Gate implementations: build orchestration and tool checks |
| `tests/` | Unit tests |
| `docs/` | AXP1 standard, ledger format, operations runbook, corrections log |

## Quick start

```sh
./gate-keepers.sh          # verify required tools are installed
./build.sh check-all -q   # tests, mutation tests, markdown lint, AXP1-guard
```

The root `build.sh` and `gate-keepers.sh` are thin wrappers; the gate implementations live in `gates/`.

Read [docs/operations.md](docs/operations.md) for the full runbook, [docs/axp1.md](docs/axp1.md) for the integrity standard enforced by the guard, and [docs/ledger-format.md](docs/ledger-format.md) for the record formats.

## Integrity model

- Ledger batches, manifests, evidence files, and the pinned owner fingerprint are append-only. `scripts/AXP1-guard` fails if any of them is modified or deleted after it is committed, including delete-and-restore.
- Each batch records the SHA-256 of the previous batch, forming a hash chain rooted in the first batch.
- Each manifest is OpenTimestamps-stamped. Upgraded receipts are checked against the Merkle root reported by the configured public block explorer; pending receipts are reported as pending and never claimed as confirmed. Independent full-chain proof-of-work validation is out of scope; see the AXP1 trust boundaries.
- The owner's GPG detached signature is the final attestation step. The guard only accepts signatures whose primary key fingerprint equals the pinned value in `keys/owner-fingerprint.txt`. The agent never holds the owner private key, and commit `Signed-off-by` trailers are developer sign-offs, not cryptographic signatures.
- The pinned fingerprint and the public key are not part of the batch 001 manifest, which predates them; the append-only history checks protect them today, and they enter the Bitcoin-anchored provenance from the first manifest that covers `keys/` (batch 002 onward).

The ledger does not claim global name availability, trademark clearance, or legal rights. It records what the recorded evidence showed at the recorded times.
