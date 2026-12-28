# 取帧、核对与导出

将 `S` 换成实际技能目录。使用 Python 3.11 或 3.12，命令在单独的工作区运行，每次选新输出目录。先检查已有依赖，需要时创建虚拟环境，之后的 python 指环境内的解释器。路径有空格时加引号。

```text
python -m venv .maimai-env
# macOS / Linux
.maimai-env/bin/python -m pip install -r "S/scripts/requirements.txt"
# Windows
.maimai-env/Scripts/python.exe -m pip install -r "S/scripts/requirements.txt"
```

## 1　看懂片源

先看全景，再根据这局素材选时间和裁框。下列命令是不同场景的例子，不能照搬坐标。短片要提高采样率。

```text
python "S/scripts/frames.py" input.mp4 overview --hz 0.5 --cols 3 --rows 3 --width 420
python "S/scripts/frames.py" input.mp4 finish --start 116 --end 120 --hz 2 --width 940 --cols 1 --rows 2
python "S/scripts/frames.py" input.mp4 digits --crop 920 152 164 42 --start 10 --end 110 --changes 3 --width 220 --cols 5 --rows 8
python "S/scripts/frames.py" input.mp4 median --crop 480 850 140 50 --start 10 --end 110 --hud 0.5 --hz 18 --width 210 --cols 6 --rows 8
python "S/scripts/frames.py" input.mp4 detail --crop 140 390 800 1050 --start 62.4 --end 64.3 --hz 0 --width 440 --cols 3 --rows 2
```

- 时间均从首个视频帧起算，结束时间不包含该帧。默认依元数据转正。若显示不对，全程指定 `--rotation 0|90|180|270`，即相对编码画面的顺时针总角度。脚本会打印转正后的宽高。裁框是转正后原图的像素 `x y 宽 高`，左上为零点。
- `--changes 3` 对固定读数区按原生帧率比较相邻帧平均亮度绝对差，留首帧及差异达阈值的帧。先在几秒内试，漏细微变化就调低，压缩噪声多就调高或缩小裁框。数字滚动、动画会多次入选。它不会识别数字或判定。
- `--hud` 对固定数字区按时间窗取中值并增强对比度，降低遮挡影响。图下为窗口中间的采样时刻。它可能吞掉同窗多个变化，勿用它确定单颗时刻。镜头移动后重新选框。
- `--hz 0` 连续取原帧，每次不超过 15 秒。用 `index.tsv` 的 seconds 记录原片秒数。裁小后看不清就提高宽度并减少行列。图片中的标签、边距不参与坐标换算。

## 2　建立可复核记录

单画面参考 [example.json](example.json)，双画面和结算表参考 [split.json](split.json)。两份都只含虚构示例。每局一份 UTF-8 JSON，脚本不提供视觉识别。示例中的字段按需要填写。

