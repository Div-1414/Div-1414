"""Fetch authentic public GitHub account, repository, language, and contribution data.

Uses Python standard library only (zero external runtime dependencies).
Strict integrity guarantees:
- Bounded retries with backoff on transient network/5xx/rate-limit errors.
- Requires exact repository-count agreement between user endpoint and repo listing
  (retries both endpoints within a bounded budget on transient disagreement).
- Detects pagination loops and max_pages truncation.
- Never silently swallows language failures or GraphQL errors (logs sanitized reasons).
- Uses explicit UTC annual ISO date ranges for GraphQL contributionsCollection.
- Reconciles public HTML headers against exact trailing 365/366-day windows when
  leading partial boundary weeks are present — zero arbitrary tolerance.
- Never fabricates or guesses contribution counts from heatmap intensity (0..4).
"""

from __future__ import annotations

import html as html_lib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

GITHUB_API_BASE = "https://api.github.com"
GITHUB_GRAPHQL_URL = "https://api.github.com/graphql"
USER_AGENT = "Div-1414-Profile-README-Automation/1.3"
DEFAULT_TIMEOUT = 20
MAX_RETRIES = 3
MAX_RETRY_BUDGET_SECONDS = 30.0
MIN_CALENDAR_DAYS = 365
MAX_CALENDAR_DAYS = 373


class GitHubFetchError(RuntimeError):
    """Raised when complete, verified GitHub data cannot be retrieved safely."""


def _sanitize_error_message(message: str) -> str:
    """Redact potential token or Authorization fragments before logging."""
    cleaned = str(message or "")
    cleaned = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._\-]+", r"\1[REDACTED]", cleaned)
    cleaned = re.sub(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]+\b", "[REDACTED_TOKEN]", cleaned)
    cleaned = re.sub(r"\bgithub_pat_[A-Za-z0-9_]+\b", "[REDACTED_TOKEN]", cleaned)
    env_tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    if len(env_tok) >= 8 and env_tok in cleaned:
        cleaned = cleaned.replace(env_tok, "[REDACTED_TOKEN]")
    return cleaned


def _build_headers(token: str | None = None, accept: str = "application/vnd.github+json") -> dict[str, str]:
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": accept,
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _http_get_text(
    url: str,
    headers: dict[str, str],
    timeout: int = DEFAULT_TIMEOUT,
    retries: int = MAX_RETRIES,
    max_retry_budget: float = MAX_RETRY_BUDGET_SECONDS,
) -> tuple[str, dict[str, str]]:
    last_err: Exception | None = None
    deadline = time.monotonic() + max_retry_budget

    for attempt in range(retries):
        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read().decode("utf-8", errors="replace")
                resp_headers = {k.lower(): v for k, v in resp.headers.items()}
                return body, resp_headers
        except urllib.error.HTTPError as err:
            last_err = err
            remaining_budget = deadline - time.monotonic()
            rl_remaining = err.headers.get("X-RateLimit-Remaining")
            if err.code in (403, 429) and (rl_remaining == "0" or err.code == 429):
                retry_after = err.headers.get("Retry-After")
                reset_raw = err.headers.get("X-RateLimit-Reset")
                wait = float(2 ** attempt)
                if retry_after and retry_after.isdigit():
                    wait = float(retry_after)
                elif reset_raw and reset_raw.isdigit():
                    delta = int(reset_raw) - int(time.time())
                    if delta > 0:
                        wait = float(delta + 1)
                if attempt < retries - 1 and wait <= min(15.0, remaining_budget):
                    time.sleep(wait)
                    continue
                raise GitHubFetchError(
                    f"GitHub API rate limit exhausted (HTTP {err.code}) for {url}."
                ) from err
            if err.code >= 500 and attempt < retries - 1 and remaining_budget > 1.0:
                time.sleep(min(float(2 ** attempt), remaining_budget))
                continue
            raise GitHubFetchError(f"HTTP {err.code} fetching {url}: {err.reason}") from err
        except (urllib.error.URLError, TimeoutError, OSError) as err:
            last_err = err
            remaining_budget = deadline - time.monotonic()
            if attempt < retries - 1 and remaining_budget > 1.0:
                time.sleep(min(float(2 ** attempt), remaining_budget))
                continue
            raise GitHubFetchError(f"Network error fetching {url}: {err}") from err
    raise GitHubFetchError(f"Failed fetching {url}: {last_err}")


