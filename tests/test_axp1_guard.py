import hashlib
import importlib.machinery
import importlib.util
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from opentimestamps.core.notary import BitcoinBlockHeaderAttestation, PendingAttestation
from opentimestamps.core.op import OpSHA256
from opentimestamps.core.serialize import StreamSerializationContext
from opentimestamps.core.timestamp import DetachedTimestampFile, Timestamp


def load_module():
    path = os.environ.get(
        "NAME_LEDGER_GUARD_PATH",
        str(Path(__file__).resolve().parents[1] / "scripts" / "AXP1-guard"),
    )
    loader = importlib.machinery.SourceFileLoader("axp1_guard", path)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


guard = load_module()

REVIEW = """# Candidate review

| Candidate | Classification | Disposition and evidence |
| --- | --- | --- |
| zyvoxen | EXACT_COLLISION | Reject. Evidence. |
| zyxenium | INCONCLUSIVE | Hold. Evidence. |
"""

KNOWN_NAMES = """# Owner-declared existing names

| Name | Owner-declared status |
| --- | --- |
| zelynic | historical product name; rebranded to zyntralium |
| zenvecha | used; archived |
"""

BATCH_TEMPLATE = """# Name ledger batch 001

Batch id: 001
Created (UTC): 2026-12-21T15:00:00Z
Previous batch: none
Previous batch SHA-256: none
Git base commit: %(base)s
Source review: screening/review-2026-12-20.md
Attestation: owner GPG (ledger/ledger-001.md.sig)
Status: recorded

## Screening decisions

| Record | Name | Classification | Disposition | Basis |
| --- | --- | --- | --- | --- |
| S-001-01 | zyvoxen | EXACT_COLLISION | reject | screening/review-2026-12-20.md |
| S-001-02 | zyxenium | INCONCLUSIVE | hold | screening/review-2026-12-20.md |

## Retirements (owner-declared)

| Record | Name | Basis | Declared |
| --- | --- | --- | --- |
| R-001-01 | zelynic | rebranded to zyntralium | 2026-12-21 (owner-declared) |

## Adoptions

No adoption records. No candidate has been approved for publication.
"""


def write_pending_receipt(path, data):
    timestamp = Timestamp(hashlib.sha256(data).digest())
    timestamp.attestations.add(PendingAttestation("https://example.com/calendar"))
    output = io.BytesIO()
    DetachedTimestampFile(OpSHA256(), timestamp).serialize(StreamSerializationContext(output))
    path.write_bytes(output.getvalue())


def write_bitcoin_receipt(path, data, height):
    timestamp = Timestamp(hashlib.sha256(data).digest())
    timestamp.attestations.add(BitcoinBlockHeaderAttestation(height))
    output = io.BytesIO()
    DetachedTimestampFile(OpSHA256(), timestamp).serialize(StreamSerializationContext(output))
    path.write_bytes(output.getvalue())


