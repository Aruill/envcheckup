"""Localized messages for envcheckup (English and Simplified Chinese)."""

from __future__ import annotations

from typing import Any, Mapping

LANGS = ("en", "zh-CN")
DEFAULT_LANG = "en"


def normalize_lang(value: str | None) -> str:
    """Return a supported language code for *value* (defaults to English)."""
    if not value:
        return DEFAULT_LANG
    key = value.strip().lower().replace("_", "-")
    if key in ("zh", "zh-cn", "zh-hans", "cn"):
        return "zh-CN"
    if key in ("en", "en-us", "en-gb"):
        return "en"
    return DEFAULT_LANG


def is_supported_lang(value: str | None) -> bool:
    """Return True when *value* names a language this tool understands."""
    if not value:
        return False
    return value.strip().lower().replace("_", "-") in (
        "zh",
        "zh-cn",
        "zh-hans",
        "cn",
        "en",
        "en-us",
        "en-gb",
    )


class _SafeDict(dict):
    def __missing__(self, key: str) -> str:  # pragma: no cover - defensive
        return "{" + key + "}"


def _fmt(template: str, params: Mapping[str, Any] | None) -> str:
    if not params:
        return template
    return template.format_map(_SafeDict(params))


# Each entry maps a stable message code to (title, hint) per language.
_MESSAGES: dict[str, dict[str, tuple[str, str | None]]] = {
    # --- system -----------------------------------------------------------
    "console_utf8_ok": {
        "en": ("Console output code page is 65001 (UTF-8).", None),
        "zh-CN": ("控制台输出代码页是 65001（UTF-8）。", None),
    },
    "console_codepage": {
        "en": (
            "Console output code page is {cp}, not UTF-8.",
            "Run `chcp 65001` in this terminal or use Windows Terminal; AI agent logs and Chinese text need UTF-8.",
        ),
        "zh-CN": (
            "控制台输出代码页是 {cp}，不是 UTF-8。",
            "在当前终端运行 `chcp 65001`，或改用 Windows Terminal；AI Agent 日志和中文文本需要 UTF-8。",
        ),
    },
    "console_cp_unknown": {
        "en": ("Could not detect the console code page (no console attached).", None),
        "zh-CN": ("无法检测控制台代码页（当前未连接控制台）。", None),
    },
    "system_not_windows": {
        "en": ("Non-Windows platform: Windows console checks were skipped.", None),
        "zh-CN": ("当前不是 Windows 平台，已跳过 Windows 控制台检查。", None),
    },
    # --- encoding ---------------------------------------------------------
    "utf8_env_ok": {
        "en": ("Python UTF-8 mode is enabled ({detail}).", None),
        "zh-CN": ("Python UTF-8 模式已启用（{detail}）。", None),
    },
    "utf8_env_ok_pending": {
        "en": ("Python UTF-8 mode is enabled for new terminals ({detail}).", None),
        "zh-CN": ("Python UTF-8 模式已对新终端启用（{detail}）。", None),
    },
    "utf8_env_missing": {
        "en": (
            "Python UTF-8 mode is not enabled (PYTHONUTF8 is not set).",
            "Run `envcheckup --fix` to set PYTHONUTF8=1 for your user account (new terminals only), or set it manually. It prevents GBK-related UnicodeEncodeError in agent output. Legacy scripts that rely on the system code page (GBK) for file I/O may need explicit `encoding=`.",
        ),
        "zh-CN": (
            "Python UTF-8 模式未启用（未设置 PYTHONUTF8）。",
            "运行 `envcheckup --fix` 可为当前用户设置 PYTHONUTF8=1（仅对新终端生效），也可手动设置；它能避免 GBK 导致的 UnicodeEncodeError。依赖系统代码页（GBK）读写文件的旧脚本可能需要显式指定 `encoding=`。",
        ),
    },
    "utf8_env_disabled": {
        "en": (
            "Python UTF-8 mode is disabled (PYTHONUTF8=0).",
            "Run `envcheckup --fix` to set PYTHONUTF8=1 (new terminals only). It prevents GBK-related UnicodeEncodeError in agent output. Legacy scripts that rely on the system code page (GBK) for file I/O may need explicit `encoding=`.",
        ),
        "zh-CN": (
            "Python UTF-8 模式被禁用（PYTHONUTF8=0）。",
            "运行 `envcheckup --fix` 可设置 PYTHONUTF8=1（仅对新终端生效）；它能避免 GBK 导致的 UnicodeEncodeError。依赖系统代码页（GBK）读写文件的旧脚本可能需要显式指定 `encoding=`。",
        ),
    },
    "utf8_env_invalid": {
        "en": (
            "PYTHONUTF8 has an invalid value ({value}); Python refuses to start with this value.",
            "Only `1` (enable) and `0` (disable) are valid. Run `envcheckup --fix` to set PYTHONUTF8=1, or remove the variable.",
        ),
        "zh-CN": (
            "PYTHONUTF8 的值非法（{value}），Python 会因此无法启动。",
            "只接受 `1`（启用）或 `0`（禁用）。运行 `envcheckup --fix` 可改为 PYTHONUTF8=1，或删除该变量。",
        ),
    },
    "acp_legacy": {
        "en": (
            "Windows system code page (ACP) is {cp}; legacy tools may still encode Chinese text as GBK.",
            "Prefer UTF-8-aware tools; `envcheckup --fix` sets PYTHONUTF8=1 for Python.",
        ),
        "zh-CN": (
            "Windows 系统代码页（ACP）是 {cp}，旧工具仍可能用 GBK 编码中文。",
            "优先使用支持 UTF-8 的工具；`envcheckup --fix` 会为 Python 设置 PYTHONUTF8=1。",
        ),
    },
    "pythonioencoding_non_utf8": {
        "en": (
            "PYTHONIOENCODING is set to a non-UTF-8 value ({value}).",
            "Unset PYTHONIOENCODING or set it to `utf-8` (optionally `utf-8:replace`); a non-UTF-8 value overrides Python's UTF-8 output and can bring back GBK garbling.",
        ),
        "zh-CN": (
            "PYTHONIOENCODING 被设置为非 UTF-8 的值（{value}）。",
            "取消 PYTHONIOENCODING，或改为 `utf-8`（可写 `utf-8:replace`）；非 UTF-8 值会覆盖 Python 的 UTF-8 输出，导致 GBK 乱码。",
        ),
    },
    "locale_utf8": {
        "en": ("Locale looks UTF-8 friendly ({detail}).", None),
        "zh-CN": ("区域设置对 UTF-8 友好（{detail}）。", None),
    },
    "locale_non_utf8": {
        "en": (
            "Locale is not UTF-8 ({detail}).",
            "Set LANG=C.UTF-8 (or your language with UTF-8) in your shell profile.",
        ),
        "zh-CN": (
            "区域设置不是 UTF-8（{detail}）。",
            "在 shell 配置中设置 LANG=C.UTF-8（或带 UTF-8 的区域设置）。",
        ),
    },
    # --- path -------------------------------------------------------------
    "path_ok": {
        "en": ("PATH looks healthy ({count} entries).", None),
        "zh-CN": ("PATH 状态良好（共 {count} 项）。", None),
    },
    "path_duplicates": {
        "en": (
            "PATH contains duplicate entries ({count}).",
            "Run `envcheckup --fix` to remove duplicates from your user PATH (a backup is written first).",
        ),
        "zh-CN": (
            "PATH 中有 {count} 个重复项。",
            "运行 `envcheckup --fix` 可清理用户 PATH 中的重复项（会先写备份）。",
        ),
    },
    "path_duplicates_manual": {
        "en": (
            "PATH contains duplicate entries ({count}).",
            "The duplicates come from system or session PATH; remove them manually in the system environment variables.",
        ),
        "zh-CN": (
            "PATH 中有 {count} 个重复项。",
            "重复项来自系统或当前会话 PATH，请到「系统环境变量」中手动清理。",
        ),
    },
    "path_missing": {
        "en": (
            "PATH points to missing folders ({count}): {sample}.",
            "Remove stale entries or reinstall the matching tool.",
        ),
        "zh-CN": (
            "PATH 中有 {count} 个目录不存在：{sample}。",
            "移除失效条目，或重新安装对应工具。",
        ),
    },
    "path_empty": {
        "en": (
            "PATH contains empty entries ({count}).",
            "Run `envcheckup --fix` to remove empty entries from your user PATH.",
        ),
        "zh-CN": (
            "PATH 中有 {count} 个空项。",
            "运行 `envcheckup --fix` 可清理用户 PATH 中的空项。",
        ),
    },
    "path_empty_manual": {
        "en": (
            "PATH contains empty entries ({count}).",
            "The empty entries come from system or session PATH; remove the extra semicolons manually.",
        ),
        "zh-CN": (
            "PATH 中有 {count} 个空项。",
            "空项来自系统或当前会话 PATH，请手动删除多余的分号。",
        ),
    },
    "path_too_long": {
        "en": (
            "PATH is {length} characters long (some Windows tools truncate above 2048).",
            "Remove duplicates and stale entries, or move long tool folders to shorter paths.",
        ),
        "zh-CN": (
            "PATH 长度达到 {length} 个字符（部分 Windows 工具超过 2048 会截断）。",
            "清理重复与失效项，或把较长的工具目录移到更短的路径。",
        ),
    },
    "path_empty_all": {
        "en": (
            "PATH is empty; commands cannot be found.",
            "Open a new terminal or restore PATH from System Properties > Environment Variables.",
        ),
        "zh-CN": (
            "PATH 为空，系统找不到任何命令。",
            "打开新终端，或在「系统属性 > 环境变量」中恢复 PATH。",
        ),
    },
    # --- tools ------------------------------------------------------------
    "tool_ok": {
        "en": ("{tool} {version} is installed.", None),
        "zh-CN": ("已安装 {tool} {version}。", None),
    },
    "tool_missing": {
        "en": (
            "{tool} is not installed.",
            "Install it with `{install}`, then reopen your terminal.",
        ),
        "zh-CN": (
            "未安装 {tool}。",
            "可用 `{install}` 安装，装完重开终端。",
        ),
    },
    "tool_outdated": {
        "en": (
            "{tool} {version} is installed, older than the recommended {min_version}.",
            "Update it with `{install}`, then reopen your terminal.",
        ),
        "zh-CN": (
            "已安装 {tool} {version}，低于建议版本 {min_version}。",
            "可用 `{install}` 更新，完成后重开终端。",
        ),
    },
    "npm_bin_not_in_path": {
        "en": (
            "npm's global bin folder is not on PATH: {dir}.",
            "Add `{dir}` to your user PATH, then reopen the terminal, so globally installed CLIs such as codex, claude, or opencode are found.",
        ),
        "zh-CN": (
            "npm 全局 bin 目录不在 PATH 中：{dir}。",
            "把 `{dir}` 加入用户 PATH 后重开终端，否则全局安装的 codex、claude、opencode 等 CLI 会找不到。",
        ),
    },
    # --- git --------------------------------------------------------------
    "git_unavailable": {
        "en": ("Git is not installed; Git configuration checks were skipped.", None),
        "zh-CN": ("未安装 Git，已跳过 Git 配置检查。", None),
    },
    "git_identity_ok": {
        "en": ("Git identity is configured: {name} <{email}>.", None),
        "zh-CN": ("Git 身份已配置：{name} <{email}>。", None),
    },
    "git_identity_missing": {
        "en": (
            "Git identity is incomplete (missing: {missing}).",
            'Run `git config --global user.name "Your Name"` and `git config --global user.email "you@example.com"`; commits fail without them.',
        ),
        "zh-CN": (
            "Git 身份不完整（缺少：{missing}）。",
            '运行 `git config --global user.name "Your Name"` 和 `git config --global user.email "you@example.com"`，否则无法提交。',
        ),
    },
    "git_longpaths_on": {
        "en": ("Git core.longpaths is enabled.", None),
        "zh-CN": ("Git core.longpaths 已启用。", None),
    },
    "git_longpaths_off": {
        "en": (
            "Git core.longpaths is not enabled.",
            "Run `envcheckup --fix` to set `core.longpaths true` globally so Git handles paths longer than 260 characters.",
        ),
        "zh-CN": (
            "Git core.longpaths 未启用。",
            "运行 `envcheckup --fix` 可全局设置 `core.longpaths true`，让 Git 支持超过 260 字符的路径。",
        ),
    },
    "git_quotepath_on": {
        "en": (
            "Git core.quotepath is on (non-ASCII filenames are shown as escaped octal).",
            "Run `envcheckup --fix` to set `core.quotepath false` so `git status` shows Chinese/non-ASCII filenames.",
        ),
        "zh-CN": (
            "Git core.quotepath 处于开启状态（非 ASCII 文件名会显示为八进制转义）。",
            "运行 `envcheckup --fix` 可设置 `core.quotepath false`，让 `git status` 正常显示中文等非 ASCII 文件名。",
        ),
    },
    "git_quotepath_off": {
        "en": ("Git core.quotepath is off (non-ASCII filenames are shown as-is).", None),
        "zh-CN": ("Git core.quotepath 已关闭（非 ASCII 文件名原样显示）。", None),
    },
    "git_autocrlf_set": {
        "en": ("Git core.autocrlf is {value}.", None),
        "zh-CN": ("Git core.autocrlf 当前为 {value}。", None),
    },
    "git_autocrlf_unset": {
        "en": (
            "Git core.autocrlf is not set.",
            "Set it explicitly (`git config --global core.autocrlf true` or `input`) to avoid CRLF surprises between Windows and other tools.",
        ),
        "zh-CN": (
            "Git core.autocrlf 未设置。",
            "显式设置（`git config --global core.autocrlf true` 或 `input`），避免 Windows 与其他工具之间出现 CRLF 差异。",
        ),
    },
    # --- proxy ------------------------------------------------------------
    "proxy_configured": {
        "en": ("Proxy environment variables are set: {detail}.", None),
        "zh-CN": ("已设置代理环境变量：{detail}。", None),
    },
    "proxy_invalid": {
        "en": (
            "{var} is not a valid proxy URL.",
            "Use a URL like `http://host:port` or `socks5://host:port`, or unset {var}.",
        ),
        "zh-CN": (
            "{var} 不是合法的代理 URL。",
            "请使用 `http://host:port` 或 `socks5://host:port` 形式的 URL，或取消 {var}。",
        ),
    },
    "proxy_credentials": {
        "en": (
            "{var} embeds credentials in the proxy URL.",
            "Keep this variable private; envcheckup never prints the password.",
        ),
        "zh-CN": (
            "{var} 的 URL 中内嵌了凭据。",
            "请勿泄露该变量；envcheckup 不会打印密码。",
        ),
    },
    "proxy_no_localhost": {
        "en": (
            "Proxy is set, but NO_PROXY does not cover localhost (127.0.0.1 / ::1).",
            "Add `localhost,127.0.0.1,::1` to NO_PROXY so local MCP servers and local model APIs bypass the proxy.",
        ),
        "zh-CN": (
            "已设置代理，但 NO_PROXY 未包含本机地址（localhost / 127.0.0.1 / ::1）。",
            "在 NO_PROXY 中加入 `localhost,127.0.0.1,::1`，让本地 MCP 服务器与本地模型 API 绕过代理。",
        ),
    },
    "proxy_none": {
        "en": ("No proxy or CA bundle variables are set (using system defaults).", None),
        "zh-CN": ("未设置代理或 CA 证书变量（使用系统默认配置）。", None),
    },
    "ca_bundle_ok": {
        "en": ("{var} points to an existing file: {path}.", None),
        "zh-CN": ("{var} 指向的文件存在：{path}。", None),
    },
    "ca_bundle_missing": {
        "en": (
            "{var} does not point to an existing file: {path}.",
            "Fix the path or unset {var}; TLS requests from Python/Node tools may fail while it is set.",
        ),
        "zh-CN": (
            "{var} 未指向存在的文件：{path}。",
            "请修正路径或取消 {var}；只要它存在，Python/Node 工具的 TLS 请求可能失败。",
        ),
    },
    # --- agents -----------------------------------------------------------
    "agent_cli_ok": {
        "en": ("{agent} CLI is installed.", None),
        "zh-CN": ("已安装 {agent} CLI。", None),
    },
    "agent_cli_none": {
        "en": (
            "No supported AI coding agent CLI found (looked for opencode, codex, claude).",
            "Install one (e.g. `npm install -g @openai/codex`, `npm install -g @anthropic-ai/claude-code`, or `npm install -g opencode-ai`), or skip this check with `--skip agents`.",
        ),
        "zh-CN": (
            "未找到受支持的 AI 编程 Agent CLI（查找了 opencode、codex、claude）。",
            "可安装其一（如 `npm install -g @openai/codex`、`npm install -g @anthropic-ai/claude-code`、`npm install -g opencode-ai`），或用 `--skip agents` 跳过此项。",
        ),
    },
    "config_ok": {
        "en": ("{agent} config `{path}` is valid (MCP servers: {mcp_count}).", None),
        "zh-CN": ("{agent} 配置 `{path}` 有效（{mcp_count} 个 MCP 服务器）。", None),
    },
    "config_ok_plain": {
        "en": ("{agent} config `{path}` is valid.", None),
        "zh-CN": ("{agent} 配置 `{path}` 有效。", None),
    },
    "config_invalid": {
        "en": (
            "{agent} config `{path}` is invalid {fmt}: {error}.",
            "Fix the syntax; JSONC comments and trailing commas are only allowed in OpenCode .jsonc files, and Codex TOML must be valid.",
        ),
        "zh-CN": (
            "{agent} 配置 `{path}` 不是合法的 {fmt}：{error}。",
            "请修正语法；JSONC 注释和尾逗号只允许在 OpenCode 的 .jsonc 文件中，Codex 的 TOML 必须合法。",
        ),
    },
    "config_unreadable": {
        "en": (
            "{agent} config `{path}` could not be read: {error}.",
            "Check file permissions and encoding (UTF-8 expected).",
        ),
        "zh-CN": (
            "无法读取 {agent} 配置 `{path}`：{error}。",
            "请检查文件权限与编码（应为 UTF-8）。",
        ),
    },
    "mcp_section_invalid": {
        "en": (
            "{agent} config `{path}`: `{key}` should be an object keyed by server name.",
            "Fix the structure of the MCP section.",
        ),
        "zh-CN": (
            "{agent} 配置 `{path}` 中的 `{key}` 应为以服务器名为键的对象。",
            "请修正 MCP 配置段的结构。",
        ),
    },
    "mcp_entry_invalid": {
        "en": (
            "{agent} config `{path}`: MCP servers missing a valid `command` or `url` ({count}): {names}.",
            "Set `command` (local stdio server) or `url` (remote server) for each entry, or remove the broken entry.",
        ),
        "zh-CN": (
            "{agent} 配置 `{path}` 中有 {count} 个 MCP 服务器缺少有效的 `command` 或 `url`：{names}。",
            "请为每个条目设置 `command`（本地 stdio 服务器）或 `url`（远程服务器），或删除损坏的条目。",
        ),
    },
    "config_none": {
        "en": (
            "No AI agent configuration files found yet.",
            "Checked: {paths}. This is normal for a fresh setup.",
        ),
        "zh-CN": (
            "尚未发现 AI Agent 配置文件。",
            "已检查：{paths}。全新环境里这是正常的。",
        ),
    },
    "toml_parser_unavailable": {
        "en": (
            "{agent} config `{path}` was skipped: parsing TOML needs Python 3.11+.",
            "Run envcheckup with Python 3.11 or newer to validate TOML configs.",
        ),
        "zh-CN": (
            "已跳过 {agent} 配置 `{path}`：解析 TOML 需要 Python 3.11+。",
            "请使用 Python 3.11 或更新版本运行 envcheckup 以校验 TOML 配置。",
        ),
    },
    # --- shell ------------------------------------------------------------
    "shell_not_windows": {
        "en": ("PowerShell policy and long path checks apply to Windows only.", None),
        "zh-CN": ("PowerShell 执行策略与长路径检查仅适用于 Windows。", None),
    },
    "ps_policy_ok": {
        "en": ("PowerShell execution policy is {policy}.", None),
        "zh-CN": ("PowerShell 执行策略为 {policy}。", None),
    },
    "ps_policy_restricted": {
        "en": (
            "PowerShell execution policy is {policy}.",
            "Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` in PowerShell so npm/venv .ps1 scripts can run.",
        ),
        "zh-CN": (
            "PowerShell 执行策略为 {policy}。",
            "在 PowerShell 中运行 `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`，否则 npm/venv 的 .ps1 脚本可能无法执行。",
        ),
    },
    "ps_policy_unknown": {
        "en": (
            "Could not read the PowerShell execution policy.",
            "Check it with `Get-ExecutionPolicy -List` in PowerShell.",
        ),
        "zh-CN": (
            "无法读取 PowerShell 执行策略。",
            "可在 PowerShell 中用 `Get-ExecutionPolicy -List` 查看。",
        ),
    },
    "long_paths_on": {
        "en": ("Windows long path support is enabled (LongPathsEnabled=1).", None),
        "zh-CN": ("Windows 长路径支持已开启（LongPathsEnabled=1）。", None),
    },
    "long_paths_off": {
        "en": (
            "Windows long path support is disabled (LongPathsEnabled=0).",
            'As admin run `reg add "HKLM\\SYSTEM\\CurrentControlSet\\Control\\FileSystem" /v LongPathsEnabled /t REG_DWORD /d 1 /f` and reboot; `envcheckup --fix` also sets Git core.longpaths.',
        ),
        "zh-CN": (
            "Windows 长路径支持未开启（LongPathsEnabled=0）。",
            '以管理员身份运行 `reg add "HKLM\\SYSTEM\\CurrentControlSet\\Control\\FileSystem" /v LongPathsEnabled /t REG_DWORD /d 1 /f` 并重启；`envcheckup --fix` 还会为 Git 设置 core.longpaths。',
        ),
    },
    "long_paths_unknown": {
        "en": ("Could not read LongPathsEnabled from the registry.", None),
        "zh-CN": ("无法从注册表读取 LongPathsEnabled。", None),
    },
    "terminal_wt_ok": {
        "en": ("Windows Terminal (wt.exe) is installed.", None),
        "zh-CN": ("已安装 Windows Terminal（wt.exe）。", None),
    },
    "terminal_wt_missing": {
        "en": (
            "Windows Terminal (wt.exe) was not found.",
            "Install Windows Terminal from the Microsoft Store for reliable UTF-8 and font rendering.",
        ),
        "zh-CN": (
            "未找到 Windows Terminal（wt.exe）。",
            "建议从 Microsoft Store 安装 Windows Terminal，以获得稳定的 UTF-8 与字体渲染。",
        ),
    },
    # --- common -----------------------------------------------------------
    "check_error": {
        "en": (
            "Check `{check}` failed internally: {error}.",
            "This is a bug in envcheckup; please report it with the command you ran.",
        ),
        "zh-CN": (
            "检查项 `{check}` 内部出错：{error}。",
            "这是 envcheckup 的 bug，请附上运行的命令反馈。",
        ),
    },
    # --- fixes ------------------------------------------------------------
    "fixdesc_python_utf8": {
        "en": ("set user environment variable PYTHONUTF8=1", None),
        "zh-CN": ("设置用户环境变量 PYTHONUTF8=1", None),
    },
    "fixdesc_user_path_dedupe": {
        "en": ("remove {count} duplicate/empty entries from user PATH", None),
        "zh-CN": ("从用户 PATH 移除 {count} 个重复/空项", None),
    },
    "fixdesc_git_longpaths": {
        "en": ("set Git core.longpaths=true", None),
        "zh-CN": ("设置 Git core.longpaths=true", None),
    },
    "fixdesc_git_quotepath": {
        "en": ("set Git core.quotepath=false", None),
        "zh-CN": ("设置 Git core.quotepath=false", None),
    },
    "fix_applied": {
        "en": ("Applied: {desc}.", None),
        "zh-CN": ("已应用：{desc}。", None),
    },
    "fix_planned": {
        "en": ("Would apply: {desc}.", None),
        "zh-CN": ("将应用（试运行）：{desc}。", None),
    },
    "fix_skipped": {
        "en": ("Skipped (nothing to change): {desc}.", None),
        "zh-CN": ("已跳过（无需修改）：{desc}。", None),
    },
    "fix_failed": {
        "en": (
            "Failed: {desc} ({error}).",
            "Nothing was changed for this item. Check permissions and try again.",
        ),
        "zh-CN": (
            "失败：{desc}（{error}）。",
            "该项未做任何改动，请检查权限后重试。",
        ),
    },
}