| 范围 | 字段 | 含义 |
|---|---|---|
| 整局 | song、difficulty、achievement | 曲名必填，未知写“曲名待确认”。难度和达成率为可选字符串，达成率按原片保留小数及百分号。 |
| 整局 | summary、practice | 本局观察字符串和练习建议字符串数组。写出覆盖时段、判定依据、未核实处和优先顺序。 |
| 整局 | rotation、crop | 旋转角度、原片裁框。单屏保留手和判定线，双屏只框游戏直录。 |
| 整局 | hand_crop、hand_offset、sync_evidence | 同一文件含多路画面时，分别裁出手元和谱面。手元片源秒数 = 谱面秒数 + hand_offset。机摄画面晚出现 0.08 秒就填 0.08。明确偏移（含零）需提供对齐依据。偏移不定则填 null，按原片同时刻展示，可在 sync_evidence 记录实测误差。 |
| 整局 | result_time、result_crop | 结算秒数和裁框。无结算时省略。分屏的结算可能在另一块区域，需单独框选，避开姓名和头像。 |
| 整局 | totals、breakdown | totals 为 great、good、miss 的整局计数，未知填 null。breakdown 仅在常规 DX 结算五行都看清时提供，见下节。 |
| 整局 | before、after | 回放前后留时，默认各 0.7 秒，可设 0.1 至 4 秒。 |
| 每个事件 | a、b | events 数组的两帧原片秒数，a 早于 b，间隔最多 12 秒。逐次写入真实时间，不能用录像的墙上时钟。 |
| 每个事件 | mark_a、mark_b | 可选圈注 [x,y,r]，以本事件对应的单个 crop 为准，圈心除以宽、高，半径除以短边。不要用合成画面的宽度。 |
| 每个事件 | hand_mark_a、hand_mark_b | 可选，规则同上，相对 hand_crop。手被挡住或左右手不明时可不圈。两幅图不会在暂停时跳到不同机位。 |
| 每个事件 | title、judge、why、how | 必填短标题、判定内容、可见证据和具体建议。why 写判定首现位置、计数或相邻音符等可查事实。 |
| 每个事件 | hands、cause、confidence | 手元观察和原因推断分别填写，可省略。confidence 必填，画面可见、推断、待核实三选一。按最不确定的结论标记，在正文写清确定和存疑之处。 |
| 每个事件 | note_type、great、good、miss、break_p | 可选音符类型用结算行名。三个失误计数只记新增，明确没有填 0，未知填 null。break_p 单独记 BREAK 普通 PERFECT 数，不计入粉绿漏。 |
| 每个事件 | loss、loss_source | 正数或零，单位百分点。可留 null。脚本能核算时自动填写，否则手填需写明同口径读数或计算依据，无依据不展示。 |

## 3　计分与证据自查

完整的 breakdown 含 TAP、HOLD、SLIDE、TOUCH、BREAK 五行，每行依次填 [CRITICAL PERFECT, PERFECT, GREAT, GOOD, MISS]。不要把 SLIDE 的星头漏判直接记成轨道漏判，不要把 BREAK 普通 P 记成普通 TAP。无法确认类型时省略 note_type。初次核对可先填空 events。

```text
python "S/scripts/scoring.py" reviewed.json
python "S/scripts/build.py" input.mp4 reviewed.json proof --proof-only
```

计分按常规舞萌 DX。TAP、TOUCH、HOLD、SLIDE、BREAK 基础权重为 1、1、2、3、5，绝赞有独立奖励。使用完整精度核对四位截断值。多种绝赞档位都能解释结算时，不向某一颗分配确定分值。展示值逐颗四舍五入，整局勿将已舍入值相加。特殊规则、旧计分模式或结算读不全时省略 breakdown。脚本报矛盾先复读结算和有争议的事件，勿通过改计数强行对齐。规则参考 [SEGA 关于绝赞奖励的说明](https://maimai.sega.jp/news/2019-08-07/) 和 [分值表](https://gamerch.com/maimai/533719)。

`--proof-only` 可先只填事件 a、b 和裁框。每组输出一张四格图，顺序为 PRE（A 前）、A、B、POST（B 后）。双屏时每格左手元右谱面。逐组确认首次出字、前后读数和实际落点，还不清楚就回看连续原帧。密集段相隔一帧也可能是两个不同判定，勿凭同色残影决定次数。

## 4　最终导出

```text
python "S/scripts/build.py" input.mp4 reviewed.json review-out
```

得到 report.pdf 和 replay.html。单画面默认长边最多 900 像素，双画面默认两格各 600×600，保持宽高比。体积太大时可加 `--size 640` 或按时段拆分，注明范围。所有播放器时间标签对应片源帧，播放采用等间隔，变帧率素材速度近似。回放内嵌无声 H.264，建议用 Chrome 或 Edge 离线查看。

依赖 PyAV 的 libx264 和可用中文字体。Playwright 优先使用 Chrome、Edge 或 Chromium。浏览器不可用时，可在允许时用 `python -m playwright install chromium`，也可以加 `--no-pdf` 得到可打印报告和回放。自动打印失败退出码为 2，保留 report.html 与 replay.html。修复后换新目录重试。

旧记录中的 crop_a、crop_b 属于非标准扩展。迁移时先看两幅原图，按内容分别设 hand_crop 和 crop，删去旧字段，把手部圈注改为相对新手元裁框的 hand_mark_a/b。不要在技能目录存放原片或输出。
