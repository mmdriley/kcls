# Project: KCLS

## Workflow
- Make small, self-contained commits for individual logical changes.
- For multi-commit changes, push a feature branch and open a GitHub PR for commit-by-commit review and CI checks; single-commit changes can be reviewed directly in the Review pane.
- Ask the user before pushing to `main` (pushes to `main` auto-deploy via `.github/workflows/deploy.yml`), unless the current task requires observing production behavior.
- Keep the app runnable and testable locally rather than coupling functionality solely to Cloud Functions.
- This project should fit within the GCP free tier. For example, secrets are loaded from GCS rather than Secret Manager.

## Python
- Target Python 3.12+ (matches the Cloud Functions runtime).
- Follow the Google Python style guide.
- Keep type annotations lightweight: annotate cross-module interfaces with simple concrete types, and omit annotations (like `-> None` or locals) that `ty` doesn't require.
- Before finishing changes, run:
  - `pipenv run ruff format`
  - `pipenv run ruff check`
  - `pipenv run ty check`
- Manage dependencies in `Pipfile` (kept sorted) and `Pipfile.lock`; do not commit `requirements.txt` (generated at deploy time).

## CSS
- Avoid inline CSS styles; put CSS in standalone files under `static/`.
- Prefer semantic class names over `nth-child` with a constant index.
