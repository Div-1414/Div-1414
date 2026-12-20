"""Generate self-contained, theme-paired, mobile-legible animated SVG assets.

Design System: "Meridian Precision" (Executive Analytics Aesthetic)
- Light & dark SVGs matching GitHub Primer canvases (#FFFFFF / #0D1117).
- Sized for strong mobile legibility at 360px/390px widths (compact viewBoxes,
  2x3 KPI grid, vertically stacked calendar & trend panels, larger type).
- Pure CSS @keyframes animations with full @media (prefers-reduced-motion: reduce).
- Unique, stable, order-independent skill icon filenames (C, C++, C# never collide).
- Decorative banner artwork carries no misleading "LIVE" measurement labels.
"""

from __future__ import annotations

import hashlib
import html
import re
from datetime import datetime
from pathlib import Path
from typing import Any

FONT_SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
FONT_MONO = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, monospace"

THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "canvas": "#FFFFFF",
        "bg": "#FFFFFF",
        "surface": "#F6F8FA",
        "border": "#D0D7DE",
        "border_soft": "#E5E9F0",
        "text": "#1F2328",
        "text_muted": "#59636E",
        "text_subtle": "#6E7781",
        "grid": "#E2E8F0",
        "primary": "#2563EB",
        "secondary": "#0891B2",
        "emerald": "#059669",
        "indigo": "#4F46E5",
        "heat": ["#EBEDF0", "#A7F3D0", "#34D399", "#059669", "#065F46"],
        "pill_bg": "#F6F8FA",
        "pill_border": "#D0D7DE",
        "badge_bg": "#EFF6FF",
        "badge_border": "#BFDBFE",
        "badge_text": "#1D4ED8",
        "snake_head": "#2563EB",
        "snake_body": ["#3B82F6", "#0EA5E9", "#06B6D4", "#10B981", "#34D399"],
    },
    "dark": {
        "canvas": "#0D1117",
        "bg": "#0D1117",
        "surface": "#161B22",
        "border": "#30363D",
        "border_soft": "#21262D",
        "text": "#E6EDF3",
        "text_muted": "#8B949E",
        "text_subtle": "#6E7681",
        "grid": "#21262D",
        "primary": "#3B82F6",
        "secondary": "#22D3EE",
        "emerald": "#10B981",
        "indigo": "#818CF8",
        "heat": ["#161B22", "#064E3B", "#047857", "#10B981", "#34D399"],
        "pill_bg": "#161B22",
        "pill_border": "#30363D",
        "badge_bg": "#0F1E36",
        "badge_border": "#1E3A5F",
        "badge_text": "#60A5FA",
        "snake_head": "#22D3EE",
        "snake_body": ["#38BDF8", "#3B82F6", "#6366F1", "#10B981", "#059669"],
    },
}

LANGUAGE_COLORS: dict[str, str] = {
    "Python": "#3572A5",
    "JavaScript": "#F1E05A",
    "TypeScript": "#3178C6",
    "SQL": "#E38C00",
    "HTML": "#E34C26",
    "CSS": "#563D7C",
    "Jupyter Notebook": "#DA5B0B",
    "R": "#198CE7",
    "Shell": "#89E051",
    "Dockerfile": "#384D54",
    "Procfile": "#3B2F63",
    "C": "#555555",
    "C++": "#F34B7D",
    "C#": "#178600",
    "Other": "#8B949E",
}

SKILL_CATALOG: dict[str, dict[str, str]] = {
    "excel": {"color": "#107C41", "glyph": "X", "label": "Microsoft Excel"},
    "microsoft-excel": {"color": "#107C41", "glyph": "X", "label": "Microsoft Excel"},
    "tableau": {"color": "#E97627", "glyph": "Tb", "label": "Tableau"},
    "powerbi": {"color": "#D9A404", "glyph": "BI", "label": "Power BI"},
    "power-bi": {"color": "#D9A404", "glyph": "BI", "label": "Power BI"},
    "sql": {"color": "#2563EB", "glyph": "SQ", "label": "SQL"},
    "python": {"color": "#3776AB", "glyph": "Py", "label": "Python"},
    "pandas": {"color": "#4F46E5", "glyph": "Pd", "label": "Pandas"},
    "numpy": {"color": "#0EA5E9", "glyph": "Np", "label": "NumPy"},
    "matplotlib": {"color": "#11557C", "glyph": "Mp", "label": "Matplotlib"},
    "seaborn": {"color": "#4C72B0", "glyph": "Sb", "label": "Seaborn"},
    "mysql": {"color": "#00758F", "glyph": "My", "label": "MySQL"},
    "postgresql": {"color": "#336791", "glyph": "Pg", "label": "PostgreSQL"},
    "jupyter": {"color": "#F37626", "glyph": "Jp", "label": "Jupyter Notebook"},
    "git": {"color": "#F05032", "glyph": "Gt", "label": "Git"},
    "github": {"color": "#6E7681", "glyph": "GH", "label": "GitHub"},
    "vscode": {"color": "#007ACC", "glyph": "VS", "label": "VS Code"},
    "html": {"color": "#E34F26", "glyph": "H5", "label": "HTML"},
    "css": {"color": "#264DE4", "glyph": "C3", "label": "CSS"},
    "javascript": {"color": "#D9B310", "glyph": "JS", "label": "JavaScript"},
    "django": {"color": "#0C4B33", "glyph": "Dj", "label": "Django"},
    "react": {"color": "#0891B2", "glyph": "Re", "label": "React"},
    "supabase": {"color": "#059669", "glyph": "Sb", "label": "Supabase"},
    "antigravity": {"color": "#4F46E5", "glyph": "Ag", "label": "Antigravity"},
    "chatgpt": {"color": "#10A37F", "glyph": "AI", "label": "ChatGPT"},
    "gemini": {"color": "#4285F4", "glyph": "Gm", "label": "Gemini"},
    "r": {"color": "#276DC3", "glyph": "R", "label": "R"},
    "c": {"color": "#555555", "glyph": "C", "label": "C"},
    "cpp": {"color": "#00599C", "glyph": "C+", "label": "C++"},
    "csharp": {"color": "#512BD4", "glyph": "C#", "label": "C#"},
    "fsharp": {"color": "#378BBA", "glyph": "F#", "label": "F#"},
    "looker": {"color": "#4285F4", "glyph": "Lk", "label": "Looker Studio"},
    "scikit-learn": {"color": "#F7931E", "glyph": "Sk", "label": "Scikit-learn"},
    "docker": {"color": "#2496ED", "glyph": "Dk", "label": "Docker"},
}

