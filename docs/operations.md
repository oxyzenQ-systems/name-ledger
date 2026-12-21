# Operations runbook

## Environment

Required tools: Python 3.12, Git, GPG, and `opentimestamps-client` 0.8.0. `./gate-keepers.sh` verifies the toolchain; it exits non-zero and lists every missing tool. The CI workflow installs the same client version pinned by the runbook.

## Gates

`./build.sh check-all -q` runs every gate in order and stops on the first failure: tool check, unit tests, mutation tests, markdown lint, and `AXP1-guard verify`. The root `build.sh` and `gate-keepers.sh` are thin wrappers; the implementations live in `gates/`. Keep local runs under two minutes; if a run exceeds that, stop it, investigate, and let CI handle the heavy lifting. The required GitHub status check is named exactly `build.sh check-all -q`, produced by the single CI job of that name.

## Screening a batch of names

1. Collect API observations. Run from the repository root:

   ```sh
   scripts/screen-names --organization oxyzenQ-systems \
     --from-screening screening/initial-screening-2026-12-21.md > /tmp/name-ledger-review.json
   ```

   The command queries public GitHub search, exact GitHub logins, the organization's public repositories, and exact crates.io, npm, and PyPI records. It sleeps seven seconds between candidates by default; respect the public API rate limits. Failed requests are marked inconclusive and must never be recorded as clear.

2. Preserve the raw observations under `screening/` and write the review table with one row per candidate: classification, disposition, and evidence links. Use only the controlled vocabulary from the ledger format.

3. Record the batch. Author `ledger/ledger-NNN.md` following the format document, with the next free batch number, the previous batch hash, and the current `HEAD` as the git base commit.

4. Validate before committing:

   ```sh
   scripts/AXP1-guard verify --allow-dirty
   ```

   Tracked files must still be unmodified; the new batch is validated as an untracked candidate.

5. Build the manifest, stamp it while it is still uncommitted, and validate again. A batch, its manifest, and its receipt are committed together so every pushed batch is complete:

   ```sh
   scripts/AXP1-guard manifest 001
   ots stamp ledger/manifest-001.sha256
   mv ledger/manifest-001.sha256.ots ots/manifest-001.sha256.ots
   scripts/AXP1-guard verify --allow-dirty
   ```

6. Commit the batch, manifest, and receipt together. The commit message starts with `Internal research: night-cyberproof-1.` and ends with the owner's `Signed-off-by` trailer.

## Upgrading a pending receipt

The receipt stays pending until the calendar's Bitcoin transaction confirms. Upgrade repeatedly until an upgraded receipt verifies:

```sh
ots upgrade ots/manifest-001.sha256.ots
scripts/AXP1-guard status
```

Commit the upgraded receipt once it carries a Bitcoin attestation. The guard checks the receipt commitment against the Merkle root reported by a public explorer; it does not independently validate the full chain, proof of work, or cumulative work. Pass `--header-source` to use a different, trusted node or explorer. Report pending receipts as pending. Never describe a pending receipt as Bitcoin-confirmed.

## Owner attestation

The owner performs this step locally with the private GPG key. The agent never holds that key. The signing key's primary fingerprint must equal the pinned value in `keys/owner-fingerprint.txt`; confirm it with `gpg --list-public-keys --with-fingerprint` before exporting.

```sh
gpg --detach-sign --armor --output ledger/ledger-001.md.sig ledger/ledger-001.md
gpg --export --armor > keys/owner.pub.asc
scripts/AXP1-guard verify --strict
```

The guard rejects the exported key or any signature whose actual primary fingerprint differs from the pinned value. `--strict` requires every batch to carry a verified signature and every receipt to carry a verified Bitcoin attestation. It is the final sign-off gate.

## Branch and history policy

Only `main` exists. Repository rulesets forbid deletions and non-fast-forward pushes, and require the `build.sh check-all -q` check plus a pull request for most actors; repository admins can bypass the pull-request requirement for direct pushes. Never force-push, never rewrite published history, and keep history linear: the guard rejects merge commits. Work directly against `origin/main`, one coherent task per commit.

A `Signed-off-by` trailer is a developer sign-off, not a cryptographic signature. Agent commits are not GPG-signed by the owner, and the trailer never substitutes for the detached GPG attestation over a ledger batch.

## CI

`.github/workflows/ci.yml` runs on every push to `main` and manually via workflow dispatch. It checks out the full history, installs `opentimestamps-client==0.8.0`, and runs `./build.sh check-all -q`. Pending receipts and pending owner signatures do not fail CI; they are reported states. A failing, cancelled, or pending job is never a green result: inspect every job of the actual run before recording success.
