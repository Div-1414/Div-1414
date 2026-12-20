"""Comprehensive automated test suite (public CI-safe; does not depend on editor/)."""

from __future__ import annotations

import itertools
import json
import shutil
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.classify_repositories import classify_repositories
from scripts.fetch_github_data import (
    GitHubFetchError,
    _sanitize_error_message,
    fetch_all_data,
    fetch_all_public_repos,
    fetch_contributions,
    fetch_language_totals,
    fetch_user_and_repos_consistent,
    parse_contributions_html,
    validate_contributions_calendar,
    verify_repo_count_consistency,
)
from scripts.generate_assets import generate_all_assets, slugify_skill
from scripts.generate_readme import generate_profile
from scripts.generate_statistics import compute_statistics
from scripts.validate import (
    EMPTY_DA_LINE,
    EMPTY_WEB_LINE,
    ValidationError,
    is_safe_url,
    validate_profile_config,
    validate_projects_config,
    validate_readme_output,
    validate_svg_file,
)


def _repo(
    name: str,
    *,
    repo_id: int | None = None,
    topics: list[str] | None = None,
    pushed_at: str = "2026-08-01T00:00:00Z",
    private: bool = False,
    fork: bool = False,
    archived: bool = False,
    disabled: bool = False,
    stars: int = 0,
) -> dict:
    return {
        "id": repo_id,
        "name": name,
        "full_name": f"Div-1414/{name}",
        "html_url": f"https://github.com/Div-1414/{name}",
        "languages_url": f"https://api.github.com/repos/Div-1414/{name}/languages",
        "private": private,
        "fork": fork,
        "archived": archived,
        "disabled": disabled,
        "stargazers_count": stars,
        "topics": topics or [],
        "pushed_at": pushed_at,
    }


def _full_year_calendar(
    *,
    end_date: date = date(2026, 12, 20),
    num_days: int = 365,
    active_map: dict[int, tuple[int, int]] | None = None,
    source: str = "graphql",
) -> dict:
    start = end_date - timedelta(days=num_days - 1)
    days = []
    total = 0
    for i in range(num_days):
        d = start + timedelta(days=i)
        cnt, lvl = (active_map or {}).get(i, (0, 0))
        days.append({"date": d.isoformat(), "count": cnt, "level": lvl})
        total += cnt
    return {
        "source": source,
        "exact": True,
        "total_contributions": total,
        "days": days,
    }


def _base_projects_cfg() -> dict:
    return {
        "topics": {
            "data_analytics": ["data-analytics"],
            "web_applications": ["web-app", "web-development"],
            "featured": ["featured"],
            "hide": ["portfolio-hide"],
        },
        "overrides": {},
    }


def _sample_snapshot(
    repos: list[dict],
    *,
    followers: int = 3,
    fetched_at: str = "2026-12-20T06:00:00Z",
    num_days: int = 365,
) -> dict:
    return {
        "fetched_at": fetched_at,
        "user": {"login": "Div-1414", "followers": followers, "following": 1, "public_repos": len(repos)},
        "repositories": repos,
        "languages": {"Python": 5000, "JavaScript": 3000, "HTML": 1000},
        "contributions": _full_year_calendar(num_days=num_days, active_map={360: (2, 1), 361: (3, 2), 363: (5, 3)}),
    }


