# Name screening

The [2026-12-20 review](review-2026-12-20.md) records the latest public observations. It preserves the earlier [screening](initial-screening-2026-12-21.md) and [indexed review](indexed-registry-review-2026-12-21.md). No candidate has been approved.

## Collect API observations

Run from the repository root with Python 3 and public internet access.

```sh
scripts/screen-names --organization oxyzenQ-systems \
  --from-screening screening/initial-screening-2026-12-21.md > /tmp/name-ledger-review.json
```

Names can also be passed as positional arguments. The default delay between GitHub search requests is seven seconds. Public API rate limits and network errors can leave observations inconclusive. The command inventories only public organization repositories. It does not inspect private repositories or establish historical use.

The output records timestamps, URLs, HTTP status when available, and scoped observations. `no_exact` applies only to the queried endpoint. Similar repository names are marked potential. Failed requests and incomplete search results are marked inconclusive. Review any matches and other evidence before assigning a final classification.

## Review search pages

The [search-page extracts](search-page-extracts-2026-12-20.jsonl) contain the query URL, time, extraction state and up to ten titles and links for each Google, Bing and YouTube query. They were collected from the quoted candidate names. An unparsed page may contain results and must be reviewed separately. Search results can be stale, unrelated or incomplete.

Use the review table to distinguish an exact adopted identity, historical use, incidental mention, potential collision and inconclusive evidence. A candidate with outstanding required checks remains on hold.

## Run screening tests

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```