class Axp1PureTests(unittest.TestCase):
    """Fast pure-function tests; the mutation harness runs this class only."""

    def parse_batch(self, *replacements, base="0" * 40):
        text = BATCH_TEMPLATE % {"base": base}
        arguments = list(replacements)
        while len(arguments) >= 2:
            old, new = arguments.pop(0), arguments.pop(0)
            text = text.replace(old, new)
        return guard.parse_batch_text(text)

    def test_parse_manifest_text(self):
        entries = guard.parse_manifest_text("a" * 64 + "  ledger/ledger-001.md\n")
        self.assertEqual(entries, [("a" * 64, "ledger/ledger-001.md")])
        with self.assertRaises(ValueError):
            guard.parse_manifest_text("short  path\n")
        with self.assertRaises(ValueError):
            guard.parse_manifest_text("a" * 64 + "  x\nno newline")

    def test_manifest_format_violations(self):
        self.assertEqual(guard.manifest_format_violations([("a" * 64, "one.md")]), [])
        self.assertEqual(len(guard.manifest_format_violations([
            ("a" * 64, "b.md"), ("c" * 64, "a.md"),
        ])), 1)
        self.assertEqual(len(guard.manifest_format_violations([
            ("a" * 64, "same.md"), ("c" * 64, "same.md"),
        ])), 1)
        self.assertEqual(len(guard.manifest_format_violations([
            ("a" * 64, "../escape.md"),
        ])), 1)

    def test_parse_batch_valid(self):
        batch = self.parse_batch()
        self.assertEqual(batch["number"], 1)
        self.assertEqual(batch["header"]["Status"], "recorded")
        self.assertEqual(len(batch["screening"]), 2)
        self.assertEqual(len(batch["retirement"]), 1)
        self.assertEqual(batch["adoption"], [])

    def test_parse_batch_rejects_bad_structure(self):
        with self.assertRaises(ValueError):
            guard.parse_batch_text("# Not a ledger batch\n\nBatch id: 001\n")
        text = (BATCH_TEMPLATE % {"base": "0" * 40}).replace("Status: recorded\n", "")
        with self.assertRaises(ValueError):
            guard.parse_batch_text(text)

    def test_parse_batch_rejects_unknown_header_line(self):
        text = (BATCH_TEMPLATE % {"base": "0" * 40}).replace("Status: recorded", "Junk line: x")
        with self.assertRaises(ValueError):
            guard.parse_batch_text(text)

    def test_validate_batch_accepts_valid_batch(self):
        batch = self.parse_batch()
        self.assertEqual(guard.validate_batch(batch, None), [])

    def test_validate_batch_rejects_wrong_batch_id(self):
        batch = self.parse_batch()
        batch["header"]["Batch id"] = "002"
        self.assertTrue(guard.validate_batch(batch, None))

    def test_validate_batch_rejects_bad_previous_batch(self):
        batch = self.parse_batch()
        batch["header"]["Previous batch"] = "002"
        self.assertTrue(guard.validate_batch(batch, None))

    def test_validate_batch_rejects_chain_hash_mismatch(self):
        batch = self.parse_batch()
        batch["number"] = 2
        batch["header"]["Previous batch"] = "001"
        batch["header"]["Previous batch SHA-256"] = "b" * 64
        violations = guard.validate_batch(batch, "c" * 64)
        self.assertIn("recorded previous hash does not match the previous batch file", violations)

    def test_validate_batch_rejects_bad_previous_hash_format(self):
        batch = self.parse_batch()
        batch["number"] = 2
        batch["header"]["Previous batch"] = "001"
        batch["header"]["Previous batch SHA-256"] = "not-hex"
        violations = guard.validate_batch(batch, None)
        self.assertTrue(any("not 64 hex characters" in violation for violation in violations))

    def test_validate_batch_tolerates_absent_previous_hash_file(self):
        batch = self.parse_batch()
        batch["number"] = 2
        batch["header"]["Previous batch"] = "001"
        batch["header"]["Previous batch SHA-256"] = "b" * 64
        violations = guard.validate_batch(batch, None)
        self.assertFalse(any("does not match the previous batch file" in v for v in violations))

    def test_validate_batch_rejects_bad_base_commit_format(self):
        batch = self.parse_batch()
        batch["header"]["Git base commit"] = "not-a-commit"
        violations = guard.validate_batch(batch, None)
        self.assertTrue(any("git base commit is not a full commit hash" in v for v in violations))

    def test_validate_batch_accepts_sha256_base_commit(self):
        batch = self.parse_batch(base="f" * 64)
        self.assertEqual(guard.validate_batch(batch, None), [])

    def test_validate_batch_rejects_invalid_record_name(self):
        batch = self.parse_batch(
            "| S-001-01 | zyvoxen | EXACT_COLLISION | reject | screening/review-2026-12-20.md |",
            "| S-001-01 | BadName | EXACT_COLLISION | reject | screening/review-2026-12-20.md |",
        )
        violations = guard.validate_batch(batch, None)
        self.assertTrue(any("has invalid name" in violation for violation in violations))

    def test_validate_batch_rejects_short_screening_row(self):
        batch = self.parse_batch(
            "| S-001-01 | zyvoxen | EXACT_COLLISION | reject | screening/review-2026-12-20.md |",
            "| S-001-01 | zyvoxen | EXACT_COLLISION | reject |",
        )
        violations = guard.validate_batch(batch, None)
        self.assertTrue(any("must have five cells" in violation for violation in violations))

    def test_validate_batch_rejects_chain_hash_mismatch_none(self):
        batch = self.parse_batch()
        batch["number"] = 2
        batch["header"]["Previous batch"] = "001"
        self.assertTrue(guard.validate_batch(batch, None))

    def test_validate_batch_rejects_bad_timestamp(self):
        batch = self.parse_batch()
        batch["header"]["Created (UTC)"] = "2026-12-21 15:00:00"
        self.assertTrue(guard.validate_batch(batch, None))
        batch = self.parse_batch()
        batch["header"]["Created (UTC)"] = "2026-12-21T15:00:00+07:00"
        self.assertTrue(guard.validate_batch(batch, None))

    def test_validate_batch_rejects_wrong_attestation_field(self):
        batch = self.parse_batch()
        batch["header"]["Attestation"] = "none"
        self.assertTrue(guard.validate_batch(batch, None))

    def test_validate_batch_rejects_vocabulary_violations(self):
        batch = self.parse_batch(
            "| S-001-01 | zyvoxen | EXACT_COLLISION | reject | screening/review-2026-12-20.md |",
            "| S-001-01 | zyvoxen | PROBABLY_FREE | reject | screening/review-2026-12-20.md |",
        )
        self.assertTrue(guard.validate_batch(batch, None))
        batch = self.parse_batch(
            "| S-001-01 | zyvoxen | EXACT_COLLISION | reject | screening/review-2026-12-20.md |",
            "| S-001-01 | zyvoxen | EXACT_COLLISION | accept | screening/review-2026-12-20.md |",
        )
        self.assertTrue(guard.validate_batch(batch, None))

    def test_validate_batch_rejects_record_id_violations(self):
        batch = self.parse_batch(
            "| S-001-01 | zyvoxen | EXACT_COLLISION | reject | screening/review-2026-12-20.md |",
            "| S-001-03 | zyxenium | INCONCLUSIVE | hold | screening/review-2026-12-20.md |",
        )
        self.assertTrue(guard.validate_batch(batch, None))
        batch = self.parse_batch(
            "| S-001-01 | zyvoxen | EXACT_COLLISION | reject | screening/review-2026-12-20.md |",
            "| S-002-01 | zyxenium | INCONCLUSIVE | hold | screening/review-2026-12-20.md |",
        )
        self.assertTrue(guard.validate_batch(batch, None))

    def test_validate_batch_rejects_malformed_record_id(self):
        batch = self.parse_batch(
            "| S-001-01 | zyvoxen | EXACT_COLLISION | reject | screening/review-2026-12-20.md |",
            "| BANANA | zyvoxen | EXACT_COLLISION | reject | screening/review-2026-12-20.md |",
        )
        violations = guard.validate_batch(batch, None)
        self.assertTrue(any("record id BANANA is invalid" in violation for violation in violations))

    def test_validate_batch_rejects_basis_mismatch(self):
        batch = self.parse_batch(
            "| S-001-01 | zyvoxen | EXACT_COLLISION | reject | screening/review-2026-12-20.md |",
            "| S-001-01 | zyvoxen | EXACT_COLLISION | reject | screening/other-review.md |",
        )
        self.assertTrue(guard.validate_batch(batch, None))

    def test_validate_batch_rejects_missing_adoption_statement(self):
        batch = self.parse_batch(
            "No adoption records. No candidate has been approved for publication.",
            "No adoption records.",
        )
        self.assertTrue(guard.validate_batch(batch, None))

    def test_review_consistency(self):
        batch = self.parse_batch()
        review = guard.parse_review_table(REVIEW)
        self.assertEqual(guard.review_consistency_violations(batch["screening"], review), [])
        flipped = [
            ["S-001-01", "zyvoxen", "EXACT_COLLISION", "hold", "screening/review-2026-12-20.md"],
            ["S-001-02", "zyxenium", "INCONCLUSIVE", "hold", "screening/review-2026-12-20.md"],
        ]
        self.assertTrue(guard.review_consistency_violations(flipped, review))
        self.assertTrue(guard.review_consistency_violations(batch["screening"], {}))

    def test_parse_known_names_and_retirements(self):
        known = guard.parse_known_names(KNOWN_NAMES)
        self.assertEqual(known["zelynic"], "historical product name; rebranded to zyntralium")
        rows = [["R-001-01", "zelynic", "rebranded", "2026-12-21"]]
        self.assertEqual(guard.retirement_violations(rows, known), [])
        self.assertTrue(guard.retirement_violations([["R-001-01", "unknown", "x", "y"]], known))
        self.assertTrue(guard.retirement_violations([["R-001-01", "zenvecha", "x", "y"]], {}))
        archived = guard.parse_known_names(KNOWN_NAMES + "| testname | used; archived |\n")
        self.assertEqual(
            guard.retirement_violations([["R-001-01", "testname", "x", "y"]], archived), []
        )

    def test_adoption_requires_signature(self):
        rows = [["A-001-01", "example", "basis", "date"]]
        self.assertTrue(guard.adoption_violations(rows, False))
        self.assertEqual(guard.adoption_violations(rows, True), [])

    def test_receipt_attestations_split(self):
        data = b"manifest bytes"
        timestamp = Timestamp(hashlib.sha256(data).digest())
        timestamp.attestations.add(PendingAttestation("https://example.com/calendar"))
        timestamp.attestations.add(BitcoinBlockHeaderAttestation(800000))
        receipt = DetachedTimestampFile(OpSHA256(), timestamp)
        pending, bitcoin = guard.receipt_attestations(receipt)
        self.assertEqual(len(pending), 1)
        self.assertEqual(bitcoin, [(800000, hashlib.sha256(data).digest().hex())])

    def test_verify_receipt_pending(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "manifest-001.sha256"
            manifest.write_bytes(b"manifest bytes\n")
            receipt = Path(tmp) / "manifest-001.sha256.ots"
            write_pending_receipt(receipt, manifest.read_bytes())
            violations, state = guard.verify_receipt(receipt, manifest)
        self.assertEqual(violations, [])
        self.assertTrue(state.startswith("pending Bitcoin confirmation"))

    def test_verify_receipt_digest_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "manifest-001.sha256"
            manifest.write_bytes(b"manifest bytes\n")
            receipt = Path(tmp) / "manifest-001.sha256.ots"
            write_pending_receipt(receipt, b"different bytes\n")
            violations, state = guard.verify_receipt(receipt, manifest)
        self.assertTrue(violations)
        self.assertEqual(state, "digest-mismatch")

    def test_verify_receipt_bitcoin_confirmed(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "manifest-001.sha256"
            manifest.write_bytes(b"manifest bytes\n")
            receipt = Path(tmp) / "manifest-001.sha256.ots"
            write_bitcoin_receipt(receipt, manifest.read_bytes(), height=800000)
            with patch.object(
                guard, "fetch_block_header",
                return_value=(hashlib.sha256(manifest.read_bytes()).digest(), 1700000000),
            ):
                violations, state = guard.verify_receipt(receipt, manifest)
        self.assertEqual(violations, [])
        self.assertTrue(state.startswith("bitcoin-verified at height 800000"))

    def test_verify_receipt_bitcoin_merkle_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "manifest-001.sha256"
            manifest.write_bytes(b"manifest bytes\n")
            receipt = Path(tmp) / "manifest-001.sha256.ots"
            write_bitcoin_receipt(receipt, manifest.read_bytes(), height=800000)
            with patch.object(guard, "fetch_block_header", return_value=(b"\x00" * 32, 1700000000)):
                violations, state = guard.verify_receipt(receipt, manifest)
        self.assertTrue(violations)
        self.assertEqual(state, "bitcoin-verification failed")

    def test_verify_receipt_unreadable(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "manifest-001.sha256"
            manifest.write_bytes(b"manifest bytes\n")
            receipt = Path(tmp) / "manifest-001.sha256.ots"
            receipt.write_bytes(b"not a receipt at all")
            violations, state = guard.verify_receipt(receipt, manifest)
        self.assertTrue(violations)
        self.assertEqual(state, "unreadable")

    def test_primary_fingerprint_from_status(self):
        primary = "42A3798A67CAA831A6B3A9269877FF11433117A3"
        subkey = "0123456789ABCDEF0123456789ABCDEF01234567"
        direct = "[GNUPG:] VALIDSIG %s 2026-12-21 1700000000 0 4 0 1 10 00 %s\n" % (primary, primary)
        by_subkey = "[GNUPG:] VALIDSIG %s 2026-12-21 1700000000 0 4 0 1 10 00 %s\n" % (subkey, primary)
        lowercase = "[GNUPG:] VALIDSIG %s 2026-12-21 1700000000 0 4 0 1 10 00 %s\n" % (
            subkey.lower(), primary.lower())
        self.assertEqual(guard.primary_fingerprint_from_status(direct), primary)
        self.assertEqual(guard.primary_fingerprint_from_status(by_subkey), primary)
        self.assertEqual(guard.primary_fingerprint_from_status(lowercase), primary)
        self.assertIsNone(guard.primary_fingerprint_from_status("[GNUPG:] NODATA 1\n"))
        self.assertIsNone(guard.primary_fingerprint_from_status("[GNUPG:] BADSIG\n"))

    def test_read_owner_fingerprint(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "keys").mkdir()
            self.assertIsNone(guard.read_owner_fingerprint(root))
            pin = root / "keys" / "owner-fingerprint.txt"
            pin.write_text("42A3798A67CAA831A6B3A9269877FF11433117A3\n", encoding="utf-8")
            self.assertEqual(
                guard.read_owner_fingerprint(root), "42A3798A67CAA831A6B3A9269877FF11433117A3"
            )
            pin.write_text("not-a-fingerprint\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                guard.read_owner_fingerprint(root)


def build_repository(path, batches=(BATCH_TEMPLATE,), review=REVIEW, known=KNOWN_NAMES):
    """Create a committed fixture repository and return its root Path."""
    root = Path(path)
    root.mkdir(parents=True, exist_ok=True)
    for directory in ("screening", "internal", "ledger", "ots", "keys"):
        (root / directory).mkdir(exist_ok=True)
    (root / "screening" / "review-2026-12-20.md").write_text(review, encoding="utf-8")
    (root / "internal" / "known-names.md").write_text(known, encoding="utf-8")
    (root / "keys" / "owner-fingerprint.txt").write_text("A" * 40 + "\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True, timeout=30)
    subprocess.run(["git", "-C", str(root), "config", "user.name", "fixture"], check=True, timeout=30)
    subprocess.run(["git", "-C", str(root), "config", "user.email", "fixture@example.invalid"], check=True, timeout=30)
    subprocess.run(["git", "-C", str(root), "add", "screening", "internal", "keys"], check=True, timeout=30)
    subprocess.run(["git", "-C", str(root), "commit", "-qm", "evidence"], check=True, timeout=30)
    base = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=True, timeout=30,
    ).stdout.strip()
    return root, base


def commit_all(root, message):
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True, timeout=30)
    subprocess.run(["git", "-C", str(root), "commit", "-qm", message], check=True, timeout=30)


class Axp1IntegrationTests(unittest.TestCase):
    def make_valid_repo(self, path):
        root, base = build_repository(path)
        (root / "ledger" / "ledger-001.md").write_text(
            BATCH_TEMPLATE % {"base": base}, encoding="utf-8"
        )
        manifest = root / "ledger" / "manifest-001.sha256"
        entries = []
        for relative in sorted(["ledger/ledger-001.md", "screening/review-2026-12-20.md", "internal/known-names.md"]):
            entries.append("%s  %s" % (guard.sha256_bytes((root / relative).read_bytes()), relative))
        manifest.write_text("\n".join(entries) + "\n", encoding="utf-8")
        write_pending_receipt(root / "ots" / "manifest-001.sha256.ots", manifest.read_bytes())
        commit_all(root, "batch one")
        return root

    def run_guard(self, root, *args):
        script = Path(os.environ.get(
            "NAME_LEDGER_GUARD_PATH",
            Path(__file__).resolve().parents[1] / "scripts" / "AXP1-guard",
        ))
        return subprocess.run(
            [sys.executable, str(script), "--path", str(root), "verify", *args],
            capture_output=True, text=True, timeout=120,
            env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
        )

    def test_valid_repository_passes_with_pending_states(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_valid_repo(tmp)
            result = self.run_guard(root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS", result.stdout)
        self.assertIn("pending Bitcoin confirmation", result.stdout)
        self.assertIn("pending owner attestation", result.stdout)

    def test_strict_mode_fails_on_pending_states(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_valid_repo(tmp)
            result = self.run_guard(root, "--strict")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("strict mode requires Bitcoin anchoring", result.stdout)
        self.assertIn("lacks a verified owner signature in strict mode", result.stdout)

    def test_tampered_evidence_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_valid_repo(tmp)
            (root / "screening" / "review-2026-12-20.md").write_text(
                REVIEW.replace("EXACT_COLLISION", "INCONCLUSIVE"), encoding="utf-8"
            )
            commit_all(root, "tamper")
            result = self.run_guard(root)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("was modified across history", result.stdout)

    def test_manifest_digest_mismatch_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_valid_repo(tmp)
            (root / "internal" / "known-names.md").write_text(
                KNOWN_NAMES + "| extra | used |\n", encoding="utf-8"
            )
            result = self.run_guard(root)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("digest mismatch", result.stdout)

    def test_modified_batch_fails_history_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_valid_repo(tmp)
            batch_file = root / "ledger" / "ledger-001.md"
            batch_file.write_text(batch_file.read_text() + "\n", encoding="utf-8")
            commit_all(root, "modify batch")
            result = self.run_guard(root)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("was modified across history", result.stdout)

    def test_allow_dirty_permits_untracked_second_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_valid_repo(tmp)
            first = guard.sha256_bytes((root / "ledger" / "ledger-001.md").read_bytes())
            second = (
                "# Name ledger batch 002\n\n"
                "Batch id: 002\n"
                "Created (UTC): 2026-12-21T16:00:00Z\n"
                "Previous batch: 001\n"
                "Previous batch SHA-256: %s\n"
                "Git base commit: %s\n"
                "Source review: screening/review-2026-12-20.md\n"
                "Attestation: owner GPG (ledger/ledger-002.md.sig)\n"
                "Status: recorded\n\n"
                "## Screening decisions\n\n"
                "No screening decisions in this batch.\n\n"
                "## Retirements (owner-declared)\n\n"
                "No retirement records in this batch.\n\n"
                "## Adoptions\n\n"
                "No adoption records. No candidate has been approved for publication.\n"
            ) % (first, subprocess.run(
                ["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=30,
            ).stdout.strip())
            (root / "ledger" / "ledger-002.md").write_text(second, encoding="utf-8")
            result = self.run_guard(root, "--allow-dirty")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_build_manifest_matches_coverage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_valid_repo(tmp)
            (root / "ledger" / "manifest-001.sha256").unlink()
            built = subprocess.run(
                [sys.executable, str(Path(os.environ.get(
                    "NAME_LEDGER_GUARD_PATH",
                    Path(__file__).resolve().parents[1] / "scripts" / "AXP1-guard",
                ))), "--path", str(root), "manifest", "1"],
                capture_output=True, text=True, timeout=60,
                env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
            )
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            entries = guard.parse_manifest_text((root / "ledger" / "manifest-001.sha256").read_text())
            paths = [path for _, path in entries]
            self.assertEqual(paths, sorted([
                "internal/known-names.md", "ledger/ledger-001.md", "screening/review-2026-12-20.md",
            ]))

    @staticmethod
    def make_key(tmp, name):
        """Generate an ephemeral signing key. Returns (public_key_path, primary_fingerprint)."""
        home = Path(tmp) / ("home-" + name)
        home.mkdir()
        home.chmod(0o700)
        environment = dict(os.environ, GNUPGHOME=str(home))
        generated = subprocess.run(
            ["gpg", "--homedir", str(home), "--batch", "--yes", "--pinentry-mode", "loopback",
             "--passphrase", "", "--quick-gen-key",
             "Fixture %s <%s@fixture.invalid>" % (name, name),
             "ed25519", "sign", "0"],
            capture_output=True, text=True, env=environment, timeout=90,
        )
        assert generated.returncode == 0, generated.stderr
        public = Path(tmp) / (name + ".pub.asc")
        public.write_bytes(subprocess.run(
            ["gpg", "--homedir", str(home), "--batch", "--armor", "--export"],
            capture_output=True, env=environment, timeout=30,
        ).stdout)
        listed = subprocess.run(
            ["gpg", "--homedir", str(home), "--batch", "--with-colons", "--fingerprint"],
            capture_output=True, text=True, env=environment, timeout=30,
        )
        fingerprint = None
        expecting = False
        for line in listed.stdout.split("\n"):
            if line.startswith("pub:"):
                expecting = True
            elif line.startswith("fpr:") and expecting:
                fingerprint = line.split(":")[9].upper()
                expecting = False
        assert fingerprint and len(fingerprint) == 40, listed.stdout
        return home, public, fingerprint

    def detached_sign(self, home, target, signature_path):
        signed = subprocess.run(
            ["gpg", "--homedir", str(home), "--batch", "--yes", "--pinentry-mode", "loopback",
             "--passphrase", "", "--detach-sign", "--armor",
             "--output", str(signature_path), str(target)],
            capture_output=True, text=True, env=dict(os.environ, GNUPGHOME=str(home)), timeout=30,
        )
        self.assertEqual(signed.returncode, 0, signed.stderr)

    def test_gpg_signature_roundtrip(self):
        if not guard.shutil.which("gpg"):
            self.skipTest("gpg is not installed")
        with tempfile.TemporaryDirectory() as tmp:
            home, key, fingerprint = self.make_key(tmp, "owner")
            signed = Path(tmp) / "ledger-001.md"
            signed.write_text(BATCH_TEMPLATE % {"base": "0" * 40}, encoding="utf-8")
            signature = Path(tmp) / "ledger-001.md.sig"
            self.detached_sign(home, signed, signature)
            ok, detail = guard.gpg_verify_signature(key, signature, signed, fingerprint)
            self.assertTrue(ok, detail)
            tampered = Path(tmp) / "tampered.md"
            tampered.write_text("changed", encoding="utf-8")
            ok, detail = guard.gpg_verify_signature(key, signature, tampered, fingerprint)
            self.assertFalse(ok)

    def test_gpg_signature_from_other_key_is_rejected(self):
        if not guard.shutil.which("gpg"):
            self.skipTest("gpg is not installed")
        with tempfile.TemporaryDirectory() as tmp:
            home_owner, key_owner, fingerprint_owner = self.make_key(tmp, "owner")
            home_attacker, key_attacker, fingerprint_attacker = self.make_key(tmp, "attacker")
            signed = Path(tmp) / "ledger-001.md"
            signed.write_text(BATCH_TEMPLATE % {"base": "0" * 40}, encoding="utf-8")
            signature = Path(tmp) / "ledger-001.md.sig"
            self.detached_sign(home_attacker, signed, signature)
            ok, detail = guard.gpg_verify_signature(key_attacker, signature, signed, fingerprint_owner)
            self.assertFalse(ok)
            self.assertIn("does not match the pinned owner fingerprint", detail)
            self.assertIn(fingerprint_attacker, detail)

    def test_gpg_verify_without_pin_is_rejected(self):
        if not guard.shutil.which("gpg"):
            self.skipTest("gpg is not installed")
        with tempfile.TemporaryDirectory() as tmp:
            home, key, fingerprint = self.make_key(tmp, "owner")
            signed = Path(tmp) / "ledger-001.md"
            signed.write_text("content", encoding="utf-8")
            signature = Path(tmp) / "ledger-001.md.sig"
            self.detached_sign(home, signed, signature)
            ok, detail = guard.gpg_verify_signature(key, signature, signed, None)
            self.assertFalse(ok)
            self.assertIn("no pinned owner fingerprint", detail)

    def test_gpg_imported_primary_fingerprints(self):
        if not guard.shutil.which("gpg"):
            self.skipTest("gpg is not installed")
        with tempfile.TemporaryDirectory() as tmp:
            home, key, fingerprint = self.make_key(tmp, "owner")
            self.assertIn(fingerprint, guard.gpg_imported_primary_fingerprints(key))
            self.assertNotIn("B" * 40, guard.gpg_imported_primary_fingerprints(key))

    def test_deleted_protected_file_is_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_valid_repo(tmp)
            extra = root / "screening" / "extra-evidence.md"
            extra.write_text("# Extra\n\n| a | b |\n| --- | --- |\n| x | y |\n", encoding="utf-8")
            commit_all(root, "add extra evidence")
            extra.unlink()
            commit_all(root, "delete extra evidence")
            result = self.run_guard(root)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("protected file screening/extra-evidence.md was deleted in history", result.stdout)

    def test_readded_after_deletion_still_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_valid_repo(tmp)
            extra = root / "screening" / "extra-evidence.md"
            content = "# Extra\n\n| a | b |\n| --- | --- |\n| x | y |\n"
            extra.write_text(content, encoding="utf-8")
            commit_all(root, "add extra evidence")
            extra.unlink()
            commit_all(root, "delete extra evidence")
            extra.write_text(content, encoding="utf-8")
            commit_all(root, "restore extra evidence")
            result = self.run_guard(root)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("was deleted in history", result.stdout)


if __name__ == "__main__":
    unittest.main()
