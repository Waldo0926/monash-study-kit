# Monash Study Kit

[![类型](https://img.shields.io/badge/%E7%B1%BB%E5%9E%8B-MCP_%E6%9C%8D%E5%8A%A1_%2B_CLI-2563eb?style=for-the-badge)](#它由两部分组成)
[![技术](https://img.shields.io/badge/%E6%8A%80%E6%9C%AF-Python_%C2%B7_MCP_%C2%B7_%E6%9C%AC%E5%9C%B0%E4%BC%98%E5%85%88-7c3aed?style=for-the-badge)](#开发)
[![版本](https://img.shields.io/github/v/release/Waldo0926/monash-study-kit?style=for-the-badge&label=%E7%89%88%E6%9C%AC&color=16a34a)](https://github.com/Waldo0926/monash-study-kit/releases)
[![PyPI](https://img.shields.io/pypi/v/monash-study-kit?style=for-the-badge&label=PyPI&color=0ea5e9)](https://pypi.org/project/monash-study-kit/)
[![许可证](https://img.shields.io/badge/%E8%AE%B8%E5%8F%AF%E8%AF%81-MIT-16a34a?style=for-the-badge)](LICENSE)
[![Moodle和Ed只读](https://img.shields.io/badge/Moodle%2FEd-%E5%8F%AA%E8%AF%BB-475569?style=for-the-badge)](#隐私和安全)
[![文档](https://img.shields.io/badge/%E6%96%87%E6%A1%A3-docs.secureview.tech-1e5eff?style=for-the-badge)](https://docs.secureview.tech/zh-cn/study-kit/)

[![CI](https://github.com/Waldo0926/monash-study-kit/actions/workflows/test.yml/badge.svg)](https://github.com/Waldo0926/monash-study-kit/actions/workflows/test.yml) [![Monash Study Kit MCP server – quality and maintenance score on Glama](https://glama.ai/mcp/servers/Waldo0926/monash-study-kit/badges/score.svg)](https://glama.ai/mcp/servers/Waldo0926/monash-study-kit)

[English](README.md) · **中文**

把 Monash 的 **Moodle** 和 **Ed** 接进你电脑上的 AI 软件（Claude、Codex、Cursor、VS Code 等），直接问：

- “这周我有哪些作业和任务要完成？”：Moodle 截止日期、可能漏交的作业、Ed 上还没做的 lesson、最新公告
- “老师和助教在 Ed 上补充了什么？其他同学问了什么？”
- “回归分析是哪周讲的？在讲义第几页？”
- “Assignment 2 的要求和评分标准是什么？”、“我 ECW1101 现在成绩多少？”
- “用 FIT2109 第 3 周的测验题考考我，”在支持 MCP Apps 的软件里，待办、lesson 进度和测验题还会显示成能点的小面板

<table>
<tr>
<td width="50%"><img src="docs/screenshots/panel-todo.png" alt="待办面板：快到期的作业、可能漏交的练习、还没开始的 Ed lesson、新课件和公告，旁边有带我过一遍和练测验按钮"></td>
<td width="50%"><img src="docs/screenshots/ask-assignment-zh.png" alt="问 Assignment 2 的要求，AI 列出要交什么、评分比例、改过的截止时间和 Ed 上助教的补充，每条标着出处"><br><br><img src="docs/screenshots/ask-topic-zh.png" alt="问回归分析是哪周讲的，AI 给出讲义页码、tutorial 里对应的题和录播时间点"></td>
</tr>
<tr>
<td><img src="docs/screenshots/ask-ed-zh.png" alt="问老师和助教在 Ed 上补充了什么，AI 列出三条新回复和是谁说的"></td>
<td><img src="docs/screenshots/panel-quiz.png" alt="测验面板：一道题和四个能点的选项"></td>
</tr>
</table>

<sub>图里是编的课程数据，面板是用 Study Kit 自己的面板代码渲染的</sub>

还可以运行 `monash semester --days 7`，把 Moodle 截止、Ed 没做完的 lesson 和未读回复、本地考勤缓存放进一份周视图；加 `--ics` 把 Moodle 截止日期导出成本机的私有日历文件

它是一次性的快照，不会自动更新，也不会把你的课表上传到 Monash Hub

具体截止时间以 Moodle 为准

默认把课件、登录状态和数据库保存在**你自己的电脑上**

但你用AI软件查询时，工具返回的课程、邮件或考勤信息会交给你连接的AI服务，具体如何处理由该服务的隐私政策决定

可选远程模式由你自行托管，不经过本项目维护者的服务器

Moodle和Ed始终**只读**：不会交作业、做测验或在Ed发帖

可选的学校邮箱和考勤可以帮你起草邮件、改标签、签到，每一项都要先由你确认

适合 Monash 马来西亚校区（时间按 UTC+8 处理）；澳洲校区也能用，见[常见问题](#常见问题)

本项目 Moodle 的查询命令（overview、due、grades、alerts、论坛等）基于 [bunizao](https://github.com/bunizao) 的 [moodle-cli](https://github.com/bunizao/moodle-cli)，可选的 OnTrack / Doubtfire 支持基于 [ontrack-cli](https://github.com/bunizao/ontrack-cli)，后台保持 Moodle 登录（`monash keepalive`）也参考了 moodle-cli 的续期做法，见[致谢](#致谢)

**第一次用？** [安装](#安装) · [第一次设置](#第一次设置monash-setup) · [平时怎么用](#平时怎么用) · [常见问题](#常见问题)

## 需要什么

- 支持本地 MCP 的 AI 软件：**Claude Desktop**（[下载](https://claude.ai/download)）和 **Claude Code** 会自动接好；**Codex**（含 ChatGPT 桌面版里的 Codex）、**Cursor**、**VS Code**、**Windsurf**、**Gemini CLI**、**Hermes Agent** 多运行一条命令就行（见[接入其他 AI 客户端](#接入其他-ai-客户端)）
- **Chrome、Edge 或 Brave** 其中一个（Windows 自带 Edge 就行），用来登录 Moodle
- Monash 账号，Ed 是可选的：课不用 Ed 的话（商科、传媒等很多课都不用），只接 Moodle 也能用
- 一台 Windows、macOS 或 Linux 电脑

## 安装

**最快的办法：交给 AI 装**

如果你用的 AI 能在电脑上跑命令（Claude Code、Codex、Cursor、Gemini CLI），把这句话发给它就行：

```text
帮我安装 Monash Study Kit，步骤在这里：https://docs.secureview.tech/agents/study-kit.md
```

安装和设置它会自己做完，只有粘贴 Ed 令牌和过 Monash 的 MFA 要你自己在终端里操作，到那一步它会告诉你

详细说明见[用 AI 安装](https://docs.secureview.tech/zh-cn/ai-setup/)

不用 AI 的话，也只要一条命令：装好 `uv` 和本工具，然后直接进入 `monash setup`（可以先[看看脚本内容](https://docs.secureview.tech/zh-cn/study-kit/install/)）：

```bash
# macOS，在终端里
curl -LsSf https://docs.secureview.tech/study-kit/install.sh | sh
```

```powershell
# Windows，在 PowerShell 里
powershell -ExecutionPolicy ByPass -c "irm https://docs.secureview.tech/study-kit/install.ps1 | iex"
```

也可以手动一步步来：

### macOS

打开“终端”（启动台里搜 Terminal），一行一行粘贴运行：

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

装完**关掉终端再重新打开**，然后：

```bash
uv tool install monash-study-kit
```

```bash
monash setup
```

### Windows

打开 PowerShell（开始菜单里搜 PowerShell），一行一行粘贴运行：

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

装完**关掉 PowerShell 再重新打开**，然后：

```powershell
uv tool install monash-study-kit
```

```powershell
monash setup
```

> `uv` 是一个 Python 工具管理器，会自动准备好 Python，不用自己装 Python

## 第一次设置（`monash setup`）

跟着提示走，一共四步：

1. **Ed**：先问你的课用不用 Ed，商科、传媒等很多课不用，选不用（或者运行 `monash setup --no-ed`）就只接 Moodle，以后要用再运行 `monash login ed`；选用的话会帮你打开 Ed 的 [API 令牌页面](https://edstem.org/au/settings/api-tokens)，点 **Create Token**，名字随便写，把生成的令牌复制，粘贴回终端（粘贴时不显示，正常），这个令牌不会过期，不想用了在同一个页面删掉就作废
2. **Moodle**：会打开一个**单独的浏览器窗口**，在里面照常登录 Monash（Okta + MFA），登录成功后窗口自动关闭，这个窗口有自己独立的配置，和你平时用的浏览器互不影响，工具只从这个窗口里拿 Moodle 的登录状态，不会去读你日常浏览器里的任何东西
3. **选课**：默认跟踪本学期的课，也可以自己挑
4. **接进 AI 软件**：自动把 `monash` 加进 Claude Desktop 和 Claude Code
   - macOS 上会先帮你退出 Claude Desktop（开着的时候改配置会被它覆盖），改完再打开
   - Windows 上会请你先**完全退出** Claude Desktop：右下角托盘里的 Claude 图标 → 右键 → Quit
   - 用的是 Codex、Cursor、VS Code、Windsurf、Gemini CLI 或 Hermes？这一步提示没找到 Claude Desktop 的话，忽略就行，设置完再运行 `monash connect codex`（或 `cursor`、`vscode`、`windsurf`、`gemini`、`hermes`），然后重启那个软件
   - macOS 和 Windows 上接着会问要不要在后台保持 Moodle 登录，一般选是就行，见[AI 软件关着时也保持 Moodle 登录](#ai-软件关着时也保持-moodle-登录)

最后可以选择马上同步一次

第一次同步会下载所有课件，要几分钟到十几分钟

完成后打开你的 AI 软件

Claude Desktop 在聊天输入框的 **“+” → Connectors** 里能看到 **monash**，开着就行；其他软件可以运行 `monash connect` 看哪些已经接上

## 平时怎么用

直接在 AI 软件里问就行

软件开着的时候，工具会在后台：

- 每小时同步一次 Ed 和 Moodle（新帖、新回复、新课件），并更新全文索引；
- 每 20 分钟给 Moodle 续一次期（Moodle 空闲 4 小时就会把你登出）

### 不知道能问什么

直接用自己的话问就行：AI 按意思挑工具，不是靠关键词触发，“这周有啥要交的”和“我是不是漏交了什么”都能用到待办

想看都能做什么：

- 问 AI “你能做什么”，在 Claude 里还可以从输入框的 **“+” 菜单**选 monash 的预设提示（其他软件放在自己的位置，有的不显示）：功能大全、本周待办、Ed 新消息、找知识点、测验题复习、作业要求、成绩和反馈，预设提示点了才发给 Claude，平时不占额度
- 终端里运行 `monash help`：每项功能附一句示例问法和对应的命令

### Moodle 登录过期了怎么办

电脑关机、睡眠久了，Moodle 会话会过期

这时 AI 会告诉你，并问要不要登录，同意的话它会在你电脑上打开登录窗口；如果 Okta 还记得你，会在后台自动登录，连窗口都不用弹

也可以自己在终端运行：

```bash
monash login
```

登录过期期间，**截止日期照样能查**（用的是 Moodle 的日历订阅链接，不需要登录）；Ed 的功能完全不受影响

### AI 软件关着时也保持 Moodle 登录

Moodle 4 小时没动静就会退出登录。AI 软件开着的时候，学习助手每 20 分钟续一次期，但软件一关就没人续了。打开后台续期，就由电脑自己来续：

<img src="docs/screenshots/keepalive-zh.png" width="560" alt="两条时间线：没开后台续期时，关掉 AI 软件 4 小时后 Moodle 就退出了；打开后电脑每 20 分钟续一次，一直登录着">

```bash
monash keepalive install
```

- **macOS**：在 `~/Library/LaunchAgents` 里加一个 launchd 任务，系统可能会提示“已添加后台项目”，名字是 monash，就是它
- **Windows**：在任务计划程序里加一个叫 `monash-study-kit keepalive` 的任务，用电池时也会运行，不会弹黑窗口
- 每 20 分钟续一次期（`monash config keepalive_minutes` 可以改）；已经过期了（比如笔记本合了一晚上）就用学习助手自己的浏览器配置在后台悄悄登回去，Okta 要密码或 MFA 时会停下，`monash doctor` 会提示你运行 `monash login`，不会自己弹窗
- 电脑睡眠或关机时不会运行，醒来或开机后马上补跑一次
- `monash keepalive status` 看上次运行的结果，`monash keepalive uninstall` 关掉（`monash uninstall` 也会一起删掉）
- **Linux**：还不能自动装，运行 `monash keepalive install` 会打印一行 cron，用 `crontab -e` 加进去就行

Ed 的令牌不会过期，所以 Ed 不需要这些

### 选择下载哪些文件

`monash sync` 默认把课程放在 Moodle 上的文件都下下来，只有两类例外：

- **录像**：直接传到 Moodle 的视频只记成链接；想下载：`monash config download_videos true`
- **超过 300 MB 的文件**：比如很大的数据集，记成链接并写上大小；改上限：`monash config max_file_mb 100`，填 `0` 就是不限

也可以整类不下：

```bash
monash config skip_types audio,images
```

能填的类别：`pdf`、`slides`、`docs`、`sheets`、`archives`、`images`、`audio`、`code`

想恢复就运行 `monash config skip_types ""`

只想这一次不一样、不改设置的话：

```bash
monash sync --videos                          # 这次连录像一起下
monash sync --max-mb 50 --skip-types archives
```

录像除了看文件名，还会看 Moodle 返回的文件类型，地址里没有 `.mp4` 的录像也认得出来

Moodle 文件夹里的文件也按同样的规则处理

改了这些设置，已经下好的文件也不会被删

**看看跳过了哪些，想要的再补下

** 每次 `monash sync` 完会列出这次新跳过的文件

跳过的文件也会以链接的形式出现在每周的 `links.md` 里，整门课导出时列在“没导出的内容”里

想看全部、带编号的清单：

```bash
monash skipped              # 后面加课号只看一门课，加 --videos 连录像一起列
```

```text
大小上限：300 MB；排除的类型：无；录像：不下载

FIT2109
  [3] Week 05/Dataset.csv（太大，512 MB）
  [7] Week 09/Project data/raw.zip（太大，1200 MB）
```

然后按需要补下：

- **只要几个**：`monash skipped --get 3 7`；也可以写文件名的一部分（`monash skipped --get dataset`），写 `all` 就是全部；这样补下的不受大小上限和排除类型的限制
- **要很多个**：调大上限再同步一次，比如 `monash sync --max-mb 2000` 或 `monash config max_file_mb 0`；已经下好的不会重下，只会补上之前跳过的

在 AI 软件里也可以直接问“有哪些文件没下载？”，再告诉它要哪几个，它会在后台补下

下大文件之前会先看硬盘空间够不够

### 同步只成功了一部分

`monash status` 会显示上次同步是完整还是部分成功，`monash sync --retry-failed` 只重试失败的部分

`monash changes --days 7` 列出开始同步以来课程里的变化：新上或换掉的课件、作业说明、截止时间和 Ed 上的教师回复，这些记录都只存在你电脑上

Moodle 登录过期时，工具会用自己的浏览器配置在后台悄悄登回去，不会自己弹出 MFA 窗口；不想要的话 `monash config auto_relogin false`

AI 软件正在后台同步时，`monash sync FIT2102`、`monash export --sync` 和 `monash skipped --get` 会提示你等它跑完再试，免得两边同时写同一个文件夹

详细见 [docs/reliability.md](docs/reliability.md)（英文）

### 对照评语看自己交的作业

在 AI 软件里问，比如“把我 Assignment 2 交的文件读一遍，再对照老师的评语逐条说说”

AI 先用 `list_moodle_assignments` 找到作业，再用 `read_file` 读它的 `read_path`，拿到你或你们组交的文件、在线文本和 Moodle 上能看到的完整反馈

终端里是 `monash moodle submission <cmid>`，cmid 是 `monash moodle assignments` 里的活动 ID，不是课程 ID

- PDF 可以按页读，ZIP 里的文本、代码、PDF、Word 和 PPT 也能读
- 交过的文件用你自己的 Moodle 登录下载，单独放在 `data/submissions/`，不进课件库、全文搜索和整课导出；每次读都会重新检查权限，单个下载最多 256 MiB
- 只导课程资料的账号读不了这些；视频不会自动转文字，扫描版 PDF 还是要 OCR

### AI 没额度了也能用

命令行工具不需要 AI，不耗任何额度

先 `monash sync` 同步一下，然后：

| 想知道 | 命令 |
|---|---|
| 这周要做什么 | `monash todo` |
| 截止日期 | `monash due`（或 `monash due ETW1001`） |
| 某个知识点在哪份课件/哪一页 | `monash grep "git rebase"` |
| Ed 上的新帖和新回复 | `monash ed new` |
| 我的帖子有没有人回 | `monash ed following` |
| 读某个帖子全文 | `monash ed show FIT2102#42` |
| 成绩 / 可能漏交的作业 | `monash moodle grades ECW1101` / `monash moodle assignments --missing` |

区别是没人帮你总结，只列出原始信息

另外，后台同步是跟着 AI 软件跑的，因为软件开着时 MCP 服务器才在运行：就算额度用完也照常进行；软件关掉的话，查之前先 `monash sync`；Moodle 续期也一样，除非打开了[后台续期](#ai-软件关着时也保持-moodle-登录)，过期了就 `monash login`

## 它由两部分组成

同一套底层代码（登录、同步、查询），给两种“用户”用：

**MCP：给 AI 软件用的接口

** Moodle 和 Ed 都要 Okta + MFA 登录，AI 自己进不去

MCP 让它在聊天中途自己去查（`get_study_todo`、`search_content`、`list_ed_updates` 等工具）：

- **答案来自真实数据**：截止时间、公告、成绩都是当下查到的，还能给出处，比如“Workshop 5 Slides 第 25 页”
- **两边合起来看**：一句“这周要做什么”，同时查 Moodle 截止、Ed 没做完的 lesson、两边的公告
- **不用手动搬资料**：不用下载 PDF 再上传，AI 按需找到那份课件、只读需要的几页，省事也省额度
- **可以接着追问**：“Assignment 2 的作业说明要求什么？”“那周讲的 functor 结合讲义解释一下”

**CLI（`monash` 命令）：给人用的接口

**

1. **只有人能做的事**：安装配置、在登录窗口里过 MFA、粘贴 Ed 令牌（令牌不该经过聊天，所以只在终端输入）
2. **不依赖 AI**：没额度或只想快速看一眼时，`monash todo` 一秒出结果（见[没额度了也能用](#ai-没额度了也能用)）
3. **排错和维护**：`status`、`sync`、`update`、`uninstall`

简单说：MCP 让你的 AI 软件变成懂你课程的助教，CLI 负责装好、登录和兜底

平时在 AI 软件里问，偶尔用终端

## 整门课资料导出

不需要 AI 软件也能导出课程资料

安装或升级后，先登录并选择课程，再运行：

```bash
uv tool install --upgrade 'monash-study-kit[gmail]'
monash setup
monash google login  # 仅导出课程链接中的 Google 文件时需要；独立只读授权
monash export FIT1043 --sync --format both --to "./exports"
```

将 `FIT1043` 换成自己的课号

资料包包含 Moodle 文件、Page、Book、作业说明和能看到的评分细则、Ed Lessons 及可访问的 Google 文件；不包含个人提交、成绩、邮件或考勤

包里的 `README` 会列出没导出的内容和原因

- **存到哪**：在终端里运行时会先弹窗选文件夹（默认上次选的，没有就是“下载”）；用 `--to 文件夹` 或 `--no-ask` 跳过弹窗
- **PDF 还是 Markdown**：正文页、链接清单、测验和索引默认导出成 PDF，课件原件照常放在旁边；生成 PDF 要装 Chrome、Edge 或 Brave，没有的话自动改用 Markdown 并说明；`--format both` 两种都要，`--format md` 只要 Markdown，`monash config export_format both` 改默认值；本机同步的 Markdown 不变，照样给 AI 和搜索用
- **要最新的**：加 `--sync` 先同步这门 Moodle 课和对应的 Ed Lessons 再导出；不加就只用电脑上已有的
- **Google 文件**（Moodle 或 Ed Lessons 里链接的）：先运行一次 `monash google login`；Slides 和 Docs 导出成 PDF（`monash config google_docs_format docx` 改成 Word），Sheets 导出 XLSX，其他 Drive 文件按原格式；Google 表单导不了；第一次授权 Google 会提示“此应用未经验证”，点“高级”再继续就行；学校管理的账号可能被管理员拦下，这时链接保留为链接，索引里写明原因；只下载课程里链接到的文件，不会去翻你整个 Drive；`monash sync FIT1043 --refresh-google` 重新导出，`monash google logout` 吊销授权

![1.11.2 实际离线导出与 ZIP 内容，使用合成课程数据](docs/screenshots/course-export.png)

截图使用合成资料实际运行 `monash export` 生成，故意保留一个缺失附件和未授权 Google 链接来展示遗漏情况；没有真实账号或课程内容

已有本地缓存时可以省略 `--sync`，失败后可重新同步并导出

完整说明见[整课导出指南](https://docs.secureview.tech/zh-cn/study-kit/materials/)

![monash todo 的输出：Moodle 截止、可能漏交的作业、Ed 还没开始的 lesson、新上的课件、公告和未读回复](docs/screenshots/todo.png)

图里是 `monash todo` 的真实输出，数据库里的课程、课件和帖子都是编的

AI 软件通过 MCP 工具读到的是同样的数据

带图的使用说明：[docs.secureview.tech/zh-cn/study-kit](https://docs.secureview.tech/zh-cn/study-kit/)

---

之前的[1.1安全审计](docs/security.md)只覆盖当时的功能；新增的远程连接、邮箱与考勤另列有[1.5审查清单](docs/SECURITY-REVIEW-1.5-SCOPE.md)，不能直接沿用旧版结论

## 可选：Gmail 与考勤

1.5.0 新增

两部分在你接上之前都不会打开，只在你自己的电脑上运行

- **学校邮箱（Gmail），** 在本机保存一份 Monash 邮箱的私有副本，问“我邮箱里有什么要处理的？”，AI 会列出最近几天还没读的学校邮件（推广和社交类已去掉），也能离线搜索、读整个对话和附件里的文字（PDF、Office、图片），读邮件不会把它标成已读
- **考勤，** 从考勤门户读取你的班次和签到状态，可以问“这周还有哪节课没签到？”“今天 ENG1014 lab 的签到码是多少？”，签到码从已同步的 Moodle、Ed 和学校邮件里找，每个都标出处让你核对，只在马来西亚校区的门户上验证过

如果只是想在 Claude 或 ChatGPT 里问问邮箱里有什么，用它们自带的 Gmail 连接器最简单

这里的 Gmail 适合想把邮件和考勤签到码连在一起、离线搜邮件和附件，或者在 Codex、Cursor 这些没有自带 Gmail 的软件里用的人

不用自己去 Google Cloud 设置：安装包里自带一个 Google 应用，授权页会提示“Google 尚未验证此应用”，点“高级”再点“继续”就行

也可以用你自己建的应用

完整步骤见 [docs/google-and-attendance-setup.md](docs/google-and-attendance-setup.md)，会访问和保存哪些数据见 [PRIVACY.md](PRIVACY.md)

最简单的是直接在 AI 软件里说“帮我接上学校邮箱”或“帮我接上考勤”：缺的组件会自动安装，然后在你电脑上打开登录窗口，你只要登录就行，不用开终端，密码也不经过聊天

用终端的话是这几步：

```bash
uv tool install --reinstall "monash-study-kit[gmail,attendance]"
monash gmail login
monash gmail sync
monash attendance login
monash attendance sync
```

登录完重启 AI 软件

AI 软件开着的时候，邮件每 30 分钟在后台同步一次（`monash config gmail_sync_minutes` 改间隔，0 关掉），想马上更新就运行 `monash gmail sync`

考勤按课表读，不是按钟点：工作日早上 8 点一次，每节还没签到的课开始 15 分钟后再一次，晚上、周末和课间都不跑（`monash config attendance_auto_sync false` 关掉）

你或 AI 也可以随时让它读一次

每次读只是向门户发一次普通请求（约 5 KB，几秒钟，不开浏览器）；页面要是和预期不一样，会自动改用一个无头浏览器页面

在马来西亚校区的门户上，两种读法对门户提供的 15 天结果完全一致；`monash attendance probe` 可以在你的门户上再对照一次

开了以后 `monash status` 和 `monash doctor` 都会显示这两部分，`monash update` 也会保留你装的可选依赖

登录以后 AI 软件里全部功能都打开，包括起草邮件、发送草稿、改标签（归档、标已读、加星标）和签到

AI 必须先把完整预览给你看，你确认了这一项才会执行；签到只有在你说自己到课了才会准备

不会彻底删除邮件

只想让它读邮件，就用 `monash gmail login --read-only` 登录；想关掉某一项，`monash config gmail_manage_enabled false` 或 `monash config attendance_submit_enabled false`

用 `monash remote serve` 远程接入时，每个软件在配对页上自己勾选能用哪些功能：只列服务器上已经开了的，只读的默认勾上，写操作默认不勾

比如手机上的 Claude 只开考勤，ChatGPT 只开邮箱，或者都不开

之前已经配对的软件还是只有 Moodle 和 Ed，重新配对才会多出来；`monash remote clients` 能看到每个软件拿到了什么

每次对话开头都要多发一些工具说明：两部分都登录后约多 1,900 token（总共 5,132，不登录时是 3,232）；不登录就没有任何变化

**考勤登录过期了**：`monash attendance maintain` 会检查，能的话用这台电脑上已有的浏览器配置悄悄登回去

Monash 要密码或 MFA 时它会报告 `needs_login`，这时自己运行 `monash attendance login`

失败一次后一小时内不会再试，`monash attendance renew --timeout 30` 可以手动试一次

工具不会替你输密码或 MFA，电脑睡眠或断网时也没法保证一直登录着

从图片里识别签到码需要 Python 3.11 以上

还没验证的：考勤提交、考勤登录能维持多久、马来西亚以外校区的门户

## 可选：OnTrack / Doubtfire

1.18.0 新增

默认关闭，纯 Python 实现（不需要 Node.js，也不增加任何额外依赖），只在你自己的电脑上运行

<img src="docs/screenshots/ask-ontrack-zh.png" width="480" alt="问 AI FIT2115 在 OnTrack 上的任务进度，AI 列出 1.1P 已完成、2.1P 要改了重交并有一条未读导师评论、3.1P 还没开始">

- **复用现有登录体系，** 直接复用 Study Kit 的专用浏览器配置（`browser-profile`）：如果之前登录 Moodle 时 Okta 已经记住你，登录和静默续期都可以直接完成，绝不保存密码；日常访问令牌到期前会先用刷新 Cookie 走纯 HTTPS 换取（`POST /api/auth/access-token`），也支持 `--paste` 粘贴 Cookie、cURL、access-token JSON 或裸 `refresh_token`
- **能做什么，** 列课程、查任务进度/截止日期/等级（含弹性日期与 special consideration 顺延）、用内置 `pypdf` 把任务书 PDF 转成 Markdown（`monash ontrack read`）、下载课程或任务资源、查各任务未读导师评论数；运行 `monash ontrack sync` 缓存后，`monash todo`、`monash semester`、`monash status` 和 `monash doctor` 会把 OnTrack 任务与未读评论一并整合进来
- **安全边界，** MCP 默认只注册只读工具（`ontrack_units`、`ontrack_tasks`、`ontrack_task_sheet`、`ontrack_chats`，都不会把评论标为已读）；只有显式开启 `monash config ontrack_write_enabled true`（或登录时加 `--allow-write`）后才增加经预览与确认执行的 `ontrack_prepare_action`（读评论历史、发评论、改任务状态），且绝不通过 MCP 提交作业文件；终端里的写操作（`set`、`submit`、`chat-send` 以及会标已读的 `chats <课程> <任务>`）均须先预览并加 `--confirm` / `--yes`（或用 `--dry-run` 先看计划）；远程配对页上 `ontrack.read` 默认勾选、`ontrack.write` 默认不勾

```bash
monash ontrack login                                    # 默认连接 https://ontrack.infotech.monash.edu；登录时勾选 Remember me
monash ontrack sync                                     # 同步到本地缓存，并入 monash todo / semester
monash ontrack tasks FIT2115
monash ontrack read FIT2115 1.1P                        # 把任务书 PDF 转成 Markdown
monash ontrack chats FIT2115                            # 只读查看各任务未读导师评论数
```

如需连接其他 OnTrack / Doubtfire 站点，可加 `--url https://<域名>` 或设置 `monash config ontrack_url`

还没验证的：真实 Monash OnTrack / Doubtfire 站点上的实机登录、作业提交和弹性日期边界情况（目前基于 OnTrack API 契约完成离线测试）

## 多账号 / 只导课程资料

命名 profile 是一个单独的账号，有自己的登录、文件、数据库和浏览器会话，放在数据目录的 `profiles/<名字>/` 里，适合有第二个 Monash 账号，或者想单独存一份只有课程资料的情况

不加 `--profile` 就还是原来的账号，profile 名字只能用小写字母、数字、`-` 和 `_`，`default` 不能用

```bash
monash --profile alice setup             # 登录并选课
monash --profile alice google login      # 可选，Drive 只读
monash --profile alice sync
monash --profile alice export FIT1045 --sync
monash --profile alice mcp               # 本机 MCP，只有课程资料的工具
monash profile list                      # 这两条在原来的账号下运行
monash profile remove alice              # 退出登录，保留文件
monash profile remove alice --all --yes  # 文件和数据库也一起删
```

也可以用环境变量 `MONASH_KIT_PROFILE=alice`，两个都设了以 `--profile` 为准

**命名 profile 只管课程资料**：同步 Moodle 文件、Page、Book、作业说明和能看到的评分细则、文件夹、链接的 Google 文件和 Ed Lessons，不同步 Ed 讨论区、邮件和考勤，也不读你的截止日期、成绩和交过的作业

它只能在这台电脑上用：`remote`、`connect`、`setup claude` 和 `move` 都会被拒绝，setup 也不会把它接进 AI 软件，它还会忽略 `MONASH_KIT_DATA`、`MONASH_KIT_SECRETS`、`MONASH_KIT_FILES`、`MONASH_KIT_ED_DATA`、`MONASH_KIT_ED_TOKEN`、`ED_TOKEN` 和 `files_dir` 这些设置，免得用到原来账号的目录或令牌

原来的账号也可以用 `monash config materials_only true` 切到这个模式，想切回来就先用 `MONASH_KIT_MATERIALS_ONLY=false` 运行一次，再把它存成 `false`，已经同步的数据不会被删

**删除 profile** 时会先吊销它的 Google Drive 和 Gmail 授权，吊销失败就什么都不删，可以再试，成功后删掉登录信息（`secrets/`、`browser-profile/`、`attendance-browser/`），下载的文件默认保留，加 `--all` 才会删，不会向 Moodle 发任何请求，Ed 令牌没法从这里吊销，要到 [Ed 的 API 令牌页面](https://edstem.org/au/settings/api-tokens)手动删

<details>
<summary>只导课程资料模式下能用哪些命令和工具</summary>

被拒绝的命令退出码是 1

- 能用：`setup`（登录和选课）、`login moodle/ed`、`google login/status/logout`、`sync`、`export`、`courses`、`status`、`doctor`、`open`、`library`、`config`、`grep`、`help`、`mcp`、`changes`、`skipped`；`ed export/lessons/read/quiz`；`moodle ls/get`；在原来账号下的 `profile list/remove`
- 模式开着时 `config` 改不了 `materials_only`，命名 profile 也改不了 `files_dir`，`moodle get` 只接受课件，不接受成绩页和交过的作业
- 不能用：全部 `gmail` 和 `attendance` 命令；`todo`、`due`、`semester`、`media`、`uninstall`、`update`、`connect`、`move`、全部 `remote`、`setup claude`；`ed courses/threads/search/show/new/following`；`moodle overview/due/calendar/assignments/grades/news/search/find/open/alerts/messages`，以后新加的命令默认也不能用，要手动加进名单
- MCP 工具只有 `list_files`、`read_file`、`search_content`、`get_ed_lessons` 和 `export_ed_lessons`（`use_ed=false` 时没有后两个），其他工具会报错，没有浏览或搜索 Drive 的工具
- `doctor --deep` 只检查课程资料和全文索引

</details>

## 接入其他 AI 客户端

**ChatGPT**：平时的 ChatGPT 聊天（网页、电脑客户端、手机）是从 OpenAI 的服务器去连的，所以要用[远程模式](https://docs.secureview.tech/zh-cn/study-kit/remote/)，拿到 HTTPS 地址后在开发者模式里加成应用，开发者模式要付费会员，加一次三个地方都能用

ChatGPT 桌面版里的 Codex 不一样，它在你电脑上跑，和 Codex 共用 `~/.codex/config.toml`，运行 `monash connect codex` 就行，新开一个 Codex 对话输入 `/mcp` 能看到 monash

详细步骤见[在 ChatGPT 里用](https://docs.secureview.tech/zh-cn/study-kit/chatgpt/)

MCP 是开放协议，`monash mcp` 是标准的本地（stdio）MCP 服务器，所以支持本地 MCP 的客户端理论上都能接

`monash setup` 会配置 Claude Desktop 和 Claude Code

其他客户端先运行 `monash setup`（登录、选课），再运行一条命令：

```sh
monash connect            # 列出所有客户端和接入状态
monash connect cursor     # 或 codex、vscode、windsurf、gemini、hermes
```

它只在客户端的配置文件里加 `monash` 这一项，写程序的完整路径，其他内容原样保留，改之前先备份

装了 `codex` 命令的话 Codex 用 `codex mcp add` 接

`--print` 只打印要加的配置不改文件，`--remove` 移除

`monash uninstall` 会从所有客户端移除

> **已验证：** Claude Desktop、Claude Code 的本地接入，ChatGPT 和 Codex 通过 v1.3.0 核心的私有远程集成验证过：2026 年 10 月 30 日，Codex 成功查询了 Moodle 和 Ed 课程，ChatGPT 的课程查询也已确认，作者用 ChatGPT Plus 加自己的域名和服务器可以正常使用
>
> 2026 年 10 月 30 日，PyPI 上的 1.4.0 包也在干净环境里用编造的数据测过一遍：stdio 握手、18 个工具的目录、三个面板、`monash library`，以及 `monash remote` 用 Claude 和 ChatGPT 回调地址走完的整套登录和查询流程，这些都不等同于验证 Codex、Cursor、VS Code、Windsurf、Gemini CLI 的原生本地接入，`monash connect` 写的格式照各家官方文档（2026-10），有出入时以官方文档为准

想手动配置的话，先找到 `monash` 程序的完整路径（很多客户端启动时读不到终端的 PATH）：

- macOS：终端里运行 `which monash`，一般是 `/Users/你的用户名/.local/bin/monash`
- Windows：PowerShell 里运行 `(Get-Command monash).Source`，一般是 `C:\Users\你的用户名\.local\bin\monash.exe`

下面的例子里把 `/完整路径/monash` 换成你的路径

**Windows 路径写进 JSON 时，反斜杠要写两遍**（`C:\\Users\\...`）；写进 TOML 时用单引号（`'C:\Users\...'`）

**手动配置**

| 客户端 | 配置位置 | 状态 |
|---|---|---|
| Codex CLI / ChatGPT 桌面 App 里的 Codex / Codex IDE 插件 | `~/.codex/config.toml`（三者共用） | 未测试 |
| Cursor | `~/.cursor/mcp.json` | 未测试 |
| Windsurf | `~/.codeium/windsurf/mcp_config.json` | 未测试 |
| VS Code（Copilot） | 命令面板 → `MCP: Open User Configuration` | 未测试 |
| Gemini CLI | `~/.gemini/settings.json` | 未测试 |
| Hermes Agent | `~/.hermes/config.yaml`（设了 `HERMES_HOME` 就在那个文件夹里） | 未测试 |
| ChatGPT、Claude 网页版 / 手机 App | `monash remote serve`，用免费的 Cloudflare 临时隧道、固定地址的 Cloudflare 隧道或者自己的服务器 | 作者的 ChatGPT Plus 加自己域名可用，见[远程模式](https://docs.secureview.tech/zh-cn/study-kit/remote/) |

Codex（`~/.codex/config.toml`），或者直接运行 `codex mcp add monash -- /完整路径/monash mcp`：

```toml
[mcp_servers.monash]
command = "/完整路径/monash"
args = ["mcp"]
```

Cursor（`~/.cursor/mcp.json`）、Windsurf（`~/.codeium/windsurf/mcp_config.json`）和 Gemini CLI（`~/.gemini/settings.json`），格式一样：

```json
{
  "mcpServers": {
    "monash": { "command": "/完整路径/monash", "args": ["mcp"] }
  }
}
```

Hermes Agent（`~/.hermes/config.yaml`，YAML 格式），改完在 Hermes 里输入 `/reload-mcp`：

```yaml
mcp_servers:
  monash:
    command: "/完整路径/monash"
    args: ["mcp"]
```

Hermes 也能用 Gemini 模型，填一个 Google AI Studio 的 API key 就行。Gemini 的电脑桌面版和网页版都不能运行本地工具，想用 Gemini 配 Study Kit，就用 Gemini CLI 或 Hermes

VS Code（`mcp.json`，注意外层是 `servers` 不是 `mcpServers`）：

```json
{
  "servers": {
    "monash": { "type": "stdio", "command": "/完整路径/monash", "args": ["mcp"] }
  }
}
```

文件里已经有别的服务器的话，把 `monash` 那一项加进去就行，别把整个文件覆盖掉

改完重启客户端

**注意**：

- 登录、选课还是用 `monash setup` 做，没装 Claude 的话，最后一步会提示“没找到 Claude Desktop”，忽略就行
- 后台同步和 Moodle 续期只在客户端开着、MCP 在运行时进行
- 工具说明是按 Claude 写的，别的模型一般也能照着用，但效果没验证过
- 不想折腾的话，命令行本身跟任何 AI 都无关（见[没额度了也能用](#ai-没额度了也能用)），可以把 `monash todo` 之类的输出直接复制给任何 AI

### 给 AI 用的技能包

会读 skill 的 AI 编程工具（Claude Code、Codex、Cursor 等）可以装这个技能包

它告诉 AI 哪个问题用哪条 `monash` 命令、问作业要求时怎么用资料（作业说明和评分细则优先，再看 Ed 上教职员工的回答，每条标出处），以及哪些事必须留给你自己（登录、令牌、交作业）：

```sh
npx skills add Waldo0926/monash-study-kit
```

文件在 [`skills/monash-study-kit/SKILL.md`](skills/monash-study-kit/SKILL.md)，有测试检查里面的命令都还存在

`npx skills` 是 Vercel 做的第三方安装工具，要装 Node.js；也可以把文件手动复制到 AI 的 skills 文件夹

### 搜得到哪些内容

`monash grep` 和 AI 的课件搜索覆盖：

- Moodle 上的课件（PDF、Word、PowerPoint、文本和代码）
- Ed Lessons 里的 PDF、正文页里附的文件，以及直接写在 Ed 里的正文页
- **课程笔记网页**：很多课的讲义在老师的公开网站上，比如 FIT2102 的 tgdwyer.github.io、FIT2109 的 yqtian-se.github.io，Moodle 和 Ed 里链接到的这类页面会被抓下来转成文字，存在课件文件夹的 `Course notes (web)` 里，只抓课程直接链接的页面，不会顺着链接整站爬；每页最多一周重抓一次，学校官网、视频、Google 文档之类不抓，不想要的话：`monash config web_notes false`
- 录播字幕稿（装了 `[media]` 才有）

## 隐私和安全

- **数据存在哪**：
  - macOS：`~/Library/Application Support/monash-study-kit`
  - Windows：`%LOCALAPPDATA%\monash-study-kit`

  这只是默认位置

  第一次 `monash setup` 会问数据放在哪，列出每个盘的剩余空间；C 盘剩不到 5 GB 时会推荐别的盘

  以后想整个搬走（课件、数据库、登录状态、设置）：先关掉 AI 软件，再运行 `monash move D:\MonashStudyKit`

  数据放在别处时，默认目录里只留一个很小的 `location.json` 指过去，不用重新登录

  里面有课件（`files`）、数据库（`data`）、登录凭据（`secrets`，只有你自己的账户能读）、专用登录窗口的配置（`browser-profile`）

  运行 `monash open` 可以打开课件文件夹，`monash open ed` 打开 Ed Lessons 的课件（在 `data/ed-files` 里，按课号分）
- **存了哪些凭据**：Moodle 的会话 cookie、Ed 的 API 令牌、Moodle 日历订阅链接，都只在你电脑上，只用来访问 Moodle / Ed 本身，**别把 `secrets` 文件夹发给别人**
- **AI 能看到什么**：只有你提问时 AI 调用工具返回的内容（比如截止日期列表、某个帖子的全文、某份课件的文字），令牌和 cookie 永远不会发给 AI，**也不要把 Ed 令牌贴进聊天里**，令牌只在终端里输入。来自 Moodle 论坛与私信、Ed 帖子与回复以及 Gmail 邮件正文的外部不可信文本都会包上 `<untrusted_content>` XML 数据边界并转义闭合标签，防止外部文本被模型当成指令执行
- **课件浏览页**：`monash library` 只监听 `127.0.0.1`，启动后生成 5 分钟内一次有效的引导链接（`/auth?token=...`）换取 `HttpOnly; SameSite=Strict` 会话 Cookie，且只提供同步时登记过的文件，不要把该链接发给别人或将端口转发到公网
- **可选的远程模式**：`monash remote` 把配对过的软件记在 `secrets/remote-mcp.db`，只存令牌的哈希，访问令牌有效 1 小时，刷新令牌 30 天，每用一次就换新的，`monash remote revoke --all` 可以一次全部撤销
- **会对 Moodle / Ed 做什么**：只读，请求之间有间隔，不会像爬虫一样猛打学校的系统
- **彻底删除**：

  ```bash
  monash uninstall
  uv tool uninstall monash-study-kit
  ```

  `monash uninstall` 会把它从 Claude 和其他 AI 客户端里移除，并询问要不要删掉所有数据

  最后记得去 Ed 设置页删掉令牌

## Token 用量

每个 MCP 工具的名字、说明和参数在每次对话开始时都会发给模型，不调用也占 token

用 `scripts/measure_tokens.py` 在 1.5.0 上量的结果（估算：4 个 ASCII 字符或 1 个中文字符算 1 个 token）：

| 每次对话发一次 | Token |
| --- | ---: |
| 19 个工具定义 | 3,107 |
| 服务说明 | 270 |
| **合计** | **3,377** |

1.5.0 加了 `start_school_service_setup`（145），让你在 AI 里说一声就能接上学校邮箱或考勤；两样都接好以后它就不再列出

两样都接上时合计 5,132

1.4.0 的合计是 3,232

服务说明在 1.2.0 是 187，1.3.0 加了作业问题的规则（作业说明和评分细则优先，再看 Ed 上教职员工的回答）后变成 270

最大的单个工具是 `search_ed_threads`，324

回答占多少，用一个学生的真实数据（4 门 Moodle 课、3 门 Ed 课、376 个已索引的文件）加 `--live` 量的：

| 问题 | 工具返回 | 改成把文件贴进去 |
| --- | ---: | ---: |
| 这周要做什么（`get_study_todo`） | 3,336 | |
| 快到期的作业（`list_moodle_due`） | 408 | |
| Ed 上有什么新的（`list_ed_updates`） | 3,934 | |
| 在课件里找 "assignment"（`search_content`） | 2,596 | 25,466 |
| 读第一个结果的第一页（`read_file`） | 96 | 96 |

“改成把文件贴进去”是搜到的每个文件的全文

先搜再读大约只要它的 10%

想量自己的回答（问“这周要做什么”、搜课件时工具返回多少，和把整份文件贴进去比），运行 `uv run python scripts/measure_tokens.py --live --query <词>`，只输出数字

设了 `ANTHROPIC_API_KEY` 再加 `--api`，会用 Anthropic 免费的 token 计数接口算准确值。如果想用脱敏合成课件离线跑 `content_index` 全文检索召回与耗时基准，可运行 `uv run python scripts/benchmark_retrieval.py`。想在显式 Token 上限内一次打包单门课的作业信息、Ed 教师答疑和课件片段，可用 MCP 工具 `get_unit_context_pack`（或命令行 `monash pack`），它会预留 10% 安全余量、按槽位优先级组装并返回 `included` 与 `omitted` 明细。

## 命令速查

不用任何 AI 也可以直接在终端里查：

| 命令 | 作用 |
|---|---|
| `monash status` | 登录状态、上次同步时间 |
| `monash help` | 能做的事，每条附示例问法和对应命令 |
| `monash doctor` | 出问题时的体检：一项项查，告诉你怎么修；需要帮忙时把输出整段发给别人 |
| `monash doctor --deep` | 再去 Moodle 和 Ed 拉一遍，拿第二个来源核对工具的结果：截止日期对日历订阅，作业汇总页对课程结构，本地课件对 Moodle，全文搜索对磁盘上的文件，本地 Ed 帖子对 Ed，只输出数量、课号、日期和活动编号 |
| `monash todo` | 本周待办：截止、可能漏交、Ed 没做完的 lesson、公告、未读回复 |
| `monash due [FIT2102]` | 截止日期 |
| `monash changes [--days 7]` | 课程有什么变化：文件、作业说明、截止时间、老师的新回复 |
| `monash grep "monad" [FIT2102]` | 全文搜课件、课程笔记网页、Ed Lessons 正文、录播字幕稿（带页码/时间戳） |
| `monash pack FIT2102 "fmap" [--budget 2000] [--assignment <cmid>]` | 按 Token 预算组装单门课上下文包，合并作业、Ed 教师答疑与课件片段（MCP 里对应 `get_unit_context_pack`） |
| `monash sync [--retry-failed]` | 立刻同步；`--retry-failed` 只重试上次失败的部分 |
| `monash sync --videos` / `--max-mb N` / `--skip-types a,b` | 这一次按别的规则下载，见[选择下载哪些文件](#选择下载哪些文件) |
| `monash skipped [FIT2102] [--get 3 7\|all] [--videos]` | 因为大小上限、排除的类型或录像设置没下载的文件；`--get` 补下挑中的 |
| `monash login` / `monash login ed` | 登录 Moodle / 换 Ed 令牌 |
| `monash courses` | 重新选要跟踪的课 |
| `monash open [ed]` | 打开课件文件夹（`ed`：Ed Lessons 的课件） |
| `monash library [--open]` | 在浏览器里翻和下载已同步的课件（只在本机） |
| `monash moodle grades [FIT2102]` | 成绩和反馈 |
| `monash moodle submission <cmid>` | 某个作业你或你们组交了什么，以及完整的评分反馈 |
| `monash moodle assignments --missing` | 可能漏交的作业 |
| `monash moodle news` / `find` / `get` / `messages` / `calendar` | 公告 / 找活动 / 下载单个文件 / 站内信 / 日历订阅链接 |
| `monash ed new` / `following` / `search` / `show FIT2102#42` | Ed 新动态 / 我的帖子有没有新回复 / 搜索 / 读帖子 |
| `monash ed lessons FIT2109` / `quiz FIT2109` | Ed Lessons 进度 / 测验题（复习用） |
| `monash ed read FIT2109 "W3 Pre-Class"` | 整节 lesson 的正文：文字页、阅读网页、PDF 按页序拼成 Markdown，附测验题 |
| `monash ed export FIT2109 [--module "Week 3"] [--open]` | 整门课的 Ed 课件按周打包成 zip，存到“下载” |
| `monash export FIT1043 [--sync] [--to 文件夹\|--no-ask] [--format pdf\|both\|md] [--dir] [--open]` | 导出一门课的课程资料（Moodle + Ed Lessons），附索引，写明没导出的内容和原因 |
| `monash config` | 看/改设置（改完重启 AI 软件） |
| `monash connect [客户端]` | 接进 Codex、Cursor、VS Code、Windsurf、Gemini CLI 或 Hermes Agent（见[接入其他 AI 客户端](#接入其他-ai-客户端)） |
| `monash remote serve` / `pair` / `clients` / `revoke` | 可选：给 ChatGPT 和网页版 Claude 用的远程 MCP（[自己托管（进阶）](https://docs.secureview.tech/zh-cn/study-kit/remote/)） |
| `monash gmail todo` / `sync` / `search` / `thread` | 可选：学校邮箱的邮件待办 / 同步 / 离线搜索 / 读对话（[设置](#可选gmail-与考勤)） |
| `monash attendance login` / `status` / `sync` / `overview` / `codes` | 可选：考勤登录 / 状态 / 读门户 / 已保存的班次 / 找签到码 |
| `monash attendance renew` / `maintain` | 考勤登录过期时，用这台电脑上已有的浏览器登录状态试着恢复；要密码或 MFA 时会停下 |
| `monash ontrack login` / `sync` / `courses` / `tasks` / `read` / `chats` | 可选：OnTrack / Doubtfire 登录 / 本地快照同步 / 课程 / 任务 / 任务书转 Markdown / 未读导师评论（[设置](#可选ontrack--doubtfire)） |
| `monash keepalive install` / `status` / `uninstall` | AI 软件关着时也在后台保持 Moodle 登录（macOS、Windows） |
| `monash update` | 更新到最新版 |

加 `--json` 输出 JSON（输出被管道接走时自动是 JSON，`--text` 强制文本）

每个命令都有 `--help`

退出码（写脚本时用）：0 成功，1 参数不对，2 需要登录（`monash login` / `monash login ed`），3 连不上 Moodle/Ed 或对方出错，4 找不到课程或帖子，130 被 Ctrl-C 中断

## 录播字幕（可选）

想让 AI 知道“老师上课讲了什么”，可以把录播转成带时间戳的字幕稿：

- Ed 上 “Week N … Recording” 帖子里的 **YouTube** 链接：直接取 YouTube 字幕，很快；
- **Zoom** 录像：用帖子里的 Passcode 下载，再在你电脑上用 Whisper 转写（普通笔记本上一节两小时的课要二三十分钟）

这部分依赖比较大（约 1 GB），默认不装

想要的话重新安装时加上 `[media]`：

```bash
uv tool install --reinstall "monash-study-kit[media]"
```

然后需要的时候手动运行（不会在后台自动跑，免得拖慢电脑）：

```bash
monash media
```

Moodle 上直接挂的录像默认也不下载（动辄几百 MB），会记成链接，怎么改见[选择下载哪些文件](#选择下载哪些文件)

## 更新

```bash
monash update
```

更新后重启一下你用的 AI 软件

Windows 上它会告诉你先退出 Claude、再运行哪条命令（正在运行的程序没法被覆盖）；用 Codex、Cursor 等的话，更新前先把它们关掉

有新版本时会提醒你，还会附上这次更新了什么：

- 待办面板顶部有一条横幅，可以一键复制 `monash update`

  <img src="docs/screenshots/panel-update-zh.png" width="480" alt="待办面板顶部的更新横幅：有新版本、更新了什么、在终端运行 monash update，旁边有复制和怎么更新按钮">

- AI 每天会提一次

  <img src="docs/screenshots/ask-update-zh.png" width="480" alt="问 AI 这周要做什么，AI 列完两项后顺带提到有新版本、更新了什么，让你运行 monash update">

- 终端里运行命令后多一行提示
- 打开了[后台续期](#ai-软件关着时也保持-moodle-登录)的话，每个新版本还会弹一次系统通知（Mac 上显示是“脚本编辑器”发的）

每天最多查一次 PyPI 和 GitHub 上的一个公开文件（`notice.json`），不带任何个人信息；不想要的话 `monash config update_check false`

## 常见问题

### AI 软件里看不到 monash

Claude Desktop 或 Claude Code：运行 `monash setup claude` 重新接一次

Windows 上一定要先从托盘**完全退出** Claude 再运行

还不行的话看 Claude Desktop → Settings → Developer 里有没有报错

Codex、Cursor、VS Code、Windsurf、Gemini CLI 或 Hermes：运行 `monash connect` 看这个软件接上没有，没接上就 `monash connect <软件名>`，再重启软件

### 登录窗口打不开 / 提示没找到浏览器

装一个 Chrome 或 Edge

浏览器装在不常见的位置的话，指定一下：`monash config browser "C:\Program Files\...\chrome.exe"`

如果之前的专用窗口还开着，先把它关掉

### Windows 上课件同步报“路径太长”

Windows 默认整条路径不能超过 260 个字符，课程名 + 周次名 + 文件名叠起来可能超

把课件放到短一点的地方：`monash config files_dir C:\Monash`，然后 `monash sync`

### C 盘满了

用 `monash move D:\MonashStudyKit` 把所有数据搬到别的盘（先关掉 Claude 等 AI 软件）

程序本身不大；如果连 uv 和 Python 也不想放 C 盘，安装前把 `UV_TOOL_DIR`、`UV_PYTHON_INSTALL_DIR`、`UV_CACHE_DIR` 设成别的盘上的文件夹

### 我的课不用 Ed

没关系：截止日期、成绩、课件、全文搜索、邮件和考勤都不依赖 Ed

`monash setup` 问 Ed 令牌时直接回车跳过，再在“不用 Ed 吗”那里选是；或者随时运行 `monash config use_ed false`

之后同步、待办和 `monash doctor` 都不会再提 Ed，AI 软件里也不再列 Ed 的工具

以后要用了，运行 `monash login ed` 就会重新打开

### 澳洲校区

Moodle 页面上的时间按账号时区显示，默认按马来西亚（UTC+8）

澳洲校区：`monash config timezone Australia/Melbourne`，夏令时会自动切换

旧的 `monash config tz_offset 10` 还能用，但不会跟着夏令时变

### Ed 的“作业截止时间”在哪

Ed 的 lesson 大多没有截止日期；作业截止以 Moodle 为准

`get_study_todo` 里 Ed lesson 部分是按你自己的进度列的（做到第几周，就列到下一周为止没完成的）

### 出问题了

运行 `monash doctor`，照着每项后面的 → 去修

需要别人帮忙时把整段输出发过去，里面不含令牌、cookie 之类的东西

在 AI 软件里也可以直接说“monash 用不了了”，它会跑同一套检查

MCP 的后台日志在数据目录的 `mcp.log`

### 提示找不到 `monash` 命令

把终端关掉再重新打开；`uv` 只会给新开的窗口加上工具目录

还是找不到就运行 `uv tool update-shell`，再重开终端

### 第一次同步特别久

第一次同步会下载所有已跟踪课程的全部课件

想先拿到某一门课，运行 `monash sync FIT1045`（换成自己的课号）

`monash status` 能看到上次同步是完整还是部分成功，`monash sync --retry-failed` 只重试失败的部分

### 新学期开始了，看不到新课

运行 `monash courses` 重新选课，再 `monash sync`

### Ed 提示令牌无效

多半是在 Ed 的令牌页面把它删了

在那个页面重新建一个，运行 `monash login ed` 粘贴进去

### 想全部删干净

`monash uninstall` 先把 monash 从 Claude 和其他 AI 软件里移除，再问要不要删除所有数据

选是的话会先向 Google 吊销 Drive 和 Gmail 授权，吊销失败就什么都不删

Ed 令牌没有吊销接口，要到 Ed 的令牌页面手动删

最后运行 `uv tool uninstall monash-study-kit` 卸载程序本身

## 各版本说明

新的在前，每一处改动都在[更新日志](CHANGELOG.md)里，各功能怎么用写在上面对应的章节

- **1.21**：新版本会附上更新说明，在待办面板、AI、终端和系统通知里都能看到
- **1.20**：[`monash keepalive install`](#ai-软件关着时也保持-moodle-登录) 让 AI 软件关着时也保持 Moodle 登录
- **1.19**：`monash connect hermes` 把学习助手接进 [Hermes Agent](#接入其他-ai-客户端)；1.19.1 修好了 Windows 上 Claude Desktop 配置带 BOM 时设置会出错的问题
- **1.18**：可选的纯 Python [OnTrack / Doubtfire](#可选ontrack--doubtfire) 整合（`monash ontrack`、MCP 工具及 `todo`/`semester` 缓存）
- **1.17**：待办、lesson 进度和测验面板跟着 AI 软件的语言显示中文或英文
- **1.16**：[选择下载哪些文件](#选择下载哪些文件)，可以设大小上限、整类不下，`monash skipped` 查看并补下跳过的文件
- **1.15**：`monash uninstall` 会顺便吊销 Google 授权；1.11.2 之后第一次发到 PyPI
- **1.14**：[考勤登录](#可选gmail-与考勤)过期后能自己恢复的就自己恢复
- **1.13**：[对照评语看自己交的作业](#对照评语看自己交的作业)
- **1.12**：[同步只成功一部分时](#同步只成功了一部分)的提示、`--retry-failed` 和 `monash changes`
- **1.11**：修了 Windows 上登录窗口和 PDF 导出的问题
- **1.9**：[整门课导出](#整门课资料导出)补全了 Moodle Page、Book、评分细则、Google 文件，默认导出 PDF
- **1.7**：`monash ed export` 把一门课的 Ed 课件按周打包；Ed 课件按课号存放
- **1.6**：`monash semester` 学期周视图和私有日历文件
- **1.5**：可选的[学校邮箱和考勤](#可选gmail-与考勤)
- **1.4**：学习面板、`monash library` 和给 ChatGPT 用的[远程模式](#接入其他-ai-客户端)

## 开发

```bash
uv sync
uv run pytest
uvx ruff check src tests
uv run monash --help
```

**发新版**：改了 `src/` 就把 `src/monash_study_kit/__init__.py` 里的 `__version__` 加一（修 bug 加最后一位，加功能加中间一位），改了什么记在 [`CHANGELOG.md`](CHANGELOG.md)

CI 的 `version-bump` 检查会拦住忘了改的 PR

合进 main 之后推一个 tag，比如 `v1.1.0`：[`release.yml`](.github/workflows/release.yml) 会核对 tag、`__version__` 和 CHANGELOG，跑测试，打包，用 Trusted Publishing 传到 PyPI，再在三个系统上从 PyPI 装回来试一遍，最后建 GitHub Release

详见 [docs/releasing.md](docs/releasing.md)

另见 [CONTRIBUTING.md](CONTRIBUTING.md)、[SECURITY.md](SECURITY.md)（怎么报告安全问题）、[docs/security.md](docs/security.md)（保护了什么、怎么测的）和 [docs/adr](docs/adr)（设计决定）

这几份是英文的

每个 PR 也会打包，检查包里有什么（`scripts/check_dist.py`），装进一个干净的 venv 跑 `monash --version`、`monash help` 和一次 MCP 握手（`scripts/smoke_test.py`）

漏打包的模块会在 CI 里报错，不会等到用户装了才发现

### 整体结构

<details>
<summary>结构图和模块说明</summary>

```mermaid
flowchart LR
    Claude["Claude、Codex、Cursor 等本地 MCP 软件"] -- "stdio（JSON-RPC）" --> MCP["mcp_server"]
    You["你，在终端里"] --> CLI["cli / cli_ed"]
    MCP --> Core
    CLI --> Core
    subgraph Core["共用的核心（在你电脑上跑）"]
        Jobs["jobs：同步和续期"]
        Query["features / edquery / todo"]
        Index["content_index：SQLite FTS5"]
    end
    Core -- "会话 cookie，只读" --> Moodle["Moodle"]
    Core -- "API 令牌，只读" --> Ed["Ed"]
    Core -- "只抓公开页面" --> Notes["课程笔记网站"]
    Login["browser_login + cdp：专用登录窗口"] -- "只取 Moodle 的 cookie" --> Core
    Web["ChatGPT / 网页版 Claude（可选）"] -- "HTTPS + OAuth" --> Remote["remote"]
    Remote --> Core
    Browser["你的浏览器"] -- "只限 127.0.0.1" --> Library["library"]
    Library --> Core
```

| 模块 | 作用 |
|---|---|
| `moodlelib`、`htmldom` | Moodle 客户端（会话 cookie、AJAX 接口、下载时 cookie 不会带到别的域名）和解析页面用的小型 HTML 树 |
| `syncer` | 把每门课的 Moodle 课件同步成 `课程/Week NN - 标题/` 的目录 |
| `features`、`todo` | 截止日期（会话过期时退回 iCal 订阅链接）、成绩、作业、公告、合在一起的待办清单 |
| `edlib`、`edsync`、`edquery` | Ed 接口客户端、帖子和回复的增量同步、本地查询 |
| `lessons`、`lesson_reader` | Ed Lessons：进度、课件、测验题、整节 lesson 转成 Markdown |
| `content_index`、`textextract`、`webnotes` | 全文搜索：PDF、Office 文件、课程笔记网页、录播字幕稿 |
| `browser_login`、`cdp` | 专用登录窗口，用 Chrome DevTools 协议控制（自己用标准库写的最小 WebSocket 客户端） |
| `jobs`、`mcp_server`、`cli` | 同步和续期任务、MCP 服务器、命令行 |
| `widgets`、`ui/panel.html` | 学习面板：每个工具给 MCP Apps 宿主附带的数据，以及负责画面板的那一个 HTML 页面 |
| `library` | `monash library`：本机只读的课件浏览页 |
| `remote` | `monash remote`：可选的单用户远程 MCP，带配对码、OAuth 和 PKCE |
| `doctor`、`doctor_deep`、`help_menu`、`update_check`、`claude_setup` | 体检和 `--deep` 对照核对、帮助和预设提示、新版本提示、接进 Claude |
| `recordings`、`transcribe` | 可选：录播转带时间戳的字幕稿（`[media]`） |
| `ontrack`、`cli_ontrack` | 可选：纯 Python OnTrack / Doubtfire 客户端、会话续期、任务书 PDF 阅读与本地快照缓存 |

运行时依赖 `pypdf`，Windows 上另装轻量的 `tzdata` 时区数据；HTTP、SQLite、WebSocket、HTML 解析都用标准库

CI 在 macOS、Windows、Ubuntu 上用 Python 3.10 和 3.13 跑测试，另外用 `ruff` 查语法错误、未定义的名字和没用的 import

</details>

## 致谢

和本项目有关的其他 Monash 开源项目：

| 项目 | 做什么 | 和本项目的关系 | 协议 |
|---|---|---|---|
| [bunizao/moodle-cli](https://github.com/bunizao/moodle-cli) | Moodle 命令行工具，查截止日期、成绩、论坛 | 本项目 Moodle 的查询命令和它们的实现方式（浏览器会话、AJAX 接口加网页解析）基于它；`monash keepalive` 参考了它的 `moodle auth keepalive install`，用 launchd 定时给 Moodle 会话续期，本项目另外加了 Windows 任务计划程序的版本，过期后用自己的浏览器配置登回去 | MIT |
| [bunizao/edstem-cli](https://github.com/bunizao/edstem-cli) | Ed 命令行工具和 MCP，任何学校都能用 | 同类工具，本项目的 Ed 部分来自我之前自己做的 Ed 项目 | MIT |
| [bunizao/ontrack-cli](https://github.com/bunizao/ontrack-cli) | OnTrack / Doubtfire 命令行工具，查课程、任务、任务书、评论和提交 | 本项目可选的纯 Python OnTrack / Doubtfire 集成（`monash ontrack`、接口客户端、会话续期和 MCP 工具）基于它实现 | MIT |

感谢 bunizao 把这些项目开源出来

## 许可

MIT

这是学生自己做的工具，和 Monash University、Ed、OnTrack/Doubtfire 或 Anthropic 没有关系
