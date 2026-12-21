# name-ledger

Append-only naming provenance ledger with signed Git history and Bitcoin-anchored timestamp evidence.

Candidate invented names are screened against public evidence before the owner adopts any of them. Every screening cycle produces classifications and dispositions that are recorded in immutable ledger batches. Each batch is covered by a SHA-256 manifest, the manifest is anchored to the Bitcoin blockchain through OpenTimestamps, and the owner attests the batch with a GPG detached signature.

**Current status** — no candidate has been approved for publication. Batch 001 records eight rejections and fourteen holds, plus the owner-declared retirements of names already used.

## Layout

| Path | Contents |
| --- | --- |
| `ledger/` | Immutable batch records and SHA-256 manifests |
| `ots/` | OpenTimestamps receipts for the manifests |
| `screening/` | Screening evidence: reviews, API observations, search extracts |
| `internal/` | Owner-declared known names excluded from new batches |
| `keys/` | Owner GPG public key used for attestation verification |
| `scripts/` | Screening, integrity guard, markdown lint, mutation tests |
| `tests/` | Unit tests |
| `docs/` | AXP1 standard, ledger format, operations runbook |

## Quick start

```sh
./gate-keepers.sh          # verify required tools are installed
./build.sh check-all -q   # tests, mutation tests, markdown lint, AXP1-guard
```

Read [docs/operations.md](docs/operations.md) for the full runbook, [docs/axp1.md](docs/axp1.md) for the integrity standard enforced by the guard, and [docs/ledger-format.md](docs/ledger-format.md) for the record formats.

## Integrity model

- Ledger batches, manifests, and evidence files are append-only. `scripts/AXP1-guard` fails if any of them changes after it is committed.
- Each batch records the SHA-256 of the previous batch, forming a hash chain rooted in the first batch.
- Each manifest is OpenTimestamps-stamped. Upgraded receipts are verified against Bitcoin block headers; pending receipts are reported as pending and never claimed as confirmed.
- The owner's GPG detached signature is the final attestation step. The agent never holds the owner private key.

The ledger does not claim global name availability, trademark clearance, or legal rights. It records what the recorded evidence showed at the recorded times.
