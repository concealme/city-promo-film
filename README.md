# 城市文旅宣传片生成器 · city-promo-film

从一座城市里选出几件有辨识度的事物，用相近的轮廓、真实的动作和同一段音乐把它们连起来。这个中文 Skill 为 Codex 提供策划和分镜方法，也附带可离线运行的 Python 合成工具。

**[▶ 下载杭州《一盏湖山》样片][hangzhou-film]** · 15.36 秒 · 1080p · MP4 · 5.7 MB

[![杭州《一盏湖山》六镜分镜，点击下载有声样片](docs/hangzhou.jpg)][hangzhou-film]

[hangzhou-film]: https://github.com/concealme/city-promo-film/releases/download/v1.0.0/hangzhou-v003-1080p.mp4

[下载 v1.0.0](https://github.com/concealme/city-promo-film/releases/tag/v1.0.0) · [杭州完整工程](https://github.com/concealme/city-promo-film/releases/download/v1.0.0/hangzhou-v003.zip) · [制作流程](skills/city-promo-film/SKILL.md)

## 从石拱到茶盏

[《一盏湖山》](skills/city-promo-film/references/hangzhou-case.md)用 15.36 秒讲杭州。石拱接荷叶，露珠接藕粉，虾仁落下后在茶芽后停稳。六镜各 64 帧，最后 0.8 秒主体画面渐放大 1.6%，字幕保持原尺寸。下载杭州工程后打开 00-从这里开始.md，可直接看片或重新渲染。工程内有 AI 底图、提示词、专用动效源码、无字视频、字体、音色及分轨。

[《一杯上海》](skills/city-promo-film/references/shanghai-case.md)展示 18 镜的时间线、字幕合并与局部修改。仓库仅提供方法和回归测试。

## 安装到 Codex

在 macOS 或 Linux 下载 Release 中的完整 Skill 并解压。已有同名目录时先备份。RED 版 ZIP 用于小红书，入口位于压缩包根目录。

```sh
mkdir -p ~/.codex/skills
unzip -n city-promo-film-v1.0.0.zip -d ~/.codex/skills
```

也可在仓库根目录执行 `cp -R skills/city-promo-film ~/.codex/skills/`。在新对话里使用以下任一示例。

1. 使用 $city-promo-film 策划一支成都短片，从盖碗茶开始，先给我分镜表。
2. 使用 $city-promo-film 分析附带参考片的转场，为泉州重新设计一组镜头。
3. 使用 $city-promo-film 按确认的方案制作关键静帧，保留无字底图。
4. 使用 $city-promo-film 只调整杭州的藕粉和虾仁，输出两镜样片。
5. 使用 $city-promo-film 将确认稿导出为 4K、1080p 和小红书竖版封面。

## 本地制作

默认按方案、静帧、样片分阶段确认。联网调研和生成新图需宿主提供相应工具与额度。合成需要 Python 3.9+、NumPy、OpenCV、Pillow、SciPy、FFmpeg（可用 imageio-ffmpeg），可选 C++17 加速。以下在解压后的 hangzhou-v003 内运行。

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