def _http_get_json(url: str, headers: dict[str, str], timeout: int = DEFAULT_TIMEOUT) -> tuple[Any, dict[str, str]]:
    text, resp_headers = _http_get_text(url, headers, timeout=timeout)
    try:
        return json.loads(text), resp_headers
    except json.JSONDecodeError as err:
        raise GitHubFetchError(f"Invalid JSON from {url}: {err}") from err


def _parse_next_link(link_header: str | None) -> str | None:
    if not link_header:
        return None
    for part in link_header.split(","):
        section = part.strip().split(";")
        if len(section) < 2:
            continue
        url_part = section[0].strip()
        rel_part = ";".join(section[1:])
        if 'rel="next"' in rel_part and url_part.startswith("<") and url_part.endswith(">"):
            return url_part[1:-1]
    return None


def fetch_user(username: str, token: str | None = None) -> dict[str, Any]:
    safe_user = urllib.parse.quote(username, safe="")
    url = f"{GITHUB_API_BASE}/users/{safe_user}"
    data, _ = _http_get_json(url, _build_headers(token))
    if not isinstance(data, dict) or not data.get("login"):
        raise GitHubFetchError(f"Unexpected user payload for {username}")
    return {
        "login": data.get("login"),
        "name": data.get("name"),
        "avatar_url": data.get("avatar_url"),
        "html_url": data.get("html_url"),
        "location": data.get("location"),
        "public_repos": int(data.get("public_repos", 0)),
        "followers": int(data.get("followers", 0)),
        "following": int(data.get("following", 0)),
        "created_at": data.get("created_at"),
    }


def fetch_all_public_repos(
    username: str,
    token: str | None = None,
    per_page: int = 100,
    max_pages: int = 20,
    http_get_json_fn: Any = None,
) -> list[dict[str, Any]]:
    """Fetch all public owner repositories with pagination loop & truncation checks."""
    getter = http_get_json_fn or _http_get_json
    headers = _build_headers(token)
    safe_user = urllib.parse.quote(username, safe="")
    next_url: str | None = (
        f"{GITHUB_API_BASE}/users/{safe_user}/repos"
        f"?type=owner&sort=pushed&direction=desc&per_page={per_page}&page=1"
    )
    repos: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    seen_ids: set[int] = set()
    seen_names: set[str] = set()
    page_count = 0

    while next_url:
        if next_url in seen_urls:
            raise GitHubFetchError(f"Pagination loop detected fetching repositories: {next_url}")
        if page_count >= max_pages:
            raise GitHubFetchError(
                f"Repository pagination exceeded max_pages={max_pages}; result would be truncated."
            )
        seen_urls.add(next_url)
        page_count += 1
        data, resp_headers = getter(next_url, headers)
        if not isinstance(data, list):
            raise GitHubFetchError(f"Expected list of repos from {next_url}")

        for raw in data:
            if not isinstance(raw, dict):
                continue
            if raw.get("private") is True:
                continue
            repo_id = raw.get("id")
            name = str(raw.get("name") or "").strip()
            if not name:
                continue
            if isinstance(repo_id, int):
                if repo_id in seen_ids:
                    continue
                seen_ids.add(repo_id)
            else:
                lname = name.lower()
                if lname in seen_names:
                    continue
                seen_names.add(lname)
            seen_names.add(name.lower())

            repos.append(
                {
                    "id": repo_id,
                    "name": name,
                    "full_name": raw.get("full_name", ""),
                    "html_url": raw.get("html_url", ""),
                    "private": bool(raw.get("private", False)),
                    "fork": bool(raw.get("fork", False)),
                    "archived": bool(raw.get("archived", False)),
                    "disabled": bool(raw.get("disabled", False)),
                    "language": raw.get("language"),
                    "languages_url": raw.get("languages_url"),
                    "stargazers_count": int(raw.get("stargazers_count", 0)),
                    "forks_count": int(raw.get("forks_count", 0)),
                    "topics": [str(t).strip().lower() for t in (raw.get("topics") or []) if str(t).strip()],
                    "pushed_at": raw.get("pushed_at") or "",
                    "created_at": raw.get("created_at") or "",
                    "updated_at": raw.get("updated_at") or "",
                    "default_branch": raw.get("default_branch") or "main",
                }
            )

        explicit_next = _parse_next_link(resp_headers.get("link"))
        if explicit_next:
            next_url = explicit_next
        elif len(data) == per_page:
            parsed = urllib.parse.urlparse(f"{GITHUB_API_BASE}/users/{safe_user}/repos")
            query = f"type=owner&sort=pushed&direction=desc&per_page={per_page}&page={page_count + 1}"
            next_url = urllib.parse.urlunparse(parsed._replace(query=query))
        else:
            next_url = None

    return repos


