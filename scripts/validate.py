"""Validation suite for configuration files, URLs, generated SVGs, and README.md.

Validates the exact structural contract of generated project lists rather than
scanning repository names for KPI keywords, so legitimate repository names like
`Sales-Profit-Dashboard` or `Revenue-Analysis` are accepted while stray lines,
extra text, badges, images, duplicate links, wrong URLs, or bad markers fail.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


class ValidationError(ValueError):
    """Raised when profile configuration or generated output fails validation."""


ALLOWED_SCHEMES = {"https", "http"}
EMPTY_DA_LINE = "_No categorized Data Analytics repositories are currently published._"
EMPTY_WEB_LINE = "_No categorized Web Application repositories are currently published._"
PROJECT_LINK_RE = re.compile(
    r"^- \[([^\]\r\n]+)\]\((https://github\.com/([A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/([A-Za-z0-9_.-]+))\)$"
)


def is_safe_url(url: str, allow_mailto: bool = False) -> bool:
    raw = str(url or "").strip()
    if not raw:
        return False
    if any(ch in raw for ch in ("\r", "\n", "\x00")):
        return False
    if allow_mailto and raw.lower().startswith("mailto:"):
        addr = raw[7:].strip()
        return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", addr))
    if allow_mailto and "@" in raw and "://" not in raw:
        return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", raw))
    parsed = urlparse(raw)
    return parsed.scheme.lower() in ALLOWED_SCHEMES and bool(parsed.netloc)


def normalize_email_href(raw: str) -> str:
    value = str(raw or "").strip()
    if not value:
        return ""
    return value if value.lower().startswith("mailto:") else f"mailto:{value}"


def validate_profile_config(profile: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not isinstance(profile, dict):
        return ["profile.json root must be a JSON object."]

    gh = profile.get("github")
    if not isinstance(gh, dict):
        errors.append("profile.json missing 'github' object.")
    else:
        username = str(gh.get("username") or "").strip()
        repo = str(gh.get("profile_repo") or "").strip()
        if not username or not re.match(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$", username):
            errors.append(f"Invalid GitHub username: {username!r}")
        if not repo:
            errors.append("github.profile_repo must not be empty.")
        profile_url = str(gh.get("profile_url") or "").strip()
        if profile_url and not is_safe_url(profile_url):
            errors.append(f"Unsafe github.profile_url: {profile_url!r}")

    identity = profile.get("identity")
    if not isinstance(identity, dict) or not str(identity.get("full_name") or "").strip():
        errors.append("identity.full_name is required.")
    if not isinstance(identity, dict) or not str(identity.get("headline") or "").strip():
        errors.append("identity.headline is required.")

    social = profile.get("social_links") or {}
    if not isinstance(social, dict):
        errors.append("social_links must be a JSON object.")
    else:
        for key, val in social.items():
            if key == "other":
                if not isinstance(val, list):
                    errors.append("social_links.other must be an array.")
                    continue
                for idx, entry in enumerate(val):
                    if not isinstance(entry, dict):
                        errors.append(f"social_links.other[{idx}] must be an object.")
                        continue
                    url = str(entry.get("url") or "").strip()
                    if url and not is_safe_url(url, allow_mailto=True):
                        errors.append(f"Unsafe URL in social_links.other[{idx}]: {url!r}")
                continue
            sval = str(val or "").strip()
            if sval and not is_safe_url(sval, allow_mailto=(key == "email")):
                errors.append(f"Unsafe URL in social_links.{key}: {sval!r}")

    skills = profile.get("skills") or {}
    if not isinstance(skills, dict) or not isinstance(skills.get("categories", []), list):
        errors.append("skills.categories must be an array.")

    sections = profile.get("sections") or {}
    if not isinstance(sections, dict):
        errors.append("sections must be a JSON object.")

    theme = profile.get("theme") or {}
    if not isinstance(theme, dict):
        errors.append("theme must be a JSON object.")
    else:
        hex_re = re.compile(r"^#[0-9A-Fa-f]{6}$")
        for key in (
            "accent_primary_light",
            "accent_secondary_light",
            "accent_emerald_light",
            "accent_primary_dark",
            "accent_secondary_dark",
            "accent_emerald_dark",
        ):
            val = str(theme.get(key) or "").strip()
            if val and not hex_re.match(val):
                errors.append(f"Invalid hex color in theme.{key}: {val!r}")
        snake_src = str(theme.get("snake_source") or "local").strip().lower()
        if snake_src not in ("local", "platane_snk"):
            errors.append(f"Invalid theme.snake_source: {snake_src!r}")

    return errors


def validate_projects_config(projects: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not isinstance(projects, dict):
        return ["projects.json root must be a JSON object."]

    topics = projects.get("topics")
    if topics is not None:
        if not isinstance(topics, dict):
            errors.append("projects.json 'topics' must be an object.")
        else:
            for key, val in topics.items():
                if not isinstance(val, list) or not all(isinstance(x, str) for x in val):
                    errors.append(f"projects.json topics.{key} must be an array of strings.")

    overrides = projects.get("overrides")
    if overrides is not None:
        if not isinstance(overrides, dict):
            errors.append("projects.json 'overrides' must be an object.")
        else:
            allowed_cats = {
                "data-analytics", "data_analytics", "analytics",
                "web-app", "web_app", "web-development", "web_applications",
                "hide", "hidden", "exclude", "excluded",
            }
            for repo_name, cfg in overrides.items():
                if not isinstance(cfg, dict):
                    errors.append(f"projects.json overrides[{repo_name!r}] must be an object.")
                    continue
                cat = str(cfg.get("category") or "").strip().lower()
                if cat and cat not in allowed_cats:
                    errors.append(f"Unknown override category {cat!r} for {repo_name!r}.")
    return errors


def validate_svg_file(path: Path) -> list[str]:
    errors: list[str] = []
    if not path.exists():
        return [f"Missing SVG file: {path}"]
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        return [f"Empty SVG file: {path}"]
    lower = text.lower()
    if "<script" in lower:
        errors.append(f"Forbidden <script> tag in SVG: {path}")
    if re.search(r"\bon[a-z]+\s*=", lower):
        errors.append(f"Forbidden inline event handler in SVG: {path}")
    if "javascript:" in lower:
        errors.append(f"Forbidden javascript: URI in SVG: {path}")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        errors.append(f"Invalid XML in SVG {path}: {exc}")
        return errors
    tag_name = root.tag.split("}")[-1].lower()
    if tag_name != "svg":
        errors.append(f"Root tag is not <svg> in {path}: {root.tag}")
    if not root.attrib.get("viewBox"):
        errors.append(f"Missing viewBox in SVG: {path}")
    return errors


def _validate_project_section(
    readme_text: str,
    marker: str,
    section_enabled: bool | None,
    empty_line: str,
    expected_repos: list[dict[str, Any]] | None,
    expected_owner: str | None,
    require_web_disclosure: bool = False,
) -> tuple[list[str], set[str]]:
    errors: list[str] = []
    seen_lower: set[str] = set()

    starts = list(re.finditer(rf"<!--\s*{marker}:START\s*-->", readme_text))
    ends = list(re.finditer(rf"<!--\s*{marker}:END\s*-->", readme_text))

    if section_enabled is False:
        if starts or ends:
            errors.append(f"Disabled section {marker} must not appear in README.md.")
        return errors, seen_lower

    if section_enabled is True:
        if len(starts) != 1 or len(ends) != 1:
            errors.append(
                f"Enabled section {marker} must have exactly 1 START and 1 END marker "
                f"(found {len(starts)} START, {len(ends)} END)."
            )
            return errors, seen_lower
    else:
        # Standalone check when profile section flags aren't passed
        if not starts and not ends:
            return errors, seen_lower
        if len(starts) != 1 or len(ends) != 1:
            errors.append(
                f"Section {marker} has unbalanced or repeated markers "
                f"(found {len(starts)} START, {len(ends)} END)."
            )
            return errors, seen_lower

    start_pos = starts[0].end()
    end_pos = ends[0].start()
    if end_pos < start_pos:
        errors.append(f"Section {marker} END marker appears before START marker.")
        return errors, seen_lower

    # Ensure Web Applications AI disclosure sits strictly above the list markers
    if require_web_disclosure:
        prefix = readme_text[: starts[0].start()]
        heading_idx = prefix.rfind("## Web Applications")
        if heading_idx == -1:
            errors.append("Web Applications heading missing above WEB_APPLICATIONS:START.")
        else:
            between = prefix[heading_idx:]
            if "ai" not in between.lower():
                errors.append("AI assistance disclosure must appear above the Web Applications list markers.")

    body = readme_text[start_pos:end_pos]
    if re.search(r"<img\b|<picture\b|<svg\b", body, flags=re.IGNORECASE):
        errors.append(f"Project section {marker} must not contain images, SVGs, or badges.")

    non_blank = [ln.strip() for ln in body.splitlines() if ln.strip()]

    if expected_repos is not None:
        if len(expected_repos) == 0:
            if non_blank != [empty_line]:
                errors.append(
                    f"Empty project section {marker} must contain only {empty_line!r}, found {non_blank!r}."
                )
            return errors, seen_lower

        expected_lines = [f"- [{r['name']}]({r['url']})" for r in expected_repos]
        if len(non_blank) != len(expected_lines):
            errors.append(
                f"Project section {marker} row count mismatch: expected {len(expected_lines)}, got {len(non_blank)}."
            )
        for idx, line in enumerate(non_blank):
            m = PROJECT_LINK_RE.match(line)
            if not m:
                errors.append(f"Project section {marker} contains invalid row: {line!r}")
                continue
            label, url, url_owner, url_repo = m.groups()
            key = label.lower()
            if key in seen_lower:
                errors.append(f"Duplicate repository {label!r} in section {marker}.")
            seen_lower.add(key)
            if label != url_repo:
                errors.append(
                    f"Repository label {label!r} does not match URL repo {url_repo!r} in {marker}."
                )
            if expected_owner and url_owner.lower() != expected_owner.lower():
                errors.append(
                    f"Repository URL owner {url_owner!r} does not match {expected_owner!r} in {marker}."
                )
            if idx < len(expected_lines) and line != expected_lines[idx]:
                errors.append(
                    f"Project section {marker} row {idx + 1} mismatch: expected {expected_lines[idx]!r}, got {line!r}."
                )
    else:
        # Standalone structural validation without live classified data
        if not non_blank:
            errors.append(f"Project section {marker} is empty without empty-state notice.")
            return errors, seen_lower
        if non_blank == [empty_line]:
            return errors, seen_lower
        for line in non_blank:
            m = PROJECT_LINK_RE.match(line)
            if not m:
                errors.append(f"Project section {marker} contains non-link or extra text: {line!r}")
                continue
            label, _url, url_owner, url_repo = m.groups()
            key = label.lower()
            if key in seen_lower:
                errors.append(f"Duplicate repository {label!r} in section {marker}.")
            seen_lower.add(key)
            if label != url_repo:
                errors.append(
                    f"Repository label {label!r} does not match URL repo {url_repo!r} in {marker}."
                )
            if expected_owner and url_owner.lower() != expected_owner.lower():
                errors.append(
                    f"Repository URL owner {url_owner!r} does not match {expected_owner!r} in {marker}."
                )

    return errors, seen_lower


def validate_readme_output(
    readme_text: str,
    repo_root: Path,
    classified: dict[str, Any] | None = None,
    profile: dict[str, Any] | None = None,
) -> list[str]:
    errors: list[str] = []
    if not readme_text.strip():
        return ["Generated README.md is empty."]

    # Ensure no unresolved template markers
    leftover = re.findall(r"\{\{[A-Z0-9_]+\}\}", readme_text)
    if leftover:
        errors.append(f"Unresolved template markers in README.md: {leftover}")

    # Ensure no deprecated GitHub theme fragments
    if "#gh-dark-mode-only" in readme_text or "#gh-light-mode-only" in readme_text:
        errors.append("Deprecated #gh-dark-mode-only / #gh-light-mode-only fragment detected.")

    # Ensure no unsupported HTML tags inside README
    if re.search(r"<script\b|<style\b|<form\b|<iframe\b", readme_text, flags=re.IGNORECASE):
        errors.append("Unsupported HTML tag (<script>/<style>/<form>/<iframe>) in README.md.")

    # Verify all local asset references exist
    local_refs = re.findall(r'(?:src|srcset)="(assets/[^"?#]+)"', readme_text)
    for rel in sorted(set(local_refs)):
        target = repo_root / rel
        if not target.exists():
            errors.append(f"Broken local asset reference in README.md: {rel}")

    sections_cfg = (profile.get("sections") or {}) if isinstance(profile, dict) else {}
    da_enabled = bool(sections_cfg.get("data_analytics_projects", True)) if isinstance(profile, dict) else None
    web_enabled = bool(sections_cfg.get("web_applications", True)) if isinstance(profile, dict) else None
    owner = str(((profile.get("github") or {}).get("username") if isinstance(profile, dict) else "") or "").strip() or None

    expected_da = classified.get("data_analytics") if isinstance(classified, dict) else None
    expected_web = classified.get("web_applications") if isinstance(classified, dict) else None

    da_errors, da_seen = _validate_project_section(
        readme_text=readme_text,
        marker="DATA_ANALYTICS_PROJECTS",
        section_enabled=da_enabled,
        empty_line=EMPTY_DA_LINE,
        expected_repos=expected_da,
        expected_owner=owner,
        require_web_disclosure=False,
    )
    web_errors, web_seen = _validate_project_section(
        readme_text=readme_text,
        marker="WEB_APPLICATIONS",
        section_enabled=web_enabled,
        empty_line=EMPTY_WEB_LINE,
        expected_repos=expected_web,
        expected_owner=owner,
        require_web_disclosure=True,
    )
    errors.extend(da_errors)
    errors.extend(web_errors)

    # Ensure Data Analytics Projects appears before Web Applications when both exist
    da_match = re.search(r"<!--\s*DATA_ANALYTICS_PROJECTS:START\s*-->", readme_text)
    web_match = re.search(r"<!--\s*WEB_APPLICATIONS:START\s*-->", readme_text)
    if da_match and web_match and da_match.start() > web_match.start():
        errors.append("Data Analytics Projects must appear before Web Applications.")

    # Cross-section duplicate guard
    overlap = da_seen & web_seen
    if overlap:
        errors.append(f"Duplicate repositories across sections: {sorted(overlap)}")

    # Identity guardrail: prevent misrepresenting primary identity
    forbidden_titles = re.compile(r"\b(full[\s-]stack developer|web developer|software engineer)\b", re.IGNORECASE)
    about_m = re.search(r"<!--\s*ABOUT:START\s*-->(.*?)<!--\s*ABOUT:END\s*-->", readme_text, flags=re.DOTALL)
    if about_m and forbidden_titles.search(about_m.group(1)):
        errors.append("About section contains forbidden primary identity label.")

    if classified is not None:
        c_da = {r["name"].lower() for r in classified.get("data_analytics", [])}
        c_web = {r["name"].lower() for r in classified.get("web_applications", [])}
        c_overlap = c_da & c_web
        if c_overlap:
            errors.append(f"Duplicate repositories in classified output: {sorted(c_overlap)}")

    return errors
