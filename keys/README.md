# Owner keys

`keys/owner.pub.asc` holds the owner's GPG public key, ASCII-armored. It is the trust anchor for batch attestations: `scripts/AXP1-guard` verifies every `ledger/ledger-NNN.md.sig` against this key.

The key is not present yet. The owner exports it locally during final attestation, after pulling the ledger and independently verifying the pushed state. Until then, the guard reports every batch as pending owner attestation.

Do not commit a private key here, ever. Only the public key block belongs in this directory.
