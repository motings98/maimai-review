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

### 配置、触区和可点选的关键时刻

参见[判定机制](mechanics.md)。下列字段写在单个事件里。旧记录也可直接打开。只写能确认的路径，路径不明先填文字。

| 字段 | 写法 |
|---|---|
| pattern | 描述出判前的谱面顺序、颜色和到线关系。做双押判断时注明同圈、同步或谱面证据。 |
| slide | 需要核对的那一条滑轨，按 simai 单轨记号填写。可能是干扰来源，和掉判音符可属于两条轨道。字符大小写有区别。 |
| check_zone | 对照某一触区，例如 A4、B4、C1、D3、E2。搭配 slide 使用。网页的橙色边框只表示对照区。 |
| player_note | 玩家明确补充的观察。模型的推测只写在 cause。 |
| checkpoints | 最多 6 个 [原片秒数, 标签]，按时间递增，落在当前片段回放窗口内。用实际帧时间，标签不超过 24 字。网页可逐个跳转。 |
| input_check | TAP 或星头涉及外键、同号 A 区、同位连点及内外判定差异时填写，含未能确定来源的边界观察。 |
| tail_check | 星星收尾和邻键 TAP 有关联时填写。网页按下面记录追加检查点，PDF 和网页并列显示两个判定。 |

以下虚构事件把上一条轨道与受影响的星头分开记录。时间、键位请按原片替换。

```json
{
  "a": 18.15, "b": 18.25,
  "title": "3 到 6 下划时检查 A4",
  "note_type": "TAP", "great": 0, "good": 1, "miss": 0,
  "judge": "4 号星头 FAST GOOD",
  "pattern": "3 到 6 的直线经过 B4，此时 4 号还有一颗向外移动的星头。",
  "slide": "3-6", "check_zone": "A4",
  "why": "星头还没到线便消失，4 号出现 FAST GOOD。随后 6 号轨道尾判 CP。",
  "hands": "下划的手经过 B4 外侧，另一手挡住了指尖。",
  "cause": "可能蹭到 A4，也可能是另一只手提前按到 4 号外键。",
  "how": "仅收窄 3 到 6 的接触面，复查 4 号头判和 6 号尾判。",
  "confidence": "推断",
  "checkpoints": [[18.05, "上一条起手"], [18.15, "交叠"], [18.25, "星头绿"], [18.5, "轨道尾判"]]
}
```

### 内外输入复核