def verify_repo_count_consistency(user: dict[str, Any], repos: list[dict[str, Any]]) -> None:
    """Require EXACT agreement between user.public_repos and fetched repository list."""
    reported = int(user.get("public_repos", 0))
    fetched = len(repos)
    if reported < 0:
        raise GitHubFetchError(f"Invalid negative public_repos count: {reported}")
    if reported != fetched:
        raise GitHubFetchError(
            f"Repository count mismatch: user endpoint reports {reported} public repositories, "
            f"but repository listing returned {fetched}."
        )


def fetch_language_totals(
    repos: list[dict[str, Any]],
    profile_repo: str,
    token: str | None = None,
    http_get_json_fn: Any = None,
) -> dict[str, int]:
    """Aggregate exact language bytes across ALL eligible public non-fork repos."""
    getter = http_get_json_fn or _http_get_json
    headers = _build_headers(token)
    totals: dict[str, int] = {}
    failed_repos: list[str] = []

    for repo in repos:
        if repo.get("private") or repo.get("fork") or repo.get("archived") or repo.get("disabled"):
            continue
        if str(repo.get("name", "")).lower() == profile_repo.lower():
            continue
        url = repo.get("languages_url")
        if not url or not str(url).startswith("https://api.github.com/"):
            failed_repos.append(f"{repo.get('name', '?')} (missing languages_url)")
            continue
        try:
            lang_map, _ = getter(str(url), headers, timeout=15)
        except GitHubFetchError as exc:
            failed_repos.append(f"{repo.get('name', '?')} ({exc})")
            continue
        if not isinstance(lang_map, dict):
            failed_repos.append(f"{repo.get('name', '?')} (invalid payload)")
            continue
        for lang, size in lang_map.items():
            if isinstance(size, (int, float)) and size > 0:
                totals[str(lang)] = totals.get(str(lang), 0) + int(size)

    if failed_repos:
        raise GitHubFetchError(
            "Incomplete language data — failed fetching languages for: " + ", ".join(failed_repos)
        )
    return dict(sorted(totals.items(), key=lambda kv: (-kv[1], kv[0].lower())))


def _expected_annual_range(reference_date: date | None = None) -> tuple[date, date]:
    end = reference_date or datetime.now(timezone.utc).date()
    start = end - timedelta(days=364)
    return start, end


