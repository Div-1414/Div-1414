# Design & Architecture Research — Div-1414 GitHub Profile README

> **Project Goal:** Create a modern, executive-grade, automatically updating GitHub Profile README for **Divy Javiya (`Div-1414`)** centered strictly on **Data Analytics**, with zero reliance on fragile third-party stats endpoints, full GitHub light/dark mode support, crisp animations, and zero fake data.

---

## 1. Researched References & Ecosystem Audit (12 Verified Sources)

| # | Resource / Repository | URL | Current Status (2026) | Key Takeaways & Evaluation |
|---|---|---|---|---|
| 1 | **abhisheknaiidu/awesome-github-profile-readme** | https://github.com/abhisheknaiidu/awesome-github-profile-readme | Active / Maintained | Definitive curated gallery across minimalist, dynamic, and creative profiles. Best profiles avoid visual overload and anchor on clear hierarchy in the first 5 seconds. |
| 2 | **rahuldkjain/github-profile-readme-generator** | https://github.com/rahuldkjain/github-profile-readme-generator | Active / Reference | Popular generator blueprint. Good modular sectioning (About → Skills → Projects → Stats → Connect), though default outputs look generic without custom art direction and often include too many badges. |
| 3 | **anuraghazra/github-readme-stats** | https://github.com/anuraghazra/github-readme-stats | **Deprecated upstream** (community fork: `github-stats-extended`) | Original public Vercel instance is no longer actively maintained upstream and suffers intermittent 503/rate-limit issues. **Decision:** Do NOT rely on this external widget; generate self-contained SVG KPI cards locally via Python + GitHub Actions. |
| 4 | **DenverCoder1/readme-typing-svg** | https://github.com/DenverCoder1/readme-typing-svg | Active / Maintained | Strong typewriter-effect SVG generator, useful for animated headlines. **Decision:** Build the typing/reveal cycle natively inside our custom animated hero SVG (`banner-light.svg` / `banner-dark.svg`) so typography, gradients, charts, and `prefers-reduced-motion` stay 100% unified and offline-safe. |
| 5 | **kyechan99/capsule-render** | https://github.com/kyechan99/capsule-render | Active / Maintained | Clean animated SVG headers/waves. **Decision:** Take inspiration from its crisp wave geometry and gradient polish, but craft bespoke analytics-themed hero and footer SVGs featuring subtle grids, spline trendlines, and KPI pulse nodes. |
| 6 | **Platane/snk** (`svg-only@v3`) | https://github.com/Platane/snk | Active / Maintained | Industry-standard GitHub Actions contribution snake animation producing light and dark SVGs on an `output` branch via `crazy-max/ghaction-github-pages@v4`. **Decision:** Include a dedicated `.github/workflows/update-animations.yml` workflow for `Platane/snk/svg-only@v3`, paired with a locally Python-generated animated contribution snake SVG built from real GitHub contribution data so previews and initial loads never break. |
| 7 | **DenverCoder1/github-readme-streak-stats** | https://github.com/DenverCoder1/github-readme-streak-stats | Active / Maintained (`streak-stats.demolab.com` or GitHub Actions) | Clean streak cards, though shared public instances can hit traffic/rate limits. **Decision:** Compute authentic total contributions, active days, current streak, and longest streak directly in Python from GitHub contribution data and render into a cohesive local SVG activity card. |
| 8 | **ashutosh00710/github-readme-activity-graph** | https://github.com/ashutosh00710/github-readme-activity-graph | Active (Cloudflare Worker; legacy Heroku/Cyclic shut down) | Great concept (time-series commit activity line graph) that pairs naturally with a Data Analytics identity. **Decision:** Build our own custom smoothed area-chart sparkline + contribution heatmap SVG directly in Python to match Primer light/dark surfaces with zero third-party rate-limit risk. |
| 9 | **skillicons.dev** | https://skillicons.dev | Active / Maintained | Crisp uniform icon grid (`excel`, `tableau`, `powerbi`, `python`, `sql`, `django`, `react`, `supabase`), though missing standalone Pandas/NumPy icons. **Decision:** Generate custom local theme-aware SVG skill pills (`assets/icons/`) covering all 24 supported technologies (including Pandas, NumPy, Matplotlib, Seaborn, Antigravity, etc.) so there are zero missing icons, zero external CDN dependencies, and consistent visual weight. |
| 10 | **Shields.io & Simple Icons** | https://shields.io / https://simpleicons.org | Active / Maintained | Reliable standard for brand slugs (`microsoftexcel`, `tableau`, `powerbi`, `python`, `pandas`, `numpy`, `django`, `react`, `supabase`). Referenced for accurate brand color palettes and official icon slugs. |
| 11 | **Simon Willison's Self-Updating Profile Pattern** | https://simonwillison.net/2020/Jul/10/self-updating-profile-readme/ | Canonical Architecture | Pioneered template marker comments (`<!-- marker starts -->` / `<!-- marker ends -->`), Python build scripts, scheduled GitHub Actions, and idempotent commits (`git diff --quiet`). **Decision:** Adopt clean template-based generation (`README.template.md` → `README.md`) with atomic validation, concurrency guards, and no-op commit prevention. |
| 12 | **GitHub Primer Design System & Official Markdown Docs** | https://primer.style / https://docs.github.com/en/get-started/writing-on-github | Official Standard | Authoritative color tokens (`#ffffff`/`#0d1117` canvas, `#f6f8fa`/`#161b22` muted surface, `#d0d7de`/`#30363d` border, `#1f2328`/`#e6edf3` text, `#0969da`/`#2f81f7` accent) and official `<picture>` + `<source media="(prefers-color-scheme: dark)">` pattern. **Note:** `#gh-dark-mode-only` / `#gh-light-mode-only` URL fragments are deprecated by GitHub and are NOT used. |

