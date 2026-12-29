"""Main orchestrator for generating Div-1414's GitHub Profile README and SVG assets.

Guarantees:
- Keeps fetched_at strictly inside .cache/github_data.json (NOT assets/manifest.json),
  so timestamp-only refreshes produce ZERO tracked diffs in README.md or assets/.
- Generates and validates ALL outputs inside an isolated temporary staging directory.
- Atomically replaces managed outputs AND updates .cache/github_data.json within a
  single rollback boundary — any write/cache failure restores every previous file
  byte-for-byte.
- Cleans up only obsolete project-generated icon files previously tracked in manifest.json.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.classify_repositories import classify_repositories
from scripts.fetch_github_data import (
    GitHubFetchError,
    fetch_all_data,
    load_snapshot,
    save_snapshot,
    validate_snapshot_integrity,
)
from scripts.generate_assets import generate_all_assets
from scripts.generate_statistics import compute_statistics
from scripts.validate import (
    EMPTY_DA_LINE,
    EMPTY_WEB_LINE,
    ValidationError,
    is_safe_url,
    normalize_email_href,
    validate_profile_config,
    validate_projects_config,
    validate_readme_output,
    validate_svg_file,
)

MANIFEST_REL = "assets/manifest.json"
CACHE_REL = ".cache/github_data.json"
ALLOWED_CLEANUP_PREFIXES = ("assets/icons/skill-", "assets/icons/social-")
CONTRIBUTION_SVG_RELS = (
    "assets/statistics/activity-light.svg",
    "assets/statistics/activity-dark.svg",
    "assets/animations/snake-light.svg",
    "assets/animations/snake-dark.svg",
)


def _load_previous_verified_contributions(target_dir: Path) -> dict[str, Any] | None:
    """Load previously committed, verified contribution stats & SVG paths (works without .cache)."""
    manifest_path = target_dir / MANIFEST_REL
    if not manifest_path.exists():
        return None
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(manifest, dict):
        return None

    source = str(manifest.get("contribution_source") or "").strip().lower()
    if source not in ("graphql", "public_html"):
        return None
    mstats = manifest.get("stats")
    if not isinstance(mstats, dict):
        return None

    required_ints = ("total_contributions", "active_days", "current_streak", "longest_streak")
    parsed_stats: dict[str, int] = {}
    for key in required_ints:
        val = mstats.get(key)
        if not isinstance(val, int) or isinstance(val, bool) or val < 0:
            return None
        parsed_stats[key] = val

    for rel in CONTRIBUTION_SVG_RELS:
        svg_path = target_dir / rel
        if not svg_path.exists() or validate_svg_file(svg_path):
            return None

    return {
        "source": source,
        "stats": parsed_stats,
        "svg_rels": list(CONTRIBUTION_SVG_RELS),
    }


def _picture_block(light_src: str, dark_src: str, alt: str, width: str | None = "100%") -> str:
    safe_alt = html.escape(alt, quote=True)
    w_attr = f' width="{width}"' if width else ""
    return (
        f"<picture>\n"
        f'  <source media="(prefers-color-scheme: dark)" srcset="{dark_src}">\n'
        f'  <source media="(prefers-color-scheme: light)" srcset="{light_src}">\n'
        f'  <img alt="{safe_alt}" src="{light_src}"{w_attr}>\n'
        f"</picture>"
    )


def _inline_pill(light_src: str, dark_src: str, alt: str, href: str | None = None) -> str:
    safe_alt = html.escape(alt, quote=True)
    pic = (
        f"<picture>"
        f'<source media="(prefers-color-scheme: dark)" srcset="{dark_src}">'
        f'<img alt="{safe_alt}" src="{light_src}" height="34">'
        f"</picture>"
    )
    if href:
        safe_href = html.escape(href, quote=True)
        return f'<a href="{safe_href}">{pic}</a>'
    return pic


def _escape_md_inline(text: str) -> str:
    return str(text or "").replace("\r", " ").replace("\n", " ").strip()


def _render_banner(profile: dict[str, Any]) -> str:
    if not (profile.get("sections") or {}).get("banner", True):
        return ""
    identity = profile.get("identity") or {}
    full_name = str(identity.get("full_name") or "Divy Javiya")
    headline = str(identity.get("headline") or "Data Analytics")
    return (
        '<p align="center">\n'
        + _picture_block("assets/banner-light.svg", "assets/banner-dark.svg", f"{full_name} — {headline}")
        + "\n</p>"
    )


def _render_about(profile: dict[str, Any]) -> str:
    if not (profile.get("sections") or {}).get("about", True):
        return ""
    identity = profile.get("identity") or {}
    info = profile.get("personal_info") or {}

    about_text = str(identity.get("about_me") or "").strip()
    lines = ["<!-- ABOUT:START -->", "## About Me", ""]
    if about_text:
        lines.append(about_text)
        lines.append("")

    field_labels = [
        ("education", "Education"),
        ("institution", "Institution"),
        ("location", "Location"),
        ("currently_learning", "Currently Learning"),
        ("current_interests", "Interests"),
        ("career_objective", "Career Objective"),
    ]
    rows = []
    for key, label in field_labels:
        val = _escape_md_inline(str(info.get(key) or ""))
        if val:
            rows.append(f"| **{label}** | {val} |")

    if rows:
        lines.append("| | |")
        lines.append("| :--- | :--- |")
        lines.extend(rows)

    lines.append("<!-- ABOUT:END -->")
    return "\n".join(lines)


def _render_skills(profile: dict[str, Any], skill_refs: dict[str, dict[str, str]]) -> str:
    if not (profile.get("sections") or {}).get("skills", True):
        return ""
    categories = (profile.get("skills") or {}).get("categories") or []
    rendered_cats: list[str] = []

    for cat in categories:
        if not isinstance(cat, dict) or not cat.get("visible", True):
            continue
        cat_name = _escape_md_inline(str(cat.get("name") or ""))
        items = [
            it for it in (cat.get("items") or [])
            if isinstance(it, dict) and str(it.get("name") or "").strip()
        ]
        if not cat_name or not items:
            continue
        pills = []
        for it in items:
            name = str(it["name"]).strip()
            ref = skill_refs.get(name)
            if not ref:
                continue
            pills.append(_inline_pill(ref["light"], ref["dark"], name))
        if pills:
            rendered_cats.append(f"**{cat_name}**\n\n<p>\n  " + "&nbsp;&nbsp;\n  ".join(pills) + "\n</p>")

    if not rendered_cats:
        return ""

    return "## Technology Stack & Skills\n\n" + "\n\n".join(rendered_cats)


def _render_statistics(profile: dict[str, Any], stats: dict[str, Any]) -> str:
    if not (profile.get("sections") or {}).get("statistics", True):
        return ""
    alt_summary = (
        f"Portfolio Overview: {stats['public_repos']} public repositories, "
        f"{stats['selected_portfolio_projects']} selected portfolio projects "
        f"({stats['data_analytics_projects']} Data Analytics, {stats['web_applications']} Web Applications), "
        f"{stats['total_stars']} stars earned, {stats['followers']} followers."
    )
    text_summary = (
        f"<sub>"
        f"Public repositories: <strong>{stats['public_repos']}</strong> &middot; "
        f"Selected portfolio: <strong>{stats['selected_portfolio_projects']}</strong> "
        f"(Data Analytics: <strong>{stats['data_analytics_projects']}</strong>, "
        f"Web Apps: <strong>{stats['web_applications']}</strong>) &middot; "
        f"Stars: <strong>{stats['total_stars']}</strong> &middot; "
        f"Followers: <strong>{stats['followers']}</strong><br>"
        f"Public repository counts include all public repositories on the account. "
        f"Selected portfolio counts include only categorized non-fork repositories and exclude the profile repository. Figures reflect the last successful generated snapshot."
        f"</sub>"
    )
    return (
        "## Portfolio Overview\n\n"
        '<p align="center">\n'
        + _picture_block(
            "assets/statistics/stats-light.svg",
            "assets/statistics/stats-dark.svg",
            alt_summary,
        )
        + "\n</p>\n\n"
        + text_summary
    )


def _render_data_analytics_projects(profile: dict[str, Any], classified: dict[str, Any]) -> str:
    if not (profile.get("sections") or {}).get("data_analytics_projects", True):
        return ""
    repos = classified.get("data_analytics") or []
    lines = ["## Data Analytics Projects", "", "<!-- DATA_ANALYTICS_PROJECTS:START -->"]
    if repos:
        for repo in repos:
            lines.append(f"- [{repo['name']}]({repo['url']})")
    else:
        lines.append(EMPTY_DA_LINE)
    lines.append("<!-- DATA_ANALYTICS_PROJECTS:END -->")
    return "\n".join(lines)


def _render_web_applications(profile: dict[str, Any], classified: dict[str, Any]) -> str:
    if not (profile.get("sections") or {}).get("web_applications", True):
        return ""
    disclosure = str(
        profile.get("ai_disclosure")
        or "The web applications listed below were developed with the assistance of AI tools."
    ).strip()
    repos = classified.get("web_applications") or []
    lines = ["## Web Applications", ""]
    if disclosure:
        lines.append(f"<sub>{html.escape(disclosure)}</sub>")
        lines.append("")
    lines.append("<!-- WEB_APPLICATIONS:START -->")
    if repos:
        for repo in repos:
            lines.append(f"- [{repo['name']}]({repo['url']})")
    else:
        lines.append(EMPTY_WEB_LINE)
    lines.append("<!-- WEB_APPLICATIONS:END -->")
    return "\n".join(lines)


def _render_activity(profile: dict[str, Any], stats: dict[str, Any]) -> str:
    sections = profile.get("sections") or {}
    show_act = sections.get("activity", True)
    show_lang = sections.get("languages", True)
    show_snake = sections.get("snake", True)
    if not (show_act or show_lang or show_snake):
        return ""

    parts = ["## GitHub Activity"]
    if show_act:
        act_alt = (
            f"Contribution activity: {stats['total_contributions']} contributions in the last year, "
            f"{stats['active_days']} active days, {stats['current_streak']} day current streak, "
            f"{stats['longest_streak']} day longest streak."
        )
        parts.append(
            '<p align="center">\n'
            + _picture_block(
                "assets/statistics/activity-light.svg",
                "assets/statistics/activity-dark.svg",
                act_alt,
            )
            + "\n</p>\n\n"
            + f"<sub>Last 12 months: <strong>{stats['total_contributions']}</strong> contributions &middot; "
            + f"<strong>{stats['active_days']}</strong> active days &middot; "
            + f"Current streak: <strong>{stats['current_streak']}d</strong> &middot; "
            + f"Longest streak: <strong>{stats['longest_streak']}d</strong></sub>"
        )
    if show_lang:
        langs = stats.get("languages") or []
        lang_text = ", ".join(f"{l['name']} {l['percent']:.1f}%" for l in langs if l.get("percent", 0) >= 0.1)
        lang_alt = f"Language distribution across public repositories: {lang_text or 'none recorded'}."
        parts.append(
            '<p align="center">\n'
            + _picture_block(
                "assets/statistics/languages-light.svg",
                "assets/statistics/languages-dark.svg",
                lang_alt,
            )
            + "\n</p>"
            + (f"\n\n<sub>Languages (public non-fork repos): {html.escape(lang_text)}</sub>" if lang_text else "")
        )
    if show_snake:
        theme_cfg = profile.get("theme") or {}
        gh = profile.get("github") or {}
        username = str(gh.get("username") or "Div-1414")
        profile_repo = str(gh.get("profile_repo") or username)
        if str(theme_cfg.get("snake_source") or "local").lower() == "platane_snk":
            dark_src = f"https://raw.githubusercontent.com/{username}/{profile_repo}/output/github-snake-dark.svg"
            light_src = f"https://raw.githubusercontent.com/{username}/{profile_repo}/output/github-snake.svg"
        else:
            dark_src = "assets/animations/snake-dark.svg"
            light_src = "assets/animations/snake-light.svg"
        parts.append(
            '<p align="center">\n'
            + _picture_block(light_src, dark_src, "Animated GitHub contribution snake")
            + "\n</p>"
        )
    return "\n\n".join(parts)


def _render_connect(profile: dict[str, Any], social_refs: dict[str, dict[str, str]]) -> str:
    if not (profile.get("sections") or {}).get("connect", True):
        return ""
    social_cfg = profile.get("social_links") or {}
    pills: list[str] = []

    for key in ("github", "linkedin", "email", "resume", "tableau_public", "kaggle", "portfolio"):
        raw_val = str(social_cfg.get(key) or "").strip()
        if not raw_val or key not in social_refs:
            continue
        href = normalize_email_href(raw_val) if key == "email" else raw_val
        if not is_safe_url(href, allow_mailto=(key == "email")):
            continue
        ref = social_refs[key]
        pills.append(_inline_pill(ref["light"], ref["dark"], ref["label"], href=href))

    for idx, other in enumerate(social_cfg.get("other") or []):
        ref_key = f"other:{idx}"
        if not isinstance(other, dict) or ref_key not in social_refs:
            continue
        href = str(other.get("url") or "").strip()
        if not is_safe_url(href, allow_mailto=True):
            continue
        ref = social_refs[ref_key]
        pills.append(_inline_pill(ref["light"], ref["dark"], ref["label"], href=href))

    if not pills:
        return ""

    return "## Connect\n\n<p>\n  " + "&nbsp;&nbsp;\n  ".join(pills) + "\n</p>"


def _render_footer(profile: dict[str, Any]) -> str:
    if not (profile.get("sections") or {}).get("footer", True):
        return ""
    identity = profile.get("identity") or {}
    full_name = str(identity.get("full_name") or "Divy Javiya")
    return (
        '<p align="center">\n'
        + _picture_block("assets/footer-light.svg", "assets/footer-dark.svg", f"{full_name} footer")
        + "\n</p>"
    )


def render_readme_from_template(
    template: str,
    profile: dict[str, Any],
    classified: dict[str, Any],
    stats: dict[str, Any],
    skill_refs: dict[str, dict[str, str]],
    social_refs: dict[str, dict[str, str]],
) -> str:
    replacements = {
        "{{SECTION_BANNER}}": _render_banner(profile),
        "{{SECTION_ABOUT}}": _render_about(profile),
        "{{SECTION_SKILLS}}": _render_skills(profile, skill_refs),
        "{{SECTION_STATISTICS}}": _render_statistics(profile, stats),
        "{{SECTION_DATA_ANALYTICS_PROJECTS}}": _render_data_analytics_projects(profile, classified),
        "{{SECTION_WEB_APPLICATIONS}}": _render_web_applications(profile, classified),
        "{{SECTION_ACTIVITY}}": _render_activity(profile, stats),
        "{{SECTION_CONNECT}}": _render_connect(profile, social_refs),
        "{{SECTION_FOOTER}}": _render_footer(profile),
    }

    output = template
    for marker, block in replacements.items():
        output = output.replace(marker, block)

    lines = output.splitlines()
    collapsed: list[str] = []
    blank_count = 0
    for line in lines:
        if line.strip() == "":
            blank_count += 1
            if blank_count <= 1:
                collapsed.append("")
        else:
            blank_count = 0
            collapsed.append(line.rstrip())
    return "\n".join(collapsed).strip() + "\n"


def _is_safe_cleanup_rel(rel: str) -> bool:
    norm = rel.replace("\\", "/").lstrip("./")
    if ".." in norm.split("/"):
        return False
    return norm.startswith(ALLOWED_CLEANUP_PREFIXES) and norm.endswith(".svg")


def _atomic_copy_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".tmp")
    shutil.copyfile(src, tmp)
    os.replace(tmp, dst)


def _commit_staged_outputs(
    staging_dir: Path,
    target_dir: Path,
    managed_rels: list[str],
    obsolete_rels: list[str],
    cache_payload: dict[str, Any] | None = None,
) -> None:
    """Atomically replace managed files and .cache snapshot with full byte-for-byte rollback."""
    cache_path = target_dir / CACHE_REL
    backups: dict[str, bytes | None] = {}
    all_touched = sorted(set(managed_rels) | set(obsolete_rels))

    for rel in all_touched:
        dst = target_dir / rel
        backups[rel] = dst.read_bytes() if dst.exists() else None
    if cache_payload is not None:
        backups[CACHE_REL] = cache_path.read_bytes() if cache_path.exists() else None

    try:
        for rel in managed_rels:
            src = staging_dir / rel
            dst = target_dir / rel
            new_bytes = src.read_bytes()
            if backups[rel] != new_bytes:
                _atomic_copy_file(src, dst)
        for rel in obsolete_rels:
            dst = target_dir / rel
            if dst.exists():
                dst.unlink()
        if cache_payload is not None:
            save_snapshot(cache_path, cache_payload)
    except Exception:
        for rel, orig in backups.items():
            dst = target_dir / rel
            if orig is None:
                if dst.exists():
                    dst.unlink()
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                tmp = dst.with_name(dst.name + ".rollback.tmp")
                tmp.write_bytes(orig)
                os.replace(tmp, dst)
        raise


def generate_profile(
    repo_root: Path,
    output_dir: Path | None = None,
    snapshot_path: Path | None = None,
    offline: bool = False,
    *,
    require_full_year: bool = True,
) -> dict[str, Any]:
    target_dir = output_dir or repo_root
    profile_path = repo_root / "profile.json"
    projects_path = repo_root / "projects.json"
    template_path = repo_root / "README.template.md"
    cache_path = target_dir / CACHE_REL
    manifest_path = target_dir / MANIFEST_REL

    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    projects = json.loads(projects_path.read_text(encoding="utf-8"))
    template = template_path.read_text(encoding="utf-8")

    cfg_errors = validate_profile_config(profile) + validate_projects_config(projects)
    if cfg_errors:
        raise ValidationError("Configuration validation failed:\n- " + "\n- ".join(cfg_errors))

    username = profile["github"]["username"]
    profile_repo = profile["github"]["profile_repo"]

    fetched_live = False
    if snapshot_path is not None:
        data = load_snapshot(snapshot_path, require_full_year=require_full_year)
    elif offline:
        if not cache_path.exists():
            raise GitHubFetchError(f"Offline mode requested, but snapshot not found: {cache_path}")
        data = load_snapshot(cache_path, require_full_year=require_full_year)
    else:
        data = fetch_all_data(
            username=username,
            profile_repo=profile_repo,
            allow_missing_contributions=True,
        )
        fetched_live = True

    user = data["user"]
    repositories = data["repositories"]
    languages = data["languages"]
    contributions = data.get("contributions")
    contributions_preserved = False
    preserved_contrib: dict[str, Any] | None = None

    if contributions is None:
        reason = str(data.get("contribution_error") or "Contribution data unavailable")
        preserved_contrib = _load_previous_verified_contributions(target_dir)
        if preserved_contrib is None:
            raise GitHubFetchError(
                f"Contribution data could not be verified ({reason}) and no previously verified "
                "contribution assets/statistics exist to preserve."
            )
        contributions_preserved = True
        print(
            f"[WARN] Contribution data could not be verified ({reason}). "
            "Preserving previously verified contribution statistics, activity SVGs, snake SVGs, "
            "and README text while updating independently verified repository and language data.",
            file=sys.stderr,
        )
    else:
        validate_snapshot_integrity(data, require_full_year=True) if fetched_live else None

    classified = classify_repositories(
        repositories=repositories,
        projects_config=projects,
        profile_repo=profile_repo,
        owner=username,
    )
    stats = compute_statistics(
        user=user,
        repositories=repositories,
        classified=classified,
        languages=languages,
        contributions=contributions if contributions is not None else {"source": "preserved", "days": []},
        profile_repo=profile_repo,
    )
    if contributions_preserved and preserved_contrib is not None:
        stats.update(preserved_contrib["stats"])
        stats["contribution_source"] = preserved_contrib["source"]

    prev_managed_icons: set[str] = set()
    if manifest_path.exists():
        try:
            prev_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            for rel in prev_manifest.get("managed_files", []):
                if isinstance(rel, str) and _is_safe_cleanup_rel(rel):
                    prev_managed_icons.add(rel.replace("\\", "/"))
        except (OSError, json.JSONDecodeError):
            prev_managed_icons = set()

    with tempfile.TemporaryDirectory(prefix="div1414_stage_") as tmp_str:
        staging_dir = Path(tmp_str)
        asset_result = generate_all_assets(
            profile=profile,
            stats=stats,
            contributions=contributions,
            output_dir=staging_dir,
            skip_contribution_assets=contributions_preserved,
        )

        # When preserving contributions, copy exact previously verified SVGs into staging
        if contributions_preserved and preserved_contrib is not None:
            for rel in preserved_contrib["svg_rels"]:
                src_svg = target_dir / rel
                dst_svg = staging_dir / rel
                dst_svg.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src_svg, dst_svg)
                asset_result["files"].append(dst_svg)

        svg_errors: list[str] = []
        for svg_path in asset_result["files"]:
            svg_errors.extend(validate_svg_file(svg_path))
        if svg_errors:
            raise ValidationError("SVG validation failed:\n- " + "\n- ".join(svg_errors))

        readme_text = render_readme_from_template(
            template=template,
            profile=profile,
            classified=classified,
            stats=stats,
            skill_refs=asset_result["skill_refs"],
            social_refs=asset_result["social_refs"],
        )
        (staging_dir / "README.md").write_text(readme_text, encoding="utf-8")

        readme_errors = validate_readme_output(
            readme_text,
            staging_dir,
            classified=classified,
            profile=profile,
        )
        if readme_errors:
            raise ValidationError("README validation failed:\n- " + "\n- ".join(readme_errors))

        managed_asset_rels = sorted(
            p.relative_to(staging_dir).as_posix() for p in asset_result["files"]
        )
        # Strictly deterministic manifest (no fetched_at timestamp — avoids timestamp-only diffs!)
        manifest_payload = {
            "schema_version": 1,
            "contribution_source": str(stats["contribution_source"]),
            "managed_files": managed_asset_rels,
            "projects": {
                "data_analytics": [{"name": r["name"], "url": r["url"]} for r in classified["data_analytics"]],
                "web_applications": [{"name": r["name"], "url": r["url"]} for r in classified["web_applications"]],
            },
            "stats": {
                "public_repos": stats["public_repos"],
                "selected_portfolio_projects": stats["selected_portfolio_projects"],
                "data_analytics_projects": stats["data_analytics_projects"],
                "web_applications": stats["web_applications"],
                "total_stars": stats["total_stars"],
                "followers": stats["followers"],
                "total_contributions": stats["total_contributions"],
                "active_days": stats["active_days"],
                "current_streak": stats["current_streak"],
                "longest_streak": stats["longest_streak"],
            },
        }
        (staging_dir / MANIFEST_REL).write_text(
            json.dumps(manifest_payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

        readme_path = target_dir / "README.md"
        readme_changed = not (readme_path.exists() and readme_path.read_text(encoding="utf-8") == readme_text)

        new_icon_rels = {rel for rel in managed_asset_rels if _is_safe_cleanup_rel(rel)}
        obsolete_rels = sorted(prev_managed_icons - new_icon_rels)

        all_managed = ["README.md", MANIFEST_REL] + managed_asset_rels
        # Only update .cache when live contribution data was fully verified
        _commit_staged_outputs(
            staging_dir=staging_dir,
            target_dir=target_dir,
            managed_rels=all_managed,
            obsolete_rels=obsolete_rels,
            cache_payload=data if (fetched_live and not contributions_preserved) else None,
        )

    return {
        "readme_path": str(target_dir / "README.md"),
        "readme_changed": readme_changed,
        "svg_count": len(asset_result["files"]),
        "obsolete_removed": obsolete_rels,
        "contributions_preserved": contributions_preserved,
        "stats": stats,
        "classified": classified,
    }


def _validate_existing(repo_root: Path) -> int:
    profile = json.loads((repo_root / "profile.json").read_text(encoding="utf-8"))
    projects = json.loads((repo_root / "projects.json").read_text(encoding="utf-8"))
    errors = validate_profile_config(profile) + validate_projects_config(projects)

    readme_path = repo_root / "README.md"
    if readme_path.exists():
        errors.extend(
            validate_readme_output(readme_path.read_text(encoding="utf-8"), repo_root, profile=profile)
        )
    else:
        errors.append("README.md does not exist yet.")

    for svg_file in sorted((repo_root / "assets").rglob("*.svg")):
        errors.extend(validate_svg_file(svg_file))

    if errors:
        print("VALIDATION FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1
    print("VALIDATION PASSED: configs, README.md, and all SVG assets are valid.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Div-1414 GitHub Profile README.")
    parser.add_argument("--offline", action="store_true", help="Use verified cached snapshot instead of GitHub API.")
    parser.add_argument("--snapshot", type=Path, default=None, help="Path to a GitHub snapshot JSON file.")
    parser.add_argument("--output-dir", type=Path, default=None, help="Directory to write generated README and assets.")
    parser.add_argument("--validate-only", action="store_true", help="Validate existing files without regenerating.")
    args = parser.parse_args()

    if args.validate_only:
        return _validate_existing(REPO_ROOT)

    try:
        result = generate_profile(
            repo_root=REPO_ROOT,
            output_dir=args.output_dir,
            snapshot_path=args.snapshot,
            offline=args.offline,
        )
    except (ValidationError, GitHubFetchError) as exc:
        print("[ERROR] Refresh aborted — previous README, SVGs, manifest, and snapshot were kept intact.", file=sys.stderr)
        print(f"        Reason: {exc}", file=sys.stderr)
        return 1

    stats = result["stats"]
    contrib_state = "preserved" if result.get("contributions_preserved") else stats["contribution_source"]
    print(
        f"[OK] Generated {result['readme_path']} (changed={result['readme_changed']}, "
        f"svgs={result['svg_count']}, obsolete_removed={len(result['obsolete_removed'])})"
    )
    print(
        f"     Public repos: {stats['public_repos']} | Portfolio: {stats['selected_portfolio_projects']} "
        f"(Data Analytics: {stats['data_analytics_projects']}, Web Apps: {stats['web_applications']}) | "
        f"Stars: {stats['total_stars']} | Followers: {stats['followers']} | "
        f"Contributions (1y): {stats['total_contributions']} ({contrib_state})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