def validate_contributions_calendar(
    contributions: dict[str, Any],
    *,
    require_full_year: bool = True,
    expected_from: date | None = None,
    expected_to: date | None = None,
) -> None:
    """Strictly validate contribution calendar dates, uniqueness, contiguity, and totals.

    Reconciliation rules (zero arbitrary tolerance):
    - GraphQL: sum of exact daily counts MUST equal totalContributions exactly.
      If explicit expected_from/expected_to are provided, calendar bounds must match.
    - public_html:
      * If len(days) <= 366: sum of daily counts MUST equal header total exactly.
      * If len(days) > 366 (leading Sunday-aligned partial boundary week, 367..373 days):
        header total MUST equal the exact sum of either the trailing 365-day window
        OR the trailing 366-day (leap-year) window. Otherwise reject as mismatched.
    """
    if not isinstance(contributions, dict):
        raise GitHubFetchError("Contributions payload must be an object.")
    if contributions.get("errors"):
        raise GitHubFetchError(
            f"Contributions response contains errors: {_sanitize_error_message(str(contributions['errors']))}"
        )

    source = str(contributions.get("source") or "").strip().lower()
    if source not in ("graphql", "public_html"):
        raise GitHubFetchError(
            f"Contributions data is not verified (source={source!r}); refusing to overwrite profile."
        )
    if contributions.get("exact") is False:
        raise GitHubFetchError("Contributions data is marked inexact.")

    total = contributions.get("total_contributions")
    if not isinstance(total, int) or isinstance(total, bool) or total < 0:
        raise GitHubFetchError(f"Invalid total_contributions value: {total!r}")

    raw_days = contributions.get("days")
    if not isinstance(raw_days, list) or not raw_days:
        raise GitHubFetchError("Contributions calendar has no daily entries.")

    ordered_pairs: list[tuple[date, int]] = []
    seen_dates: set[str] = set()

    for entry in raw_days:
        if not isinstance(entry, dict):
            raise GitHubFetchError("Contributions day entry must be an object.")
        ds = str(entry.get("date") or "")
        try:
            dt = datetime.strptime(ds, "%Y-%m-%d").date()
        except ValueError as exc:
            raise GitHubFetchError(f"Invalid contribution date: {ds!r}") from exc
        if ds in seen_dates:
            raise GitHubFetchError(f"Duplicate contribution date detected: {ds}")
        seen_dates.add(ds)

        cnt = entry.get("count")
        lvl = entry.get("level")
        if not isinstance(cnt, int) or isinstance(cnt, bool) or cnt < 0:
            raise GitHubFetchError(f"Invalid contribution count for {ds}: {cnt!r}")
        if not isinstance(lvl, int) or isinstance(lvl, bool) or lvl < 0 or lvl > 4:
            raise GitHubFetchError(f"Invalid contribution level for {ds}: {lvl!r}")
        if cnt == 0 and lvl > 0:
            raise GitHubFetchError(f"Inconsistent zero count with positive level on {ds}.")
        if cnt > 0 and lvl == 0:
            raise GitHubFetchError(f"Inconsistent positive count with level 0 on {ds}.")

        ordered_pairs.append((dt, cnt))

    ordered_pairs.sort(key=lambda pair: pair[0])
    parsed_dates = [pair[0] for pair in ordered_pairs]
    ordered_counts = [pair[1] for pair in ordered_pairs]
    sum_counts = sum(ordered_counts)

    for i in range(1, len(parsed_dates)):
        if (parsed_dates[i] - parsed_dates[i - 1]).days != 1:
            raise GitHubFetchError(
                f"Contribution calendar has a date gap between {parsed_dates[i - 1]} and {parsed_dates[i]}."
            )

    if require_full_year:
        if not (MIN_CALENDAR_DAYS <= len(parsed_dates) <= MAX_CALENDAR_DAYS):
            raise GitHubFetchError(
                f"Contributions calendar coverage invalid: got {len(parsed_dates)} day(s), "
                f"expected {MIN_CALENDAR_DAYS}..{MAX_CALENDAR_DAYS} days (including partial boundary weeks)."
            )

    if expected_from is not None and parsed_dates[0] > expected_from:
        raise GitHubFetchError(
            f"Contributions calendar starts late ({parsed_dates[0]} > requested {expected_from})."
        )
    if expected_to is not None and parsed_dates[-1] < expected_to:
        raise GitHubFetchError(
            f"Contributions calendar ends early ({parsed_dates[-1]} < requested {expected_to})."
        )

    if source == "graphql":
        if sum_counts != total:
            raise GitHubFetchError(
                f"GraphQL contributions mismatch: totalContributions={total}, sum of days={sum_counts}."
            )
    else:
        if len(ordered_counts) <= 366:
            if sum_counts != total:
                raise GitHubFetchError(
                    f"Contributions total mismatch: header reports {total}, cells sum to {sum_counts}."
                )
        else:
            # Leading partial boundary week (367..373 days): header must match an exact trailing 365- or 366-day window
            trailing_365 = sum(ordered_counts[-365:])
            trailing_366 = sum(ordered_counts[-366:])
            if total != trailing_365 and total != trailing_366:
                raise GitHubFetchError(
                    f"Contributions total mismatch: header reports {total}, cells sum to {sum_counts} "
                    f"(trailing 365d={trailing_365}, trailing 366d={trailing_366})."
                )