SOCIAL_CATALOG: dict[str, dict[str, str]] = {
    "github": {"color": "#24292F", "dark_color": "#58A6FF", "glyph": "GH", "label": "GitHub"},
    "linkedin": {"color": "#0A66C2", "dark_color": "#3B82F6", "glyph": "in", "label": "LinkedIn"},
    "email": {"color": "#DC2626", "dark_color": "#F87171", "glyph": "@", "label": "Email"},
    "resume": {"color": "#059669", "dark_color": "#10B981", "glyph": "CV", "label": "Resume"},
    "tableau_public": {"color": "#E97627", "dark_color": "#FB923C", "glyph": "Tb", "label": "Tableau Public"},
    "kaggle": {"color": "#20BEFF", "dark_color": "#22D3EE", "glyph": "K", "label": "Kaggle"},
    "portfolio": {"color": "#4F46E5", "dark_color": "#818CF8", "glyph": "↗", "label": "Portfolio"},
    "other": {"color": "#0891B2", "dark_color": "#22D3EE", "glyph": "↗", "label": "Link"},
}

EXACT_SKILL_SLUGS: dict[str, str] = {
    "c": "c",
    "c++": "cpp",
    "c#": "csharp",
    "f#": "fsharp",
    "node.js": "nodejs",
    "vue.js": "vuejs",
    "next.js": "nextjs",
    ".net": "dotnet",
    "asp.net": "aspnet",
    "objective-c": "objective-c",
    "pl/sql": "pl-sql",
    "t-sql": "t-sql",
}


def esc(value: Any) -> str:
    return html.escape(str(value or ""), quote=True)


def slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", str(text).strip().lower()).strip("-")
    return cleaned or "item"


def slugify_skill(name: str) -> str:
    """Return a unique, stable, order-independent filename slug for a skill name.

    Distinguishes C, C++, C#, F#, Node.js, etc. without order-dependent counters.
    If punctuation outside standard replacements is present, appends a short
    deterministic hash of the exact normalized name to prevent collisions.
    """
    norm = re.sub(r"\s+", " ", str(name).strip().lower())
    if not norm:
        return "skill"
    if norm in EXACT_SKILL_SLUGS:
        return EXACT_SKILL_SLUGS[norm]

    translated = (
        norm.replace("++", "-pp")
        .replace("+", "-plus")
        .replace("#", "-sharp")
        .replace(".", "-dot-")
        .replace("&", "-and-")
        .replace("/", "-")
    )
    base = re.sub(r"[^a-z0-9]+", "-", translated).strip("-") or "skill"
    has_unusual_punct = bool(re.search(r"[^a-z0-9\s\-_]", norm))
    if has_unusual_punct:
        digest = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:6]
        return f"{base}-{digest}"
    return base


def _theme_with_overrides(mode: str, profile: dict[str, Any]) -> dict[str, Any]:
    t = dict(THEMES[mode])
    theme_cfg = profile.get("theme") or {}
    if isinstance(theme_cfg, dict):
        hex_re = re.compile(r"^#[0-9A-Fa-f]{6}$")
        for key, cfg_key in [
            ("primary", f"accent_primary_{mode}"),
            ("secondary", f"accent_secondary_{mode}"),
            ("emerald", f"accent_emerald_{mode}"),
        ]:
            val = str(theme_cfg.get(cfg_key, "")).strip()
            if hex_re.match(val):
                t[key] = val
    return t


def _estimate_text_width(text: str, font_size: float = 13.0) -> float:
    width = 0.0
    for ch in text:
        if ch in "ilI.,:;!|' ":
            width += font_size * 0.34
        elif ch in "mwMW":
            width += font_size * 0.86
        elif ch.isupper():
            width += font_size * 0.68
        else:
            width += font_size * 0.58
    return width


def _estimate_mono_width(text: str, font_size: float = 11.0, letter_spacing: float = 1.0) -> float:
    if not text:
        return 0.0
    # Conservative width across Consolas, SF Mono, Menlo, Liberation Mono, DejaVu Sans Mono
    return len(text) * (font_size * 0.66 + letter_spacing)


def _write_svg(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".svg.tmp")
    tmp.write_text(content.strip() + "\n", encoding="utf-8")
    tmp.replace(path)


def _format_int(num: int) -> str:
    return f"{int(num):,}"


