# Monash Study Kit

[![Type](https://img.shields.io/badge/Type-MCP_server_%2B_CLI-2563eb?style=for-the-badge)](#what-it-does)
[![Tech](https://img.shields.io/badge/Tech-Python_%C2%B7_MCP_%C2%B7_Local--first-7c3aed?style=for-the-badge)](#development)
[![Release](https://img.shields.io/github/v/release/Waldo0926/monash-study-kit?style=for-the-badge&label=Release&color=16a34a)](https://github.com/Waldo0926/monash-study-kit/releases)
[![PyPI](https://img.shields.io/pypi/v/monash-study-kit?style=for-the-badge&label=PyPI&color=0ea5e9)](https://pypi.org/project/monash-study-kit/)
[![License](https://img.shields.io/badge/License-MIT-16a34a?style=for-the-badge)](LICENSE)
[![Moodle/Ed read-only](https://img.shields.io/badge/Moodle%20%2F%20Ed-read--only-475569?style=for-the-badge)](#privacy-and-security)
[![Docs](https://img.shields.io/badge/Docs-docs.sxwen.com-1e5eff?style=for-the-badge)](https://docs.sxwen.com/study-kit/)

[![CI](https://github.com/Waldo0926/monash-study-kit/actions/workflows/test.yml/badge.svg)](https://github.com/Waldo0926/monash-study-kit/actions/workflows/test.yml) [![Monash Study Kit MCP server quality badge on Glama](https://glama.ai/mcp/servers/Waldo0926/monash-study-kit/badges/score.svg)](https://glama.ai/mcp/servers/Waldo0926/monash-study-kit)

**English** · [中文](README.zh-CN.md)

Local-first **MCP server and CLI** that connects Monash **Moodle**, **Ed Discussion**, and optional **OnTrack / Doubtfire** to Claude Desktop, Claude Code, Codex, Cursor, VS Code, Windsurf, Gemini CLI, and Hermes Agent.

> Complete setup walkthroughs, CLI reference, troubleshooting, and ChatGPT/remote guides live at **[docs.sxwen.com/study-kit](https://docs.sxwen.com/study-kit/)**.

<table>
<tr>
<td colspan="2"><img src="docs/screenshots/panel-my-en.png" alt="My study panel: classes, assignments, exams and results"></td>
</tr>
<tr>
<td width="50%"><img src="docs/screenshots/panel-todo-en.png" alt="Study Kit to-do panel"></td>
<td width="50%"><img src="docs/screenshots/ask-assignment-en.png" alt="Assignment requirements and sources"><br><br><img src="docs/screenshots/ask-topic-en.png" alt="Slide and recording search"></td>
</tr>
<tr>
<td><img src="docs/screenshots/ask-ed-en.png" alt="Staff replies on Ed"></td>
<td><img src="docs/screenshots/panel-quiz-en.png" alt="Interactive quiz panel"></td>
</tr>
</table>

<sub>Synthetic course data rendered by Study Kit's built-in MCP Apps panels.</sub>

## Installation

Ask an agent with terminal access (Claude Code, Codex, Cursor, Gemini CLI):

```text
Install Monash Study Kit for me. The steps are here: https://docs.sxwen.com/agents/study-kit.md
```

Or install manually with [`uv`](https://docs.astral.sh/uv/):

```bash
# macOS / Linux
uv tool install monash-study-kit
monash setup
```

```powershell
# Windows (PowerShell)
uv tool install monash-study-kit
monash setup
```

One-line installer scripts (install `uv`, `monash-study-kit`, and launch `monash setup`):

- **macOS**: `curl -LsSf https://docs.sxwen.com/study-kit/install.sh | sh`
- **Windows**: `powershell -ExecutionPolicy ByPass -c "irm https://docs.sxwen.com/study-kit/install.ps1 | iex"`

For client connection commands (`monash connect`), Windows/Linux caveats, and updating (`monash update` / `monash keepalive install`), see the [Installation & Setup Guide](https://docs.sxwen.com/study-kit/install/).

## What It Does

| Area | Highlights | Docs |
| --- | --- | --- |
| Moodle & Ed sync | Local-first sync into structured unit/week folders (`MONASH_KIT_HOME`), background keepalive, change feed (`monash changes`), selective file filtering (`monash skipped`) | [Materials & Sync](https://docs.sxwen.com/study-kit/materials/) |
| Full-text search & Context Packs | SQLite FTS5 search across PDFs, Office files, transcripts, and Ed lessons (`monash grep`), plus layered token-budgeted XML context packs (`monash pack` / `get_unit_context_pack`) | [Commands & Prompts](https://docs.sxwen.com/study-kit/commands/) |
| Semester view & Export | Combined weekly Moodle/Ed/OnTrack schedule with optional private `.ics` snapshot (`monash semester`), single-unit Markdown/PDF course packages (`monash export`), local library browser (`monash library`) | [CLI Reference](https://docs.sxwen.com/study-kit/cli/) |
| Allocate+ & WES (opt-in) | Weekly classes with room and teacher (`monash allocate`, both years around New Year), marks, WAM and GPA (`monash wes`). Read-only, kept on this computer, not available to remote clients | `monash allocate --help` |
| My study page | Classes, assignments, exams, results and CGPA on one page, as a panel in the AI app or in the browser. Needs Allocate+ or WES for the panel | `monash my` |
| OnTrack / Doubtfire (opt-in) | Pure-Python client sharing Study Kit's browser profile, task snapshots, task-sheet PDF extraction, unread chat tracking, and confirmation-gated write commands | [OnTrack Guide](https://docs.sxwen.com/study-kit/ontrack/) |
| Recordings, Mail & Attendance (opt-in) | `[media]` local transcription (`faster-whisper` / `yt-dlp`), `[gmail]` and `[attendance]` extras with explicit two-step preview confirmation before any side effect | [Mail, Attendance & Media](https://docs.sxwen.com/study-kit/mail-attendance/) |
| Remote MCP (self-hosted) | Single-user OAuth 2.1 + PKCE HTTPS server with per-client scopes for ChatGPT or web clients | [Remote Mode](https://docs.sxwen.com/study-kit/remote/) |

Built for Monash Malaysia (`UTC+8`); Australian campuses also work (set `monash config timezone Australia/Melbourne`).

## Privacy and Security

- **Local by default**: Cookies, tokens, synced course files, and SQLite indexes stay under `MONASH_KIT_HOME` on your machine (`0600`/`0700` on macOS/Linux). See [`PRIVACY.md`](PRIVACY.md).
- **Read-only Moodle & Ed**: Never submits Moodle quizzes/assignments or posts to Ed ([ADR 0002](docs/adr/0002-read-only-public-package.md)), and wraps third-party forum/mail text in escaped `<untrusted_content>` tags.
- **Explicit write gates**: Optional Gmail drafts/labels, attendance check-in, and OnTrack comments/status changes require two-step preview confirmation ([ADR 0004](docs/adr/0004-confirmed-mail-and-attendance-actions.md)).
- **Threat model & verification**: Documented in [`docs/security.md`](docs/security.md) (including Google Desktop OAuth client scope boundaries) and [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md). Reports: [`SECURITY.md`](SECURITY.md).

## Development

```bash
uv sync
uv run pytest -q
uvx ruff@0.6.9 check src tests scripts
uv run monash --help
```

Rules for contributors live in [`AGENTS.md`](AGENTS.md), [`CONTRIBUTING.md`](CONTRIBUTING.md), [`CHANGELOG.md`](CHANGELOG.md), and [`docs/releasing.md`](docs/releasing.md).

## Acknowledgements

Based on open-source Monash student CLI projects by [bunizao](https://github.com/bunizao):

- [bunizao/moodle-cli](https://github.com/bunizao/moodle-cli) (MIT): Moodle query conventions, browser-session parsing model, and launchd keepalive design ([ADR 0006](docs/adr/0006-system-keepalive-job.md)).
- [bunizao/ontrack-cli](https://github.com/bunizao/ontrack-cli) (MIT): API flow and session model for the pure-Python OnTrack integration.
- [bunizao/edstem-cli](https://github.com/bunizao/edstem-cli) (MIT): related open-source Ed CLI/MCP effort (Study Kit's Ed module evolved from `ed-web` and `ed-digest`).

## License

MIT License. See [`LICENSE`](LICENSE). Independent student-built project, not affiliated with Monash University, Ed, OnTrack/Doubtfire, or Anthropic.
