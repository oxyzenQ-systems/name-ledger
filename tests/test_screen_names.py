import importlib.machinery
import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch


loader = importlib.machinery.SourceFileLoader(
    "screen_names", str(Path(__file__).resolve().parents[1] / "scripts" / "screen-names")
)
spec = importlib.util.spec_from_loader(loader.name, loader)
screen_names = importlib.util.module_from_spec(spec)
loader.exec_module(screen_names)


class ScreeningTests(unittest.TestCase):
    def test_failed_request_is_inconclusive(self):
        response = {"url": "https://example.org", "checked_at_utc": "test", "state": "inconclusive"}
        with patch.object(screen_names, "fetch", return_value=response):
            result = screen_names.named_endpoint("example", response["url"], lambda body: (body["name"], None))
        self.assertEqual(result["state"], "inconclusive")
        self.assertNotIn("matches", result)

    def test_not_found_is_scoped_to_the_endpoint(self):
        response = {"url": "https://example.org", "checked_at_utc": "test", "http_status": 404, "state": "not_found"}
        with patch.object(screen_names, "fetch", return_value=response):
            result = screen_names.named_endpoint("example", response["url"], lambda body: (body["name"], None))
        self.assertEqual(result["state"], "no_exact")
        self.assertEqual(result["http_status"], 404)

    def test_unexpected_name_is_inconclusive(self):
        response = {"url": "https://example.org", "checked_at_utc": "test", "state": "ok", "body": {"name": "other"}}
        with patch.object(screen_names, "fetch", return_value=response):
            result = screen_names.named_endpoint("example", response["url"], lambda body: (body["name"], None))
        self.assertEqual(result["state"], "inconclusive")

    def test_search_distinguishes_similar_and_exact(self):
        response = {
            "url": "https://example.org", "checked_at_utc": "test", "state": "ok",
            "body": {"items": [{"name": "example-tools", "html_url": "https://example.org/tools"}],
                     "total_count": 1, "incomplete_results": False},
        }
        with patch.object(screen_names, "fetch", return_value=response):
            self.assertEqual(screen_names.github_repositories("example")["state"], "potential")
            response["body"]["items"].append({"name": "Example", "html_url": "https://example.org/exact"})
            self.assertEqual(screen_names.github_repositories("example")["state"], "exact")

    def test_truncated_search_cannot_establish_absence(self):
        response = {
            "url": "https://example.org", "checked_at_utc": "test", "state": "ok",
            "body": {"items": [], "total_count": 1, "incomplete_results": False},
        }
        with patch.object(screen_names, "fetch", return_value=response):
            self.assertEqual(screen_names.github_repositories("example")["state"], "inconclusive")


if __name__ == "__main__":
    unittest.main()