# ---------------------------------------------------------------------------
# 1. Hero Banner SVG (760 x 220) — Mobile-legible, generous badge fit,
#    purely decorative analytics graphic (no "LIVE" claim on fixed curves)
# ---------------------------------------------------------------------------
def build_banner_svg(profile: dict[str, Any], mode: str) -> str:
    t = _theme_with_overrides(mode, profile)
    identity = profile.get("identity") or {}
    full_name = esc(identity.get("full_name") or "Divy Javiya")
    raw_headline = str(identity.get("headline") or "Data Analytics").strip()
    badge_text = f"{raw_headline.upper()} PORTFOLIO"
    raw_taglines = identity.get("banner_taglines") or [
        "Data Analytics & Business Insights",
        "Completed Microsoft Excel · Learning Tableau",
        "Dashboards, Patterns & Problem Solving",
    ]
    taglines = [esc(str(x).strip()) for x in raw_taglines if str(x).strip()][:3]
    if not taglines:
        taglines = ["Data Analytics &amp; Business Insights"]

    raw_sub = str(identity.get("subheadline") or "Information Technology Engineering Student").strip()
    if "·" in raw_sub and _estimate_text_width(raw_sub, 12.0) > 410:
        left_part, right_part = [p.strip() for p in raw_sub.split("·", 1)]
        sub_svg = (
            f'<text x="34" y="176" class="submeta" fill="{t["text_muted"]}">{esc(left_part)}</text>'
            f'<text x="34" y="194" class="submeta" fill="{t["text_muted"]}">{esc(right_part)}</text>'
        )
    else:
        sub_svg = f'<text x="34" y="180" class="submeta" fill="{t["text_muted"]}">{esc(raw_sub)}</text>'

    badge_font_size = 10.5
    badge_ls = 0.8
    badge_text_w = _estimate_mono_width(badge_text, badge_font_size, badge_ls)
    badge_width = int(min(400, max(210, 36 + badge_text_w + 18)))

    tagline_elements = []
    n_tags = len(taglines)
    if n_tags == 1:
        tagline_elements.append(
            f'<text x="34" y="148" class="tagline-static" fill="{t["text"]}">{taglines[0]}</text>'
        )
        tagline_css = ""
    else:
        cycle = n_tags * 4
        tagline_css_lines = []
        for idx, line in enumerate(taglines):
            delay = idx * 4
            cls = f"tag-{idx}"
            tagline_elements.append(
                f'<text x="34" y="148" class="tagline {cls}" fill="{t["text"]}">{line}</text>'
            )
            tagline_css_lines.append(
                f".{cls} {{ opacity: {1 if idx == 0 else 0}; animation: tagCycle {cycle}s ease-in-out {delay}s infinite; }}"
            )
        pct_hold = round(100.0 / n_tags - 4.0, 2)
        pct_out = round(100.0 / n_tags, 2)
        tagline_css = (
            f"@keyframes tagCycle {{"
            f" 0% {{ opacity: 1; transform: translateY(0); }}"
            f" {pct_hold}% {{ opacity: 1; transform: translateY(0); }}"
            f" {pct_out}% {{ opacity: 0; transform: translateY(-4px); }}"
            f" 96% {{ opacity: 0; transform: translateY(4px); }}"
            f" 100% {{ opacity: 1; transform: translateY(0); }}"
            f"}} "
            + " ".join(tagline_css_lines)
        )

    # Decorative panel geometry (x=470..736, purely illustrative)
    grid_lines = []
    for gx in range(478, 736, 36):
        grid_lines.append(f'<line x1="{gx}" y1="30" x2="{gx}" y2="190" stroke="{t["grid"]}" stroke-width="1" opacity="0.55"/>')
    for gy in range(44, 190, 36):
        grid_lines.append(f'<line x1="472" y1="{gy}" x2="736" y2="{gy}" stroke="{t["grid"]}" stroke-width="1" opacity="0.55"/>')

    bar_heights = [20, 34, 26, 46, 38, 58, 48, 70, 62, 82]
    bars = []
    for i, bh in enumerate(bar_heights):
        bx = 482 + i * 25
        by = 182 - bh
        delay = f"{i * 0.14:.2f}s"
        fill_id = "barGradA" if i % 3 != 2 else "barGradB"
        bars.append(
            f'<rect x="{bx}" y="{by}" width="11" height="{bh}" rx="3" fill="url(#{fill_id})" '
            f'opacity="0.24" class="bar-pulse" style="animation-delay:{delay}"/>'
        )

    nodes = [(518, 134), (566, 144), (612, 98), (660, 108), (702, 70), (726, 56)]
    nodes_svg = []
    for idx, (nx, ny) in enumerate(nodes):
        delay = f"{idx * 0.45:.2f}s"
        color = t["emerald"] if idx == len(nodes) - 1 else (t["secondary"] if idx % 2 else t["primary"])
        nodes_svg.append(
            f'<g class="node-pulse" style="animation-delay:{delay}">'
            f'<circle cx="{nx}" cy="{ny}" r="7" fill="{color}" opacity="0.2"/>'
            f'<circle cx="{nx}" cy="{ny}" r="3.6" fill="{t["canvas"]}" stroke="{color}" stroke-width="2"/>'
            f'</g>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 220" width="760" height="220" role="img" aria-label="{full_name} — {esc(raw_headline)}">
  <defs>
    <linearGradient id="topBar" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t["primary"]}"/>
      <stop offset="50%" stop-color="{t["secondary"]}"/>
      <stop offset="100%" stop-color="{t["emerald"]}"/>
    </linearGradient>
    <linearGradient id="glowBg" x1="60%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{t["primary"]}" stop-opacity="{'0.08' if mode == 'light' else '0.16'}"/>
      <stop offset="55%" stop-color="{t["secondary"]}" stop-opacity="{'0.05' if mode == 'light' else '0.10'}"/>
      <stop offset="100%" stop-color="{t["emerald"]}" stop-opacity="{'0.07' if mode == 'light' else '0.14'}"/>
    </linearGradient>
    <linearGradient id="lineMain" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t["primary"]}"/>
      <stop offset="55%" stop-color="{t["secondary"]}"/>
      <stop offset="100%" stop-color="{t["emerald"]}"/>
    </linearGradient>
    <linearGradient id="areaFill" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{t["primary"]}" stop-opacity="{'0.20' if mode == 'light' else '0.28'}"/>
      <stop offset="100%" stop-color="{t["secondary"]}" stop-opacity="0.0"/>
    </linearGradient>
    <linearGradient id="barGradA" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{t["primary"]}"/>
      <stop offset="100%" stop-color="{t["secondary"]}" stop-opacity="0.35"/>
    </linearGradient>
    <linearGradient id="barGradB" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{t["emerald"]}"/>
      <stop offset="100%" stop-color="{t["secondary"]}" stop-opacity="0.35"/>
    </linearGradient>
    <clipPath id="frameClip"><rect x="0" y="0" width="760" height="220" rx="14"/></clipPath>
    <clipPath id="chartClip"><rect x="470" y="24" width="268" height="172" rx="10"/></clipPath>
  </defs>
  <style>
    .hero-name {{
      font-family: {FONT_SANS};
      font-size: 42px;
      font-weight: 800;
      letter-spacing: -1.2px;
    }}
    .hero-badge {{
      font-family: {FONT_MONO};
      font-size: {badge_font_size}px;
      font-weight: 700;
      letter-spacing: {badge_ls}px;
    }}
    .tagline, .tagline-static {{
      font-family: {FONT_SANS};
      font-size: 16.5px;
      font-weight: 600;
      letter-spacing: -0.2px;
    }}
    .submeta {{
      font-family: {FONT_SANS};
      font-size: 12.5px;
      font-weight: 400;
    }}
    .dot-accent {{ animation: livePulse 2.6s ease-in-out infinite; }}
    .spline-draw {{ stroke-dasharray: 700; stroke-dashoffset: 0; animation: splineReveal 1.3s ease-out 1 both; }}
    .spline-flow {{ stroke-dasharray: 6 8; animation: dashFlow 9s linear infinite; }}
    .bar-pulse {{ transform-box: fill-box; transform-origin: bottom; animation: barBreathe 4.2s ease-in-out infinite; }}
    .node-pulse {{ animation: nodeGlow 3.6s ease-in-out infinite; }}
    @keyframes livePulse {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.4; }} }}
    @keyframes splineReveal {{ 0% {{ stroke-dashoffset: 700; opacity: 0.5; }} 100% {{ stroke-dashoffset: 0; opacity: 1; }} }}
    @keyframes dashFlow {{ 0% {{ stroke-dashoffset: 0; }} 100% {{ stroke-dashoffset: -56; }} }}
    @keyframes barBreathe {{ 0%, 100% {{ transform: scaleY(1); }} 50% {{ transform: scaleY(0.86); }} }}
    @keyframes nodeGlow {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.65; }} }}
    {tagline_css}
    @media (prefers-reduced-motion: reduce) {{
      .dot-accent, .spline-draw, .spline-flow, .bar-pulse, .node-pulse, .tagline {{ animation: none !important; }}
      .spline-draw {{ stroke-dashoffset: 0 !important; }}
      .tag-0 {{ opacity: 1 !important; transform: none !important; }}
      .tag-1, .tag-2 {{ opacity: 0 !important; }}
    }}
  </style>

  <g clip-path="url(#frameClip)">
    <rect width="760" height="220" fill="{t["surface"]}"/>
    <rect x="440" y="0" width="320" height="220" fill="url(#glowBg)"/>
    <rect x="0" y="0" width="760" height="4" fill="url(#topBar)"/>

    <!-- Purely decorative analytics illustration (no measurement claims) -->
    <g aria-hidden="true">
      <rect x="470" y="24" width="268" height="172" rx="11" fill="{t["canvas"]}" fill-opacity="{'0.76' if mode == 'light' else '0.68'}" stroke="{t["border_soft"]}" stroke-width="1"/>
      <g clip-path="url(#chartClip)">
        {"".join(grid_lines)}
        {"".join(bars)}
        <path d="M474 160 C495 148, 502 134, 518 134 C540 134, 546 144, 566 144 C588 144, 592 98, 612 98 C634 98, 640 108, 660 108 C680 108, 684 70, 702 70 C714 70, 718 60, 726 56 L726 190 L474 190 Z" fill="url(#areaFill)"/>
        <path d="M474 170 C498 164, 508 156, 528 156 C552 156, 558 128, 582 128 C606 128, 612 136, 636 136 C662 136, 672 106, 726 92" fill="none" stroke="{t["secondary"]}" stroke-width="1.6" opacity="0.62" class="spline-flow"/>
        <path d="M474 160 C495 148, 502 134, 518 134 C540 134, 546 144, 566 144 C588 144, 592 98, 612 98 C634 98, 640 108, 660 108 C680 108, 684 70, 702 70 C714 70, 718 60, 726 56" fill="none" stroke="url(#lineMain)" stroke-width="2.6" stroke-linecap="round" class="spline-draw"/>
        {"".join(nodes_svg)}
      </g>
      <circle cx="486" cy="39" r="3" fill="{t["primary"]}" opacity="0.8"/>
      <circle cx="497" cy="39" r="3" fill="{t["secondary"]}" opacity="0.8"/>
      <circle cx="508" cy="39" r="3" fill="{t["emerald"]}" opacity="0.8"/>
    </g>

    <!-- Left Typography Zone -->
    <rect x="34" y="34" width="{badge_width}" height="26" rx="13" fill="{t["badge_bg"]}" stroke="{t["badge_border"]}" stroke-width="1"/>
    <circle cx="50" cy="47" r="3.6" fill="{t["emerald"]}" class="dot-accent"/>
    <text x="61" y="51" class="hero-badge" fill="{t["badge_text"]}">{esc(badge_text)}</text>

    <text x="32" y="108" class="hero-name" fill="{t["text"]}">{full_name}</text>
    <rect x="34" y="118" width="66" height="3.5" rx="2" fill="url(#topBar)"/>

    {"".join(tagline_elements)}
    {sub_svg}
  </g>
  <rect x="0.5" y="0.5" width="759" height="219" rx="13.5" fill="none" stroke="{t["border"]}" stroke-width="1"/>
