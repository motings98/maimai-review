# 本地工作流

将命令中的 `S` 替换为安装后的技能目录，视频、记录和输出都放到用户工作区，路径有空格时加引号。用 Python 3.11 或 3.12 的隔离环境。先检查已有依赖，缺失时在允许的环境内安装。创建环境后，下文的 python 都指这个环境内的解释器。

```text
python -m venv .maimai-env
# macOS 或 Linux
.maimai-env/bin/python -m pip install -r "S/scripts/requirements.txt"
# Windows
.maimai-env/Scripts/python.exe -m pip install -r "S/scripts/requirements.txt"
```

取帧使用 PyAV、NumPy、Pillow，视频编码使用 PyAV 的 libx264。报告由 Playwright 调用本机 Chrome、Edge 或 Chromium 打印，需可用中文字体。无浏览器时，可在允许安装时运行 `python -m playwright install chromium`，也可用 `--no-pdf` 只生成可打印 HTML 与离线回放。分析脚本无需账号或 API 密钥。不要把新环境建在 Skill 内。

## 取帧

```text
python "S/scripts/frames.py" "input.mp4" survey --hz 0.25 --cols 4 --rows 3 --width 280
python "S/scripts/frames.py" "input.mp4" finish --start 178 --end 185 --hz 2 --width 450
python "S/scripts/frames.py" "input.mp4" digits --crop 480 850 140 50 --start 10 --end 170 --hud 0.5 --hz 18 --width 210 --cols 6 --rows 10
python "S/scripts/frames.py" "input.mp4" detail --crop 140 390 800 1050 --start 62.4 --end 64.3 --hz 0 --width 430 --cols 3 --rows 3
```

上面是四类操作示例，必须看过本次全景后再选秒数与裁框。时间从首个视频帧起算，结束时间不含该帧。默认按元数据转正，显示不对时全程指定 `--rotation 0|90|180|270`，为相对编码画面的顺时针总角度。输出第一行给出转正后的宽高。裁框是转正后全图像素 x、y、宽、高，左上为原点。每次选一个空输出目录。

- 先查看 survey 的各张图，太短的视频缩小采样间隔。用较高分辨率检查结算或局部区域。
- `--hud` 取固定数字区域，按时间窗叠帧取中值并拉伸对比度，减少掠过的手与音符干扰。逐张查看所有数字图，记录跳变和难辨窗口。图下时间是该窗中间的采样时间，不能直接当作掉分时刻。若短时间多个变化被合并，用更小窗口、更高采样率重查或看原帧。相机偏移后重新选框。
- `--hz 0` 逐帧输出，单次不超过 15 秒。细查时按连续区间取图，用目录内 `index.tsv` 中的 seconds 值记录 A/B 时间。图标签为分、秒、毫秒。横向和纵向分别按所截画面宽高换算圈心，切勿把标签栏或格间距算进画面。
- 没有稳定分数区时，以时间顺序分段寻找判定变化，不要把数字模板硬套在其他机位上。不要忘记覆盖最初、最后的可玩段。若视频有变速或剪辑，仅对当前文件做时间定位。

## 填写分析记录

按 [示例 JSON](example.json) 结构写一局一份 UTF-8 文件。示例为虚构数字，只说明字段格式。必须用这次视频的证据替换。

| 字段 | 约定 |
|---|---|
| song、difficulty、achievement | 曲名必填，不明写“曲名待确认”。后两项是可直接展示的文字，可省略。达成率保留原片位数及百分号。 |
| rotation、crop | 可省略，和取帧的转向、裁框保持一致。只设置全局裁框，确保全曲重要动作都在框内。 |
| result_time、result_crop | 结算帧秒数和裁框。没有结算时省略。裁框默认沿用 crop，上传公开版前避开姓名、头像和旁人。 |
| totals | 结算 great、good、miss 三个计数。没看清填 null。不可根据已找出的片段反推结算数。 |
| summary、practice | summary 是本局观察字符串，practice 是练习建议字符串数组。把覆盖情况、计分依据和未核实项写进摘要，建议约百字。 |
| before、after | 可选的片段前后留时，单位秒，默认各 0.7，取 0.1 到 4。 |
| events | 按事件列数组。a、b 为不同原帧的数值秒数，a 早于 b，间隔最多 12 秒。分不开的同组动作合并。 |
| mark_a、mark_b | 每帧可选 [x,y,r]，圈心分别按裁后宽、高归一化，半径按短边归一化。右下方的 x 与 y 均大于 0.5。圈不准就省略。 |
| title、judge、why、how | 简短动作标题、判定、证据与原因、改法，均必填。证据和改法各建议不超过 70 字。 |
| confidence | 画面可见、推断、待核实 三选一。标注整组最不确定的一项，正文解释。 |
| great、good、miss | 每组新增数量。确知没有才填 0，看不出填 null。MISS 筛选只用已记入的 miss 正数。 |
| loss | 该组已核实的掉分百分点，正数或零，无法定量填 null。注意 0.05 个百分点填 0.05。 |

## 生成结果

```text
python "S/scripts/build.py" "input.mp4" reviewed.json review-out
```

- 输出路径必须尚不存在。得到 report.pdf 和 replay.html。HTML 内嵌截取的无声 H.264 片段，可独立打开。默认片段长边最多 900 像素，很多事件时可调至 `--size 640`。数据太多时按原片时间拆成几份独立报告并分别标出覆盖范围。
- 如果 PDF 打印失败，程序退出码为 2，保留回放及 report.html。检查字体、长文本、浏览器，修复后用新目录重试。必要时说明只能交付可打印版本。在已有浏览器中打印可选 A4、背景图形、无页眉页脚。
- PDF 和回放共用记录。回放用源帧的实际时间做时间标签，相邻帧在播放器里等间隔播放。可变帧率素材的速度可能近似。网页是否能播取决于浏览器能否解码 H.264，必要时在 Chrome 或 Edge 中复核。
- 检查每个标注和已知计数。成片、原始记录、参考文件、截图缓存不是 Skill 的组成部分，不要复制进分发包。
