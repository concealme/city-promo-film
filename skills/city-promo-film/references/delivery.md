# 本地命令与交付

在项目的上一级工作目录执行。先将 `SKILL` 设为本技能目录的绝对路径，`PROJECT` 设为新建作品目录。使用独立 Python 环境并安装 `requirements.txt` 中的依赖。用 `CITY_PROMO_FONT` 指定有权使用的南西初夏宋-简繁.ttf。字体不随包分发。

## 从方案到成片

以下命令是各阶段的入口。按用户要求停在相应阶段，编号取自实际输出。

```sh
python3 "$SKILL/scripts/project.py" init "$PROJECT" --city 杭州 --title 一盏湖山
python3 "$SKILL/scripts/export.py" "$PROJECT" plan
python3 "$SKILL/scripts/project.py" status "$PROJECT"
```

初始化会创建 `v001/project.json` 和 `media/`。把模板改成当前城市的分镜，再生成方案。用 `init "$PROJECT" --demo` 可改为杭州六镜模板。先执行 `plan` 核对轮廓和拍位，再在 `v001/media/` 准备 bridge.png、lotus.png、pork.png、tea.png 四张无字写实图，以及 root-motion.mp4、shrimp-motion.mp4 两段无字幕、无放大的 25 fps 动态素材（各 64 帧）。它们不随技能提供。根据实际取景调整动效范围。通用模板初始配乐静音，查证城市音乐后设定 `music` 并开启音量。

```sh
python3 "$SKILL/scripts/export.py" "$PROJECT" board --shots 01,02 --width 1280
python3 "$SKILL/scripts/export.py" "$PROJECT" reel --shots 01,02
python3 "$SKILL/scripts/export.py" "$PROJECT" preview
python3 "$SKILL/scripts/export.py" "$PROJECT" deliver
python3 "$SKILL/scripts/export.py" "$PROJECT" cover
```

- `--shots` 使用当前镜号，以逗号分隔。杭州模板用 `bridge,lotus,root,pork,shrimp,tea`。板图默认输出 4K 静帧，`reel` 和 `preview` 默认 1080p。三者可改宽度，320 至 3840，使用 32 的倍数。
- `deliver` 同时生成带字及无字静帧、分镜总览、修改表、SRT、音轨、1080p 和 4K 全片。只需母版用 `master`。`cover` 生成 3:4 三联图及双列长图。各批次独立存放在对应版本的 `outputs/` 下。保留项目配置、媒体、相同字体和本地音色配置以便重建。
- 每次出稿得到新的编号。收到用户对具体批次的明确认可后才运行 `python3 "$SKILL/scripts/project.py" approve "$PROJECT" board-001 --version v001`。脚本记录用户的决定，审稿停点由助手负责。素材签名变化会标记旧稿。
- 执行 `python3 "$SKILL/scripts/project.py" fork "$PROJECT" --version v001` 会复制指定版本的配置和媒体到新版本。编辑新版本，保持旧版意见和输出不变。CSV 用来记录意见，按镜号把采纳的意见同步到 JSON。显式传 `--version v002` 可选择任一版本，默认最新。
- 中断后按原参数追加 `--resume deliver-001`，从已经完成的阶段继续。未完成的视频会重新编码，保留旧片段。源素材改变时另起批次。
- 单独更换无间距分镜板第一格，使用 `python3 "$SKILL/scripts/storyboard.py" board.png 01.png revised.png --columns 3 --index 1`。替换图自带同版字幕，其他格保留原有像素。

## 验片

验片报告核对帧数、画幅、帧率、H.264、AAC 立体声、峰值和解码音轨与混音的时间一致性。黑帧、重复缩略图、切点外跳变列为警告。逐项核对片段，以实际内容判断是否需要调整。检查实拍或写实生成底图的来源、分辨率与授权，关键动作看开始、接触、峰值和离场。视觉真实性、字体缺字和地标结构需另看原图，自动检查无法判断。