</svg>'''


# ---------------------------------------------------------------------------
# 2. Portfolio Statistics Card (720 x 264) — 2 rows x 3 cols for mobile clarity
# ---------------------------------------------------------------------------
def build_stats_svg(stats: dict[str, Any], profile: dict[str, Any], mode: str) -> str:
    t = _theme_with_overrides(mode, profile)
    cards = [
        ("PUBLIC REPOS", _format_int(stats["public_repos"]), "All public repositories", t["text_muted"], t["border"]),
        ("PORTFOLIO", _format_int(stats["selected_portfolio_projects"]), "Selected projects", t["primary"], t["primary"]),
        ("DATA ANALYTICS", _format_int(stats["data_analytics_projects"]), "Primary focus", t["emerald"], t["emerald"]),
        ("WEB APPS", _format_int(stats["web_applications"]), "AI-assisted builds", t["secondary"], t["secondary"]),
        ("STARS EARNED", _format_int(stats["total_stars"]), "Public repos total", t["indigo"], t["indigo"]),
        ("FOLLOWERS", _format_int(stats["followers"]), "GitHub network", t["text_muted"], t["border"]),
    ]

    card_w = 224
    card_h = 114
    gap = 12
    start_x = 12
    card_svgs = []
    for i, (label, value, sub, accent, bar_color) in enumerate(cards):
        col = i % 3
        row = i // 3
        cx = start_x + col * (card_w + gap)
        cy = 12 + row * (card_h + gap)
        val_color = accent if i in (1, 2, 3, 4) else t["text"]
        delay = f"{i * 0.06:.2f}s"
        card_svgs.append(
            f'<g class="kpi-card" style="animation-delay:{delay}">'
            f'<rect x="{cx}" y="{cy}" width="{card_w}" height="{card_h}" rx="12" fill="{t["surface"]}" stroke="{t["border"]}" stroke-width="1"/>'
            f'<rect x="{cx + 20}" y="{cy}" width="{card_w - 40}" height="3.5" rx="1.75" fill="{bar_color}" opacity="{'0.92' if i in (1,2,3,4) else '0.45'}"/>'
            f'<text x="{cx + 20}" y="{cy + 32}" class="kpi-label" fill="{t["text_muted"]}">{esc(label)}</text>'
            f'<text x="{cx + 20}" y="{cy + 76}" class="kpi-val" fill="{val_color}">{esc(value)}</text>'
            f'<text x="{cx + 20}" y="{cy + 98}" class="kpi-sub" fill="{t["text_subtle"]}">{esc(sub)}</text>'
            f'</g>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 264" width="720" height="264" role="img" aria-label="Dynamic GitHub portfolio statistics">
  <style>
    .kpi-label {{
      font-family: {FONT_MONO};
      font-size: 13px;
      font-weight: 700;
      letter-spacing: 0.7px;
    }}
    .kpi-val {{
      font-family: {FONT_MONO};
      font-size: 40px;
      font-weight: 800;
      letter-spacing: -1.2px;
    }}
    .kpi-sub {{
      font-family: {FONT_SANS};
      font-size: 12.5px;
      font-weight: 400;
    }}
    .kpi-card {{
      animation: kpiRise 0.45s ease-out both;
    }}
    @keyframes kpiRise {{
      from {{ opacity: 0.95; transform: translateY(3px); }}
      to {{ opacity: 1; transform: translateY(0); }}
    }}
    @media (prefers-reduced-motion: reduce) {{
      .kpi-card {{ animation: none !important; opacity: 1 !important; transform: none !important; }}
    }}
  </style>
  <rect width="720" height="264" fill="{t["canvas"]}"/>
  {"".join(card_svgs)}
</svg>'''


