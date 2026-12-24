# envcheckup

[English](README.md) | **简体中文**

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python](https://img.shields.io/badge/python-3.9%2B-blue)

> 面向 AI 编程 Agent 的 Windows 开发环境体检 CLI：一条命令检查编码、PATH、开发工具、Git、代理/CA 证书与 Agent 配置，并提供安全、可回滚的修复。

`envcheckup` 是一个零第三方依赖的小型 Python 命令行工具，面向在 Windows（尤其是中文环境）上使用 AI 编程 Agent（OpenCode、Codex CLI、Claude Code 等）的开发者。它检查那些会悄悄搞坏 Agent 会话的环境问题，用清晰的语言解释每一项结果，并能对安全项做「先备份、可回滚」的修复。

## 为什么需要 envcheckup

Agent 工作流依赖很多容易出问题的前提：UTF-8 控制台、Python UTF-8 模式、干净的 `PATH`、可用的 `git` / `node` / `npm` / `uv` / `gh`、适配长路径与中文文件名的 Git 设置、有效的代理与 CA 证书变量、以及能正常解析的配置文件。在 Windows 上，这些问题往往以很隐蔽的方式出现——控制台默认代码页 936（GBK）、安装器反复追加导致 `PATH` 重复、`git status` 里中文文件名变成八进制转义、Agent 配置 JSONC/TOML 写坏、或者一个早已失效的 CA 证书环境变量让 TLS 请求失败。

现有工具大多只管一段（PATH 清理器、各种语言自己的 doctor）。`envcheckup` 提供一站式、中英双语、面向 Agent 使用者的体检，并且修复在设计上就是安全的。

## 特性亮点

- **8 类检查、30+ 项诊断**：`system`、`encoding`、`path`、`tools`、`git`、`proxy`、`agents`、`shell`。
- **默认只读**：`--fix` 只修改用户级环境变量与 Git 全局配置；修改前先写带时间戳的备份，`--revert` 可一键恢复。
- **不泄露密钥**：代理 URL 中的凭据脱敏为 `***`；绝不打印环境变量值、密钥、token 或配置文件内容。
- **中英双语**：默认英文；`--lang zh-CN` 可切换中文报告、`--help` 与报错信息。
- **适合 CI**：`--json` 输出、`--only` / `--skip` 选择检查项、`--strict` 退出码、`--no-color`。
- **零运行时依赖**、支持 Python 3.9+，可在 Windows、macOS、Linux 运行（非 Windows 平台自动跳过 Windows 专项检查）。

## 安装

需要 Python 3.9 或更高版本。

### 从源码安装

```powershell
git clone https://github.com/Aruill/envcheckup.git
cd envcheckup
py -m pip install .
envcheckup
```

也可以用 [pipx](https://pipx.pypa.io/) 隔离安装：

```powershell
pipx install .
```

### 从 GitHub Release 的 wheel 安装

```powershell
py -m pip install https://github.com/Aruill/envcheckup/releases/download/v0.2.1/envcheckup-0.2.1-py3-none-any.whl
```

PyPI 发布正在计划中；在此之前请使用上面的源码安装或 wheel 安装。

## 快速开始

```powershell
envcheckup                  # 完整只读体检（英文）
envcheckup --lang zh-CN     # 中文报告与帮助
envcheckup --fix --dry-run  # 预览安全修复，不写入任何改动
envcheckup --fix            # 应用安全修复（先写备份）
envcheckup --revert         # 回滚最近一次 --fix
envcheckup --json --only path,git
envcheckup --list-checks
```

### 输出示例（节选）

以下为 Windows 11 + Python 3.13 的真实输出（为简洁删除了部分行）：

```text
envcheckup 0.2.1 | AI 编程 Agent 开发环境体检
系统: Windows-11-10.0.26300-SP0 | Python: 3.13.17 | 终端: Windows console

  [警告] system    控制台输出代码页是 936，不是 UTF-8。
                   建议：在当前终端运行 `chcp 65001`，或改用 Windows Terminal；AI Agent 日志和中文文本需要 UTF-8。
  [警告] encoding  Python UTF-8 模式未启用（未设置 PYTHONUTF8）。 [可修复]
                   建议：运行 `envcheckup --fix` 可为当前用户设置 PYTHONUTF8=1（仅对新终端生效），也可手动设置；它能避免 GBK 导致的 UnicodeEncodeError。
  [警告] path      PATH 中有 1 个空项。 [可修复]
  [通过] tools     已安装 git 2.56.0。
  [警告] tools     未安装 uv。
                   建议：可用 `winget install --id astral-sh.uv -e` 安装，装完重开终端。
  [通过] git       Git 身份已配置：Arui <Aruill@users.noreply.github.com>。
  [警告] git       Git core.longpaths 未启用。 [可修复]
  [提示] git       Git core.quotepath 处于开启状态（非 ASCII 文件名会显示为八进制转义）。 [可修复]
  [通过] agents    Codex CLI 配置 `~/.codex/config.toml` 有效（7 个 MCP 服务器）。
  [通过] shell     PowerShell 执行策略为 RemoteSigned。

汇总：14 项通过，3 项提示，6 项警告，0 项失败 | 4 项可用 --fix 修复
运行 `envcheckup --fix` 可修复安全项。
```

## 检查项

| ID | 检查内容 | 自动修复 |
| --- | --- | --- |
| `system` | 操作系统与控制台输出代码页（是否 UTF-8 / 65001） | — |
| `encoding` | Python UTF-8 模式（`PYTHONUTF8`）、非 UTF-8 的 `PYTHONIOENCODING`、Windows 系统代码页（ACP）、POSIX 区域设置 | 设置用户环境变量 `PYTHONUTF8=1` |
| `path` | 重复项、空项、失效目录、PATH 长度 | 清理用户 `Path` 中的重复/空项（Windows） |
| `tools` | `git`、`python`、`node`、`npm`、`uv`、`gh` 是否存在及版本（低于 Python 3.10 / Node 20 会提示）；npm 全局 bin 目录不在 `PATH` 时告警 | —（给出安装提示） |
| `git` | `user.name` / `user.email`、`core.longpaths`（Windows）、`core.quotepath`、`core.autocrlf` | `core.longpaths=true`、`core.quotepath=false` |
| `proxy` | `HTTP_PROXY` / `HTTPS_PROXY` / `ALL_PROXY` 是否合法（凭据脱敏）、`NO_PROXY` 是否覆盖本机地址、CA 证书变量指向的文件是否存在 | — |
| `agents` | `opencode` / `codex` / `claude` CLI；OpenCode JSONC、Codex TOML、Claude Code JSON 配置与 MCP 条目 | — |
| `shell` | PowerShell 执行策略、Windows `LongPathsEnabled`、是否有 Windows Terminal | — |

用 `envcheckup --list-checks` 查看列表；用 `--only` / `--skip` 加逗号分隔的 ID 聚焦某几项检查。

## 安全修复

| 修复 ID | 改动内容 | `--revert` 效果 |
| --- | --- | --- |
| `python_utf8` | 设置用户级环境变量 `PYTHONUTF8=1` | 恢复原值；原先不存在则删除 |
| `user_path_dedupe` | 移除用户 `Path`（`HKCU\Environment`）中的空项与重复项，保留顺序和注册表值类型 | 恢复完全一致的旧字符串与类型 |
| `git_longpaths` | `git config --global core.longpaths true` | 恢复原值或取消该设置 |
| `git_quotepath` | `git config --global core.quotepath false` | 恢复原值或取消该设置 |

工作方式：

1. `envcheckup` 为可修复项生成修复计划；`--dry-run` 只打印计划，不写入任何内容。
2. 写入前把备份保存到 `~/.envcheckup/backups/envcheckup-<UTC 时间戳>.json`。
3. 应用改动后重新运行检查，让报告反映修复结果。
4. `envcheckup --revert` 恢复最近一次备份；`envcheckup --revert <path>` 恢复指定备份文件。

说明：

- 环境变量改动只对**新终端**生效（工具会请求 Windows 广播环境变更，但已打开的终端仍保留旧副本）。
- 不需要管理员权限；`envcheckup` 不会修改系统级 `PATH`、`HKLM` 或 PowerShell 执行策略，也不会安装软件。
- 如果某一项修复中途失败，备份中只保留真正成功的改动。

## 隐私与安全

- 不发起任何网络请求，无遥测，不上传数据。
- 绝不打印 token、API 密钥、代理密码、环境变量值或配置文件内容。
- 代理 URL 以脱敏形式展示，例如 `HTTPS_PROXY=http://***@proxy.local:8080`，不显示路径与查询参数。
- MCP 检查只报告服务器名称以及 `command` / `url` 是否存在，不显示具体值。
- 文本输出会替换不可信值（MCP 服务器名、路径、Git 身份等）中的控制字符，防止终端转义序列注入或伪造输出行。
- 报告会包含系统版本、工具版本、Git 身份和文件路径；公开发到 issue 前请先自行检查。

## 命令行参数

| 参数 | 说明 |
| --- | --- |
| `--lang LANG` | 报告语言：`en`（默认）或 `zh-CN`（别名 `zh`、`zh_CN`） |
| `--json` | 以 JSON 输出报告 |
| `--only IDS` | 只运行这些检查项（逗号分隔，如 `path,git`） |
| `--skip IDS` | 跳过这些检查项（逗号分隔） |
| `--list-checks` | 列出可用检查项并退出 |
| `--fix` | 自动修复安全项（修改前先写备份） |
| `--dry-run` | 与 `--fix` 搭配，只预览要修改的内容，不写入任何改动 |
| `--revert [PATH]` | 从备份文件恢复改动（默认恢复最近一次备份）并退出 |
| `--no-color` | 禁用 ANSI 颜色（同时遵循 `NO_COLOR` 环境变量） |
| `--strict` | 存在警告时也以退出码 1 结束 |
| `--version` | 显示版本号并退出 |
| `-h`, `--help` | 显示帮助（带 `--lang zh-CN` 时显示中文帮助） |

### 退出码

| 退出码 | 含义 |
| --- | --- |
| `0` | 无失败项（允许警告与提示） |
| `1` | 至少一个失败项、`--fix` 有修复项失败、`--strict` 下的警告，或回滚失败等运行时错误 |
| `2` | 用法错误（未知检查项、不支持的语言、冲突参数等） |

### JSON 输出

`envcheckup --json` 输出单个 JSON 文档：

```json
{
  "tool": "envcheckup",
  "version": "0.2.1",
  "generated_at": "2026-12-25T01:45:00Z",
  "language": "zh-CN",
  "context": {
    "os": "Windows-11-10.0.26300-SP0",
    "python": "3.13.17",
    "terminal": "Windows console"
  },
  "summary": { "ok": 14, "info": 3, "warn": 6, "fail": 0, "fixable": 4 },
  "findings": [
    {
      "check": "encoding",
      "severity": "warn",
      "code": "utf8_env_missing",
      "title": "Python UTF-8 模式未启用（未设置 PYTHONUTF8）。",
      "hint": "运行 `envcheckup --fix` 可为当前用户设置 PYTHONUTF8=1（仅对新终端生效），也可手动设置；它能避免 GBK 导致的 UnicodeEncodeError。",
      "fixable": true,
      "fix_id": "python_utf8"
    }
  ],
  "fixes": [],
  "backup": null,
  "dry_run": false,
  "fix_attempted": false
}
```

`findings[].title` 与 `hint` 会随 `--lang` 本地化；`code`、`check`、`fix_id` 是稳定标识符，可用于脚本处理。

## 开发

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -e .
.venv\Scripts\python -m unittest discover -s tests -v
```

macOS / Linux 下把 `.venv\Scripts\python` 换成 `.venv/bin/python`。

可选的 lint 与构建检查：

```powershell
.venv\Scripts\python -m pip install ruff build
.venv\Scripts\ruff check .
.venv\Scripts\ruff format --check .
.venv\Scripts\python -m build
```

测试只依赖标准库 `unittest`，并包含隔离的真实环境集成测试：真实 Windows 注册表存储（临时 `HKCU\Software` 子键）与真实 `git config --global`（通过 `GIT_CONFIG_GLOBAL` 重定向到临时文件），因此运行测试不会改动你的任何设置。

## 常见问题（FAQ）

**非 Windows 系统能用吗？**
诊断功能可以。PowerShell 执行策略、Windows 代码页、长路径以及用户 `Path` 检查/修复仅适用于 Windows；在 macOS 与 Linux 上这些会被跳过或提示不适用。

**为什么要设置 `PYTHONUTF8=1`？**
Python 的 UTF-8 模式（PEP 540）让 Python 对文件和标准 I/O 使用 UTF-8，而不是 Windows 旧代码页（如 GBK），从而避免 Agent 工具输出中文或 emoji 时出现 `UnicodeEncodeError`。注意它同时会改变文本文件 `open()` 的默认编码：依赖系统代码页（GBK）读写文件的旧脚本可能需要显式指定 `encoding=`；可以用 `envcheckup --revert` 撤销该改动。

**设了 `PYTHONUTF8=true` 之后 Python 启动不了？**
CPython 只接受 `1` 和 `0`；其他任何非空值（包括 `true`、`yes`、` 1`）都会让 Python 在启动时直接中止。先在当前终端临时设置 `PYTHONUTF8=1`（或删除该变量），再运行 `envcheckup --fix` 修正用户级的值。

**`--fix` 会不会改坏环境？**
它只做四项保守修改，全部备份在 `~/.envcheckup/backups/`，可用 `--revert` 回滚；不会安装软件、不会改系统级 `PATH`，也不会改 Windows 注册表策略。`--revert` 会恢复备份中保存的值，并覆盖你在 `--fix` 之后对这些设置的后续修改。

**我运行了 `--fix`，当前终端怎么还显示警告？**
环境变量改动只对新终端生效，工具无法修改已经打开的 shell 的环境。请打开新终端再运行 `envcheckup`——检查读取的是当前进程环境，这是有意为之；Git 设置则立即生效。

**体检报告可以公开分享吗？**
代理凭据和密钥不会出现在输出中，但报告包含系统/工具版本、Git 身份和路径。公开发到 issue 前请先自己检查一遍。

**备份存在哪里？怎么清理？**
`~/.envcheckup/backups/`。可以随时删除旧备份文件；`--revert` 默认恢复最新的备份。

**为什么头部显示 `终端: Windows console`？**
当既没有 Windows Terminal 的 `WT_SESSION` 也没有 `TERM_PROGRAM` 时，工具会回退到通用名称。它只影响显示，不影响任何检查。

**如何卸载？**
`py -m pip uninstall envcheckup`；如需要，再删除 `~/.envcheckup`。

## 参与贡献

欢迎提 issue 和 pull request。开发流程与规范见 [CONTRIBUTING.md](CONTRIBUTING.md)。面向用户的文案请同时维护英文与简体中文（`src/envcheckup/i18n.py`）。

## 许可证

[MIT](LICENSE) © 2026 Aruill
