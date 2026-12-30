# 2.2.0 从这里开始

只写词或分镜可直接看[五个实例](field-guide.md)。需要把既定分拍变成工单，用[镜头写作](../references/compose.md)的完整命令。想做一图多参，先看[如何选择素材路径](../references/sheet.md)。

## 先试这两项

“这场打戏看着像排舞，帮我加强打击感。不要加特效，也不要换角色。” 先看 `action-plan.json` 的 S02 第2拍及 `fix-impact.json`，按[专项流程](../references/direction.md)导出导演表和单变量改稿。它们都是虚构方案，不是已经生成的片段。

“我的短片第 7 秒左右太乱，帮我看看哪里有问题，先别重拍。” 用用户授权的原片做本地扫片，回看重点窗口。没有原片就交假设和核对清单，不能编造时间证据。用户说的秒数是源片时间，不是镜内时间。

## 基础版三种试用方法

包内均为虚构示例，不含任何真实媒体、付款或授权记录。以下从包根目录运行，输出放在独立项目。无需账号，不会生成视频。

## 1. 先看设计，不制作

“雨后戏台，两人同时碰响一枚铃，15秒写实武侠，先给我动作表，不出片。”

```bash
python3 workflows/cinema.py prepare --plan examples/text-plan.json --out project/board-01
```

应有三镜六拍、逐镜提示词及工单，planned 不等于已拍。`rain-plan.json` 是另一版，首镜要两张角色图和一张场景图，第二镜要首帧和上一镜验收，未附真实图片，故不可提交；不自动补图。

## 2. 只看第二镜试拍预览

```bash
python3 workflows/take.py --plan examples/text-plan.json --runtime project/runtime.json --shot S02 --dry-run
```

只规划一条5秒视频，0次请求，无金额时不能称免费。正式项目先把计划移到项目，确认角色身份和真实规格，按[执行步骤](../references/delivery-pattern.md)单独确认。

## 3. 只改第二镜，不重拍

```bash
python3 workflows/cinema.py revise --plan examples/text-plan.json --runtime project/runtime.json --shot S02 --patch examples/S02-patch.json --reason '留出白飘带的空间'
python3 workflows/cinema.py prepare --plan examples/text-plan.json --runtime project/runtime.json --shot S02 --out project/board-S02-r2
```

只输出改过的 S02，版本变为2；S01、S03继续使用原版本。示例补丁只适用于 text-plan；正式项目必须按当前镜头写补丁。`attach-evidence.template.json` 和 `qc-review.template.json` 是空模板，不是审核结果。