def _fetch_contributions_graphql(
    username: str,
    token: str,
    *,
    from_date: date | None = None,
    to_date: date | None = None,
) -> dict[str, Any]:
    req_from, req_to = (from_date, to_date) if (from_date and to_date) else _expected_annual_range()
    from_iso = f"{req_from.isoformat()}T00:00:00Z"
    to_iso = f"{req_to.isoformat()}T23:59:59Z"

    query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                date
                contributionCount
                contributionLevel
              }
            }
          }
        }
      }
    }
    """
    level_map = {
        "NONE": 0,
        "FIRST_QUARTILE": 1,
        "SECOND_QUARTILE": 2,
        "THIRD_QUARTILE": 3,
        "FOURTH_QUARTILE": 4,
    }
    payload = json.dumps(
        {"query": query, "variables": {"login": username, "from": from_iso, "to": to_iso}}
    ).encode("utf-8")
    req = urllib.request.Request(
        GITHUB_GRAPHQL_URL,
        data=payload,
        headers=_build_headers(token, accept="application/json") | {"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=DEFAULT_TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="replace")[:240]
        except Exception:
            pass
        raise GitHubFetchError(
            f"GraphQL HTTP {exc.code}: {_sanitize_error_message(body or exc.reason)}"
        ) from exc
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        raise GitHubFetchError(f"GraphQL request failed: {_sanitize_error_message(str(exc))}") from exc

    if not isinstance(data, dict):
        raise GitHubFetchError("Invalid GraphQL contributions payload.")
    if data.get("errors"):
        err_msgs = []
        for item in data["errors"]:
            if isinstance(item, dict):
                etype = item.get("type", "")
                emsg = item.get("message", "")
                err_msgs.append(f"{etype}: {emsg}" if etype else str(emsg))
            else:
                err_msgs.append(str(item))
        raise GitHubFetchError(
            f"GraphQL errors ({'; '.join(_sanitize_error_message(m) for m in err_msgs)})"
        )

    cal = (
        (data.get("data") or {})
        .get("user", {})
        .get("contributionsCollection", {})
        .get("contributionCalendar")
    )
    if not isinstance(cal, dict):
        raise GitHubFetchError("GraphQL response missing contributionCalendar.")

    days: list[dict[str, Any]] = []
    for week in cal.get("weeks") or []:
        for d in (week or {}).get("contributionDays") or []:
            cnt = int(d.get("contributionCount", 0))
            raw_lvl = int(level_map.get(str(d.get("contributionLevel", "NONE")), 0))
            days.append({"date": str(d.get("date") or ""), "count": cnt, "level": raw_lvl})

    parsed = {
        "source": "graphql",
        "exact": True,
        "from": req_from.isoformat(),
        "to": req_to.isoformat(),
        "total_contributions": int(cal.get("totalContributions", -1)),
        "days": sorted(days, key=lambda d: d["date"]),
    }
    validate_contributions_calendar(
        parsed,
        require_full_year=True,
        expected_from=req_from,
        expected_to=req_to,
    )
    return parsed


def parse_contributions_html(raw_html: str, *, require_full_year: bool = True) -> dict[str, Any]:
    """Parse GitHub's public /users/<login>/contributions HTML fragment strictly."""
    header_match = re.search(
        r"([0-9][0-9,]*)\s+contributions?\s+in\s+the\s+last\s+year",
        raw_html,
        flags=re.IGNORECASE,
    )
    total_header = int(header_match.group(1).replace(",", "")) if header_match else None

    tooltip_counts: dict[str, int] = {}
    for for_id, body in re.findall(r'<tool-tip[^>]*\bfor="([^"]+)"[^>]*>(.*?)</tool-tip>', raw_html, re.DOTALL):
        text = html_lib.unescape(re.sub(r"<[^>]+>", "", body)).strip()
        if text.lower().startswith("no contributions"):
            tooltip_counts[for_id] = 0
        else:
            m = re.match(r"([0-9][0-9,]*)\s+contributions?", text, flags=re.IGNORECASE)
            if m:
                tooltip_counts[for_id] = int(m.group(1).replace(",", ""))

    days: list[dict[str, Any]] = []
    missing_exact: list[str] = []
    for tag in re.findall(r'<td\b[^>]*data-date="[0-9-]+"[^>]*>', raw_html):
        date_m = re.search(r'data-date="([0-9-]+)"', tag)
        level_m = re.search(r'data-level="([0-4])"', tag)
        id_m = re.search(r'id="([^"]+)"', tag)
        if not date_m or not level_m:
            continue
        day_date = date_m.group(1)
        level = int(level_m.group(1))
        cell_id = id_m.group(1) if id_m else ""
        if cell_id in tooltip_counts:
            count = tooltip_counts[cell_id]
        elif level == 0:
            count = 0
        else:
            missing_exact.append(day_date)
            continue
        days.append({"date": day_date, "count": count, "level": level})

    if not days:
        raise GitHubFetchError("Contributions calendar contained no parseable day cells.")
    if missing_exact:
        raise GitHubFetchError(
            f"Exact contribution counts missing for {len(missing_exact)} active day(s); "
            "refusing to guess counts from heatmap intensity."
        )

    days.sort(key=lambda d: d["date"])
    sum_counts = sum(d["count"] for d in days)
    parsed = {
        "source": "public_html",
        "exact": True,
        "total_contributions": total_header if total_header is not None else sum_counts,
        "days": days,
    }
    validate_contributions_calendar(parsed, require_full_year=require_full_year)
    return parsed


