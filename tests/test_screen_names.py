import importlib.machinery
import importlib.util
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch


def load_module():
    path = os.environ.get(
        "NAME_LEDGER_SCREEN_NAMES_PATH",
        str(Path(__file__).resolve().parents[1] / "scripts" / "screen-names"),
    )
    loader = importlib.machinery.SourceFileLoader("screen_names", path)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


screen_names = load_module()

SCREENING_TABLE = """# Initial candidate screening

| Candidate | Classification and disposition | Evidence |
| --- | --- | --- |
| zyvoxen | EXACT_COLLISION — reject | x |
| zyxenium | INCONCLUSIVE — hold | y |
"""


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

    def test_exact_match_returns_exact(self):
        response = {
            "url": "https://example.org", "checked_at_utc": "test", "state": "ok",
            "body": {"name": "example", "html_url": "https://example.org/example"},
        }
        with patch.object(screen_names, "fetch", return_value=response):
            result = screen_names.named_endpoint(
                "example", response["url"], lambda body: (body["name"], body["html_url"])
            )
        self.assertEqual(result["state"], "exact")
        self.assertEqual(result["matches"], [{"name": "example", "url": "https://example.org/example"}])

    def test_error_state_is_always_inconclusive(self):
        response = {
            "url": "https://example.org", "checked_at_utc": "test", "state": "server_error",
            "body": {"name": "example", "html_url": "https://example.org/example"},
        }
        with patch.object(screen_names, "fetch", return_value=response):
            result = screen_names.named_endpoint(
                "example", response["url"], lambda body: (body["name"], body["html_url"])
            )
        self.assertEqual(result["state"], "inconclusive")

    def test_extract_failure_is_inconclusive(self):
        response = {"url": "https://example.org", "checked_at_utc": "test", "state": "ok", "body": None}
        with patch.object(screen_names, "fetch", return_value=response):
            result = screen_names.named_endpoint("example", response["url"], lambda body: (body["name"], None))
        self.assertEqual(result["state"], "inconclusive")
        self.assertIn("Unexpected package or account response", result["detail"])

    def test_non_string_match_is_inconclusive(self):
        response = {"url": "https://example.org", "checked_at_utc": "test", "state": "ok", "body": {"name": 5}}
        with patch.object(screen_names, "fetch", return_value=response):
            result = screen_names.named_endpoint("example", response["url"], lambda body: (body["name"], None))
        self.assertEqual(result["state"], "inconclusive")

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

    def test_incomplete_search_flag_cannot_establish_absence(self):
        response = {
            "url": "https://example.org", "checked_at_utc": "test", "state": "ok",
            "body": {"items": [], "total_count": 0, "incomplete_results": True},
        }
        with patch.object(screen_names, "fetch", return_value=response):
            self.assertEqual(screen_names.github_repositories("example")["state"], "inconclusive")

    def test_failed_search_request_is_inconclusive(self):
        response = {"url": "https://example.org", "checked_at_utc": "test", "state": "inconclusive"}
        with patch.object(screen_names, "fetch", return_value=response):
            result = screen_names.github_repositories("example")
        self.assertEqual(result["state"], "inconclusive")

    def test_malformed_search_body_is_inconclusive(self):
        for body in (["not", "a", "dict"], {"items": "not a list"}):
            response = {"url": "https://example.org", "checked_at_utc": "test", "state": "ok", "body": body}
            with patch.object(screen_names, "fetch", return_value=response):
                result = screen_names.github_repositories("example")
            self.assertEqual(result["state"], "inconclusive")
            self.assertIn("Unexpected search response", result["detail"])

    def test_malformed_repository_entry_is_inconclusive(self):
        for items in (["not a dict"], [{"name": 5}]):
            response = {
                "url": "https://example.org", "checked_at_utc": "test", "state": "ok",
                "body": {"items": items, "total_count": 1, "incomplete_results": False},
            }
            with patch.object(screen_names, "fetch", return_value=response):
                result = screen_names.github_repositories("example")
            self.assertEqual(result["state"], "inconclusive")
            self.assertIn("Unexpected repository entry", result["detail"])

    def test_non_integer_total_count_is_inconclusive(self):
        response = {
            "url": "https://example.org", "checked_at_utc": "test", "state": "ok",
            "body": {"items": [], "total_count": None, "incomplete_results": False},
        }
        with patch.object(screen_names, "fetch", return_value=response):
            self.assertEqual(screen_names.github_repositories("example")["state"], "inconclusive")

    def test_missing_incomplete_flag_is_inconclusive(self):
        response = {
            "url": "https://example.org", "checked_at_utc": "test", "state": "ok",
            "body": {"items": [], "total_count": 0},
        }
        with patch.object(screen_names, "fetch", return_value=response):
            self.assertEqual(screen_names.github_repositories("example")["state"], "inconclusive")

    def test_clean_search_reports_no_exact(self):
        response = {
            "url": "https://example.org", "checked_at_utc": "test", "state": "ok",
            "body": {"items": [], "total_count": 0, "incomplete_results": False},
        }
        with patch.object(screen_names, "fetch", return_value=response):
            result = screen_names.github_repositories("example")
        self.assertEqual(result["state"], "no_exact")
        self.assertEqual(result["matches"], [])


