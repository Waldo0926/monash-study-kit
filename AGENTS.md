# AGENTS.md

Repository rules for human and AI contributors working on `monash-study-kit`. This package handles student credentials (Moodle, Ed, OnTrack, optional Gmail/attendance), local course libraries, and optional remote MCP endpoints, so changes must strictly preserve read-only boundaries, confirmation gates, privacy, and cross-platform packaging reliability.

## Do not

- **Do not break the Moodle / Ed read-only boundary (ADR 0002).** Tools for Moodle and Ed must never submit assignments, attempt quizzes, post messages, or mutate upstream state.
- **Do not bypass two-step confirmation for optional write actions (ADR 0004).** Gmail sending, attendance check-in, and opt-in OnTrack write operations (`ontrack_prepare_action`, `set`, `submit`, `chat-send`) must remain opt-in and require an explicit preview + user confirmation. Never execute a state-changing action solely from an AI-generated confirmation flag. OnTrack file submission remains terminal/website-only.
- **Do not expand existing remote MCP client scopes silently.** Upgrading the server must not grant legacy paired clients Gmail, attendance, or OnTrack write permissions automatically.
- **Do not leak personal data or secrets into tests, docs, or diagnostics.** Test fixtures, screenshots, and `monash doctor` output must never contain real student names, student IDs, emails, cookies, session tokens, calendar URLs, or private course materials.
- **Do not mix personal submissions into the shared course library.** Submission caches stay outside the course library, search index, and exports; materials-only profiles must not read personal submissions or grades.
- **Do not make tests hit live networks.** Every test uses trimmed, scrubbed synthetic HTML/JSON fixtures.

## Do

- **Keep one shared core package (ADR 0001).** Local CLI, local MCP (`mcp_server.py`), and optional remote MCP (`remote.py`) share the same core logic in `src/monash_study_kit/`.
- **Respect cross-platform paths and locks.** Sync operations (`monash sync`, `monash export --sync`, `monash skipped --get`) must share the same sync lock, use atomic writes for state/cache files, and sanitize Windows-reserved filenames (`CON`, `NUL`, `AUX`, etc.).
- **Bump `__version__` whenever `src/` changes.** Update `src/monash_study_kit/__init__.py` (patch for fix, minor for feature) and record the release entry in `CHANGELOG.md`. CI (`version-bump`) enforces this on every PR that touches `src/`.
- **Record major design shifts as ADRs.** Add a short numbered record under `docs/adr/` and update `docs/adr/README.md`.

## Testing & verification

```bash
uv sync
uv run pytest -q
uvx ruff@0.6.9 check src tests
uv run --with mypy==2.4.1 python scripts/mypy_ratchet.py   # no new type errors; --update after fixing some
uv build && uv run --no-project scripts/check_dist.py dist "$(sed -n 's/^__version__ = "\(.*\)"/\1/p' src/monash_study_kit/__init__.py)"
```

- When experimenting locally, set `MONASH_KIT_HOME` to an empty directory so you do not touch your real student data folder.
- CI (`.github/workflows/test.yml`) runs tests on Linux, macOS, and Windows across Python 3.10 and 3.13, checks `ruff`, runs mypy with a no-new-errors baseline (`scripts/mypy_ratchet.py`, `mypy-baseline.json`), builds wheels, and runs `scripts/smoke_test.py` in a clean venv.

## Project-status synchronization

- Treat GitHub Issues (`priority:P0`–`P3`, `area:*`) as the executable backlog. `TODO.md` is the prioritized summary and must link to Issues rather than drifting into an independent list.
- When a PR changes user-visible CLI/MCP capabilities, security posture, or backlog state, update `README.md`, `README.zh-CN.md`, `TODO.md`, `docs/ARCHITECTURE.md`, and `CHANGELOG.md` (when `src/` changes) in the same PR.
- Never check off items in `docs/SECURITY-REVIEW-1.5-SCOPE.md` without recording actual test commands, environment, and commit/version evidence. Never report skipped tests as passed.
- Keep private deployment hosts, internal paths, and personal operational notes strictly outside this public repository.

## Conventions

- Code comments and CLI user-facing strings follow each file's existing language (Chinese in CLI/comments, English docs with `README.zh-CN.md`).
- Releases are cut strictly from signed/tagged versions via `.github/workflows/release.yml` (ADR 0003; see `docs/releasing.md`).