def fetch_contributions(
    username: str,
    token: str | None = None,
    *,
    max_attempts: int = 2,
    retry_delay: float = 1.5,
) -> dict[str, Any]:
    """Fetch verified contributions (GraphQL preferred with sanitized diagnostics, then HTML)."""
    graphql_reason: str | None = None
    if token:
        try:
            return _fetch_contributions_graphql(username, token)
        except GitHubFetchError as exc:
            graphql_reason = _sanitize_error_message(str(exc))
            print(
                f"[WARN] GraphQL contributions unavailable ({graphql_reason}); "
                "falling back to public contributions HTML.",
                file=sys.stderr,
            )

    safe_user = urllib.parse.quote(username, safe="")
    url = f"https://github.com/users/{safe_user}/contributions"
    last_html_err: GitHubFetchError | None = None
    deadline = time.monotonic() + MAX_RETRY_BUDGET_SECONDS

    for attempt in range(max_attempts):
        try:
            raw_html, _ = _http_get_text(url, {"User-Agent": USER_AGENT}, timeout=DEFAULT_TIMEOUT)
            return parse_contributions_html(raw_html, require_full_year=True)
        except GitHubFetchError as exc:
            last_html_err = exc
            remaining = deadline - time.monotonic()
            if attempt < max_attempts - 1 and remaining > retry_delay:
                time.sleep(retry_delay)
                continue
            break

    detail = _sanitize_error_message(str(last_html_err))
    if graphql_reason:
        raise GitHubFetchError(f"GraphQL failed ({graphql_reason}); HTML failed ({detail})")
    raise GitHubFetchError(detail)