# UI chrome (rendered text, not finding codes).
_UI: dict[str, dict[str, str]] = {
    "ui_tagline": {
        "en": "environment checkup for AI coding agents",
        "zh-CN": "AI 编程 Agent 开发环境体检",
    },
    "ui_os": {"en": "OS", "zh-CN": "系统"},
    "ui_python": {"en": "Python", "zh-CN": "Python"},
    "ui_terminal": {"en": "Terminal", "zh-CN": "终端"},
    "ui_hint_prefix": {"en": "hint: ", "zh-CN": "建议："},
    "ui_fixable": {"en": "fixable", "zh-CN": "可修复"},
    "ui_summary": {
        "en": "Summary: {ok} ok, {info} info, {warn} warn, {fail} fail",
        "zh-CN": "汇总：{ok} 项通过，{info} 项提示，{warn} 项警告，{fail} 项失败",
    },
    "ui_fixable_count": {
        "en": "{n} fixable with --fix",
        "zh-CN": "{n} 项可用 --fix 修复",
    },
    "ui_fix_hint": {
        "en": "Run `envcheckup --fix` to apply safe fixes.",
        "zh-CN": "运行 `envcheckup --fix` 可修复安全项。",
    },
    "ui_fixes_header": {"en": "Fixes:", "zh-CN": "修复结果："},
    "ui_fixes_header_dry": {"en": "Fixes (dry run):", "zh-CN": "修复预览（试运行）："},
    "ui_nothing_to_fix": {"en": "Nothing to fix.", "zh-CN": "没有可自动修复的项。"},
    "ui_backup_saved": {
        "en": "Backup saved to {path}. Undo with `envcheckup --revert`.",
        "zh-CN": "已备份到 {path}，可用 `envcheckup --revert` 回滚。",
    },
    "ui_dry_run": {
        "en": "Dry run: no changes were written.",
        "zh-CN": "试运行：未写入任何改动。",
    },
    "ui_sev_ok": {"en": "OK", "zh-CN": "通过"},
    "ui_sev_info": {"en": "INFO", "zh-CN": "提示"},
    "ui_sev_warn": {"en": "WARN", "zh-CN": "警告"},
    "ui_sev_fail": {"en": "FAIL", "zh-CN": "失败"},
    "ui_status_applied": {"en": "applied", "zh-CN": "已修复"},
    "ui_status_planned": {"en": "planned", "zh-CN": "将执行"},
    "ui_status_skipped": {"en": "skipped", "zh-CN": "已跳过"},
    "ui_status_failed": {"en": "failed", "zh-CN": "失败"},
    "ui_revert_header": {
        "en": "Reverted from backup: {path}",
        "zh-CN": "已从备份恢复：{path}",
    },
    "ui_restored_count": {
        "en": "Restored {count} change(s).",
        "zh-CN": "已恢复 {count} 项改动。",
    },
    "ui_action_restored": {"en": "restored", "zh-CN": "已恢复"},
    "ui_action_removed": {"en": "removed", "zh-CN": "已移除"},
    "ui_kind_env": {"en": "environment variable", "zh-CN": "环境变量"},
    "ui_kind_git": {"en": "Git setting", "zh-CN": "Git 设置"},
    "ui_list_checks_header": {"en": "Available checks:", "zh-CN": "可用检查项："},
    # Errors
    "err_unsupported_lang": {
        "en": "Unsupported language: {value}. Use `en` or `zh-CN`.",
        "zh-CN": "不支持的语言：{value}。请使用 `en` 或 `zh-CN`。",
    },
    "err_unknown_check": {
        "en": "Unknown check: {value}. Available checks: {available}.",
        "zh-CN": "未知检查项：{value}。可用检查项：{available}。",
    },
    "err_no_checks": {"en": "No checks selected.", "zh-CN": "没有选中任何检查项。"},
    "err_fix_revert_conflict": {
        "en": "Use either --fix or --revert, not both.",
        "zh-CN": "--fix 与 --revert 不能同时使用。",
    },
    "err_dry_run_without_fix": {
        "en": "--dry-run must be used together with --fix.",
        "zh-CN": "--dry-run 需要与 --fix 一起使用。",
    },
    "err_revert_no_backups": {
        "en": "No backup files found in {dir}.",
        "zh-CN": "备份目录 {dir} 中没有找到备份文件。",
    },
    "err_revert_not_found": {
        "en": "Backup file not found: {path}.",
        "zh-CN": "找不到备份文件：{path}。",
    },
    "err_revert_invalid": {
        "en": "Not a valid envcheckup backup file: {path}.",
        "zh-CN": "不是有效的 envcheckup 备份文件：{path}。",
    },
    "err_revert_failed": {
        "en": "Revert failed at {target}: {error}",
        "zh-CN": "恢复 {target} 时失败：{error}",
    },
    "err_internal": {
        "en": "Unexpected error: {error}",
        "zh-CN": "发生意外错误：{error}",
    },
}

