# 舞萌手元复盘 · maimai-review

把一局舞萌 DX（maimai）的手元交给 AI Agent，按原片时间找出掉分点，核对粉、绿、MISS。既能单看某一拍，也能生成整局的**圈注 PDF** 和**离线逐帧回放**。

[下载最新版安装包](https://github.com/motings98/maimai-review/releases/latest/download/maimai-review.zip) · [查看 Skill 源码](skills/maimai-review/SKILL.md) · [查看版本记录](https://github.com/motings98/maimai-review/releases)

**需要什么环境？** 这套 [Agent Skill](https://agentskills.io/home) 用 Python 从视频取帧，再由模型看图判断。只要模型能看懂截图，就不必直接支持 MP4。完整复盘还需要 Agent 能读取原片、运行 Python、把生成的图片交给模型并保存结果。

## v1.4　扫键时，外键和内屏都要看

- **外蹭内、内蹭外**　扫过 2 号外键时，掌缘可能带到 A2。点 A2 时，指尖也可能顺带拍到 2 号外键。若后面还有一颗 2，复盘会查前一颗是否已判、另一侧有没有新动作、后一颗是否已进入判定窗并提前出粉或出绿。
- **看着同时，判定不同**　同拍一手打内屏、一手拍外键，出现不同判定时，会对照同局的相似动作、左右手和出判结果。单次录像不够测出固定延迟。

PDF 与离线网页分开写外键和 A 区观察。点回放里的「前一颗出判」「外键」「内屏」「目标出判」可检查原帧。看不清就写明遮挡，避免把一个跨界手势直接算成两次击打。详见[内外输入复核](skills/maimai-review/references/workflow.md#内外输入复核)。

### v1.3　星星收尾和下一颗一起看

- **划过头蹭绿**　比如弧线星星收在 A4，手继续扫进 A5，5 号 TAP 出了 FAST GOOD。复盘会对照星星是否已经划完、手何时进入邻区，以及另一只手有没有提前按外键。
- **防蹭留尾**　比如为了避开 A6，手从 B6 往里收，没回到 A5。复盘会跟到尾判，检查最后一段是否一直残留，排除稍后补完的情况。

PDF 和回放将星星尾判、邻键判定分开写。网页可点「轨道末段」「收尾动作」「邻键判定」跳到原帧。标签来自 Agent 核实的时间。画面看不清或时序冲突时，原因保留为待核实。详见[两类收尾的复查方法](skills/maimai-review/references/mechanics.md#星星划过头还是为了防蹭没划到尾)。

### 结合判定机制查原因

**绝赞小 P 默认收起。** 绝赞判为 PERFECT 时，基础分拿满，奖励分低于 CRITICAL PERFECT。复盘会照常核对整局达成率。平时只看粉、绿、MISS，冲高分时在回放上方勾选「显示绝赞小 P」。同一片段的编号保持不变。绝赞的 GREAT、GOOD 和 MISS 始终保留。

想要两份 PDF，可以告诉 Agent「常规报告照旧，再给我一份包含绝赞小 P 的 PDF」。对应参数是 `--with-break-p-pdf`。直接要求展示小 P 时可用 `--show-break-p`。

- **双押和连点**　先看出判前的引导圈、音符半径和 EACH 提示。两颗几乎同时出字，也可能是前一颗晚、后一颗早。
- **查蹭键**　把前一条滑动与下一颗星头放到一起看，核对哪只手可能提前进了哪个区。手被挡住时保留其他可能。
- **查跳区**　按滑轨形状生成判定段，区分同段任选、允许跳区、受保护的区段和扇形三路。结合实际消除位置和尾判复核。
- **动手核对**　HTML 中点时间标签定位原帧。带路径的事件可点选判定段查看触区示意图。绿色表示路径中的区，橙边表示对照区。示意图不能读取机台的真实触摸记录。

查看[判定机制、来源与示例](skills/maimai-review/references/mechanics.md)。在仓库根目录也能用 Python 单独查路线，无需安装视频依赖。

```sh
python skills/maimai-review/scripts/mechanics.py "1-4" A2
python skills/maimai-review/scripts/mechanics.py "1V75"
python skills/maimai-review/scripts/mechanics.py "1w5"
```

触区示意按判定段绘制，参考 TRG 的 *maimai slide notes touch sensor usage* 和 [MaiMuriDX](https://github.com/Minepig/MaiMuriDX)。判定研究和模拟与实际版本可能有差异，请以原片和同版本实机复查为准。

### 双视角回放与结算核对

- **分屏回放**　同一玩家有手元和游戏直录时，PDF 并排放两路画面，网页播放和暂停都能切换双屏、手元或谱面。机位有延迟时可标明偏移和依据。
- **逐颗核实**　把接近判定线的 A 帧和判定出现的 B 帧分开，逐颗核对能拆开的连判。报告分开写画面、手势和推断。看不清触键就保留疑点。
- **结算核算**　常规 DX 结算表清晰时，核对达成率和绝赞普通 PERFECT。拍不到结算时保留局部判断。脚本负责取帧、计分和生成报告，判定识别仍需要模型看图。

**从旧版升级**　如果旧的技能目录内有原片、分析记录或报告，先把整个目录备份到技能搜索路径以外。解压新版到原位置，开新会话。把视频放在工作区，导出到新目录。不要混用新旧脚本。

## 第一次用

在电脑上建个文件夹，放入手元视频，再用 Agent 打开这个文件夹。下文称它为「工作区」，用 `play.mp4` 代表你的文件名。用远程 Agent 时，把视频放到远端可访问的工作区。

**让 Agent 安装**　如果它能访问 GitHub 和管理文件，直接把下面这段发给它。

```text
请检查这个仓库里的舞萌手元复盘 Skill，并按你当前客户端的规则安装到本工作区。
https://github.com/motings98/maimai-review/tree/main/skills/maimai-review
请保留完整的 maimai-review 目录，有同名旧版时先别覆盖。
按 references/workflow.md 检查 Python 环境和依赖，告诉我怎么确认技能已经加载。
```

**手动安装**　下载并解压 [maimai-review.zip](https://github.com/motings98/maimai-review/releases/latest/download/maimai-review.zip)，把整个 `maimai-review` 文件夹放到下表对应位置。目录从当前工作区根目录算起，缺少的父目录可以新建。安装后开一个新会话。

## 各客户端怎么安装和调用

选自己使用的客户端。手动安装后，打开对应目录应直接看到 `SKILL.md`、`scripts/`、`assets/` 和 `references/`。点击客户端名称可查看官方说明。

| 客户端 | 工作区内的安装目录 | 如何开始复盘 |
| --- | --- | --- |
| [CodeBuddy IDE](https://www.codebuddy.cn/docs/ide/Features/Skills) / [CLI](https://www.codebuddy.cn/docs/cli/skills) | `.codebuddy/skills/maimai-review/` | 新会话发送「请用 maimai-review 复盘 play.mp4」。CLI 可用 `/skills` 检查加载情况 |
| [Claude Code](https://code.claude.com/docs/en/skills) | `.claude/skills/maimai-review/` | 输入 `/maimai-review 复盘 play.mp4` |
| [Gemini CLI](https://geminicli.com/docs/cli/skills/) | `.gemini/skills/maimai-review/` | 用 `/skills reload` 刷新，`/skills list` 确认。发送「请用 maimai-review 复盘 play.mp4」，按提示确认启用 |
| [Cursor](https://cursor.com/docs/context/skills) | `.cursor/skills/maimai-review/` | 在 Agent 对话中输入 `/`，选中 `maimai-review`，再写「复盘 play.mp4」 |
| [VS Code · GitHub Copilot](https://code.visualstudio.com/docs/agents/reference/agent-skills-reference) | `.github/skills/maimai-review/` | 在 Copilot 的 [Agent 对话](https://code.visualstudio.com/docs/agent-customization/agent-skills)中输入 `/`，选择 `maimai-review`，补上「复盘 play.mp4」 |
| [OpenCode](https://opencode.ai/docs/skills/) | `.opencode/skills/maimai-review/` | 发送「请用 skill 工具加载 maimai-review，复盘 play.mp4」 |
| [OpenClaw](https://docs.openclaw.ai/tools/skills) | `skills/maimai-review/` | 在目标 Agent 的工作区安装，发送 [`/skill maimai-review 复盘 play.mp4`](https://docs.openclaw.ai/tools/slash-commands) |
| [Codex](https://developers.openai.com/codex/skills/) | `.agents/skills/maimai-review/` | 输入 `$maimai-review 复盘 play.mp4`，也可从 `/skills` 选择 |

<details>
<summary>习惯用终端？Claude Code 和 Gemini CLI 可以直接从 GitHub 安装</summary>

在放视频的工作区根目录运行对应的一条命令即可。已有同名技能时，先检查是否需要保留旧版。

Claude Code 可用 [Vercel 的 skills 命令行工具](https://github.com/vercel-labs/skills)，需要 Node.js 和 Git。

```sh
npx skills add motings98/maimai-review --skill maimai-review -a claude-code --copy
```

Gemini CLI 可用自带的安装命令。

```sh
gemini skills install https://github.com/motings98/maimai-review.git --path skills/maimai-review --scope workspace
```

</details>

<details>
<summary>用的是 Claude 网页版或桌面版？</summary>

按 [Claude 的上传说明](https://support.claude.com/en/articles/12512180-use-skills-in-claude)开启代码执行与文件创建，在 `Plugins → Add → Upload plugin` 上传未解压的 `maimai-review.zip`，确认技能已启用。旧界面可从 `Customize → Skills → + → Create skill → Upload a skill` 进入。

普通聊天的[附件格式列表](https://support.claude.com/en/articles/8241126-upload-files-to-claude)未列出 MP4。生成回放需要让 Agent 读取原始视频，可以用本机的 Claude Code。若只想确认一个动作，可以上传连续关键帧，问「请用 maimai-review 看这几张图，漏的是单点还是长条？」

</details>

**其他 Agent**　如果客户端支持 [Agent Skills](https://agentskills.io/specification)，按客户端说明放入完整目录，再用自然语言要求加载 `maimai-review`。如果没有 Skill 菜单，也可以把解压后的文件夹放在视频旁边，发送「请先读 `maimai-review/SKILL.md`，按其中的工作流复盘 `play.mp4`」。

## CodeBuddy 第一次使用

确认工作区里的文件是 `.codebuddy/skills/maimai-review/SKILL.md`，视频可放在工作区根目录。在能调用本地工具的会话中发送下面这段。

```text
请加载 maimai-review 复盘 play.mp4。先截全景和结算，调用可用的看图工具（如 ViewImage），
指出手元、谱面的位置，读出一个可核实的数字。分屏时保留两路，检查延迟。
按原片逐帧核对到线和出字，拆开能分辨的连续判定，另查绝赞小 P，默认收起。
请按判定机制查双押、蹭键和跳区，分开星头与轨道。检查星星划过头蹭到下一颗 TAP、为防蹭而留尾。关键动作加可点选的时间标签。
检查四时刻证据图后生成 PDF 和离线 HTML。只收到文字摘要时请说明，手看不清不要猜。
```

如何判断看图是否正常？在原片对照 Agent 报出的数字、判定位置和手的移动。按照 [CodeBuddy CLI 的工具说明](https://www.codebuddy.cn/docs/cli/release-notes/v2.173.0)，ViewImage 可能直接传图，也可能返回图像描述，取决于模型和接入方式。以 [DeepSeek V4.1 Flash](https://api-docs.deepseek.com/zh-cn/api/list-models/) 为例，模型支持图片输入，High 表示推理强度。仅凭模型名和档位无法确认实际传入了哪些画面。

## 可以直接复制的复盘请求

**看整局**　可以把上表简短的「复盘 play.mp4」换成下面这段，保留各自的技能调用方式。

```text
帮我复盘 play.mp4。按原片时间列出掉分点，对照结算核对粉、绿、MISS。绝赞小 P 也核算，默认收起。
先核对同押和连点。每颗 TAP 和星头都看外键与同号 A 区，查外蹭内、内蹭外及混打的判定差异。遇到滑动时查星头、轨道消除、蹭键和跳区，重点区分划过头蹭绿和防蹭留尾，给出动作关键帧和下一把怎么改。看不清的标为待核实。
生成带圈注的 PDF 和能逐帧回看的 HTML，最后告诉我最值得先练的地方。
```

**只看一拍**　把时间换成想查的片段。

```text
帮我看 play.mp4 的 01:25 到 01:30。漏的是前面的单点，还是后面的长条？
请对照音符到线、MISS 出现和长条亮起的几帧，解释你判断的依据。
```

| 生成的文件 | 怎么看 |
| --- | --- |
| `report.pdf` | 首页看结算核对和练习建议，后面按时间对照两张关键帧、判定和改法。 |
| `replay.html` | 在浏览器里按时间或掉分量排序，也能只看 MISS。点 A 看到线或动作，点 B 看判定。可选显示绝赞小 P。分屏可单独放大手元或谱面。方向键可以逐帧检查，最低支持 ⅛ 倍速循环播放。 |

## 第一次运行遇到问题

- **找不到技能**　检查是否多套了一层 `maimai-review/`，以及 Agent 打开的工作区是否正确。重新加载技能或新建会话后再试。
- **Gemini CLI 装好了却找不到 maimai-review**　用 `/permissions` 查看[工作区信任设置](https://geminicli.com/docs/cli/trusted-folders/)。仅在确认目录内容可信时信任当前文件夹，再运行 `/skills reload` 和 `/skills list`。
- **能读视频却看不了画面**　请 Agent 先截一张图并描述图中的按键和双手。只能执行脚本、无法查看截图时，不能可靠判断掉分。
- **缺少依赖或没有 PDF**　让 Agent 按[本地工作流](skills/maimai-review/references/workflow.md)准备 Python 3.11 或 3.12 和[依赖](skills/maimai-review/scripts/requirements.txt)。导出 PDF 还需要 Chrome、Edge 或 Chromium 和中文字体。缺少浏览器时可用 `--no-pdf` 生成可打印的 `report.html` 和离线回放。

拍摄时尽量拍到整圈按键、双手、判定线和计数，打完后多留几秒结算画面。缺少结算时只能核对拍到的部分。分享前检查 PDF 截图和 HTML 内嵌的无声片段中是否有玩家名、头像或旁人。手元无需提交到 GitHub。

**验证范围**　在 Codex 环境验证过取帧、结算核算、PDF 生成和双视角离线回放。两类收尾用合成记录和模拟画面测试过，实际归因仍需逐帧检查手元。CodeBuddy 的用法按官方文档整理，尚未在 CodeBuddy 与 DeepSeek 组合下做整局实测。在独立工作区试过 Claude Code 的安装命令和 Gemini CLI 的安装、技能识别。其余用法按各客户端文档整理，尚未在每个平台做整局复盘。