# ---------------------------------------------------------------------------
# 3. Activity Heatmap + Monthly Trend (760 x 398) — Vertically stacked!
# ---------------------------------------------------------------------------
def build_activity_svg(
    stats: dict[str, Any],
    contributions: dict[str, Any],
    profile: dict[str, Any],
    mode: str,
) -> str:
    t = _theme_with_overrides(mode, profile)
    days = sorted(contributions.get("days", []), key=lambda d: d["date"])
    recent_days = days[-371:] if len(days) > 371 else days

    # Top panel: Contribution Calendar (full 736px wide)
    cell_size = 10
    cell_gap = 3
    step = cell_size + cell_gap
    grid_x = 34
    grid_y = 66

    cells_svg = []
    month_labels_svg = []
    seen_months: set[str] = set()
    n_cols = (len(recent_days) + 6) // 7

    for idx, d in enumerate(recent_days):
        col = idx // 7
        row = idx % 7
        x = grid_x + col * step
        y = grid_y + row * step
        level = max(0, min(4, int(d.get("level", 0))))
        cells_svg.append(
            f'<rect x="{x}" y="{y}" width="{cell_size}" height="{cell_size}" rx="2.5" fill="{t["heat"][level]}"/>'
        )
        ym = str(d.get("date", ""))[:7]
        if row == 0 and ym and ym not in seen_months:
            seen_months.add(ym)
            try:
                mlabel = datetime.strptime(ym + "-01", "%Y-%m-%d").strftime("%b")
            except ValueError:
                mlabel = ""
            if mlabel and col < n_cols - 1:
                month_labels_svg.append(
                    f'<text x="{x}" y="{grid_y - 9}" class="axis-txt" fill="{t["text_subtle"]}">{esc(mlabel)}</text>'
                )

    legend_x = 610
    legend_y = 179
    legend_svg = [
        f'<text x="{legend_x - 8}" y="{legend_y + 9}" text-anchor="end" class="axis-txt" fill="{t["text_subtle"]}">Less</text>'
    ]
    for lv, color in enumerate(t["heat"]):
        legend_svg.append(
            f'<rect x="{legend_x + lv * 13}" y="{legend_y}" width="10" height="10" rx="2" fill="{color}"/>'
        )
    legend_svg.append(
        f'<text x="{legend_x + 5 * 13 + 4}" y="{legend_y + 9}" class="axis-txt" fill="{t["text_subtle"]}">More</text>'
    )

    streak_items = [
        ("TOTAL (1Y)", _format_int(stats["total_contributions"])),
        ("ACTIVE DAYS", _format_int(stats["active_days"])),
        ("CURRENT STREAK", f'{stats["current_streak"]}d'),
        ("LONGEST STREAK", f'{stats["longest_streak"]}d'),
    ]
    streak_svg = []
    for i, (s_lbl, s_val) in enumerate(streak_items):
        sx = 34 + i * 140
        streak_svg.append(
            f'<text x="{sx}" y="185" class="mini-k" fill="{t["text_subtle"]}">{esc(s_lbl)}</text>'
            f'<text x="{sx}" y="206" class="mini-v" fill="{t["text"]}">{esc(s_val)}</text>'
        )

    # Bottom panel: 12-Month Activity Trend (full 736px wide)
    monthly = stats.get("monthly_activity") or []
    chart_x, chart_y, chart_w, chart_h = 54, 276, 670, 84
    max_val = max((m["count"] for m in monthly), default=0)
    scale_max = max(max_val, 4)

    guides_svg = []
    for frac in (0.0, 0.5, 1.0):
        gy = chart_y + chart_h - frac * chart_h
        gval = int(round(scale_max * frac))
        guides_svg.append(
            f'<line x1="{chart_x}" y1="{gy:.1f}" x2="{chart_x + chart_w}" y2="{gy:.1f}" stroke="{t["grid"]}" stroke-width="1" stroke-dasharray="3 4"/>'
            f'<text x="{chart_x - 10}" y="{gy + 4:.1f}" text-anchor="end" class="axis-txt" fill="{t["text_subtle"]}">{gval}</text>'
        )

    pts: list[tuple[float, float, dict[str, Any]]] = []
    if monthly:
        step_x = chart_w / max(len(monthly) - 1, 1)
        for i, m in enumerate(monthly):
            px = chart_x + i * step_x
            py = chart_y + chart_h - (m["count"] / scale_max) * chart_h
            pts.append((px, py, m))

    line_d = ""
    area_d = ""
    dots_svg = []
    x_labels = []
    if len(pts) >= 2:
        segs = [f"M{pts[0][0]:.1f} {pts[0][1]:.1f}"]
        for i in range(1, len(pts)):
            x0, y0, _ = pts[i - 1]
            x1, y1, _ = pts[i]
            cx_mid = (x0 + x1) / 2
            segs.append(f"C{cx_mid:.1f} {y0:.1f}, {cx_mid:.1f} {y1:.1f}, {x1:.1f} {y1:.1f}")
        line_d = " ".join(segs)
        base_y = chart_y + chart_h
        area_d = f"{line_d} L{pts[-1][0]:.1f} {base_y:.1f} L{pts[0][0]:.1f} {base_y:.1f} Z"
        for px, py, m in pts:
            x_labels.append(
                f'<text x="{px:.1f}" y="{chart_y + chart_h + 20}" text-anchor="middle" class="axis-txt" fill="{t["text_subtle"]}">{esc(m["label"])}</text>'
            )
            if m["count"] > 0:
                is_peak = m["count"] == max_val and max_val > 0
                r = 5 if is_peak else 3.5
                fill = t["emerald"] if is_peak else t["primary"]
                dots_svg.append(
                    f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{r}" fill="{t["surface"]}" stroke="{fill}" stroke-width="2.2"/>'
                )
    elif len(pts) == 1:
        px, py, m = pts[0]
        dots_svg.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.5" fill="{t["primary"]}"/>')
        x_labels.append(f'<text x="{px:.1f}" y="{chart_y + chart_h + 20}" text-anchor="middle" class="axis-txt" fill="{t["text_subtle"]}">{esc(m["label"])}</text>')

    peak_caption = f"Peak: {max_val} / mo" if max_val > 0 else "No recent peaks"

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 404" width="760" height="404" role="img" aria-label="GitHub contribution heatmap and 12-month activity trend">
  <defs>
    <linearGradient id="sparkLine" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t["primary"]}"/>
      <stop offset="100%" stop-color="{t["emerald"]}"/>
    </linearGradient>
    <linearGradient id="sparkArea" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{t["emerald"]}" stop-opacity="{'0.22' if mode == 'light' else '0.28'}"/>
      <stop offset="100%" stop-color="{t["primary"]}" stop-opacity="0.0"/>
    </linearGradient>
  </defs>
  <style>
    .panel-title {{ font-family: {FONT_SANS}; font-size: 15.5px; font-weight: 700; }}
    .panel-sub {{ font-family: {FONT_SANS}; font-size: 12px; }}
    .axis-txt {{ font-family: {FONT_MONO}; font-size: 11px; }}
    .mini-k {{ font-family: {FONT_MONO}; font-size: 10.5px; font-weight: 700; letter-spacing: 0.6px; }}
    .mini-v {{ font-family: {FONT_MONO}; font-size: 18px; font-weight: 800; }}
    .spark-draw {{ stroke-dasharray: 1200; stroke-dashoffset: 0; animation: drawSpark 0.9s ease-out 1 both; }}
    @keyframes drawSpark {{ from {{ stroke-dashoffset: 1200; opacity: 0.55; }} to {{ stroke-dashoffset: 0; opacity: 1; }} }}
    @media (prefers-reduced-motion: reduce) {{ .spark-draw {{ animation: none !important; stroke-dashoffset: 0 !important; }} }}
  </style>
  <rect width="760" height="404" fill="{t["canvas"]}"/>

  <!-- Top Panel: Contribution Calendar -->
  <rect x="12" y="6" width="736" height="214" rx="14" fill="{t["surface"]}" stroke="{t["border"]}" stroke-width="1"/>
  <text x="34" y="34" class="panel-title" fill="{t["text"]}">Contribution Calendar</text>
  <text x="726" y="34" text-anchor="end" class="panel-sub" fill="{t["text_subtle"]}">Last 12 months</text>
  {"".join(month_labels_svg)}
  {"".join(cells_svg)}
  <line x1="34" y1="166" x2="726" y2="166" stroke="{t["border_soft"]}" stroke-width="1"/>
  {"".join(streak_svg)}
  {"".join(legend_svg)}

  <!-- Bottom Panel: 12-Month Trend -->
  <rect x="12" y="232" width="736" height="164" rx="14" fill="{t["surface"]}" stroke="{t["border"]}" stroke-width="1"/>
  <text x="34" y="259" class="panel-title" fill="{t["text"]}">Monthly Activity Trend</text>
  <text x="726" y="259" text-anchor="end" class="axis-txt" fill="{t["emerald"]}">{esc(peak_caption)}</text>
  {"".join(guides_svg)}
  {f'<path d="{area_d}" fill="url(#sparkArea)"/>' if area_d else ''}
  {f'<path d="{line_d}" fill="none" stroke="url(#sparkLine)" stroke-width="2.8" stroke-linecap="round" class="spark-draw"/>' if line_d else ''}
  {"".join(dots_svg)}
  {"".join(x_labels)}