---

## 2. Evaluation Criteria & Scoring Summary

| Design Pattern | Visual Quality | Hierarchy & Readability | Recruiter Friendly | Animation & Polish | Mobile & Accessibility | GitHub Reliability | Maintainability |
|---|---|---|---|---|---|---|---|
| Generic generator dump (20+ badges + random GIFs) | Low | Poor | Weak | Distracting | Poor | Medium | Low |
| Third-party stats cards only (`github-readme-stats` + Heroku graphs) | Medium | Medium | Good | Low | Good | **Low (503/rate limits/deprecation)** | Medium |
| Plain text minimalist only | High | High | Very Good | None | Excellent | Excellent | High |
| **Selected: Self-Contained Executive Analytics System (Python SVG + Primer Tokens + `<picture>`)** | **Very High** | **Very High** | **Excellent** | **Subtle & Purposeful** | **Excellent (`prefers-reduced-motion`)** | **Excellent (100% repo-hosted)** | **Very High (JSON config + Actions)** |

---

## 3. Selected Visual Direction — *"Meridian Precision"*

An original, calm, dashboard-inspired aesthetic tailored specifically for **Data Analytics**:

### Color Palette (WCAG AA+ Contrast, Seamless on GitHub)
| Token | Light Mode (Crisp Analytical Slate) | Dark Mode (Deep Navy Telemetry) | Usage |
|---|---|---|---|
| Canvas Background | `#FFFFFF` | `#0D1117` | Matches GitHub native page canvas seamlessly |
| Card Surface | `#F6F8FA` | `#161B22` | KPI panels, activity cards, subtle pills |
| Card Border | `#D0D7DE` | `#30363D` | Crisp 1px hairlines & grid rules |
| Primary Ink | `#1F2328` | `#E6EDF3` | Headings, hero name, KPI numbers |
| Muted Ink | `#59636E` | `#8B949E` | Labels, metadata, captions |
| Primary Accent | `#2563EB` (Royal Electric Blue) | `#3B82F6` / `#58A6FF` | Primary trendline, active indicators |
| Secondary Accent | `#0891B2` (Cyan Teal) | `#22D3EE` | Secondary spline, data nodes |
| Tertiary Accent | `#059669` (Emerald Signal) | `#10B981` | Positive analytics highlights & contribution scale |
| Subtle Accent | `#4F46E5` (Indigo) | `#818CF8` | Gradient blend & secondary category accents |

### Typography
- **Display & UI:** `-apple-system, BlinkMacSystemFont, "Segoe UI", "Inter", Helvetica, Arial, sans-serif` (renders identically inside GitHub's camo proxy with zero blocked external webfont requests).
- **Telemetry / Indices / Numbers:** `ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace`.

### Motion & Accessibility Principles
- GitHub proxies all README SVGs via `camo.githubusercontent.com`, stripping `<script>`, event handlers, and external font/CSS loads.
- **CSS `@keyframes`** are strictly preferred over SMIL animations because CSS supports `@media (prefers-reduced-motion: reduce)` cleanly — keeping every element legible and complete when animations are disabled.
- All animations are subtle, smooth, and continuous (slow spline stroke reveal, gentle node pulses, smooth bar fill, calm contribution snake traversal, slow wave drift). No flashing, no neon strobes, no distracting loops.

### Strict Identity & Content Guardrails
- Primary identity is **Data Analytics** (`Divy Javiya` — IT Engineering Student pursuing Data Analytics; completed Microsoft Excel; currently learning Tableau).
- Verified skills only initially: **Microsoft Excel** (known) and **Tableau** (currently learning). No fake percentages or unverified tool claims.
- **Data Analytics Projects** (primary) and **Web Applications** (secondary, with AI-assistance disclosure) display **ONLY clickable repository names** — no project descriptions, KPIs, revenue/profit figures, screenshots, badges, or dates.
- Real GitHub data only, automatically discovered, classified by topics, and validated before every commit.

---

## 4. Confirmed Technical Stack
- **Markup:** GitHub Flavored Markdown + supported HTML (`<picture>`, `<source>`, `<img>`, `<p>`, `<a>`, `<div>`, `<sub>`, `<sup>`, `<hr>`) — zero JS/CSS inside `README.md`.
- **Visual Assets:** Self-contained animated SVGs generated by Python (zero third-party runtime dependencies).
- **Automation:** Python 3.11+ standard library (with `PyYAML` only for tests) + GitHub Actions (`update-profile.yml` every 6 hours + `update-animations.yml` for `Platane/snk/svg-only@v3`).
- **Configuration:** Human-friendly `profile.json` + `projects.json` + separate local browser editor (`editor/index.html`) for live light/dark/mobile/reduced-motion preview.