# Short titles and descriptions for --list-checks.
CHECK_INFO: dict[str, dict[str, tuple[str, str]]] = {
    "system": {
        "en": ("Console UTF-8 readiness", "OS and console output code page"),
        "zh-CN": ("控制台 UTF-8 就绪情况", "操作系统与控制台输出代码页"),
    },
    "encoding": {
        "en": ("Python UTF-8 mode and locale", "PYTHONUTF8, Windows ACP, and POSIX locale"),
        "zh-CN": ("Python UTF-8 模式与区域设置", "PYTHONUTF8、Windows ACP 与 POSIX 区域设置"),
    },
    "path": {
        "en": ("PATH health", "Duplicates, empty entries, stale folders, and length"),
        "zh-CN": ("PATH 健康度", "重复项、空项、失效目录与长度"),
    },
    "tools": {
        "en": ("Developer tools", "git, python, node, npm, uv, and gh"),
        "zh-CN": ("开发工具", "git、python、node、npm、uv 与 gh"),
    },
    "git": {
        "en": ("Git configuration", "Identity, long paths, quotepath, and autocrlf"),
        "zh-CN": ("Git 配置", "身份、长路径、中文路径显示与换行"),
    },
    "proxy": {
        "en": ("Proxy and CA certificates", "Proxy variables (redacted) and CA bundle paths"),
        "zh-CN": ("代理与 CA 证书", "代理变量（已脱敏）与 CA 证书路径"),
    },
    "agents": {
        "en": ("AI coding agents", "Agent CLIs and config/MCP validity"),
        "zh-CN": ("AI 编程 Agent", "Agent CLI 与配置/MCP 有效性"),
    },
    "shell": {
        "en": (
            "Windows shell settings",
            "PowerShell execution policy, long paths, Windows Terminal",
        ),
        "zh-CN": ("Windows Shell 设置", "PowerShell 执行策略、长路径与 Windows Terminal"),
    },
}

