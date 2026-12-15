import unittest
from datetime import date
from unittest.mock import patch
from urllib.parse import unquote_plus

from scripts import build, collect, mongo_store


class RecentRankingTests(unittest.TestCase):
    def test_window_order_deduplication_and_links(self):
        items = [dict(id=i, full_name=f"ai/model-{i}", html_url=f"https://github.com/ai/model-{i}",
                      description="Text & images", created_at="2026-10-29T00:00:00Z",
                      stargazers_count=i) for i in range(1, 26)]
        items.append(dict(items[-1], id=26, created_at="2026-10-28T23:59:59Z", stargazers_count=999))
        with patch.object(collect, "api", return_value={"items": items, "incomplete_results": False}) as api:
            repos = collect.discover(date(2026, 11, 27))
        self.assertTrue(all("created:2026-10-29..2026-11-27" in unquote_plus(c.args[0])
                            for c in api.call_args_list))
        self.assertEqual([r["stars"] for r in repos], list(range(25, 5, -1)))
        edition = dict(date="2026-11-27", start="2026-10-29", observed="2026-11-27T00:00:00Z", repos=repos)
        html = build.render(edition, [edition["date"]], "./")
        self.assertEqual(html.count('<h2><a href="https://github.com/ai/model-'), 20)
        self.assertIn('datetime="2026-10-29"', html)

    def test_previous_edition_excluded_before_ranking(self):
        items = [dict(id=i, full_name=f"ai/model-{i}", html_url=f"https://github.com/ai/model-{i}",
                      description="", created_at="2026-11-27", stargazers_count=i)
                 for i in range(1, 25)]
        previous = [{"name": "AI/MODEL-24"}, {"name": "ai/old-name", "id": 23}]
        with patch.object(collect, "api", return_value={"items": items, "incomplete_results": False}):
            repos = collect.discover(date(2026, 11, 28), previous)
        self.assertEqual([repo["id"] for repo in repos], list(range(22, 2, -1)))

    def test_repositories_from_any_of_last_seven_editions_are_excluded(self):
        items = [dict(id=i, full_name=f"ai/model-{i}", html_url=f"https://github.com/ai/model-{i}",
                      description="", created_at="2026-11-27", stargazers_count=i)
                 for i in range(1, 26)]
        recent = [[{"id": 25, "name": "ai/model-25"}],
                  [{"id": 23, "name": "ai/model-23"}]]
        with patch.object(collect, "api", return_value={"items": items, "incomplete_results": False}):
            repos = collect.discover(date(2026, 11, 28), recent_editions=recent)
        self.assertNotIn(25, [repo["id"] for repo in repos])
        self.assertNotIn(23, [repo["id"] for repo in repos])
        self.assertEqual(len(repos), 20)

    def test_cross_owner_clones_keep_highest_starred_repository(self):
        items = [
            dict(id=1, full_name="owner-a/Gemini-Config-Checker-", html_url="https://github.com/owner-a/Gemini-Config-Checker-",
                 description="Chain region scanner: find proxy configs that get you into Google AI Studio and Gemini",
                 created_at="2026-11-27", stargazers_count=252, forks_count=10, watchers_count=20, pushed_at="2026-11-27T00:00:00Z"),
            dict(id=2, full_name="owner-b/Gemini-Config-Checker-", html_url="https://github.com/owner-b/Gemini-Config-Checker-",
                 description="Chain region scanner: find proxy configs that get you into Google AI Studio and Gemini",
                 created_at="2026-11-27", stargazers_count=254, forks_count=9, watchers_count=19, pushed_at="2026-11-27T00:00:00Z"),
            dict(id=3, full_name="owner-c/Unrelated-Project", html_url="https://github.com/owner-c/Unrelated-Project",
                 description="A different AI tool", created_at="2026-11-27", stargazers_count=100, forks_count=2, watchers_count=3, pushed_at="2026-11-27T00:00:00Z"),
        ]
        with patch.object(collect, "api", return_value={"items": items, "incomplete_results": False}):
            repos = collect.discover(date(2026, 11, 28))
        self.assertEqual([repo["id"] for repo in repos], [2, 3])
        self.assertEqual(repos[0]["name"], "owner-b/Gemini-Config-Checker-")

    def test_different_projects_with_same_slug_but_different_descriptions_are_kept(self):
        repos = [
            {"id": 1, "name": "owner-a/agent-kit", "description": "A toolkit for building autonomous coding agents", "stars": 100},
            {"id": 2, "name": "owner-b/agent-kit", "description": "A collection of AI agent evaluation datasets", "stars": 90},
        ]
        self.assertEqual(len(collect.deduplicate_repositories(repos)), 2)


class MongoStoreTests(unittest.TestCase):
    def test_upsert_edition_uses_date_as_id(self):
        class FakeCollection:
            def __init__(self):
                self.replaced = None

            def replace_one(self, query, document, upsert):
                self.replaced = (query, document, upsert)

        collection = FakeCollection()
        edition = {"date": "2026-12-15", "repos": [{"id": 1}]}
        mongo_store.upsert_edition(collection, edition)

        self.assertEqual(
            collection.replaced,
            ({"_id": "2026-12-15"}, {"date": "2026-12-15", "_id": "2026-12-15", "repos": [{"id": 1}]}, True),
        )
