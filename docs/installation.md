# 多 Agent 安装指南

只需安装一次。先在下表找到 Agent，再选 [ZIP 安装](../README.md#安装-skill)或 [Skills CLI](#cli)。ZIP 固定为 v1.0.0，CLI 从仓库默认分支获取源码。

不用命令行也可以安装。解压 [完整 ZIP](https://github.com/concealme/city-promo-film/releases/download/v1.0.0/city-promo-film-v1.0.0.zip)，将整个 `city-promo-film` 文件夹复制到下表的用户目录。已下载仓库时，复制其中的 `skills/city-promo-film` 即可。保留脚本、模板和参考文档。

## Agents

`~` 代表当前用户主目录，Windows 资源管理器中可输入 `%USERPROFILE%`。下表列出默认用户目录与 [Skills CLI](https://github.com/vercel-labs/skills/blob/main/docs/agents.md) 的目标名。CLI 路径按 1.11.0 验证，其他版本可能不同。共享同一个目录的 Agent 可以共用一份安装。

| Agent | 用户目录 | CLI 的 `-a` 参数 |
| --- | --- | --- |
| [DeepSeek Harness（DSH）](#dsh) | `~/.dsh/skills/` 或 `~/.agents/skills/` | 用 ZIP 或下方 DSH 命令 |
| [Codex](https://developers.openai.com/codex/skills/) | `~/.agents/skills/` | `codex` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `~/.claude/skills/` | `claude-code` |
| [Cursor](https://cursor.com/docs/context/skills) | `~/.agents/skills/` | `cursor` |
| [GitHub Copilot](https://docs.github.com/en/copilot/concepts/agents/about-agent-skills) | `~/.agents/skills/` | `github-copilot` |
| [Gemini CLI](https://geminicli.com/docs/cli/skills/) | `~/.agents/skills/` | `gemini-cli` |
| [OpenCode](https://opencode.ai/docs/skills/) | `~/.agents/skills/` | `opencode` |
| [Kimi Code CLI](https://moonshotai.github.io/kimi-cli/en/customization/skills.html) | `~/.agents/skills/` | `kimi-code-cli` |
| Cline | `~/.agents/skills/` | `cline` |
| [OpenClaw](https://docs.openclaw.ai/tools/skills) | `~/.openclaw/skills/` | `openclaw` |
| Qwen Code | `~/.qwen/skills/` | `qwen-code` |
| [Trae](https://docs.trae.ai/ide/skills) 国际版 / 国内版 | `~/.trae/skills/` / `~/.trae-cn/skills/` | `trae` / `trae-cn` |
| Qoder 国际版 / 国内版 | `~/.qoder/skills/` / `~/.qoder-cn/skills/` | `qoder` / `qoder-cn` |
| CodeBuddy | `~/.codebuddy/skills/` | `codebuddy` |
| Antigravity | `~/.gemini/config/skills/` | `antigravity` |
| Windsurf | `~/.codeium/windsurf/skills/` | `windsurf` |

## DSH

[DeepSeek Harness 的文件系统技能提供器](https://github.com/deepseek-ai/deepseek-harness/tree/master/packages/skill/skill-filesystem)会扫描用户目录和项目目录。已按 README 安装到共享目录时，直接开新会话即可。只想在一个项目使用时，将文件夹放在该项目的 `.dsh/skills/city-promo-film/` 下。

如果只有 ZIP，解压后把整个 `city-promo-film` 目录放进 `%USERPROFILE%\.dsh\skills\`（Windows）或 `~/.dsh/skills/`（macOS 和 Linux）。

如果已下载仓库源码，在本仓库根目录运行下面任一段即可单独安装到 DSH。命令会优先使用自定义的 `DSH_HOME`。共享目录由 `DSH_AGENTS_HOME` 决定，默认是 `~/.agents` 下的 `skills`。

**Windows PowerShell**

```powershell
$base = if ($env:DSH_HOME) { $env:DSH_HOME } else { Join-Path $HOME '.dsh' }
$root = Join-Path $base 'skills'
$dest = Join-Path $root 'city-promo-film'
if (Test-Path -LiteralPath $dest) {
    Write-Warning "已存在，跳过复制 $dest"
} else {
    New-Item -ItemType Directory -Force -Path $root -ErrorAction Stop | Out-Null
    Copy-Item -LiteralPath '.\skills\city-promo-film' -Destination $dest -Recurse -ErrorAction Stop
    Get-Item -LiteralPath (Join-Path $dest 'SKILL.md')
}
```

**macOS / Linux**

```sh
root="${DSH_HOME:-$HOME/.dsh}/skills"
if [ -e "$root/city-promo-film" ]; then
  echo "已存在，跳过复制"
else
  mkdir -p "$root" && cp -R skills/city-promo-film "$root/" &&
    ls "$root/city-promo-film/SKILL.md"
fi
```

在 DSH 新会话中输入“请加载 city-promo-film，按杭州案例说明镜尾放大幅度和字幕处理，先不要渲染”。检查是否提到末尾 0.8 秒放大 1.6%、字幕位置和大小保持固定。若当前会话在远程主机运行，请检查该主机上的技能目录。

## CLI

已安装 Git 和 Node.js 22.20.0 或以上版本时，可以用 [Vercel Skills CLI](https://github.com/vercel-labs/skills/blob/main/docs/commands.md) 直接安装。把下面的 `claude-code` 替换为表中目标名。运行前先备份同名技能，CLI 可能替换已有文件。

**Windows PowerShell**

```powershell
npx.cmd skills@1.11.0 add concealme/city-promo-film --skill city-promo-film -a claude-code -g --copy
```

**macOS / Linux**

```sh
npx skills@1.11.0 add concealme/city-promo-film --skill city-promo-film -a claude-code -g --copy
```

- `-g` 安装给当前用户。只在本项目使用时，进入目标项目根目录并去掉 `-g`。
- `--copy` 复制实际文件，避免依赖符号链接。多个目标可写成 `-a codex claude-code openclaw`。
- 想先检查仓库，可运行 `npx skills@1.11.0 add concealme/city-promo-film --list`。在 PowerShell 里使用 `npx.cmd`。

## 验证与排查

1. 确认目标目录下直接存在 `city-promo-film/SKILL.md` 和 `city-promo-film/scripts/export.py`。不要多套一层仓库或版本文件夹。
2. 新开会话。Codex 输入 `$city-promo-film`，Claude Code 输入 `/city-promo-film`，其他 Agent 可直接要求“使用 city-promo-film 为成都设计六镜分镜”。若识别到旧版，先检查当前项目是否还有一份同名技能。
3. 运行在 WSL、容器或远程开发环境中的 Agent 需要在对应环境里安装。WSL 内使用 Linux 命令，Windows 主机上的 PowerShell 命令只安装到 Windows 用户目录。
4. 只做调研或分镜时无需启动渲染器。要输出视频，按[本地制作](../README.md#本地制作)准备 Python、依赖、字体和素材。Windows 使用默认 NumPy 路径，保持 `CITY_PROMO_NATIVE` 未设置。无法执行本地脚本的客户端可先生成方案、提示词和修改清单。