</svg>'''


# ---------------------------------------------------------------------------
# 4. Language Distribution SVG (760 x 146) — Larger text for mobile clarity
# ---------------------------------------------------------------------------
def build_languages_svg(stats: dict[str, Any], profile: dict[str, Any], mode: str) -> str:
    t = _theme_with_overrides(mode, profile)
    langs = stats.get("languages") or []
    bar_x = 34
    bar_w = 692
    bar_y = 58
    bar_h = 20

    segments_svg = []
    legend_svg = []
    if not langs:
        segments_svg.append(
            f'<rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="10" fill="{t["border_soft"]}"/>'
        )
        legend_svg.append(
            f'<text x="{bar_x}" y="110" class="panel-sub" fill="{t["text_muted"]}">No language data available yet.</text>'
        )
    else:
        cursor = float(bar_x)
        total_pct = sum(float(l["percent"]) for l in langs) or 100.0
        for i, lang in enumerate(langs):
            name = lang["name"]
            pct = float(lang["percent"])
            w = max(4.0, (pct / total_pct) * bar_w)
            if i == len(langs) - 1:
                w = max(0.0, (bar_x + bar_w) - cursor)
            color = LANGUAGE_COLORS.get(name, t["primary"])
            segments_svg.append(
                f'<rect x="{cursor:.1f}" y="{bar_y}" width="{w:.1f}" height="{bar_h}" fill="{color}"/>'
            )
            cursor += w

        lx = bar_x
        ly = 110
        for lang in langs:
            name = lang["name"]
            pct = float(lang["percent"])
            if pct < 0.1:
                continue
            color = LANGUAGE_COLORS.get(name, t["primary"])
            pct_str = f"{pct:.1f}%"
            name_w = _estimate_text_width(name, 13.5)
            pct_w = _estimate_text_width(pct_str, 12.5)
            item_w = int(16 + name_w + 8 + pct_w + 26)
            if lx + item_w > 730 and lx > bar_x:
                lx = bar_x
                ly += 24
            legend_svg.append(
                f'<circle cx="{lx + 5}" cy="{ly - 4}" r="5.5" fill="{color}"/>'
                f'<text x="{lx + 16}" y="{ly}" class="lang-name" fill="{t["text"]}">{esc(name)}</text>'
                f'<text x="{lx + 16 + name_w + 7:.1f}" y="{ly}" class="lang-pct" fill="{t["text_muted"]}">{pct_str}</text>'
            )
            lx += item_w

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 150" width="760" height="150" role="img" aria-label="Programming language distribution across public repositories">
  <defs>
    <clipPath id="langBarClip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="10"/>
    </clipPath>
  </defs>
  <style>
    .panel-title {{ font-family: {FONT_SANS}; font-size: 15.5px; font-weight: 700; }}
    .panel-sub {{ font-family: {FONT_SANS}; font-size: 12px; }}
    .lang-name {{ font-family: {FONT_SANS}; font-size: 13.5px; font-weight: 600; }}
    .lang-pct {{ font-family: {FONT_MONO}; font-size: 12.5px; }}
    .bar-wrap {{ transform-origin: {bar_x}px {bar_y}px; animation: growBar 0.7s cubic-bezier(0.22, 1, 0.36, 1) 1 both; }}
    @keyframes growBar {{ from {{ transform: scaleX(0.94); opacity: 0.94; }} to {{ transform: scaleX(1); opacity: 1; }} }}
    @media (prefers-reduced-motion: reduce) {{ .bar-wrap {{ animation: none !important; transform: none !important; opacity: 1 !important; }} }}
  </style>
  <rect width="760" height="150" fill="{t["canvas"]}"/>
  <rect x="12" y="6" width="736" height="136" rx="14" fill="{t["surface"]}" stroke="{t["border"]}" stroke-width="1"/>
  <text x="34" y="36" class="panel-title" fill="{t["text"]}">Language Distribution</text>
  <text x="726" y="36" text-anchor="end" class="panel-sub" fill="{t["text_subtle"]}">Public non-fork repos</text>
  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="10" fill="{t["border_soft"]}"/>
  <g clip-path="url(#langBarClip)" class="bar-wrap">
    {"".join(segments_svg)}
  </g>
  {"".join(legend_svg)}
</svg>'''


