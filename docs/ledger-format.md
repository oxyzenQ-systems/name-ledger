# Ledger format

This document defines the record formats that `scripts/AXP1-guard` validates. Anything that deviates from this format is a guard failure.

## Batch file `ledger/ledger-NNN.md`

A batch file starts with an H1 heading `Name ledger batch NNN`, optionally followed by a blank line, then header fields, each on its own line as `Key: value`.

| Field | Value |
| --- | --- |
| `Batch id` | Three-digit zero-padded batch number, matching the filename |
| `Created (UTC)` | RFC 3339 date and time with a `Z` or `+00:00` offset |
| `Previous batch` | `none` for batch 001, otherwise the three-digit previous batch number |
| `Previous batch SHA-256` | `none` for batch 001, otherwise the current SHA-256 hex of the previous batch file |
| `Git base commit` | Full commit hash the batch builds on: 40 characters in SHA-1 repositories, 64 in SHA-256 repositories; it must be an ancestor of the branch head when the batch is committed |
| `Source review` | Repository-relative path of the review the screening decisions come from |
| `Attestation` | `owner GPG (ledger/ledger-NNN.md.sig)` — the signature file is added by the owner and is never part of the batch file |
| `Status` | `recorded` when the batch is committed |

A batch file never changes after it is committed. Corrections and supersessions are recorded in later batches.

### Screening decisions

The `## Screening decisions` section holds one row per candidate.

| Record | Name | Classification | Disposition | Basis |
| --- | --- | --- | --- | --- |
| S-001-01 | zyvoxen | EXACT_COLLISION | reject | screening/review-2026-12-20.md |

The record identifier is `S-<batch>-<sequence>`. The classification and disposition must match the row for that name in the source review table. The basis is the source review path.

### Retirements

The `## Retirements (owner-declared)` section holds one row per retired name.

| Record | Name | Basis | Declared |
| --- | --- | --- | --- |
| R-001-01 | zelynic | historical product name; rebranded to zyntralium | 2026-12-21 (owner-declared) |

Every retired name must appear in `internal/known-names.md` with a used or archived status. Owner declarations do not establish historical first-use dates.

### Adoptions

The `## Adoptions` section holds either an explicit statement that no adoption records exist, in the words `No adoption records. No candidate has been approved for publication.`, or one row per adoption.

| Record | Name | Basis | Adopted |
| --- | --- | --- | --- |
| A-001-01 | example | project adoption recorded in batch 001 | 2026-12-21 (owner-declared) |

An adopted name must not appear in `internal/known-names.md` before the adoption and must carry a completed screening with disposition `adopt` in a prior or the same batch. Adoption requires the owner's GPG-attested batch.

## Controlled vocabularies

| Vocabulary | Values |
| --- | --- |
| Classification | `EXACT_COLLISION`, `HISTORICAL_EXACT_USE`, `POTENTIAL_COLLISION`, `INCIDENTAL_MENTION`, `INCONCLUSIVE` |
| API observation classification | `NO_EXACT_IN_API_SCOPE`, in addition to the values above as recorded by `scripts/screen-names` |
| Disposition | `reject`, `hold`, `adopt` |
| Record types | `S` screening decision, `R` retirement, `A` adoption |
| Batch status | `recorded` |

## Manifest `ledger/manifest-NNN.sha256`

A manifest is a text file in sha256sum format with exactly two spaces between the digest and the path, LF line endings, and a trailing newline. Lines are sorted by path. A manifest covers exactly:

1. its own batch file `ledger/ledger-NNN.md`,
2. every file under `screening/` at the time the manifest is committed,
3. `internal/known-names.md`, and
4. from batch 002 onward, every file under `keys/` at the time the manifest is committed, so the pinned fingerprint and the owner public key are part of the anchored provenance.

Build a manifest with the guard's `manifest` mode or any sha256sum-compatible tool; the guard accepts any file that satisfies the coverage and format rules.

## OpenTimestamps receipt `ots/manifest-NNN.sha256.ots`

The receipt is produced by `ots stamp ledger/manifest-NNN.sha256` and stored at `ots/manifest-NNN.sha256.ots`. The receipt's file digest must equal the manifest's SHA-256. Receipts are upgrade-only artifacts: `ots upgrade` may append attestations, and the guard re-verifies the digest binding on every run. Receipts are excluded from the append-only file check by design; their integrity is anchored by the digest they commit to.

## Owner attestation `ledger/ledger-NNN.md.sig`

The owner produces the detached signature with `gpg --detach-sign --armor` and stores it next to the batch file. The verifying public key lives at `keys/owner.pub.asc`, and the pinned primary fingerprint lives at `keys/owner-fingerprint.txt`. The guard verifies each signature against that key and requires the signing key's actual primary fingerprint, read from GPG machine-readable status output, to equal the pinned value; a cryptographically valid signature from any other key is rejected. Until a signature exists, the batch is reported as pending owner attestation, which is an allowed state in the default mode and a failure in `--strict` mode.

Both files under `keys/` are append-only: they may be added, never modified or deleted. A future key rotation introduces a new pin file with a documented standard update rather than rewriting the existing one.
