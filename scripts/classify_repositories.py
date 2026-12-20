"""Repository discovery and topic-based classification engine.

Classification priority rules:
1. Always exclude private repos, forks, archived repos, disabled repos, and the profile repo.
2. Deduplicate repositories by lowercase repository name.
3. GitHub topic `portfolio-hide` has the HIGHEST priority (always excludes).
4. GitHub topic `data-analytics` takes priority over `web-app` / `web-development`.
5. GitHub topics `web-app` or `web-development` classify into Web Applications.
6. Manual overrides in `projects.json` apply only when no category/hide GitHub topic is set.
7. Uncategorized repositories are excluded from both portfolio lists.
8. Featured repositories (`featured` topic or override) sort first; remaining sort by
   latest `pushed_at` timestamp descending, then repository name ascending.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote


def _normalize_topic_set(topics_cfg: dict[str, Any], key: str, defaults: list[str]) -> set[str]:
    raw = topics_cfg.get(key, defaults)
    if not isinstance(raw, list):
        raw = defaults
    return {str(t).strip().lower() for t in raw if str(t).strip()}


def _build_safe_repo_url(repo: dict[str, Any], fallback_owner: str) -> str:
    url = str(repo.get("html_url") or "").strip()
    if url.startswith("https://github.com/"):
        return url
    name = str(repo.get("name") or "").strip()
    return f"https://github.com/{quote(fallback_owner, safe='')}/{quote(name, safe='')}"


def classify_repositories(
    repositories: list[dict[str, Any]],
    projects_config: dict[str, Any],
    profile_repo: str,
    owner: str,
) -> dict[str, Any]:
    topics_cfg = projects_config.get("topics", {}) if isinstance(projects_config, dict) else {}
    da_topics = _normalize_topic_set(topics_cfg, "data_analytics", ["data-analytics"])
    web_topics = _normalize_topic_set(topics_cfg, "web_applications", ["web-app", "web-development"])
    featured_topics = _normalize_topic_set(topics_cfg, "featured", ["featured"])
    hide_topics = _normalize_topic_set(topics_cfg, "hide", ["portfolio-hide"])

    raw_overrides = projects_config.get("overrides", {}) if isinstance(projects_config, dict) else {}
    overrides: dict[str, dict[str, Any]] = {}
    if isinstance(raw_overrides, dict):
        for name, cfg in raw_overrides.items():
            if isinstance(cfg, dict):
                overrides[str(name).strip().lower()] = cfg

    seen_names: set[str] = set()
    data_analytics: list[dict[str, Any]] = []
    web_applications: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    eligible_non_profile_repos: list[dict[str, Any]] = []

    profile_lower = profile_repo.strip().lower()

    for repo in repositories:
        if not isinstance(repo, dict):
            continue
        name = str(repo.get("name") or "").strip()
        if not name:
            continue
        key = name.lower()

        # Prevent duplicate entries
        if key in seen_names:
            continue
        seen_names.add(key)

        # Hard exclusions
        if repo.get("private") is True:
            excluded.append({"name": name, "reason": "private"})
            continue
        if repo.get("fork") is True:
            excluded.append({"name": name, "reason": "fork"})
            continue
        if repo.get("archived") is True:
            excluded.append({"name": name, "reason": "archived"})
            continue
        if repo.get("disabled") is True:
            excluded.append({"name": name, "reason": "disabled"})
            continue
        if key == profile_lower:
            excluded.append({"name": name, "reason": "profile_repo"})
            continue

        eligible_non_profile_repos.append(repo)

        topics = {str(t).strip().lower() for t in (repo.get("topics") or []) if str(t).strip()}
        override = overrides.get(key)

        # 1. Highest priority: portfolio-hide topic
        if topics & hide_topics:
            excluded.append({"name": name, "reason": "topic:portfolio-hide"})
            continue

        # 2. Category topics (data-analytics takes priority over web-app/web-development)
        category: str | None = None
        source = "topic"
        if topics & da_topics:
            category = "data-analytics"
        elif topics & web_topics:
            category = "web-app"
        elif override:
            # 3. Fallback to manual override when no category topic is present
            ov_cat = str(override.get("category") or "").strip().lower()
            source = "override"
            if ov_cat in ("hide", "hidden", "exclude", "excluded"):
                excluded.append({"name": name, "reason": "override:hide"})
                continue
            if ov_cat in ("data-analytics", "data_analytics", "analytics"):
                category = "data-analytics"
            elif ov_cat in ("web-app", "web_app", "web-development", "web_applications"):
                category = "web-app"

        if category is None:
            excluded.append({"name": name, "reason": "uncategorized"})
            continue

        is_featured = bool(topics & featured_topics) or (
            source == "override" and bool(override and override.get("featured"))
        )

        # Strictly minimal portfolio record — NO descriptions, KPIs, or stats leaked to README
        entry = {
            "name": name,
            "url": _build_safe_repo_url(repo, owner),
            "category": category,
            "featured": is_featured,
            "pushed_at": str(repo.get("pushed_at") or ""),
            "classification_source": source,
        }

        if category == "data-analytics":
            data_analytics.append(entry)
        else:
            web_applications.append(entry)

    def sort_key(item: dict[str, Any]) -> tuple[int, str, str]:
        # Featured first, then latest pushed_at descending (invert string via helper)
        return (0 if item["featured"] else 1, "", item["name"].lower())

    def sort_entries(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        # Two-pass stable sort: name asc -> pushed_at desc -> featured desc
        res = sorted(items, key=lambda x: x["name"].lower())
        res = sorted(res, key=lambda x: x["pushed_at"], reverse=True)
        res = sorted(res, key=lambda x: (0 if x["featured"] else 1))
        return res

    data_analytics = sort_entries(data_analytics)
    web_applications = sort_entries(web_applications)

    return {
        "data_analytics": data_analytics,
        "web_applications": web_applications,
        "excluded": excluded,
        "eligible_non_profile_count": len(eligible_non_profile_repos),
    }
