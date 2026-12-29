# Customization Guide — Div-1414 Profile README

Everything is controlled by `profile.json` and `projects.json` — or locally via `start-editor.bat`.

> **Privacy Reminder:** `profile.json` and `projects.json` are committed to your **public** profile repository. Anything placed in them — including blanked/hidden fields or `note` fields — becomes public. Keep `editor/` local only (it is listed in `.gitignore`).

---

## 1. Quick Guide: Updating Your Skills

Edit `skills.categories` in `profile.json` (or use Aurum Studio):

```json
{
  "id": "data-visualization",
  "name": "Data Visualization",
  "visible": true,
  "items": [
    { "name": "Power BI", "icon": "powerbi" }
  ]
}
```

- Your starting profile retains Microsoft Excel and Tableau Prep under Data Analytics, and Tableau under Data Visualization.
- **Empty categories** (`items: []`) are automatically hidden on the public README.
- **Unique icon slugs:** Skills like `C`, `C++`, and `C#` automatically generate distinct, stable filenames (`skill-c-*`, `skill-cpp-*`, `skill-csharp-*`).
- **Moving a skill** (e.g., once you finish Tableau): move its entry from `currently-learning` to `data-visualization`, click **Save & Publish**, and let Actions regenerate the assets.

---

## 2. Quick Guide: Adding the Right Topic to Your Next Repository

1. Open your new public repository on GitHub (e.g., `FITbuddy` or a new analytics dashboard).
2. Click the gear icon next to **About**.
3. Add the appropriate topic:
   - **`data-analytics`** → listed under **Data Analytics Projects** (takes priority if both category topics are set).
   - **`web-app`** or **`web-development`** → listed under **Web Applications** (with the AI-assistance disclosure above the list).
   - **`featured`** → moves the repository to the top of its category (order only — still displays only the repository name).
   - **`portfolio-hide`** → completely excludes the repository (highest priority).
4. Click **Save changes**.
5. The repository appears automatically on the next **6-hour scheduled run** or when you click **Update Profile README → Run workflow** manually.

Repositories without a category topic or manual override in `projects.json` stay excluded. Forks, archived repos, disabled repos, private repos, and `Div-1414/Div-1414` are always excluded.

---

## 3. Using Aurum Studio

1. Double-click `start-editor.bat` in the extracted repository folder. The editor is private and runs only on your own computer.
2. Edit Identity, Skills, Links, Sections or Theme. The hero, text and skill previews update immediately; statistics, contribution assets and project lists use the last generated files.
3. Choose **Save & Publish** to validate, back up, commit, synchronize and push `profile.json`. No force push or automatic conflict resolution is used.
4. Wait for **Update Profile README** to finish in GitHub Actions, then choose **Refresh from GitHub**. It only fast-forwards a clean local branch; it never publishes a browser draft.
5. Import/Export JSON remains available for backing up drafts. Imported files are validated before replacing your draft.
6. The reduced-motion preview option pauses inline animations. Generated SVGs also respect the operating system's reduced-motion preference.

## 4. Personal Details, Links & Theme

- Leave unknown fields in `personal_info` or `social_links` as `""` — empty fields stay hidden on the rendered README.
- Note: Do **not** store private data in empty/hidden fields inside `profile.json` if you publish the file.
- Choose Aurum Orbit (default), Ember Studio, Ivory & Brass, or one of the original accent presets; or adjust the six-digit hex colors in `theme`. Keep `"snake_source": "local"` unless you opt in to the `Platane/snk` workflow (see `SETUP.md`).