def build_empty_contributions(reference_date: datetime | None = None) -> dict[str, Any]:
    """Return an explicitly unavailable 52-week structure for synthetic tests only."""
    end = (reference_date or datetime.now(timezone.utc)).date()
    start = end - timedelta(days=364)
    days = []
    cur = start
    while cur <= end:
        days.append({"date": cur.isoformat(), "count": 0, "level": 0})
        cur += timedelta(days=1)
    return {"source": "unavailable", "exact": False, "total_contributions": 0, "days": days}


def validate_snapshot_integrity(data: dict[str, Any], *, require_full_year: bool = True) -> None:
    """Validate that a fetched or cached snapshot is complete and trustworthy."""
    if not isinstance(data, dict):
        raise GitHubFetchError("Snapshot payload must be a JSON object.")
    user = data.get("user")
    repos = data.get("repositories")
    languages = data.get("languages")
    contributions = data.get("contributions")

    if not isinstance(user, dict) or not user.get("login"):
        raise GitHubFetchError("Snapshot missing valid 'user' object.")
    if not isinstance(repos, list):
        raise GitHubFetchError("Snapshot missing valid 'repositories' list.")
    verify_repo_count_consistency(user, repos)

    if not isinstance(languages, dict):
        raise GitHubFetchError("Snapshot missing valid 'languages' mapping.")

    validate_contributions_calendar(contributions, require_full_year=require_full_year)


def fetch_user_and_repos_consistent(
    username: str,
    token: str | None = None,
    max_attempts: int = 3,
    retry_delay: float = 1.5,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Retry BOTH user and repository endpoints within a bounded budget on count mismatch."""
    last_err: GitHubFetchError | None = None
    deadline = time.monotonic() + MAX_RETRY_BUDGET_SECONDS

    for attempt in range(max_attempts):
        user = fetch_user(username, token=token)
        repos = fetch_all_public_repos(username, token=token)
        try:
            verify_repo_count_consistency(user, repos)
            return user, repos
        except GitHubFetchError as exc:
            last_err = exc
            remaining = deadline - time.monotonic()
            if attempt < max_attempts - 1 and remaining > retry_delay:
                time.sleep(retry_delay)
                continue
            raise
    raise last_err or GitHubFetchError("Failed fetching consistent user and repository counts.")


def fetch_all_data(
    username: str,
    profile_repo: str,
    token: str | None = None,
    *,
    allow_missing_contributions: bool = False,
) -> dict[str, Any]:
    token = token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or None
    user, repos = fetch_user_and_repos_consistent(username, token=token)
    languages = fetch_language_totals(repos, profile_repo=profile_repo, token=token)

    contributions: dict[str, Any] | None
    contribution_error: str | None = None
    try:
        contributions = fetch_contributions(username, token=token)
    except GitHubFetchError as exc:
        if not allow_missing_contributions:
            raise
        contributions = None
        contribution_error = _sanitize_error_message(str(exc))

    payload: dict[str, Any] = {
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "user": user,
        "repositories": repos,
        "languages": languages,
        "contributions": contributions,
    }
    if contribution_error:
        payload["contribution_error"] = contribution_error
    if contributions is not None:
        validate_snapshot_integrity(payload, require_full_year=True)
    else:
        verify_repo_count_consistency(user, repos)
    return payload


def load_snapshot(path: Path, *, require_full_year: bool = True) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise GitHubFetchError(f"Could not read snapshot {path}: {exc}") from exc
    validate_snapshot_integrity(data, require_full_year=require_full_year)
    return data


def save_snapshot(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)
