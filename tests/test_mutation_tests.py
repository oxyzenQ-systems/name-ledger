import importlib.machinery
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path


def load_module():
    path = os.environ.get(
        "NAME_LEDGER_MUTATION_PATH",
        str(Path(__file__).resolve().parents[1] / "scripts" / "mutation-tests"),
    )
    loader = importlib.machinery.SourceFileLoader("mutation_tests", path)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


FIXTURE_SOURCE = '''def classify(value):
    if value == 1:
        return "exact"
    return "no_exact"
'''

FIXTURE_TEST = '''import importlib.machinery
import importlib.util
import os
import unittest


class FixtureTests(unittest.TestCase):
    def test_classify(self):
        loader = importlib.machinery.SourceFileLoader("fixture", os.environ["FIXTURE_PATH"])
        spec = importlib.util.spec_from_loader(loader.name, loader)
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
        self.assertEqual(module.classify(1), "exact")
        self.assertEqual(module.classify(2), "no_exact")


if __name__ == "__main__":
    unittest.main()
'''


class MutationHarnessTests(unittest.TestCase):
    def setUp(self):
        self.harness = load_module()

    def test_enumeration_is_deterministic(self):
        source = (Path(__file__).resolve().parents[1] / "scripts" / "screen-names").read_text()
        functions = self.harness.FUNCTIONS["scripts/screen-names"]
        first = self.harness.enumerate_mutations(source, functions)
        second = self.harness.enumerate_mutations(source, functions)
        self.assertEqual(first, second)
        self.assertTrue(len(first) > 10)

    def test_apply_mutation_changes_the_source(self):
        source = (Path(__file__).resolve().parents[1] / "scripts" / "screen-names").read_text()
        functions = self.harness.FUNCTIONS["scripts/screen-names"]
        for index in range(3):
            mutated = self.harness.apply_mutation(source, functions, index)
            self.assertNotEqual(mutated, source)

    def test_apply_mutation_rejects_out_of_range_index(self):
        source = (Path(__file__).resolve().parents[1] / "scripts" / "screen-names").read_text()
        functions = self.harness.FUNCTIONS["scripts/screen-names"]
        count = len(self.harness.enumerate_mutations(source, functions))
        with self.assertRaises(IndexError):
            self.harness.apply_mutation(source, functions, count)

    def test_fixture_mutants_are_all_killed(self):
        functions = ("classify",)
        descriptions = self.harness.enumerate_mutations(FIXTURE_SOURCE, functions)
        self.assertGreaterEqual(len(descriptions), 2)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "fixture_tests.py").write_text(FIXTURE_TEST, encoding="utf-8")
            results = []
            for index in range(len(descriptions)):
                mutant = root / ("fixture-%03d.py" % index)
                mutant.write_text(
                    self.harness.apply_mutation(FIXTURE_SOURCE, functions, index), encoding="utf-8"
                )
                results.append(
                    self.harness.run_suite("FIXTURE_PATH", mutant, "fixture_tests", root, 30)
                )
            self.assertNotIn(0, results)

    def test_fixture_baseline_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "fixture_tests.py").write_text(FIXTURE_TEST, encoding="utf-8")
            fixture = root / "fixture.py"
            fixture.write_text(FIXTURE_SOURCE, encoding="utf-8")
            self.assertEqual(
                self.harness.run_suite("FIXTURE_PATH", fixture, "fixture_tests", root, 30), 0
            )


if __name__ == "__main__":
    unittest.main()
