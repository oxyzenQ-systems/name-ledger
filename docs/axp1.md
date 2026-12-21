# AXP1 — append-only, externally-anchored provenance, level 1

AXP1 is the integrity standard implemented by `scripts/AXP1-guard`. It defines what the name-ledger repository proves, what it deliberately does not claim, and the checks the guard performs. Level 1 is the minimum bar: append-only records, hash-chained batches, SHA-256 manifests, OpenTimestamps anchoring, and owner GPG attestation.

## Claims and non-claims

The ledger proves, for the files it covers and the commits it has seen:

1. What public endpoints and search pages returned at the recorded times, as preserved in the screening evidence.
2. Which classification and disposition each candidate name received in the recorded review.
3. That the decision records, the evidence, and the owner-declared exclusions have not been modified since they were committed.
4. That each manifest was submitted to at least one OpenTimestamps calendar, and — once a Bitcoin attestation is present — that the anchored digest matches the manifest.
5. That the recorded batches carry the owner's GPG signature, once the owner has signed them.

The ledger does not claim: global name availability, absence from private registries or unindexed pages, trademark or legal clearance, or that a search engine index is current or complete. A name with no surfaced collision is recorded with the wording "No exact-match collision surfaced within the recorded screening scope" and nothing stronger.

## Invariants

The guard verifies the following invariants. A violation is a failure.

- I1 History — Git history reachable from `HEAD` is linear; no merge commits exist on it.
- I2 Immutability — every file under `ledger/`, `screening/`, and `internal/` has one identical blob across all commits in which it appears. A file modified after introduction fails the check, even if it was later reverted.
- I3 Batch numbering — `ledger/ledger-NNN.md` files are numbered contiguously from 001 with no gaps.
- I4 Hash chain — batch NNN greater than 001 records `Previous batch: NNN-1` and `Previous batch SHA-256:` equal to the current SHA-256 of `ledger/ledger-(NNN-1).md`. Batch 001 records `none` for both fields.
- I5 Batch header — each batch declares a parseable RFC 3339 creation time in UTC, a `Git base commit` that resolves and is an ancestor of `HEAD`, and the batch file its decisions are based on.
- I6 Manifest integrity — each `ledger/manifest-NNN.sha256` uses sha256sum-compatible lines, every listed path exists in the repository with the listed SHA-256, the manifest lists its own batch file, and no path is listed twice.
- I7 Manifest coverage — the manifest for batch NNN lists every file under `screening/` and `internal/` that existed at the commit that introduced the manifest, so evidence cannot be silently dropped.
- I8 Record consistency — every screening decision in the batch matches the classification and disposition recorded for that name in the batch's source review table, and the name sets of both tables are identical. Retirement records only contain names declared as used in `internal/known-names.md`.
- I9 Vocabulary — classifications, dispositions, record identifiers, and batch statuses come from the controlled vocabularies in the ledger format.
- I10 Anchoring — for every manifest there is a receipt `ots/manifest-NNN.sha256.ots` whose file digest equals the manifest's SHA-256. Receipts that still contain only pending attestations are reported as pending. Receipts with a Bitcoin attestation are verified against a Bitcoin block header; a mismatch or an unobtainable header is a failure.
- I11 Attestation — when `ledger/ledger-NNN.md.sig` exists, it is verified against `keys/owner.pub.asc` with GPG. Batches without a signature are reported as pending owner attestation.

## Guard modes

- `scripts/AXP1-guard verify` — runs all invariant checks. Pending external states (pending Bitcoin confirmation, pending owner signature) are allowed and reported explicitly. This is the mode CI runs.
- `scripts/AXP1-guard verify --strict` — additionally requires every batch to carry a verified GPG signature and every receipt to carry a verified Bitcoin attestation. The owner runs this mode for final sign-off after anchoring confirms.
- `scripts/AXP1-guard status` — prints the ledger state, manifest and receipt status per batch, and attestation state without failing on pending items.
- `scripts/AXP1-guard manifest NNN` — builds `ledger/manifest-NNN.sha256` from the batch file and the current evidence set, following the coverage rules of the ledger format.
- `scripts/AXP1-guard verify --allow-dirty` — permits a not-yet-committed batch under authorship. Tracked files must still be unmodified. Use this to validate a new batch before committing it; the CI run always executes on a clean tree.

Exit code 0 means every checked invariant passed. Exit code 1 means at least one failed. Exit code 2 means the environment is not usable, for example a required tool is missing.

## Threat model

Detected: post-commit modification of records or evidence, batch renumbering or gap insertion, chain forgeries, manifest drift or evidence omission, ledger or evidence divergence from the recorded review, receipt substitution, digest mismatch, forged or unverifiable owner signatures, and rewrites that introduce merge commits.

Not detected by the guard alone: name adoption outside the recorded scope, registry squatting that happens after the recorded screening time, search index staleness or incompleteness, and identity theft on platforms the screening did not query. These residual risks are the reason adoption requires the owner's explicit attestation rather than the guard's verdict.

## Requirements

Python 3.12, Git, GPG, and the `opentimestamps-client` package 0.8.0 with its `opentimestamps` and `python-bitcoinlib` dependencies. Bitcoin header verification fetches headers from a public block explorer; the base URL can be overridden with `--header-source`.