先按[手势和判定对照](mechanics.md#内外输入与同号连点)逐颗看两侧，记录有辨别价值的观察。以下是虚构的事件，实际要用原片秒数。`input_check` 与 `tail_check` 可同时存在。它只补充观察，不增加事件或分值。

```json
{
  "a": 12.200, "b": 12.300,
  "title": "扫过 2 时，下一颗 2 提前出绿",
  "note_type": "TAP", "judge": "2 号 FAST GOOD", "great": 0, "good": 1, "miss": 0,
  "pattern": "两颗 2 先后到线。对照同版本谱面与前后拍点，掌缘移入时第二颗已在早判窗内。",
  "hands": "右手沿外键扫过，掌缘随后滑进屏边，左手仍在 7 附近。",
  "why": "第一颗出 CP，第二颗提前消失，2 号新出 FAST GOOD，连击再加一。",
  "cause": "可能是掌缘带到 A2，也可能是主动连点过早。",
  "how": "保持原来的两拍，只收住扫键手的掌缘，复查第二颗 2。", "confidence": "推断",
  "input_check": {
    "case": "外蹭内", "key": 2, "outer": "指尖先落在键帽一侧", "inner": "掌缘随后滑进屏边",
    "outer_at": 12.167, "inner_at": 12.267, "first_key": 2, "first_at": 12.200,
    "window": "已入窗", "cross": "新跨入"
  }
}
```

| 字段 | 如何填写 |
|---|---|
| case、key | 可选「外蹭内」「内蹭外」「内外时差」「边界复核」。key 是本次掉判的目标号 1–8。只见一颗、持续占区、看不清顺序、未认清触发来源，用「边界复核」，在 cause 保留替代解释。 |
| outer、inner | 分开写外键和 A 区的可见动作，遮挡就写遮挡。各 1–80 字。内蹭外需看到内屏手势在先，之后指尖、侧指或掌根移向同号键帽。 |
| outer_at、inner_at | 两侧各取一个可复查的观察帧，秒数按游戏时间轴填写，双画面由 hand_offset 对齐。可以同帧。未见动作就省略或填 null，不用判定时间补齐。 |
| first_key、first_at | 疑似误触带早下一颗时，记前一颗的键号与独立出判首帧。当前事件 b 是下一颗的新判定。前一颗若也掉分，另按实际判定记一次，勿在本条重复。 |
| window、cross | 第二次动作时后继「已入窗」「未入窗」或「不明」，在 pattern 给依据。另一侧「新跨入」「持续覆盖」或「不明」，指录像所见的手势。方向性推断须同号、有新动作且后继独立早判。 |
| comparison | 复核内外时差时用 1–80 字写同条件的其他时刻、打法与结果。异号同押可另填 outer_key、inner_key，默认均为 key。只见一次差异或两路未校准时用「边界复核」。 |

**同拍混打的对照示例**　下例只替换事件里的 `input_check`，还要在 pattern、hands、why 分别写实际的同拍依据、左右手动作和两颗判定，b 指目标 5 的出判。这里无需同位前一颗或第二次动作。两侧同一观察帧允许合并显示，不能据此量出硬件时差。

```json
{
  "case": "内外时差", "key": 5, "outer_key": 1, "inner_key": 5,
  "outer": "右手指尖落到键帽", "inner": "左手指腹贴屏",
  "outer_at": 24.15, "inner_at": 24.15,
  "comparison": "同机同设置下 20.15、24.15 秒同型双押均外键 CP、内屏 LATE GREAT，尚需换手对照"
}
```

回放标签跳到观察帧。`--proof-only` 另存 `001-input.jpg` 等图，按时间对照 FIRST（前一颗出判）、OUTER（外键）、INNER（A 区）、TARGET（目标出判）。原帧重合、时序矛盾、机位未对齐或证据不足时先修订结论。脚本只核对填写内容和取帧，无法自动识别传感器和谱面入窗时刻。

### 星星收尾复核

每次看到邻键早判或星星末段残留，按[收尾复查方法](mechanics.md#星星划过头还是为了防蹭没划到尾)向前和向后核对。确认属于途中蹭键、同位撞尾、跳区或正常补完时按常规记录。需要检验**收尾过冲**或**防蹭留尾**时，把下列字段并入事件。示例只说明写法，秒数和判定均为虚构。

**弧线划到 A4 后又扫入 A5，下一颗早绿。** 这一绿归 5 号 TAP。原始 A/B 仍围绕这颗 TAP，SLIDE 尾判用来验证前一条已完成。

```json
{
  "slide": "1>4", "check_zone": "A5", "note_type": "TAP",
  "pattern": "外圈弧到 4 号，5 号单点仍在向判定线移动。",
  "hands": "划弧的手经过 A4 后，手缘继续扫入 A5。",
  "tail_check": {
    "case": "收尾过冲", "track_state": "消尽",
    "slide_result": "CP", "tap_result": "FAST GOOD",
    "track_at": 12.30, "motion_at": 12.35, "tap_at": 12.38
  }
}
```

**为避 A6 内收，没拐回 A5。** 这一绿归 SLIDE 本体。核实末段直到超时仍未收完，另用手动检查点标记最终尾判。没有玩家说明时只推测防蹭意图。

```json
{
  "slide": "8-5", "check_zone": "A6", "note_type": "SLIDE",
  "pattern": "直线经 B6 到 A5，6 号另有一颗 TAP。",
  "hands": "手到 B6 附近向内收，在 A5 前离开。",
  "tail_check": {
    "case": "防蹭留尾", "track_state": "末段未消",
    "slide_result": "LATE GOOD", "tap_result": "PERFECT",
    "motion_at": 24.20, "track_at": 24.40, "tap_at": 24.60
  },
  "checkpoints": [[24.72, "确认尾判"]]
}
```

- `case` 可填「收尾过冲」「防蹭留尾」「待核实」。`track_state` 记录独立观察，填「消尽」「末段未消」「后来补完」「前段停滞」或「待核实」。对照区 `check_zone` 填风险 TAP 的内屏 A 区，终点由 `slide` 推导。遇到干扰来自其他滑轨、没有对应 TAP 时，改用 `pattern`、`hands`、`checkpoints` 分别标出两轨。
- `slide_result` 只填轨道尾判，`tap_result` 只填邻键判定。用明确的单一档位，如 CP、PERFECT、FAST GOOD、LATE GREAT、MISS。只见绿但早晚不明可填 GOOD。详细观察写在 `why`，不要把假设填成判定。两个结果只作对照，脚本不会据此增加掉分。两边都掉判时分别按实际音符计数，绝赞仍按 BREAK 处理。
- `track_at` 是末段消尽或收手后仍残留的证据帧，不能用延迟显示的尾判字替代。`motion_at` 是扫入邻区或开始避让、收手的帧。`tap_at` 是邻键新判定首帧。全部用回放窗口内的原片游戏时间，分屏需从手元时刻减去 `hand_offset`。不确定的值用 null 或省略，勿为补齐标签编造时间。
- 标签按实际时间排列，与手动检查点同帧时合并。关键先后无法区分、证据不足或信息互相矛盾时，保留可见判定，原因写待核实。脚本只校验部分矛盾，不能替代看图。若复查排除原假设，修订整条记录及关联练习。

## 3　计分与证据自查

完整的 breakdown 含 TAP、HOLD、SLIDE、TOUCH、BREAK 五行，每行依次填 [CRITICAL PERFECT, PERFECT, GREAT, GOOD, MISS]。不要把 SLIDE 的星头漏判直接记成轨道漏判，不要把 BREAK 普通 P 记成普通 TAP。无法确认类型时省略 note_type。初次核对可先填空 events。

```text
python "S/scripts/scoring.py" reviewed.json
python "S/scripts/build.py" input.mp4 reviewed.json proof --proof-only
```

计分按常规舞萌 DX。TAP、TOUCH、HOLD、SLIDE、BREAK 基础权重为 1、1、2、3、5，绝赞有独立奖励。使用完整精度核对四位截断值。多种绝赞档位都能解释结算时，不向某一颗分配确定分值。展示值逐颗四舍五入，整局勿将已舍入值相加。特殊规则、旧计分模式或结算读不全时省略 breakdown。脚本报矛盾先复读结算和有争议的事件，勿通过改计数强行对齐。规则参考 [SEGA 关于绝赞奖励的说明](https://maimai.sega.jp/news/2019-08-07/) 和 [分值表](https://gamerch.com/maimai/533719)。

`--proof-only` 可先只填事件 a、b 和裁框。每组输出一张四格图，顺序为 PRE（A 前）、A、B、POST（B 后）。双屏时每格左手元右谱面。存在 A 前、B 后的检查点时，PRE 和 POST 分别取最早和最晚的检查点。逐组确认首次出字、前后读数和实际落点，还不清楚就回看连续原帧。密集段相隔一帧也可能是两个不同判定，勿凭同色残影决定次数。

有收尾时刻时，同目录另有 `001-tail.jpg` 等按时间排列的证据图。依次对照 TRACK（轨道末段）、MOTION（收尾动作）、TAP（邻键判定）的实际顺序，尤其注意 A、B 之间的变化。遇到同帧、遮挡或轨道稍后消失，回原片用 `--hz 0` 逐帧核实。

### 绝赞小 P 的展示范围

BREAK 的 PERFECT 可以拿满基础分，奖励低于 CRITICAL PERFECT。结算表通常只给出总颗数。能从四位达成率唯一确定同档时再给单颗估值。普通音符的 PERFECT、BREAK 的 CRITICAL PERFECT 都不应作为小 P。

- 每组用 `note_type: "BREAK"`、`break_p: 1` 记录一颗绝赞小 P，`great`、`good`、`miss` 均为 0。只见结算数时写完整 breakdown，保留未定位差额。
- 同帧有常规掉分时建议独立成组，允许一个普通组和一个纯小 P 组使用相同 A 时间。旧记录中混有粉、绿或 MISS 的组始终显示。只过滤纯小 P，绝赞的粉、绿、漏照常列出。
- `summary` 和 `practice` 在两种视图通用。小 P 的专属练习写顶层可选字符串 `break_practice`，只在展开时展示。两种视图都用原始编号，避免跳转后引用错位。常规报告的编号可能不连续。
- 核算、证据图和原始 JSON 仍包含全部记录。隐藏仅影响展示，实际完成率保持不变。网页已内嵌可选片段，不能靠隐藏来删除私密内容。

## 4　最终导出

```text
python "S/scripts/build.py" input.mp4 reviewed.json review-out
```

得到 report.pdf 和 replay.html。默认收起绝赞小 P，网页用「显示绝赞小 P」开关切换。

- 若用户要额外保留完整 PDF，加 `--with-break-p-pdf`。有小 P 时同时生成 report-with-break-p.pdf，网页仍默认收起。
- 若明确要直接展示绝赞小 P，加 `--show-break-p`。主报告和网页首次打开时均显示，网页仍可手动收起。
- `--no-pdf` 时对应报告输出为可打印 HTML。

单画面默认长边最多 900 像素，双画面默认两格各 600×600，保持宽高比。体积太大时可加 `--size 640` 或按时段拆分，注明范围。所有播放器时间标签对应片源帧，播放采用等间隔，变帧率素材速度近似。回放内嵌无声 H.264，建议用 Chrome 或 Edge 离线查看。

依赖 PyAV 的 libx264 和可用中文字体。Playwright 优先使用 Chrome、Edge 或 Chromium。浏览器不可用时，可在允许时用 `python -m playwright install chromium`，也可以加 `--no-pdf` 得到可打印报告和回放。自动打印失败退出码为 2，保留 report.html 与 replay.html。修复后换新目录重试。

旧记录中的 crop_a、crop_b 属于非标准扩展。迁移时先看两幅原图，按内容分别设 hand_crop 和 crop，删去旧字段，把手部圈注改为相对新手元裁框的 hand_mark_a/b。不要在技能目录存放原片或输出。
