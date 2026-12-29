"""Compute authentic, non-double-counted portfolio & GitHub activity statistics."""

from __future__ import annotations

from collections import OrderedDict
from datetime import date, datetime
from typing import Any


def _compute_streaks(days: list[dict[str, Any]]) -> tuple[int, int, int]:
    """Return (active_days, current_streak, longest_streak) from sorted daily records."""
    if not days:
        return 0, 0, 0

    ordered = sorted(days, key=lambda d: d["date"])
    active_days = sum(1 for d in ordered if int(d.get("count", 0)) > 0 or int(d.get("level", 0)) > 0)

    longest = 0
    running = 0
    prev_date: date | None = None
    for d in ordered:
        try:
            cur_date = datetime.strptime(d["date"], "%Y-%m-%d").date()
        except ValueError:
            continue
        is_active = int(d.get("count", 0)) > 0 or int(d.get("level", 0)) > 0
        if is_active:
            if prev_date is not None and (cur_date - prev_date).days == 1:
                running += 1
            else:
                running = 1
            if running > longest:
                longest = running
        else:
            running = 0
        prev_date = cur_date

    # Current streak: walk backwards from most recent day (allow today to be 0 if yesterday active)
    current = 0
    idx = len(ordered) - 1
    if idx >= 0 and int(ordered[idx].get("count", 0)) == 0 and int(ordered[idx].get("level", 0)) == 0:
        idx -= 1
    prev_back: date | None = None
    while idx >= 0:
        d = ordered[idx]
        try:
            cur_date = datetime.strptime(d["date"], "%Y-%m-%d").date()
        except ValueError:
            break
        if prev_back is not None and (prev_back - cur_date).days != 1:
            break
        is_active = int(d.get("count", 0)) > 0 or int(d.get("level", 0)) > 0
        if is_active:
            current += 1
            prev_back = cur_date
            idx -= 1
        else:
            break

    return active_days, current, longest


def _compute_monthly_buckets(days: list[dict[str, Any]], max_months: int = 12) -> list[dict[str, Any]]:
    buckets: OrderedDict[str, int] = OrderedDict()
    for d in sorted(days, key=lambda x: x["date"]):
        ym = str(d.get("date", ""))[:7]
        if len(ym) != 7:
            continue
        buckets[ym] = buckets.get(ym, 0) + int(d.get("count", 0))
    items = list(buckets.items())[-max_months:]
    out = []
    for ym, total in items:
        try:
            label = datetime.strptime(ym + "-01", "%Y-%m-%d").strftime("%b")
        except ValueError:
            label = ym
        out.append({"month": ym, "label": label, "count": total})
    return out


def compute_language_breakdown(languages: dict[str, int], top_n: int = 6) -> list[dict[str, Any]]:
    cleaned = [(k, int(v)) for k, v in languages.items() if isinstance(v, (int, float)) and v > 0]
    cleaned.sort(key=lambda kv: (-kv[1], kv[0].lower()))
    total_bytes = sum(v for _, v in cleaned)
    if total_bytes <= 0:
        return []
    top = cleaned[:top_n]
    remainder = sum(v for _, v in cleaned[top_n:])
    if remainder > 0:
        top.append(("Other", remainder))
    out = []
    for lang, size in top:
        pct = (size / total_bytes) * 100.0
        out.append({"name": lang, "bytes": size, "percent": round(pct, 1)})
    return out


def compute_statistics(
    user: dict[str, Any],
    repositories: list[dict[str, Any]],
    classified: dict[str, Any],
    languages: dict[str, int],
    contributions: dict[str, Any],
    profile_repo: str,
) -> dict[str, Any]:
    """Compute strictly authentic portfolio statistics without double counting."""
    # Deduplicate public repos safely for star/count computation
    seen: set[str] = set()
    public_owner_repos: list[dict[str, Any]] = []
    for repo in repositories:
        if not isinstance(repo, dict) or repo.get("private") is True:
            continue
        name = str(repo.get("name") or "").strip().lower()
        if not name or name in seen:
            continue
        seen.add(name)
        public_owner_repos.append(repo)

    public_repo_count = len(public_owner_repos)
    total_stars = sum(int(r.get("stargazers_count", 0)) for r in public_owner_repos)
    non_profile_stars = sum(
        int(r.get("stargazers_count", 0))
        for r in public_owner_repos
        if str(r.get("name", "")).strip().lower() != profile_repo.strip().lower()
    )

    da_count = len(classified.get("data_analytics", []))
    web_count = len(classified.get("web_applications", []))
    selected_portfolio_count = da_count + web_count

    days = contributions.get("days", []) if isinstance(contributions, dict) else []
    active_days, current_streak, longest_streak = _compute_streaks(days)
    total_contributions = int(contributions.get("total_contributions", 0)) if isinstance(contributions, dict) else 0
    monthly = _compute_monthly_buckets(days, max_months=12)

    return {
        "public_repos": public_repo_count,
        "eligible_non_profile_repos": int(classified.get("eligible_non_profile_count", 0)),
        "selected_portfolio_projects": selected_portfolio_count,
        "data_analytics_projects": da_count,
        "web_applications": web_count,
        "total_stars": total_stars,
        "non_profile_stars": non_profile_stars,
        "followers": int(user.get("followers", 0)),
        "following": int(user.get("following", 0)),
        "total_contributions": total_contributions,
        "active_days": active_days,
        "current_streak": current_streak,
        "longest_streak": longest_streak,
        "contribution_source": str(contributions.get("source", "unavailable")) if isinstance(contributions, dict) else "unavailable",
        "monthly_activity": monthly,
        "languages": compute_language_breakdown(languages),
    }
