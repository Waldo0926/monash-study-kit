# Monash Study Kit

[![类型](https://img.shields.io/badge/%E7%B1%BB%E5%9E%8B-MCP_%E6%9C%8D%E5%8A%A1_%2B_CLI-2563eb?style=for-the-badge)](#主要功能)
[![技术](https://img.shields.io/badge/%E6%8A%80%E6%9C%AF-Python_%C2%B7_MCP_%C2%B7_%E6%9C%AC%E5%9C%B0%E4%BC%98%E5%85%88-7c3aed?style=for-the-badge)](#开发)
[![版本](https://img.shields.io/github/v/release/Waldo0926/monash-study-kit?style=for-the-badge&label=%E7%89%88%E6%9C%AC&color=16a34a)](https://github.com/Waldo0926/monash-study-kit/releases)
[![PyPI](https://img.shields.io/pypi/v/monash-study-kit?style=for-the-badge&label=PyPI&color=0ea5e9)](https://pypi.org/project/monash-study-kit/)
[![许可证](https://img.shields.io/badge/%E8%AE%B8%E5%8F%AF%E8%AF%81-MIT-16a34a?style=for-the-badge)](LICENSE)
[![Moodle和Ed只读](https://img.shields.io/badge/Moodle%2FEd-%E5%8F%AA%E8%AF%BB-475569?style=for-the-badge)](#隐私和安全)
[![文档](https://img.shields.io/badge/%E6%96%87%E6%A1%A3-docs.sxwen.com-1e5eff?style=for-the-badge)](https://docs.sxwen.com/zh-cn/study-kit/)

[![CI](https://github.com/Waldo0926/monash-study-kit/actions/workflows/test.yml/badge.svg)](https://github.com/Waldo0926/monash-study-kit/actions/workflows/test.yml) [![Monash Study Kit MCP server quality badge on Glama](https://glama.ai/mcp/servers/Waldo0926/monash-study-kit/badges/score.svg)](https://glama.ai/mcp/servers/Waldo0926/monash-study-kit)

[English](README.md) · **中文**

本地优先的 **MCP 服务器与命令行工具**，把 Monash 的 **Moodle**、**Ed Discussion** 以及可选的 **OnTrack / Doubtfire** 接入 Claude Desktop、Claude Code、Codex、Cursor、VS Code、Windsurf、Gemini CLI 和 Hermes Agent。

> 完整安装教程、全部命令说明、常见问题与 ChatGPT/远程接入指南请见 **[docs.sxwen.com/zh-cn/study-kit](https://docs.sxwen.com/zh-cn/study-kit/)**。

<table>
<tr>
<td colspan="2"><img src="docs/screenshots/panel-my.png" alt="我的 Monash 面板：课表、作业、考试和成绩"></td>
</tr>
<tr>
<td width="50%"><img src="docs/screenshots/panel-todo.png" alt="待办面板"></td>
<td width="50%"><img src="docs/screenshots/ask-assignment-zh.png" alt="作业要求与出处"><br><br><img src="docs/screenshots/ask-topic-zh.png" alt="课件与录播时间点定位"></td>
</tr>
<tr>
<td><img src="docs/screenshots/ask-ed-zh.png" alt="Ed 教师补充回复"></td>
<td><img src="docs/screenshots/panel-quiz.png" alt="交互测验面板"></td>
</tr>
</table>

<sub>示例使用虚构课程数据，由 Study Kit 内置 MCP Apps 面板渲染。</sub>

## 快速开始

如果你使用的 AI 支持运行终端命令（Claude Code、Codex、Cursor、Gemini CLI），直接发给它：

```text
帮我安装 Monash Study Kit，步骤在这里：https://docs.sxwen.com/agents/study-kit.md
```

或使用 [`uv`](https://docs.astral.sh/uv/) 手动安装：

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

一键安装脚本（自动装 `uv`、`monash-study-kit` 并运行 `monash setup`）：

- **macOS**：`curl -LsSf https://docs.sxwen.com/study-kit/install.sh | sh`
- **Windows**：`powershell -ExecutionPolicy ByPass -c "irm https://docs.sxwen.com/study-kit/install.ps1 | iex"`

各客户端接入命令（`monash connect`）、后台保活（`monash keepalive install`）与更新（`monash update`）请见[安装与设置指南](https://docs.sxwen.com/zh-cn/study-kit/install/)。

## 主要功能

| 模块 | 核心能力 | 文档 |
| --- | --- | --- |
| Moodle 与 Ed 同步 | 本地按课程与周次分目录保存（`MONASH_KIT_HOME`），支持后台续期、变更追踪（`monash changes`）与文件过滤管理（`monash skipped`） | [资料与同步](https://docs.sxwen.com/zh-cn/study-kit/materials/) |
| 全文检索与上下文包 | 基于 SQLite FTS5 搜索 PDF、Office 课件、录播字幕与 Ed 帖子（`monash grep`），并支持按 Token 预算聚合的 XML 上下文包（`monash pack` / `get_unit_context_pack`） | [命令与预设问题](https://docs.sxwen.com/zh-cn/study-kit/commands/) |
| 学期周视图与导出 | 汇总 Moodle/Ed/OnTrack 待办并可生成私有 `.ics` 日历快照（`monash semester`），整课导出 Markdown/PDF（`monash export`）及本地资料浏览器（`monash library`） | [CLI 命令行参考](https://docs.sxwen.com/zh-cn/study-kit/cli/) |
| Allocate+ 与 WES（可选） | 每周的课、教室和老师（`monash allocate`，跨年时两年的课一起读），每门课的成绩、WAM 和 GPA（`monash wes`）。只读，只存在本机，远程客户端用不了 | `monash allocate --help` |
| 我的 Monash | 课表、作业、考试、成绩和 CGPA 放在一页，在 AI 软件里是面板，也能在浏览器里打开。面板要先接上 Allocate+ 或 WES | `monash my` |
| OnTrack / Doubtfire（可选） | 复用本地浏览器会话的纯 Python 客户端，提供任务快照、任务书 PDF 提取、未读评论与需二次确认的写操作 | [OnTrack 指南](https://docs.sxwen.com/zh-cn/study-kit/ontrack/) |
| 录播、邮箱与考勤（可选） | `[media]` 本地离线转写，`[gmail]` 与 `[attendance]` 可选组件，所有有副作用操作均强制两步预览确认 | [邮箱、考勤与录播](https://docs.sxwen.com/zh-cn/study-kit/mail-attendance/) |
| 自托管远程 MCP（可选） | 单用户 OAuth 2.1 + PKCE HTTPS 服务与细粒度客户端授权范围，支持 ChatGPT 与网页端接入 | [远程模式](https://docs.sxwen.com/zh-cn/study-kit/remote/) |

默认面向 Monash 马来西亚校区（`UTC+8`）；澳洲校区可通过 `monash config timezone Australia/Melbourne` 切换时区。

## 隐私和安全

- **默认本地保存**：Cookie、令牌、同步课件与 SQLite 索引仅保存在本机 `MONASH_KIT_HOME`（macOS/Linux 使用 `0600`/`0700` 权限），详见 [`PRIVACY.md`](PRIVACY.md)。
- **Moodle 与 Ed 严格只读**：不会自动提交测验、作业或在 Ed 发帖（[ADR 0002](docs/adr/0002-read-only-public-package.md)），并对第三方论坛与邮件正文包裹转义后的 `<untrusted_content>` 数据边界。
- **写操作两步确认**：可选的 Gmail 草稿/标签、考勤签到与 OnTrack 状态/评论操作全部要求先预览并经用户明确确认（[ADR 0004](docs/adr/0004-confirmed-mail-and-attendance-actions.md)）。
- **威胁模型与架构说明**：测试依据、Google 桌面端 OAuth 客户端边界说明与模块结构见 [`docs/security.md`](docs/security.md) 与 [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)，漏洞报告见 [`SECURITY.md`](SECURITY.md)。

## 开发

```bash
uv sync
uv run pytest -q
uvx ruff@0.6.9 check src tests scripts
uv run monash --help
```

开发规范与发版流程见 [`AGENTS.md`](AGENTS.md)、[`CONTRIBUTING.md`](CONTRIBUTING.md)、[`CHANGELOG.md`](CHANGELOG.md) 与 [`docs/releasing.md`](docs/releasing.md)。

## 致谢

感谢 [bunizao](https://github.com/bunizao) 开源的同类 Monash 学生项目：

- [bunizao/moodle-cli](https://github.com/bunizao/moodle-cli)（MIT）：Moodle 查询命令约定、会话解析思路以及 launchd 定时续期参考（[ADR 0006](docs/adr/0006-system-keepalive-job.md)）。
- [bunizao/ontrack-cli](https://github.com/bunizao/ontrack-cli)（MIT）：OnTrack 接口流程与会话刷新模型参考。
- [bunizao/edstem-cli](https://github.com/bunizao/edstem-cli)（MIT）：同类开源 Ed 工具（Study Kit 的 Ed 部分延续自本人早期的 `ed-web` 与 `ed-digest`）。

## 许可协议

基于 MIT License 开源，详见 [`LICENSE`](LICENSE)。本项目为学生独立开发工具，与 Monash University、Ed、OnTrack/Doubtfire 或 Anthropic 无关联。