HELP: dict[str, dict[str, str]] = {
    "en": {
        "description": (
            "Environment checkup for AI coding agents: diagnose Windows, encoding, PATH, "
            "developer tools, Git, proxy, and agent config issues, with safe reversible fixes."
        ),
        "epilog": (
            "Examples:\n"
            "  envcheckup\n"
            "  envcheckup --lang zh-CN\n"
            "  envcheckup --fix --dry-run\n"
            "  envcheckup --json --only path,git\n"
            "  envcheckup --revert\n\n"
            "Exit codes: 0 = no failures, 1 = failures (or warnings with --strict), 2 = usage error."
        ),
        "lang": "report language: en or zh-CN (default: en)",
        "json": "print the report as JSON",
        "only": "run only these checks (comma-separated IDs, see --list-checks)",
        "skip": "skip these checks (comma-separated IDs)",
        "list_checks": "list available checks and exit",
        "fix": "apply safe fixes for fixable findings (a backup is written first)",
        "dry_run": "with --fix, show planned changes without writing anything",
        "revert": "restore changes from a backup file (default: latest backup) and exit",
        "no_color": "disable ANSI colors",
        "strict": "exit with code 1 when warnings are present",
        "version": "show the version and exit",
    },
    "zh-CN": {
        "description": (
            "AI 编程 Agent 开发环境体检：检查 Windows 控制台、编码、PATH、开发工具、Git、"
            "代理与 Agent 配置问题，并提供安全、可回滚的修复。"
        ),
        "epilog": (
            "示例：\n"
            "  envcheckup\n"
            "  envcheckup --lang zh-CN\n"
            "  envcheckup --fix --dry-run\n"
            "  envcheckup --json --only path,git\n"
            "  envcheckup --revert\n\n"
            "退出码：0 = 无失败，1 = 有失败（--strict 下警告也算失败），2 = 用法错误。"
        ),
        "lang": "报告语言：en 或 zh-CN（默认 en）",
        "json": "以 JSON 格式输出报告",
        "only": "只运行这些检查项（逗号分隔，见 --list-checks）",
        "skip": "跳过这些检查项（逗号分隔）",
        "list_checks": "列出可用检查项并退出",
        "fix": "自动修复安全项（修改前先写备份）",
        "dry_run": "与 --fix 搭配，只预览要修改的内容，不写入任何改动",
        "revert": "从备份文件恢复改动（默认恢复最近一次备份）并退出",
        "no_color": "禁用 ANSI 颜色",
        "strict": "存在警告时也以退出码 1 结束",
        "version": "显示版本号并退出",
    },
}