class TestClassification(unittest.TestCase):
    def test_add_data_analytics_and_web_repos(self) -> None:
        repos = [
            _repo("Retail-Analytics", topics=["data-analytics"], pushed_at="2026-06-01T00:00:00Z"),
            _repo("FITbuddy", topics=["web-app"], pushed_at="2026-07-01T00:00:00Z"),
            _repo("Alt-Web", topics=["web-development"], pushed_at="2026-08-01T00:00:00Z"),
        ]
        res = classify_repositories(repos, _base_projects_cfg(), "Div-1414", "Div-1414")
        self.assertEqual([r["name"] for r in res["data_analytics"]], ["Retail-Analytics"])
        self.assertEqual([r["name"] for r in res["web_applications"]], ["Alt-Web", "FITbuddy"])

    def test_uncategorized_excluded(self) -> None:
        res = classify_repositories([_repo("Random-Experiment")], _base_projects_cfg(), "Div-1414", "Div-1414")
        self.assertEqual(res["data_analytics"], [])
        self.assertEqual(res["web_applications"], [])

    def test_portfolio_hide_has_highest_priority(self) -> None:
        cfg = _base_projects_cfg()
        cfg["overrides"] = {"Secret-Project": {"category": "data-analytics", "featured": True}}
        repos = [_repo("Secret-Project", topics=["data-analytics", "web-app", "portfolio-hide"])]
        res = classify_repositories(repos, cfg, "Div-1414", "Div-1414")
        self.assertEqual(res["data_analytics"], [])
        self.assertEqual(res["web_applications"], [])

    def test_data_analytics_beats_web_app_when_both_present(self) -> None:
        res = classify_repositories(
            [_repo("Hybrid-Dashboard", topics=["web-app", "data-analytics"])],
            _base_projects_cfg(),
            "Div-1414",
            "Div-1414",
        )
        self.assertEqual([r["name"] for r in res["data_analytics"]], ["Hybrid-Dashboard"])
        self.assertEqual(res["web_applications"], [])

    def test_deleted_renamed_and_recategorized_repos(self) -> None:
        cfg = _base_projects_cfg()
        r1 = classify_repositories([_repo("Old-Name", topics=["web-app"])], cfg, "Div-1414", "Div-1414")
        r2 = classify_repositories([_repo("New-Name", topics=["data-analytics"])], cfg, "Div-1414", "Div-1414")
        self.assertEqual([r["name"] for r in r1["web_applications"]], ["Old-Name"])
        self.assertEqual(r2["web_applications"], [])
        self.assertEqual([r["name"] for r in r2["data_analytics"]], ["New-Name"])

    def test_override_recategorized_by_topic(self) -> None:
        cfg = _base_projects_cfg()
        cfg["overrides"] = {"Pivot-Repo": {"category": "web-app"}}
        res = classify_repositories([_repo("Pivot-Repo", topics=["data-analytics"])], cfg, "Div-1414", "Div-1414")
        self.assertEqual([r["name"] for r in res["data_analytics"]], ["Pivot-Repo"])
        self.assertEqual(res["web_applications"], [])

    def test_excludes_private_fork_archived_disabled_profile_and_duplicates(self) -> None:
        repos = [
            _repo("Div-1414", topics=["data-analytics"]),
            _repo("Private-Repo", topics=["data-analytics"], private=True),
            _repo("Fork-Repo", topics=["data-analytics"], fork=True),
            _repo("Archived-Repo", topics=["data-analytics"], archived=True),
            _repo("Disabled-Repo", topics=["web-app"], disabled=True),
            _repo("Real-Analytics", topics=["data-analytics"]),
            _repo("real-analytics", topics=["data-analytics"]),
        ]
        res = classify_repositories(repos, _base_projects_cfg(), "Div-1414", "Div-1414")
        self.assertEqual([r["name"] for r in res["data_analytics"]], ["Real-Analytics"])
        self.assertEqual(res["web_applications"], [])
        self.assertEqual(res["eligible_non_profile_count"], 1)

    def test_featured_sorting_and_pushed_date_order(self) -> None:
        repos = [
            _repo("Newest-Normal", topics=["data-analytics"], pushed_at="2026-12-01T00:00:00Z"),
            _repo("Older-Featured", topics=["data-analytics", "featured"], pushed_at="2026-01-01T00:00:00Z"),
            _repo("Middle-Normal", topics=["data-analytics"], pushed_at="2026-06-01T00:00:00Z"),
        ]
        res = classify_repositories(repos, _base_projects_cfg(), "Div-1414", "Div-1414")
        self.assertEqual(
            [r["name"] for r in res["data_analytics"]],
            ["Older-Featured", "Newest-Normal", "Middle-Normal"],
        )


class TestProjectListStructuralValidation(unittest.TestCase):
    def _wrap_da(self, body: str) -> str:
        return (
            "## Data Analytics Projects\n\n"
            f"<!-- DATA_ANALYTICS_PROJECTS:START -->\n{body}\n<!-- DATA_ANALYTICS_PROJECTS:END -->\n"
        )

    def test_accepts_legitimate_kpi_words_in_repo_names(self) -> None:
        names = ["Quarterly-Dashboard", "Sales-Profit-Dashboard", "Revenue-Analysis"]
        classified = {
            "data_analytics": [{"name": n, "url": f"https://github.com/Div-1414/{n}"} for n in names],
            "web_applications": [],
        }
        body = "\n".join(f"- [{n}](https://github.com/Div-1414/{n})" for n in names)
        self.assertEqual(validate_readme_output(self._wrap_da(body), REPO_ROOT, classified=classified), [])
        self.assertEqual(validate_readme_output(self._wrap_da(body), REPO_ROOT), [])

    def test_rejects_stray_plain_line_extra_text_images_duplicates_and_wrong_links(self) -> None:
        self.assertTrue(validate_readme_output(self._wrap_da("- [Quarterly-Dashboard](https://github.com/Div-1414/Quarterly-Dashboard)\nExtra line"), REPO_ROOT))
        self.assertTrue(validate_readme_output(self._wrap_da("- [Revenue-Analysis](https://github.com/Div-1414/Revenue-Analysis) — Summary"), REPO_ROOT))
        self.assertTrue(validate_readme_output(self._wrap_da("- [Quarterly-Dashboard](https://github.com/Div-1414/Quarterly-Dashboard)\n![b](https://img.shields.io/badge/x-y)"), REPO_ROOT))
        self.assertTrue(validate_readme_output(self._wrap_da("- [Quarterly-Dashboard](https://github.com/Div-1414/Quarterly-Dashboard)\n- [Quarterly-Dashboard](https://github.com/Div-1414/Quarterly-Dashboard)"), REPO_ROOT))
        self.assertTrue(validate_readme_output(self._wrap_da("- [Quarterly-Dashboard](https://github.com/Div-1414/Other-Repo)"), REPO_ROOT))

        classified = {
            "data_analytics": [
                {"name": "A-Repo", "url": "https://github.com/Div-1414/A-Repo"},
                {"name": "B-Repo", "url": "https://github.com/Div-1414/B-Repo"},
            ],
            "web_applications": [],
        }
        self.assertTrue(
            validate_readme_output(
                self._wrap_da("- [B-Repo](https://github.com/Div-1414/B-Repo)\n- [A-Repo](https://github.com/Div-1414/A-Repo)"),
                REPO_ROOT,
                classified=classified,
            )
        )

    def test_missing_repeated_disabled_and_empty_sections(self) -> None:
        profile = json.loads((REPO_ROOT / "profile.json").read_text(encoding="utf-8"))
        profile["sections"]["data_analytics_projects"] = True
        profile["sections"]["web_applications"] = True

        self.assertTrue(validate_readme_output("## About Me\nHi\n", REPO_ROOT, profile=profile))
        repeated = (
            self._wrap_da(EMPTY_DA_LINE)
            + "\n"
            + self._wrap_da(EMPTY_DA_LINE)
            + "\n## Web Applications\n\n<sub>Built with AI tools.</sub>\n"
            + f"<!-- WEB_APPLICATIONS:START -->\n{EMPTY_WEB_LINE}\n<!-- WEB_APPLICATIONS:END -->\n"
        )
        self.assertTrue(validate_readme_output(repeated, REPO_ROOT, profile=profile))

        valid_empty = (
            self._wrap_da(EMPTY_DA_LINE)
            + "\n## Web Applications\n\n<sub>The web applications listed below were developed with the assistance of AI tools.</sub>\n\n"
            + f"<!-- WEB_APPLICATIONS:START -->\n{EMPTY_WEB_LINE}\n<!-- WEB_APPLICATIONS:END -->\n"
        )
        self.assertEqual(
            validate_readme_output(valid_empty, REPO_ROOT, classified={"data_analytics": [], "web_applications": []}, profile=profile),
            [],
        )

        profile_disabled = json.loads(json.dumps(profile))
        profile_disabled["sections"]["data_analytics_projects"] = False
        profile_disabled["sections"]["web_applications"] = False
        self.assertTrue(validate_readme_output(self._wrap_da(EMPTY_DA_LINE), REPO_ROOT, profile=profile_disabled))