# ---------------------------------------------------------------------------
# 5. Animated Contribution Snake SVG (760 x 146) — Pure CSS, Real Grid Data
# ---------------------------------------------------------------------------
def build_snake_svg(contributions: dict[str, Any], profile: dict[str, Any], mode: str) -> str:
    t = _theme_with_overrides(mode, profile)
    days = sorted(contributions.get("days", []), key=lambda d: d["date"])
    recent = days[-371:] if len(days) > 371 else days

    cols = 53
    rows = 7
    cell = 10
    gap = 3
    step = cell + gap
    grid_w = cols * step - gap
    grid_x = (760 - grid_w) / 2
    grid_y = 38

    cells_svg = []
    for col in range(cols):
        for row in range(rows):
            idx = col * rows + row
            level = int(recent[idx].get("level", 0)) if idx < len(recent) else 0
            level = max(0, min(4, level))
            x = grid_x + col * step
            y = grid_y + row * step
            cells_svg.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell}" height="{cell}" rx="2.5" fill="{t["heat"][level]}"/>'
            )

    path_pts = []
    for row in range(rows):
        y = grid_y + row * step + cell / 2
        x_start = grid_x + cell / 2
        x_end = grid_x + (cols - 1) * step + cell / 2
        if row % 2 == 0:
            path_pts.append((x_start, y))
            path_pts.append((x_end, y))
        else:
            path_pts.append((x_end, y))
            path_pts.append((x_start, y))
    snake_path = "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in path_pts)

    segments = []
    total_dur = 26.0
    body_colors = [t["snake_head"]] + list(t["snake_body"])
    radii = [5.4, 4.8, 4.2, 3.7, 3.2, 2.8]
    for i, (color, r) in enumerate(zip(body_colors, radii)):
        delay = f"-{i * 0.14:.2f}s"
        segments.append(
            f'<circle r="{r}" fill="{color}" opacity="{1.0 - i * 0.11:.2f}" '
            f'class="snake-seg" style="offset-path: path(\'{snake_path}\'); animation-delay: {delay};"/>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 146" width="760" height="146" role="img" aria-label="Animated GitHub contribution snake">
  <style>
    .snake-caption {{
      font-family: {FONT_MONO};
      font-size: 11px;
      font-weight: 700;
      letter-spacing: 0.7px;
    }}
    .snake-seg {{
      offset-rotate: 0deg;
      offset-distance: 0%;
      animation: snakeRun {total_dur}s linear infinite;
    }}
    @keyframes snakeRun {{
      0% {{ offset-distance: 0%; }}
      100% {{ offset-distance: 100%; }}
    }}
    @media (prefers-reduced-motion: reduce) {{
      .snake-seg {{
        animation: none !important;
        offset-distance: 28% !important;
      }}
    }}
  </style>
  <rect width="760" height="146" fill="{t["canvas"]}"/>
  <rect x="12" y="6" width="736" height="134" rx="14" fill="{t["surface"]}" stroke="{t["border"]}" stroke-width="1"/>
  <text x="34" y="27" class="snake-caption" fill="{t["text_subtle"]}">CONTRIBUTION SNAKE</text>
  <text x="726" y="27" text-anchor="end" class="snake-caption" fill="{t["text_subtle"]}">53 WEEKS</text>
  {"".join(cells_svg)}
  <path d="{snake_path}" fill="none" stroke="{t["primary"]}" stroke-width="1" opacity="0.06"/>
  {"".join(reversed(segments))}
</svg>'''


# ---------------------------------------------------------------------------
# 6. Footer Wave SVG (760 x 76)
# ---------------------------------------------------------------------------
def build_footer_svg(profile: dict[str, Any], mode: str) -> str:
    t = _theme_with_overrides(mode, profile)
    full_name = esc((profile.get("identity") or {}).get("full_name") or "Divy Javiya")
    headline = esc((profile.get("identity") or {}).get("headline") or "Data Analytics")

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 76" width="760" height="76" role="img" aria-label="{full_name} footer">
  <defs>
    <linearGradient id="waveGradA" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t["primary"]}" stop-opacity="{'0.14' if mode == 'light' else '0.22'}"/>
      <stop offset="50%" stop-color="{t["secondary"]}" stop-opacity="{'0.16' if mode == 'light' else '0.24'}"/>
      <stop offset="100%" stop-color="{t["emerald"]}" stop-opacity="{'0.14' if mode == 'light' else '0.22'}"/>
    </linearGradient>
    <linearGradient id="waveLine" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t["primary"]}"/>
      <stop offset="50%" stop-color="{t["secondary"]}"/>
      <stop offset="100%" stop-color="{t["emerald"]}"/>
    </linearGradient>
    <clipPath id="footClip"><rect width="760" height="76" rx="12"/></clipPath>
  </defs>
  <style>
    .foot-txt {{ font-family: {FONT_MONO}; font-size: 11px; font-weight: 700; letter-spacing: 0.7px; }}
    .wave-drift {{ animation: waveShift 12s ease-in-out infinite alternate; }}
    @keyframes waveShift {{ from {{ transform: translateX(-18px); }} to {{ transform: translateX(18px); }} }}
    @media (prefers-reduced-motion: reduce) {{ .wave-drift {{ animation: none !important; transform: none !important; }} }}
  </style>
  <g clip-path="url(#footClip)">
    <rect width="760" height="76" fill="{t["surface"]}"/>
    <g class="wave-drift">
      <path d="M-30 52 C120 34, 240 68, 380 50 C520 32, 640 66, 790 46 L790 76 L-30 76 Z" fill="url(#waveGradA)"/>
      <path d="M-30 52 C120 34, 240 68, 380 50 C520 32, 640 66, 790 46" fill="none" stroke="url(#waveLine)" stroke-width="2" opacity="0.6"/>
    </g>
    <text x="380" y="28" text-anchor="middle" class="foot-txt" fill="{t["text_muted"]}">{full_name.upper()} · {headline.upper()}</text>
  </g>
  <rect x="0.5" y="0.5" width="759" height="75" rx="11.5" fill="none" stroke="{t["border"]}" stroke-width="1"/>
</svg>'''


# ---------------------------------------------------------------------------
# 7. Theme-Paired Skill & Social Pill SVGs
# ---------------------------------------------------------------------------
def build_pill_svg(label: str, glyph: str, accent_hex: str, mode: str) -> str:
    t = THEMES[mode]
    safe_label = esc(label)
    safe_glyph = esc(glyph[:2])
    text_w = _estimate_text_width(label, 12.5)
    pill_w = int(max(86, 40 + text_w + 18))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {pill_w} 34" width="{pill_w}" height="34" role="img" aria-label="{safe_label}">
  <rect x="0.5" y="0.5" width="{pill_w - 1}" height="33" rx="8" fill="{t["pill_bg"]}" stroke="{t["pill_border"]}" stroke-width="1"/>
  <rect x="6" y="6" width="22" height="22" rx="6" fill="{accent_hex}" fill-opacity="{'0.14' if mode == 'light' else '0.24'}"/>
  <rect x="6" y="6" width="22" height="22" rx="6" fill="none" stroke="{accent_hex}" stroke-opacity="0.55" stroke-width="1"/>
  <text x="17" y="21" text-anchor="middle" font-family="{FONT_MONO}" font-size="9.5" font-weight="800" fill="{accent_hex if mode == 'light' else t['text']}">{safe_glyph}</text>
  <text x="36" y="21.5" font-family="{FONT_SANS}" font-size="12.5" font-weight="600" fill="{t["text"]}">{safe_label}</text>
</svg>'''


def resolve_skill_meta(item: dict[str, Any]) -> tuple[str, str, str]:
    name = str(item.get("name") or "").strip()
    icon_key = str(item.get("icon") or slugify_skill(name)).strip().lower()
    name_slug = slugify_skill(name)
    meta = SKILL_CATALOG.get(icon_key) or SKILL_CATALOG.get(name_slug)
    if meta:
        return name_slug, meta["glyph"], meta["color"]
    words = [w for w in re.split(r"[\s\-_]+", name) if w]
    if len(words) >= 2:
        glyph = (words[0][0] + words[1][0]).upper()
    else:
        glyph = name[:2].upper() if name else "··"
    return name_slug, glyph, "#2563EB"


def resolve_social_meta(kind: str, custom_label: str = "") -> tuple[str, str, str, str]:
    k = slugify(kind).replace("-", "_")
    meta = SOCIAL_CATALOG.get(k) or SOCIAL_CATALOG["other"]
    label = custom_label.strip() or meta["label"]
    return k.replace("_", "-"), label, meta["glyph"], meta["color"]


# ---------------------------------------------------------------------------
# Master Generator
# ---------------------------------------------------------------------------
def generate_all_assets(
    profile: dict[str, Any],
    stats: dict[str, Any],
    contributions: dict[str, Any] | None,
    output_dir: Path,
    *,
    skip_contribution_assets: bool = False,
) -> dict[str, Any]:
    assets_dir = output_dir / "assets"
    stats_dir = assets_dir / "statistics"
    anim_dir = assets_dir / "animations"
    icons_dir = assets_dir / "icons"

    generated_files: list[Path] = []
    for mode in ("light", "dark"):
        banner_path = assets_dir / f"banner-{mode}.svg"
        _write_svg(banner_path, build_banner_svg(profile, mode))
        generated_files.append(banner_path)

        footer_path = assets_dir / f"footer-{mode}.svg"
        _write_svg(footer_path, build_footer_svg(profile, mode))
        generated_files.append(footer_path)

        kpi_path = stats_dir / f"stats-{mode}.svg"
        _write_svg(kpi_path, build_stats_svg(stats, profile, mode))
        generated_files.append(kpi_path)

        if not skip_contribution_assets and contributions is not None:
            act_path = stats_dir / f"activity-{mode}.svg"
            _write_svg(act_path, build_activity_svg(stats, contributions, profile, mode))
            generated_files.append(act_path)

            snake_path = anim_dir / f"snake-{mode}.svg"
            _write_svg(snake_path, build_snake_svg(contributions, profile, mode))
            generated_files.append(snake_path)

        lang_path = stats_dir / f"languages-{mode}.svg"
        _write_svg(lang_path, build_languages_svg(stats, profile, mode))
        generated_files.append(lang_path)

    skill_refs: dict[str, dict[str, str]] = {}
    skills_cfg = (profile.get("skills") or {}).get("categories") or []
    for cat in skills_cfg:
        if not isinstance(cat, dict):
            continue
        for item in cat.get("items") or []:
            if not isinstance(item, dict) or not str(item.get("name") or "").strip():
                continue
            name = str(item["name"]).strip()
            skill_slug, glyph, color = resolve_skill_meta(item)
            file_slug = f"skill-{skill_slug}"
            for mode in ("light", "dark"):
                pill_color = color
                if mode == "dark" and color.lower() in ("#0c4b33", "#107c41", "#11557c", "#00758f", "#336791"):
                    pill_color = "#34D399" if "4b33" in color.lower() or "7c41" in color.lower() else "#38BDF8"
                p = icons_dir / f"{file_slug}-{mode}.svg"
                _write_svg(p, build_pill_svg(name, glyph, pill_color, mode))
                generated_files.append(p)
            skill_refs[name] = {
                "light": f"assets/icons/{file_slug}-light.svg",
                "dark": f"assets/icons/{file_slug}-dark.svg",
            }

    social_refs: dict[str, dict[str, str]] = {}
    social_cfg = profile.get("social_links") or {}
    for key in ("github", "linkedin", "email", "resume", "tableau_public", "kaggle", "portfolio"):
        val = str(social_cfg.get(key) or "").strip()
        if not val:
            continue
        slug, label, glyph, color = resolve_social_meta(key)
        dark_color = SOCIAL_CATALOG.get(key, SOCIAL_CATALOG["other"])["dark_color"]
        for mode in ("light", "dark"):
            p = icons_dir / f"social-{slug}-{mode}.svg"
            _write_svg(p, build_pill_svg(label, glyph, color if mode == "light" else dark_color, mode))
            generated_files.append(p)
        social_refs[key] = {
            "label": label,
            "light": f"assets/icons/social-{slug}-light.svg",
            "dark": f"assets/icons/social-{slug}-dark.svg",
        }

    for idx, other in enumerate(social_cfg.get("other") or []):
        if not isinstance(other, dict):
            continue
        lbl = str(other.get("label") or "").strip()
        url = str(other.get("url") or "").strip()
        if not lbl or not url:
            continue
        slug = f"other-{slugify_skill(lbl)}"
        for mode in ("light", "dark"):
            p = icons_dir / f"social-{slug}-{mode}.svg"
            c = SOCIAL_CATALOG["other"]["color"] if mode == "light" else SOCIAL_CATALOG["other"]["dark_color"]
            _write_svg(p, build_pill_svg(lbl, "↗", c, mode))
            generated_files.append(p)
        social_refs[f"other:{idx}"] = {
            "label": lbl,
            "light": f"assets/icons/social-{slug}-light.svg",
            "dark": f"assets/icons/social-{slug}-dark.svg",
        }

    return {
        "files": generated_files,
        "skill_refs": skill_refs,
        "social_refs": social_refs,
    }