def message(
    code: str, lang: str, params: Mapping[str, Any] | None = None
) -> tuple[str, str | None]:
    """Resolve *code* into a localized ``(title, hint)`` pair."""
    entry = _MESSAGES.get(code)
    if entry is None:
        return code, None
    title, hint = entry.get(lang) or entry[DEFAULT_LANG]
    return _fmt(title, params), (_fmt(hint, params) if hint is not None else None)


def has_message(code: str) -> bool:
    """Return True when *code* has localized messages."""
    return code in _MESSAGES


def all_message_codes() -> tuple[str, ...]:
    """Return every known message code (used by tests)."""
    return tuple(_MESSAGES)


def ui(key: str, lang: str, **params: Any) -> str:
    """Resolve a UI string for *lang*."""
    entry = _UI.get(key)
    if entry is None:
        return key
    return _fmt(entry.get(lang) or entry[DEFAULT_LANG], params)


def check_info(check: str, lang: str) -> tuple[str, str]:
    """Return the localized ``(title, description)`` for a check ID."""
    entry = CHECK_INFO.get(check)
    if entry is None:
        return check, ""
    return entry.get(lang) or entry[DEFAULT_LANG]


def help_text(lang: str) -> dict[str, str]:
    """Return argparse help strings for *lang*."""
    return HELP.get(lang) or HELP[DEFAULT_LANG]
