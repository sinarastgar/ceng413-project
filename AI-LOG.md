# AI use log

The course allows AI assistants with four rules: I can explain every line,
I keep this log, no secrets go into the chat or the repo, and AI code passes
the same pipeline checks.

| Date | Tool | Task | What I changed or checked | Mistake the AI made |
| --- | --- | --- | --- | --- |
| 2026-12-05 | Claude Code | Read the course slides and the term project brief; wrote PLAN.md | Checked the FR list against the class recording | — |
| 2026-12-08 | Claude Code | Project skeleton: Flask app, `/healthz` and `/readyz`, status rules, unit tests, Dockerfile, CI pipeline, local check script | Ran `./scripts/check.sh` (all gates green) and called the health endpoints | First named the status function `test_status`; pytest would collect it as a test, so it was renamed to `case_status` |
| 2026-12-11 | Claude Code | Rotated the GitHub token used by VibeHub | Deleted both old tokens, made a new one (scopes `repo`, `workflow`, 30 days) and pasted it straight into VibeHub | A token was shown in a chat screenshot, so it counted as leaked ("a pushed secret is a burned secret"); it was revoked, not reused. The AI also noticed a trailing space in the pasted token and removed it |
| 2026-12-11 | Claude Code | Database layer (SQLAlchemy, `DATABASE_URL`), CSRF protection, security headers, FR-01 – FR-04 (projects and epics) with tests | Ran all gates: ruff, 30 tests, bandit, pip-audit, detect-secrets | A test still passed a fake PostgreSQL URL; after the database layer it would try to connect, so the test now also sets an in-memory SQLite URL |