class ClassificationAggregationTests(unittest.TestCase):
    def screen_with_states(self, repository_state, endpoint_state, inventory_state="complete_public"):
        inventory = {"state": inventory_state, "repositories": [], "pages": []}
        with patch.object(screen_names, "github_repositories", return_value={"state": repository_state}), \
                patch.object(screen_names, "named_endpoint", return_value={"state": endpoint_state}):
            return screen_names.screen("example", inventory)

    def test_exact_collision_dominates(self):
        result = self.screen_with_states("exact", "inconclusive")
        self.assertEqual(result["api_classification"], "EXACT_COLLISION")

    def test_inconclusive_outranks_potential(self):
        result = self.screen_with_states("potential", "inconclusive")
        self.assertEqual(result["api_classification"], "INCONCLUSIVE")

    def test_potential_is_reported_when_no_exact(self):
        result = self.screen_with_states("potential", "no_exact")
        self.assertEqual(result["api_classification"], "POTENTIAL_COLLISION")

    def test_clean_sources_report_no_exact_in_api_scope(self):
        result = self.screen_with_states("no_exact", "no_exact")
        self.assertEqual(result["api_classification"], "NO_EXACT_IN_API_SCOPE")
        self.assertEqual(result["sources"]["organization_public_repositories"]["state"], "no_exact")

    def test_incomplete_inventory_is_inconclusive(self):
        result = self.screen_with_states("no_exact", "no_exact", inventory_state="inconclusive")
        self.assertEqual(result["api_classification"], "INCONCLUSIVE")

    def test_organization_repository_match_is_exact(self):
        inventory = {
            "state": "complete_public",
            "repositories": [{"name": "example", "url": "https://example.org/example"}],
            "pages": [],
        }
        with patch.object(screen_names, "github_repositories", return_value={"state": "no_exact"}), \
                patch.object(screen_names, "named_endpoint", return_value={"state": "no_exact"}):
            result = screen_names.screen("example", inventory)
        self.assertEqual(result["sources"]["organization_public_repositories"]["state"], "exact")
        self.assertEqual(result["api_classification"], "EXACT_COLLISION")


class OrganizationInventoryTests(unittest.TestCase):
    @staticmethod
    def page(body, next_link):
        return {
            "url": "https://api.example.org", "checked_at_utc": "test", "http_status": 200,
            "state": "ok", "body": body, "next": next_link,
        }

    def test_follows_pagination_until_no_next_link(self):
        page_one = self.page([{"name": "one", "html_url": "u1"}], '<https://api.example.org?page=2>; rel="next"')
        page_two = self.page([{"name": "two", "html_url": "u2"}], "")
        with patch.object(screen_names, "fetch", side_effect=[page_one, page_two]):
            inventory = screen_names.organization_inventory("org")
        self.assertEqual(inventory["state"], "complete_public")
        self.assertEqual([repo["name"] for repo in inventory["repositories"]], ["one", "two"])
        self.assertEqual(len(inventory["pages"]), 2)

    def test_failed_page_makes_inventory_inconclusive(self):
        page_one = self.page([{"name": "one", "html_url": "u1"}], '<https://api.example.org?page=2>; rel="next"')
        failure = {"url": "https://api.example.org", "checked_at_utc": "test", "state": "inconclusive"}
        with patch.object(screen_names, "fetch", side_effect=[page_one, failure]):
            inventory = screen_names.organization_inventory("org")
        self.assertEqual(inventory["state"], "inconclusive")
        self.assertEqual([repo["name"] for repo in inventory["repositories"]], ["one"])

    def test_malformed_entry_makes_inventory_inconclusive(self):
        page_one = self.page([{"html_url": "u1"}], "")
        with patch.object(screen_names, "fetch", return_value=page_one):
            inventory = screen_names.organization_inventory("org")
        self.assertEqual(inventory["state"], "inconclusive")

    def test_non_list_body_makes_inventory_inconclusive(self):
        page_one = self.page({"not": "a list"}, "")
        with patch.object(screen_names, "fetch", return_value=page_one):
            inventory = screen_names.organization_inventory("org")
        self.assertEqual(inventory["state"], "inconclusive")

    def test_page_limit_makes_inventory_inconclusive(self):
        page = self.page([{"name": "one", "html_url": "u1"}], '<https://api.example.org?page=2>; rel="next"')
        with patch.object(screen_names, "fetch", return_value=page):
            inventory = screen_names.organization_inventory("org")
        self.assertEqual(inventory["state"], "inconclusive")
        self.assertEqual(len(inventory["pages"]), 100)


class MainTests(unittest.TestCase):
    def run_main(self, argv):
        with patch("sys.argv", ["screen-names"] + argv):
            screen_names.main()

    def test_rejects_invalid_names(self):
        for bad in ("Example", "1abc", "a_b", ""):
            with self.assertRaises(SystemExit):
                self.run_main(["--organization", "org", bad])

    def test_rejects_duplicate_names(self):
        with self.assertRaises(SystemExit):
            self.run_main(["--organization", "org", "example", "example"])

    def test_rejects_negative_search_delay(self):
        with self.assertRaises(SystemExit):
            self.run_main(["--organization", "org", "--search-delay", "-1", "example"])

    def test_reads_names_from_screening_table(self):
        inventory = {"state": "complete_public", "repositories": [], "pages": []}
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "initial-screening.md"
            source.write_text(SCREENING_TABLE, encoding="utf-8")
            with patch.object(screen_names, "organization_inventory", return_value=inventory), \
                    patch.object(screen_names, "github_repositories", return_value={"state": "no_exact"}), \
                    patch.object(screen_names, "named_endpoint", return_value={"state": "no_exact"}), \
                    redirect_stdout(io.StringIO()) as captured:
                self.run_main(["--organization", "org", "--search-delay", "0", "--from-screening", str(source)])
        data = json.loads(captured.getvalue())
        self.assertEqual(data["organization"], "org")
        self.assertEqual([result["name"] for result in data["results"]], ["zyvoxen", "zyxenium"])
        self.assertEqual(data["results"][0]["api_classification"], "NO_EXACT_IN_API_SCOPE")


if __name__ == "__main__":
    unittest.main()
