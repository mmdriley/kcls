# Project: KCLS

## Workflow
- Do not commit or push changes (pushes to `main` auto-deploy via `.github/workflows/deploy.yml`). Stage changes and ask the user to review them.
- Keep the app runnable and testable locally rather than coupling functionality solely to Cloud Functions.

## Python
- Target Python 3.12+ (matches the Cloud Functions runtime).
- Follow the Google Python style guide.
- Annotate cross-module interfaces fully; omit local annotations where they can reasonably be inferred.
- Before finishing changes, run:
  - `pipenv run ruff format`
  - `pipenv run ruff check`
  - `pipenv run ty check`
- Manage dependencies in `Pipfile` (kept sorted) and `Pipfile.lock`; do not commit `requirements.txt` (generated at deploy time).

## CSS
- Avoid inline CSS styles; put CSS in standalone files under `static/`.
- Prefer semantic class names over `nth-child` with a constant index.