class TestConfigChangesAndTimestampStability(unittest.TestCase):
    def _copy_project_inputs(self, dst: Path) -> None:
        for fname in ("profile.json", "projects.json", "README.template.md"):
            shutil.copyfile(REPO_ROOT / fname, dst / fname)

    def test_config_edits_move_tableau_add_sql_personal_details_and_toggle_web(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            self._copy_project_inputs(work)
            snap_file = work / "snap.json"
            repos = [
                _repo("Meridian-Retail-Analytics", repo_id=1, topics=["data-analytics", "featured"]),
                _repo("InsightFlow", repo_id=2, topics=["web-app"]),
            ]
            snap_file.write_text(json.dumps(_sample_snapshot(repos)), encoding="utf-8")

            # Edit 1: Move Tableau -> Data Visualization, add SQL, fill Institution & Career Objective, hide Web Apps
            prof = json.loads((work / "profile.json").read_text(encoding="utf-8"))
            prof["personal_info"]["institution"] = "Example Institute"
            prof["personal_info"]["career_objective"] = "Data Analytics Intern"
            for cat in prof["skills"]["categories"]:
                if cat["id"] == "currently-learning":
                    cat["items"] = []
                elif cat["id"] == "data-visualization":
                    cat["items"] = [{"name": "Tableau", "icon": "tableau"}]
                elif cat["id"] == "databases":
                    cat["items"] = [{"name": "SQL", "icon": "sql"}]
            prof["sections"]["web_applications"] = False
            (work / "profile.json").write_text(json.dumps(prof, indent=2), encoding="utf-8")

            r1 = generate_profile(work, output_dir=work, snapshot_path=snap_file)
            md1 = (work / "README.md").read_text(encoding="utf-8")
            skills_block = md1.split("## Technology Stack & Skills", 1)[1].split("## Portfolio Overview", 1)[0]
            self.assertIn("**Data Visualization**", skills_block)
            self.assertIn("**Databases**", skills_block)
            self.assertNotIn("**Currently Learning**", skills_block)
            self.assertIn("**Institution**", md1)
            self.assertIn("**Career Objective**", md1)
            self.assertNotIn("WEB_APPLICATIONS:START", md1)
            self.assertEqual(validate_readme_output(md1, work, classified=r1["classified"], profile=prof), [])

            # Second run after regeneration stays clean and valid
            r1_again = generate_profile(work, output_dir=work, snapshot_path=snap_file)
            self.assertFalse(r1_again["readme_changed"])

            # Edit 2: Clear personal details and show Web Applications again
            prof["personal_info"]["institution"] = ""
            prof["personal_info"]["career_objective"] = ""
            prof["sections"]["web_applications"] = True
            (work / "profile.json").write_text(json.dumps(prof, indent=2), encoding="utf-8")

            r2 = generate_profile(work, output_dir=work, snapshot_path=snap_file)
            md2 = (work / "README.md").read_text(encoding="utf-8")
            self.assertNotIn("**Institution**", md2)
            self.assertNotIn("**Career Objective**", md2)
            self.assertIn("WEB_APPLICATIONS:START", md2)
            self.assertEqual(validate_readme_output(md2, work, classified=r2["classified"], profile=prof), [])

    def test_timestamp_only_refresh_produces_zero_tracked_diffs_then_new_repo_updates_once(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            repos = [
                _repo("Meridian-Retail-Analytics", repo_id=1, topics=["data-analytics", "featured"], stars=1),
                _repo("InsightFlow", repo_id=2, topics=["web-app"], stars=1),
            ]
            fetch_1 = _sample_snapshot(repos, fetched_at="2026-12-20T06:00:00Z")
            fetch_2 = _sample_snapshot(repos, fetched_at="2026-12-20T12:00:00Z")

            with mock.patch("scripts.generate_readme.fetch_all_data", return_value=fetch_1):
                generate_profile(REPO_ROOT, output_dir=out_dir)

            tracked_before = {
                p.relative_to(out_dir).as_posix(): p.read_bytes()
                for p in sorted(out_dir.rglob("*"))
                if p.is_file() and ".cache" not in p.parts
            }

            with mock.patch("scripts.generate_readme.fetch_all_data", return_value=fetch_2):
                res2 = generate_profile(REPO_ROOT, output_dir=out_dir)

            tracked_after = {
                p.relative_to(out_dir).as_posix(): p.read_bytes()
                for p in sorted(out_dir.rglob("*"))
                if p.is_file() and ".cache" not in p.parts
            }
            self.assertFalse(res2["readme_changed"])
            self.assertEqual(tracked_before, tracked_after)
            # Cache STILL keeps the latest fetched_at timestamp
            cache_obj = json.loads((out_dir / ".cache" / "github_data.json").read_text(encoding="utf-8"))
            self.assertEqual(cache_obj["fetched_at"], "2026-12-20T12:00:00Z")

            # Adding a tagged repository updates README, counts, and manifest exactly once
            repos_plus = repos + [_repo("Sales-Profit-Dashboard", repo_id=3, topics=["data-analytics"])]
            fetch_3 = _sample_snapshot(repos_plus, fetched_at="2026-12-20T18:00:00Z")
            with mock.patch("scripts.generate_readme.fetch_all_data", return_value=fetch_3):
                res3 = generate_profile(REPO_ROOT, output_dir=out_dir)
            self.assertTrue(res3["readme_changed"])
            self.assertEqual(res3["stats"]["data_analytics_projects"], 2)
            md3 = (out_dir / "README.md").read_text(encoding="utf-8")
            self.assertEqual(
                md3.count("- [Sales-Profit-Dashboard](https://github.com/Div-1414/Sales-Profit-Dashboard)"),
                1,
            )
            manifest3 = json.loads((out_dir / "assets" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest3["stats"]["data_analytics_projects"], 2)
            self.assertNotIn("generated_from", manifest3)


class TestDataIntegrityAndAtomicity(unittest.TestCase):
    def test_calendar_failure_aborts_instead_of_zeroing(self) -> None:
        repos = [_repo("Meridian-Retail-Analytics", repo_id=1, topics=["data-analytics"])]
        user = {"login": "Div-1414", "public_repos": 1, "followers": 0, "following": 0}
        with mock.patch("scripts.fetch_github_data.fetch_user", return_value=user), \
             mock.patch("scripts.fetch_github_data.fetch_all_public_repos", return_value=repos), \
             mock.patch("scripts.fetch_github_data.fetch_language_totals", return_value={"Python": 100}), \
             mock.patch("scripts.fetch_github_data.fetch_contributions", side_effect=GitHubFetchError("calendar down")):
            with self.assertRaises(GitHubFetchError):
                fetch_all_data("Div-1414", "Div-1414")

    def test_missing_tooltip_refuses_to_guess_from_heatmap_intensity(self) -> None:
        html_no_tip = (
            '<h2>5 contributions in the last year</h2>'
            '<td id="c1" data-date="2026-12-01" data-level="3"></td>'
        )
        with self.assertRaises(GitHubFetchError):
            parse_contributions_html(html_no_tip, require_full_year=False)

    def test_calendar_validation_rejects_partial_graphql_and_accepts_partial_boundary_week(self) -> None:
        # 1 zero day with total=36 must FAIL
        with self.assertRaises(GitHubFetchError):
            validate_contributions_calendar(
                {"source": "graphql", "exact": True, "total_contributions": 36, "days": [{"date": "2026-12-20", "count": 0, "level": 0}]},
                require_full_year=True,
            )
        # Header 39, calendar sum 35 on 365-day window must FAIL
        c_39_35 = _full_year_calendar(num_days=365, active_map={100: (35, 4)}, source="public_html")
        c_39_35["total_contributions"] = 39
        with self.assertRaises(GitHubFetchError):
            validate_contributions_calendar(c_39_35, require_full_year=True)
        # Header smaller than calendar sum on 365-day window must FAIL
        c_30_35 = _full_year_calendar(num_days=365, active_map={100: (35, 4)}, source="public_html")
        c_30_35["total_contributions"] = 30
        with self.assertRaises(GitHubFetchError):
            validate_contributions_calendar(c_30_35, require_full_year=True)
        # Valid 371-day leading partial boundary week: leading 6 days have 4, trailing 365 days have 36, header=36
        valid_bw = _full_year_calendar(num_days=371, active_map={2: (4, 2), 100: (36, 4)}, source="public_html")
        valid_bw["total_contributions"] = 36
        validate_contributions_calendar(valid_bw, require_full_year=True)
        # Invalid 371-day boundary week: header=36, leading=4, trailing 365=32 (total=36, compensated across boundary!)
        bad_bw = _full_year_calendar(num_days=371, active_map={2: (4, 2), 100: (32, 4)}, source="public_html")
        bad_bw["total_contributions"] = 36
        with self.assertRaises(GitHubFetchError):
            validate_contributions_calendar(bad_bw, require_full_year=True)
        # Valid 366-day leap-year window
        validate_contributions_calendar(_full_year_calendar(num_days=366, active_map={5: (2, 1)}, source="public_html"), require_full_year=True)
        # Duplicate date must FAIL
        dup_cal = _full_year_calendar(num_days=365)
        dup_cal["days"][1]["date"] = dup_cal["days"][0]["date"]
        with self.assertRaises(GitHubFetchError):
            validate_contributions_calendar(dup_cal, require_full_year=True)
        # GraphQL error payload must FAIL
        err_cal = _full_year_calendar(num_days=365)
        err_cal["errors"] = [{"message": "rate limited"}]
        with self.assertRaises(GitHubFetchError):
            validate_contributions_calendar(err_cal, require_full_year=True)
        # Mismatched GraphQL total must FAIL
        bad_tot = _full_year_calendar(num_days=365, active_map={10: (4, 2)})
        bad_tot["total_contributions"] = 99
        with self.assertRaises(GitHubFetchError):
            validate_contributions_calendar(bad_tot, require_full_year=True)

    def test_graphql_failure_logs_sanitized_warning_and_falls_back_to_html(self) -> None:
        import io
        from contextlib import redirect_stderr

        valid_html_cal = _full_year_calendar(num_days=365, active_map={360: (4, 2)}, source="public_html")
        stderr_buf = io.StringIO()
        secret = "ghp_superSecretTokenValue123456"
        self.assertNotIn(secret, _sanitize_error_message(f"Bearer {secret} failed"))

        with mock.patch("scripts.fetch_github_data._fetch_contributions_graphql", side_effect=GitHubFetchError(f"Resource not accessible by integration ({secret})")), \
             mock.patch("scripts.fetch_github_data._http_get_text", return_value=("<html></html>", {})), \
             mock.patch("scripts.fetch_github_data.parse_contributions_html", return_value=valid_html_cal), \
             redirect_stderr(stderr_buf):
            res = fetch_contributions("Div-1414", token=secret, max_attempts=1)
        self.assertEqual(res["source"], "public_html")
        self.assertEqual(res["total_contributions"], 4)
        log = stderr_buf.getvalue()
        self.assertIn("GraphQL contributions unavailable", log)
        self.assertNotIn(secret, log)

    def test_both_contribution_sources_unavailable_raises_combined_error(self) -> None:
        with mock.patch("scripts.fetch_github_data._fetch_contributions_graphql", side_effect=GitHubFetchError("GQL forbidden")), \
             mock.patch("scripts.fetch_github_data._http_get_text", return_value=("<html></html>", {})), \
             mock.patch("scripts.fetch_github_data.parse_contributions_html", side_effect=GitHubFetchError("header 39 vs sum 35")):
            with self.assertRaises(GitHubFetchError) as ctx:
                fetch_contributions("Div-1414", token="dummy-token", max_attempts=1, retry_delay=0.01)
            msg = str(ctx.exception)
            self.assertIn("GQL forbidden", msg)
            self.assertIn("header 39 vs sum 35", msg)

    def test_repo_updates_proceed_on_fresh_runner_while_preserving_contributions_then_recover(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            # Step 1: initial verified build (creates committed outputs)
            repos_v1 = [
                _repo("Meridian-Retail-Analytics", repo_id=1, topics=["data-analytics", "featured"], stars=1),
                _repo("InsightFlow", repo_id=2, topics=["web-app"], stars=1),
            ]
            snap_v1 = _sample_snapshot(repos_v1, followers=2)
            with mock.patch("scripts.generate_readme.fetch_all_data", return_value=snap_v1):
                generate_profile(REPO_ROOT, output_dir=out_dir)

            # Simulate fresh GitHub Actions runner: delete .cache/ completely!
            shutil.rmtree(out_dir / ".cache", ignore_errors=True)
            prev_activity_light = (out_dir / "assets/statistics/activity-light.svg").read_bytes()
            prev_activity_dark = (out_dir / "assets/statistics/activity-dark.svg").read_bytes()
            prev_snake_light = (out_dir / "assets/animations/snake-light.svg").read_bytes()
            prev_snake_dark = (out_dir / "assets/animations/snake-dark.svg").read_bytes()

            # Step 2: contribution verification fails, BUT a new analytics repo is added
            repos_v2 = repos_v1 + [_repo("Sales-Profit-Dashboard", repo_id=3, topics=["data-analytics"], stars=2)]
            partial_live = {
                "fetched_at": "2026-12-20T14:00:00Z",
                "user": {"login": "Div-1414", "followers": 2, "following": 1, "public_repos": 3},
                "repositories": repos_v2,
                "languages": {"Python": 8000, "JavaScript": 3000},
                "contributions": None,
                "contribution_error": "Contributions total mismatch: header reports 39, cells sum to 35.",
            }
            with mock.patch("scripts.generate_readme.fetch_all_data", return_value=partial_live):
                res2 = generate_profile(REPO_ROOT, output_dir=out_dir)

            self.assertTrue(res2["contributions_preserved"])
            self.assertEqual(res2["stats"]["data_analytics_projects"], 2)
            self.assertEqual(res2["stats"]["total_contributions"], 10)  # preserved from v1!
            md2 = (out_dir / "README.md").read_text(encoding="utf-8")
            self.assertIn("Sales-Profit-Dashboard", md2)
            self.assertIn("<strong>10</strong> contributions", md2)
            # Contribution SVGs preserved byte-for-byte!
            self.assertEqual((out_dir / "assets/statistics/activity-light.svg").read_bytes(), prev_activity_light)
            self.assertEqual((out_dir / "assets/statistics/activity-dark.svg").read_bytes(), prev_activity_dark)
            self.assertEqual((out_dir / "assets/animations/snake-light.svg").read_bytes(), prev_snake_light)
            self.assertEqual((out_dir / "assets/animations/snake-dark.svg").read_bytes(), prev_snake_dark)
            # Cache NOT poisoned with unverified data
            self.assertFalse((out_dir / ".cache").exists())

            # Step 3: contribution source recovers -> updates assets & text cleanly
            snap_v3 = _sample_snapshot(repos_v2, followers=3)
            snap_v3["contributions"] = _full_year_calendar(num_days=365, active_map={360: (12, 3), 362: (8, 2)})
            with mock.patch("scripts.generate_readme.fetch_all_data", return_value=snap_v3):
                res3 = generate_profile(REPO_ROOT, output_dir=out_dir)
            self.assertFalse(res3["contributions_preserved"])
            self.assertEqual(res3["stats"]["total_contributions"], 20)
            self.assertIn("<strong>20</strong> contributions", (out_dir / "README.md").read_text(encoding="utf-8"))

            # Step 4: fresh empty directory with NO prior assets and NO contribution data MUST fail safely
            with tempfile.TemporaryDirectory() as empty_tmp:
                empty_dir = Path(empty_tmp)
                with mock.patch("scripts.generate_readme.fetch_all_data", return_value=partial_live):
                    with self.assertRaises(GitHubFetchError):
                        generate_profile(REPO_ROOT, output_dir=empty_dir)
                self.assertFalse((empty_dir / "README.md").exists())

    def test_repo_count_mismatch_of_one_rejected_and_retried(self) -> None:
        with self.assertRaises(GitHubFetchError):
            verify_repo_count_consistency({"public_repos": 12}, [_repo(f"r{i}") for i in range(11)])
        verify_repo_count_consistency({"public_repos": 0}, [])
        verify_repo_count_consistency({"public_repos": 11}, [_repo(f"r{i}") for i in range(11)])

        # Transient mismatch retries both endpoints and succeeds once consistent
        users = [{"login": "Div-1414", "public_repos": 12}, {"login": "Div-1414", "public_repos": 12}]
        repo_lists = [[_repo(f"r{i}") for i in range(11)], [_repo(f"r{i}") for i in range(12)]]
        with mock.patch("scripts.fetch_github_data.fetch_user", side_effect=users) as fu, \
             mock.patch("scripts.fetch_github_data.fetch_all_public_repos", side_effect=repo_lists) as fr:
            u, r = fetch_user_and_repos_consistent("Div-1414", max_attempts=3, retry_delay=0.01)
            self.assertEqual(fu.call_count, 2)
            self.assertEqual(fr.call_count, 2)
            self.assertEqual(len(r), 12)
            self.assertEqual(u["public_repos"], 12)

        # Persistent mismatch aborts refresh
        with mock.patch("scripts.fetch_github_data.fetch_user", return_value={"login": "Div-1414", "public_repos": 12}), \
             mock.patch("scripts.fetch_github_data.fetch_all_public_repos", return_value=[_repo(f"r{i}") for i in range(11)]):
            with self.assertRaises(GitHubFetchError):
                fetch_user_and_repos_consistent("Div-1414", max_attempts=2, retry_delay=0.01)

    def test_pagination_loop_and_truncation_rejected(self) -> None:
        def looping_get(url: str, headers: dict):
            return ([{"id": 1, "name": "R1", "private": False}], {"link": f'<{url}>; rel="next"'})

        with self.assertRaises(GitHubFetchError):
            fetch_all_public_repos("Div-1414", http_get_json_fn=looping_get)

        def infinite_get(url: str, headers: dict):
            page = int(url.split("page=")[-1]) if "page=" in url else 1
            return (
                [{"id": page, "name": f"R{page}", "private": False}],
                {"link": f'<https://api.github.com/users/Div-1414/repos?page={page + 1}>; rel="next"'},
            )

        with self.assertRaises(GitHubFetchError):
            fetch_all_public_repos("Div-1414", max_pages=3, http_get_json_fn=infinite_get)

    def test_partial_language_failure_aborts(self) -> None:
        repos = [_repo("Repo-A", repo_id=1), _repo("Repo-B", repo_id=2)]

        def flaky_lang(url: str, headers: dict, timeout: int = 15):
            if "Repo-B" in url:
                raise GitHubFetchError("HTTP 502")
            return {"Python": 1234}, {}

        with self.assertRaises(GitHubFetchError):
            fetch_language_totals(repos, "Div-1414", http_get_json_fn=flaky_lang)

    def test_failed_validation_and_failed_cache_save_rollback_byte_for_byte(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            snap_file = out_dir / "snap.json"
            repos = [
                _repo("Meridian-Retail-Analytics", repo_id=1, topics=["data-analytics", "featured"], stars=1),
                _repo("InsightFlow", repo_id=2, topics=["web-app"], stars=1),
            ]
            snap = _sample_snapshot(repos, followers=2)
            snap_file.write_text(json.dumps(snap), encoding="utf-8")

            generate_profile(REPO_ROOT, output_dir=out_dir, snapshot_path=snap_file)
            cache_path = out_dir / ".cache" / "github_data.json"
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            good_cache = b'{"sentinel":"keep-me"}'
            cache_path.write_bytes(good_cache)

            before_files = {
                p.relative_to(out_dir).as_posix(): p.read_bytes()
                for p in out_dir.rglob("*")
                if p.is_file() and p != snap_file
            }

            mod = json.loads(json.dumps(snap))
            mod["user"]["followers"] = 999

            # Case A: validation failure
            with mock.patch("scripts.generate_readme.fetch_all_data", return_value=mod), \
                 mock.patch("scripts.generate_readme.validate_readme_output", return_value=["forced failure"]):
                with self.assertRaises(ValidationError):
                    generate_profile(REPO_ROOT, output_dir=out_dir)

            after_val = {
                p.relative_to(out_dir).as_posix(): p.read_bytes()
                for p in out_dir.rglob("*")
                if p.is_file() and p != snap_file
            }
            self.assertEqual(before_files, after_val)

            # Case B: save_snapshot failure rolls back README, manifest, SVGs AND cache byte-for-byte
            with mock.patch("scripts.generate_readme.fetch_all_data", return_value=mod), \
                 mock.patch("scripts.generate_readme.save_snapshot", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    generate_profile(REPO_ROOT, output_dir=out_dir)

            after_cache_fail = {
                p.relative_to(out_dir).as_posix(): p.read_bytes()
                for p in out_dir.rglob("*")
                if p.is_file() and p != snap_file
            }
            self.assertEqual(before_files, after_cache_fail)
            self.assertEqual(cache_path.read_bytes(), good_cache)

    def test_fresh_runner_without_cache_fails_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            with mock.patch("scripts.generate_readme.fetch_all_data", side_effect=GitHubFetchError("API down")):
                with self.assertRaises(GitHubFetchError):
                    generate_profile(REPO_ROOT, output_dir=out_dir)
            self.assertFalse((out_dir / "README.md").exists())

    def test_obsolete_icon_cleanup_preserves_unrelated_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            snap_file = out_dir / "snap.json"
            snap_file.write_text(json.dumps(_sample_snapshot([_repo("A", repo_id=1, topics=["data-analytics"])])), encoding="utf-8")

            generate_profile(REPO_ROOT, output_dir=out_dir, snapshot_path=snap_file)
            icons_dir = out_dir / "assets" / "icons"
            obsolete = icons_dir / "skill-obsolete-tool-light.svg"
            obsolete.write_text("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 10 10'/>", encoding="utf-8")
            user_file = icons_dir / "custom-note.txt"
            user_file.write_text("keep me", encoding="utf-8")

            manifest_path = out_dir / "assets" / "manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["managed_files"].append("assets/icons/skill-obsolete-tool-light.svg")
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

            res = generate_profile(REPO_ROOT, output_dir=out_dir, snapshot_path=snap_file)
            self.assertIn("assets/icons/skill-obsolete-tool-light.svg", res["obsolete_removed"])
            self.assertFalse(obsolete.exists())
            self.assertTrue(user_file.exists())


class TestSkillsAssetsWorkflowsAndConfig(unittest.TestCase):
    def test_c_cpp_csharp_unique_stable_slugs_all_orders(self) -> None:
        self.assertEqual(slugify_skill("C"), "c")
        self.assertEqual(slugify_skill("C++"), "cpp")
        self.assertEqual(slugify_skill("C#"), "csharp")
        self.assertEqual(len({slugify_skill("C"), slugify_skill("C++"), slugify_skill("C#")}), 3)

        base_stats = {
            "public_repos": 0, "selected_portfolio_projects": 0, "data_analytics_projects": 0,
            "web_applications": 0, "total_stars": 0, "followers": 0,
            "total_contributions": 0, "active_days": 0, "current_streak": 0,
            "longest_streak": 0, "monthly_activity": [], "languages": [],
        }
        expected_refs = {
            "C": {"light": "assets/icons/skill-c-light.svg", "dark": "assets/icons/skill-c-dark.svg"},
            "C++": {"light": "assets/icons/skill-cpp-light.svg", "dark": "assets/icons/skill-cpp-dark.svg"},
            "C#": {"light": "assets/icons/skill-csharp-light.svg", "dark": "assets/icons/skill-csharp-dark.svg"},
        }
        for order in itertools.permutations(["C", "C++", "C#"]):
            with tempfile.TemporaryDirectory() as tmp:
                prof = json.loads((REPO_ROOT / "profile.json").read_text(encoding="utf-8"))
                prof["skills"]["categories"] = [{
                    "id": "langs", "name": "Languages", "visible": True,
                    "items": [{"name": n, "icon": slugify_skill(n)} for n in order],
                }]
                res = generate_all_assets(prof, base_stats, {"days": []}, Path(tmp))
                self.assertEqual(res["skill_refs"], expected_refs)
                for n, pair in expected_refs.items():
                    self.assertIn(f">{n}<", (Path(tmp) / pair["light"]).read_text(encoding="utf-8"))

    def test_invalid_config_and_unsafe_urls_rejected(self) -> None:
        bad_profile = {
            "github": {"username": "bad user!", "profile_repo": "", "profile_url": "javascript:alert(1)"},
            "identity": {"full_name": "", "headline": ""},
            "social_links": {"linkedin": "javascript:void(0)", "email": "not-an-email"},
            "theme": {"accent_primary_light": "not-hex", "snake_source": "evil"},
        }
        self.assertGreaterEqual(len(validate_profile_config(bad_profile)), 7)
        self.assertFalse(is_safe_url("javascript:alert(1)"))
        self.assertFalse(is_safe_url("data:text/html,<script>"))
        self.assertTrue(is_safe_url("https://github.com/Div-1414"))
        self.assertTrue(is_safe_url("divy@example.com", allow_mailto=True))
        self.assertTrue(validate_projects_config({"overrides": {"MyRepo": {"category": "invalid-cat"}}}))

    def test_all_generated_svgs_mobile_and_config_valid(self) -> None:
        # Config-agnostic: validates current configs & assets without assuming specific user skills/fields
        profile = json.loads((REPO_ROOT / "profile.json").read_text(encoding="utf-8"))
        projects = json.loads((REPO_ROOT / "projects.json").read_text(encoding="utf-8"))
        self.assertEqual(validate_profile_config(profile), [])
        self.assertEqual(validate_projects_config(projects), [])

        svgs = sorted((REPO_ROOT / "assets").rglob("*.svg"))
        self.assertGreaterEqual(len(svgs), 16)
        for svg in svgs:
            self.assertEqual(validate_svg_file(svg), [], f"SVG error in {svg}")

        for mode in ("light", "dark"):
            banner = (REPO_ROOT / "assets" / f"banner-{mode}.svg").read_text(encoding="utf-8")
            self.assertNotIn("ANALYTICS · LIVE", banner)
            self.assertIn("prefers-reduced-motion", banner)
            self.assertIn('viewBox="0 0 760 220"', banner)
            self.assertIn('viewBox="0 0 720 264"', (REPO_ROOT / "assets" / "statistics" / f"stats-{mode}.svg").read_text(encoding="utf-8"))
            self.assertIn('viewBox="0 0 760 404"', (REPO_ROOT / "assets" / "statistics" / f"activity-{mode}.svg").read_text(encoding="utf-8"))
            self.assertIn("prefers-reduced-motion", (REPO_ROOT / "assets" / "animations" / f"snake-{mode}.svg").read_text(encoding="utf-8"))

        # Verify generating from current profile.json with synthetic data always produces valid README
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            snap_file = out / "snap.json"
            snap_file.write_text(
                json.dumps(_sample_snapshot([_repo("Sample-Analytics", repo_id=1, topics=["data-analytics"])])),
                encoding="utf-8",
            )
            res = generate_profile(REPO_ROOT, output_dir=out, snapshot_path=snap_file)
            self.assertEqual(
                validate_readme_output(
                    (out / "README.md").read_text(encoding="utf-8"),
                    out,
                    classified=res["classified"],
                    profile=profile,
                ),
                [],
            )

    def test_github_actions_least_privilege_and_opt_in_snake(self) -> None:
        wf_dir = REPO_ROOT / ".github" / "workflows"
        update_text = (wf_dir / "update-profile.yml").read_text(encoding="utf-8")
        update_yml = yaml.safe_load(update_text)
        self.assertEqual(update_yml["permissions"], {"contents": "read"})
        self.assertEqual(update_yml["jobs"]["test"]["permissions"], {"contents": "read"})
        self.assertEqual(update_yml["jobs"]["update-readme"]["permissions"], {"contents": "write"})
        self.assertEqual(update_yml["jobs"]["update-readme"]["needs"], "test")
        self.assertIn("actions/checkout@v6", update_text)
        self.assertIn("actions/setup-python@v6", update_text)
        self.assertNotIn("actions/checkout@v4", update_text)
        self.assertNotIn("actions/setup-python@v5", update_text)
        self.assertIn("0 */6 * * *", update_text)
        self.assertIn("workflow_dispatch", update_text)
        self.assertIn("[skip ci]", update_text)
        self.assertIn("requirements.txt", update_text)

        anim_text = (wf_dir / "update-animations.yml").read_text(encoding="utf-8")
        anim_yml = yaml.safe_load(anim_text)
        self.assertEqual(anim_yml["permissions"], {"contents": "read"})
        self.assertIn("actions/checkout@v6", anim_text)
        self.assertNotIn("actions/checkout@v4", anim_text)
        self.assertNotIn("schedule", anim_text)
        self.assertIn("workflow_dispatch", anim_text)
        self.assertIn("platane_snk", anim_text)
        self.assertEqual(anim_yml["jobs"]["generate-snake"]["permissions"], {"contents": "write"})

    def test_gitignore_excludes_local_editor_local_test_cache_and_screenshots(self) -> None:
        gi = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
        for entry in ("editor/", "/tests/test_editor_local.py", ".cache/", "screenshots/", "drafts/", ".env"):
            self.assertIn(entry, gi)

    def test_accurate_counts_and_streaks(self) -> None:
        repos = [
            _repo("Div-1414", repo_id=1, stars=2),
            _repo("DA-One", repo_id=2, topics=["data-analytics"], stars=5),
            _repo("Web-One", repo_id=3, topics=["web-app"], stars=3),
            _repo("Uncat-One", repo_id=4, stars=1),
        ]
        classified = classify_repositories(repos, _base_projects_cfg(), "Div-1414", "Div-1414")
        snap = _sample_snapshot(repos, followers=7)
        stats = compute_statistics(
            user=snap["user"],
            repositories=repos,
            classified=classified,
            languages=snap["languages"],
            contributions=snap["contributions"],
            profile_repo="Div-1414",
        )
        self.assertEqual(stats["public_repos"], 4)
        self.assertEqual(stats["eligible_non_profile_repos"], 3)
        self.assertEqual(stats["selected_portfolio_projects"], 2)
        self.assertEqual(stats["total_stars"], 11)
        self.assertEqual(stats["non_profile_stars"], 9)
        self.assertEqual(stats["active_days"], 3)
        self.assertEqual(stats["longest_streak"], 2)
        self.assertEqual(stats["current_streak"], 1)

    def test_api_pagination_follows_next_link(self) -> None:
        calls = []

        def fake_get_json(url: str, headers: dict):
            calls.append(url)
            if "page=1" in url:
                return (
                    [{"id": 10, "name": "Repo-1", "private": False, "topics": ["data-analytics"]}],
                    {"link": '<https://api.github.com/users/Div-1414/repos?page=2>; rel="next"'},
                )
            return ([{"id": 11, "name": "Repo-2", "private": False, "topics": ["web-app"]}], {})

        repos = fetch_all_public_repos("Div-1414", http_get_json_fn=fake_get_json)
        self.assertEqual(len(calls), 2)
        self.assertEqual([r["name"] for r in repos], ["Repo-1", "Repo-2"])


if __name__ == "__main__":
    unittest.main()
