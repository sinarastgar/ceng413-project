# AI use log

The course allows AI assistants with four rules: I can explain every line,
I keep this log, no secrets go into the chat or the repo, and AI code passes
the same pipeline checks.

| Date | Tool | Task | What I changed or checked | Mistake the AI made |
| --- | --- | --- | --- | --- |
| 2026-12-05 | Claude Code | Read the course slides and the term project brief; wrote PLAN.md | Checked the FR list against the class recording | — |
| 2026-12-08 | Claude Code | Project skeleton: Flask app, `/healthz` and `/readyz`, status rules, unit tests, Dockerfile, CI pipeline, local check script | Ran `./scripts/check.sh` (all gates green) and called the health endpoints | First named the status function `test_status`; pytest would collect it as a test, so it was renamed to `case_status` |
