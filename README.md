# 舞萌手元复盘 · maimai-review

把自己的舞萌 DX 手元交给 Codex，按原片时间找掉分点。你可以只问某一拍，也可以拿到整局的**图文 PDF** 和**离线逐帧回放**。

[下载最新版安装包](https://github.com/motings98/maimai-review/releases/latest/download/maimai-review.zip) · [查看版本记录](https://github.com/motings98/maimai-review/releases) · [查看 Skill 源码](skills/maimai-review/SKILL.md)

## 第一次用

**1. 安装**　把下面这段话复制给 Codex。

```text
请检查并安装这个舞萌手元复盘 Skill，安装前保留已有的同名版本。
https://github.com/motings98/maimai-review/tree/main/skills/maimai-review
```

也可以下载上面的 `maimai-review.zip`，把文件交给 Codex，告诉它「检查压缩包，把里面的 maimai-review 安装到我的个人技能目录」。两种方式任选一种。

**2. 上传手元**　安装后新开对话，附上视频，发送下面这句。

```text
$maimai-review 帮我复盘这局手元，按时间列出掉分点，对照结算核对粉、绿、MISS。
给我带圈注的 PDF 和能逐帧回看的 HTML。看不清的地方标为待核实，最后告诉我下一把先练哪三处。
```

只想确认一个动作，可以把时间换成你自己的。

```text
$maimai-review 帮我看 01:25 到 01:30，漏的是前面的单点还是后面的长条？给我看关键帧。
```

**3. 回看**　先翻 PDF 看最值得练的几处，再用浏览器打开 HTML，对照手上的动作。

| 文件 | 怎么看 |
| --- | --- |
| `report.pdf` | 首页看结算核对和练习建议，后面按时间对照两张关键帧、判定和改法。 |
| `replay.html` | 按时间或掉分量排序，也能只看 MISS。点 A 看动作，点 B 看判定，用方向键逐帧检查，最低可用 ⅛ 倍速循环播放。 |

## 怎样拍更容易看清

尽量拍全一圈按键、双手、判定线和计数区域，打完后让结算画面停留几秒。只拍到一小段也可以复盘该段。缺少结算时无法核对整局数量，遮挡或连续判定也可能让具体键位难以确认。

## 运行条件与隐私

- 需要能看图、读取本地视频并运行脚本的 Codex 环境。模型负责看画面和解释判定，脚本负责取帧、统计和生成文件。建议对照关键帧复核。
- 首次使用可请 Codex 按[本地工作流](skills/maimai-review/references/workflow.md)准备 Python 3.11 或 3.12 和[依赖](skills/maimai-review/scripts/requirements.txt)。导出 PDF 还需要 Chrome、Edge 或 Chromium 及中文字体。缺少浏览器时可以先生成可打印的网页。
- 生成的回放自带无声视频片段，可以离线打开。分享 PDF 和 HTML 前，记得检查玩家名、头像和旁人是否入镜。无需把手元提交到 GitHub。
