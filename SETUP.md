# Setup & Deployment Guide — Div-1414 Profile README

Follow these steps when you are ready to publish your profile README from **Windows PowerShell**.

---

## 1. Public vs Local-Only Files (Read Before Publishing)

Because `Div-1414/Div-1414` must be a **public** GitHub repository for your profile README to render, **anything you commit will be visible to the public**, including:
- `README.md`, `README.template.md`, `assets/` (including `assets/manifest.json`)
- `profile.json` and `projects.json` — **including any text in blank/hidden fields, overrides, or `note` comments!**
- `scripts/`, `tests/test_profile_automation.py`, `requirements.txt`, `.github/workflows/`, and documentation (`RESEARCH.md`, `SETUP.md`, `CUSTOMIZATION.md`)

**Kept strictly local (excluded by `.gitignore`):**
- `editor/` (your private local Studio Editor)
- `tests/test_editor_local.py` (local editor check)
- `start-editor.bat`, `setup-github.bat`, `publish.ps1`, and `START-HERE.txt` (Windows setup/publishing)
- `.cache/` (local GitHub data snapshot)
- `__pycache__/`, `.env*`, drafts, temporary files, and verification screenshots

Never put secrets, tokens, passwords, or private contact details into `profile.json` or `projects.json`.

---

## 2. Create Your Special Profile Repository

1. Sign in to GitHub as **`Div-1414`**.
2. Click **+** (top right) → **New repository**.
3. Set **Repository name** to **`Div-1414`**.
4. Choose **Public**.
5. Do **not** add a README, `.gitignore`, or license during creation.
6. Click **Create repository** (`https://github.com/Div-1414/Div-1414`).

---

## 3. One-click initial upload

Extract the entire fresh ZIP to its own folder. Keep the old repository backed up; renaming the old GitHub repository is safer than deleting it. Create the empty public repository with the exact name above. 

Open the extracted folder and run `setup-github.bat`. Review your public profile, then type `YES` when prompted. This helper initializes main, configures the exact intended origin, stages only the approved public files, commits and pushes. It refuses a non-empty remote and never force-pushes.

Open `start-editor.bat` for subsequent editing. **Save & Publish** uses your existing Git credentials, and **Refresh from GitHub** retrieves generated assets after Actions completes. Keep the local folder — the editor and launchers are intentionally ignored by Git and won't exist in the public repository.

## 4. GitHub Actions Permissions (Least Privilege)

Both workflows default to **`permissions: contents: read`** at the workflow level and request **`contents: write` only on the single job that pushes generated updates**:
- `Update Profile README` → `test` job runs with `contents: read`; `update-readme` job requests `contents: write` only after `test` passes.
- `Update External Contribution Snake (Optional)` → `check-mode` job runs with `contents: read`; `generate-snake` only runs when `theme.snake_source` is `"platane_snk"`.

You do **not** need to enable write permissions for all workflows across the repository. Only check *Settings → Actions → General → Workflow permissions* if a repository or organization policy explicitly blocks workflows from using job-scoped `contents: write`.

---

## 5. How Refreshes Work

The Actions runner retries up to four times if main advances while it is generating; each attempt fetches the newest main, retests and regenerates. The local publisher retries up to five times for push races. True merge conflicts, network failures and authentication failures stop safely for review. No existing automation is disabled.

- **Inside `Div-1414/Div-1414`:** Pushes to `profile.json`, `projects.json`, `README.template.md`, `scripts/**`, `tests/**`, `requirements.txt`, or `.github/workflows/update-profile.yml` trigger an immediate refresh.
- **Inside your OTHER repositories** (e.g. creating `FITbuddy`, adding a topic, pushing code, or archiving a repo): GitHub does **not** automatically trigger another repo's workflow. Those changes are picked up on the **6-hour scheduled run** (`0 */6 * * *`) or when you run **Update Profile README → Run workflow** manually in the Actions tab.
- **GitHub Docs note on schedules & loops:**
  - Scheduled workflows on public repositories are automatically disabled after **60 days with no manual commits** (automated bot commits do not reset that timer). Re-enable them in the Actions tab if ever paused.
  - Pushes created with `GITHUB_TOKEN` do **not** trigger other workflows automatically; `[skip ci]` provides an extra safeguard.
  - Fresh Actions runners have no `.cache/`; if live data retrieval or verification fails, the job exits non-zero **before committing**, preserving your last published README and SVGs.

---

## 6. Optional: Activating `Platane/snk` (Without Broken Links)

Local CSS-animated contribution snake (`assets/animations/snake-light.svg` / `snake-dark.svg`) is the **default** and requires no extra branch.

If you later want to switch to `Platane/snk`:
1. Set `"snake_source": "platane_snk"` in `profile.json` and commit it.
2. First run **Actions → Update External Contribution Snake (Optional) → Run workflow** so the `output` branch and both `github-snake.svg` / `github-snake-dark.svg` files exist.
3. Confirm the `output` branch URLs load in a browser, then run **Update Profile README → Run workflow** to switch the README links safely.

---

## 7. Local Commands

```powershell
cd "C:\path\to\Aurum-Portfolio"

# Live refresh (fetches GitHub data, stages & validates in temp dir, atomically updates)
python scripts/generate_readme.py

# Offline rebuild after a successful live run has created a verified cache
python scripts/generate_readme.py --offline

# Standalone validation of configs, SVGs, and README.md
python scripts/generate_readme.py --validate-only

# Public CI test suite
python -m unittest tests.test_profile_automation -v

# Optional local editor check
python -m unittest tests.test_editor_local -v
```
