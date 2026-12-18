# 城市文旅宣传片生成器 · city-promo-film

从一座城市里选出几件有辨识度的事物，用相近的轮廓、真实的动作和同一段音乐把它们连起来。这个中文 Skill 提供策划和分镜方法，也附带可离线运行的 Python 合成工具。

[Windows 安装](#windows-powershell) · [macOS / Linux 安装](#macos--linux) · [DeepSeek Harness（DSH）](docs/installation.md#dsh) · [各 Agent 安装对照表](docs/installation.md#agents)

**[▶ 下载杭州《一盏湖山》样片][hangzhou-film]** · 15.36 秒 · 1080p · MP4 · 5.7 MB

[![杭州《一盏湖山》六镜分镜，点击下载有声样片](docs/hangzhou.jpg)][hangzhou-film]

[hangzhou-film]: https://github.com/concealme/city-promo-film/releases/download/v1.0.0/hangzhou-v003-1080p.mp4

[下载 v1.0.0](https://github.com/concealme/city-promo-film/releases/tag/v1.0.0) · [杭州完整工程](https://github.com/concealme/city-promo-film/releases/download/v1.0.0/hangzhou-v003.zip) · [制作流程](skills/city-promo-film/SKILL.md)

## 从石拱到茶盏

[《一盏湖山》](skills/city-promo-film/references/hangzhou-case.md)用 15.36 秒讲杭州。石拱接荷叶，露珠接藕粉，虾仁落下后在茶芽后停稳。六镜各 64 帧，最后 0.8 秒主体画面渐放大 1.6%，字幕保持原尺寸。下载杭州工程后打开 00-从这里开始.md，可直接看片或重新渲染。工程内有 AI 底图、提示词、专用动效源码、无字视频、字体、音色及分轨。

[《一杯上海》](skills/city-promo-film/references/shanghai-case.md)展示 18 镜的时间线、字幕合并与局部修改。仓库仅提供方法和回归测试。

## 安装 Skill

下载 [city-promo-film-v1.0.0.zip](https://github.com/concealme/city-promo-film/releases/download/v1.0.0/city-promo-film-v1.0.0.zip)，在 ZIP 所在文件夹打开终端，按系统选择一段命令。无需 Node.js 或管理员权限。小红书 RED 专用包和杭州工程包另有用途。

默认安装到 [Codex](https://developers.openai.com/codex/skills/) 与 [DSH](https://github.com/deepseek-ai/deepseek-harness/tree/master/packages/skill/skill-filesystem) 都能读取的 `.agents/skills`。只给 DSH 使用时将第一行的 `.agents` 改为 `.dsh`，Claude Code 改为 `.claude`。已有可用版本（例如 `~/.codex/skills/city-promo-film`）无需重复安装。

### Windows PowerShell

也可用资源管理器解压，将整个 `city-promo-film` 文件夹放进 `%USERPROFILE%\.agents\skills\`。如目标目录不存在，先创建它。

```powershell
$root = Join-Path $HOME '.agents/skills'
& {
    $zip = '.\city-promo-film-v1.0.0.zip'
    $skill = Join-Path $root 'city-promo-film'
    if (Test-Path -LiteralPath $skill) { throw "已存在，请先备份并移走旧目录：$skill" }
    $hash = (Get-FileHash -LiteralPath $zip -Algorithm SHA256 -ErrorAction Stop).Hash
    if ($hash -ne 'a7db1d1dacf1f0eca97fc2da463c624a0f9afadb94ab9a43dee56dfbd431b98d') { throw '请重新下载 v1.0.0 完整包' }
    Expand-Archive -LiteralPath $zip -DestinationPath $root -ErrorAction Stop
    Get-Item -LiteralPath (Join-Path $skill 'SKILL.md')
}
```

### macOS / Linux

```sh
root="$HOME/.agents/skills"
if [ -e "$root/city-promo-film" ]; then
  echo "已存在，请先备份并移走旧目录"
else
  mkdir -p "$root" && unzip -qn city-promo-film-v1.0.0.zip -d "$root" &&
    ls "$root/city-promo-film/SKILL.md"
fi
```

使用 Cursor、Copilot、Gemini CLI、OpenCode、OpenClaw、Kimi、Qwen、Trae 等，或希望通过 npx 从 GitHub 安装，见[多 Agent 安装指南](docs/installation.md)。

### 在新对话中试用

先发送“使用 city-promo-film 策划一支杭州短片，先给我六镜分镜表，暂不生成素材”。只做策划无需安装 Python。以下是 Codex 的调用示例。

1. 使用 $city-promo-film 策划一支成都短片，从盖碗茶开始，先给我分镜表。
2. 使用 $city-promo-film 分析附带参考片的转场，为泉州重新设计一组镜头。
3. 使用 $city-promo-film 按确认的方案制作关键静帧，保留无字底图。
4. 使用 $city-promo-film 只调整杭州的藕粉和虾仁，输出两镜样片。
5. 使用 $city-promo-film 将确认稿导出为 4K、1080p 和小红书竖版封面。

## 本地制作

默认按方案、静帧、样片分阶段确认。联网调研和生成新图需宿主提供相应工具与额度。合成需要 Python 3.9+、NumPy、OpenCV、Pillow、SciPy 和 FFmpeg（可用 imageio-ffmpeg）。以下在解压后的 `hangzhou-v003` 内运行，先试两镜，再按需用最后一行导出全片。

**Windows PowerShell**（建议 Python 3.11 或 3.12，使用默认 NumPy 动效）

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r ".\03-Skill工程\skills\city-promo-film\requirements.txt"
.\.venv\Scripts\python.exe ".\重新渲染.py" reel --shots root,shrimp
.\.venv\Scripts\python.exe ".\重新渲染.py" deliver
```

若找不到 `py`，确认 `python --version` 显示 Python 3 后，将第一行的 `py -3` 换成 `python`。无需激活虚拟环境或修改 PowerShell 执行策略。

**macOS / Linux**（可选 C++17 加速）

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r 03-Skill工程/skills/city-promo-film/requirements.txt
.venv/bin/python 重新渲染.py reel --shots root,shrimp
.venv/bin/python 重新渲染.py deliver
```

新项目参见[命令手册](skills/city-promo-film/references/delivery.md)。通过 CITY_PROMO_FONT 指定字体，CITY_PROMO_SAMPLES 指向弦乐采样目录。用 fork 复制版本，按镜号改 project.json 后用 reel 验证。deliver 输出横版视频、静帧、分镜表、修改表、SRT、音轨和检查报告。4K 输出含放大素材。复杂动作需另备实拍或模拟片段，自动检测后仍需人工审片。

## 测试与许可

安装依赖后运行 `python3 -m unittest discover -s tests`，设置 CITY_PROMO_NATIVE=1 可测试 C++17。运行 `python3 tools/package.py` 构建两个 Skill 包。

源码、模板和文档采用 [MIT](LICENSE)。杭州示例中贡献者有权授权的内容采用 MIT。南西初夏宋基于思源宋体修改，随工程保留 SIL OFL 1.1 和署名。[VSCO 2 CE](https://github.com/sgossner/VSCO-2-CE) 弦乐采样采用 CC0。详情见示例的 05-本地资源/素材说明.md。
