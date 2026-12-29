# 可运行的原创短片示例

所有故事均为虚构。所附文件是离线制作计划，不含图片、录音或视频。先看表格中的提示词，再根据需要打开项目 JSON。

| 故事 | 观察角度 | 逐镜提示词 | 项目 |
|---|---|---|---|
| 最后一趟地铁 · 12 秒 | 深圳写字楼夜班。两声闸机响，让收线的动作快了半拍 | [大堂](night-shift-export/prompts/S01_v1.txt) | [单一时空](night-shift.state.json) |
| 两次推门 · 20 秒 | 武汉同一座工厂，二十年后还保留着抬肩顶门的习惯 | [2003 年](factory-gate-export/prompts/S01_v1.txt) · [2023 年](factory-gate-export/prompts/S02_v1.txt) | [场景级年代](factory-gate.state.json) |
| 最后一班车 · 30 秒 | 修理铺与公交站之间的一次交付 | [修理铺](last-bus-export/prompts/S01_v1.txt) · [上车](last-bus-export/prompts/S04_v1.txt) | [县城题材](last-bus.state.json) |

从技能根目录执行以下命令。每次导出用一个新目录。

```bash
python3 workflows/storyboard.py export --state examples/night-shift.state.json --out local-output/night-v1
python3 workflows/storyboard.py export --state examples/factory-gate.state.json --out local-output/gate-v1
```

《两次推门》的第二镜写了时间跳切，校验会提示 `CONTINUITY_BRIDGED`。应核对同一人的眉尾、抬肩动作和门框位置，保留两次出场的年龄、设备与声音差别。此处的提示仅供后续人工复核。

## 《最后一班车》的完整工作流

虚构河桥县、虚构人物、2020年代原创叙事设定。**没有真实拍摄、生成、录音、授权音乐或外部媒体。** `planned/*.mp4` 仅为计划字段；这些路径不代表文件存在，不计为生成任务或已用素材。

## 30 秒 / 4 镜

| 镜号 | 生成请求 | 剪辑时长 | 机位与可见行动 |
|---|---:|---:|---|
| S01 | 10 秒/任务 | 10 秒/镜 | 固定广景：林师傅合上收音机后盖、拧螺丝、确认关机并拿起；门外乘客看电子到站牌、捏零钱、走向站台。手工维修与数字公交并置。 |
| S02 | 8 秒/任务 | 8 秒/镜 | 同侧缓慢摇摄：林师傅从铺门走到站台，熟客陈姐抬手示意，交付准备可读。 |
| S03 | 8 秒/任务 | 8 秒/镜 | 固定中景：收音机从林师傅双手交到陈姐双手，陈姐摸后盖点头；乘客持续上车。 |
| S04 | 4 秒/任务 | 4 秒/镜 | 固定广景：陈姐拿收音机乘车，林师傅返回仍营业的修理铺；不安排拆迁、离乡、悲苦结局。 |

总生成请求 30 秒，成片剪辑合计 30 秒；本例恰好相等，不代表总是相等。若需要 2 秒剪辑镜，可以请求至少 3 秒合法片段后裁切；实际生成秒数及潜在费用不同，不能发 2 秒请求。本地导出和计划不产生费用。

声音仅声明拟生成的街边公交怠速与乘客声源，收音机保持关机。没有外部真实广播、音乐、解释旁白或字幕。工作灯/站台灯/残余天光都是有位置的创作设定，不用灰滤镜或破败冒充纪实。

## 文件

- `last-bus.state.json`：一句话→原创的结构化状态，S01 是 10 秒固定观察。
- `complete-script-preserve.state.json`：同一故事改为“用户已确认完整剧本”输入的示范状态，锁定人物/关系/事件/对白/结局，**没有标记观察镜**；可静态通过并提示风格，不擅自改剧本。
- `last-bus-export/`：从真实执行 export 得到的提示词、CSV/Markdown、人工清单、全 not_run 模板与指纹清单。只有文本/JSON，不含媒体。
- `last-bus-not-run.qc.json`：真实执行 qc 的报告，4 镜全 `not_run`。
- `repair-S02.changes.json`：只修改 S02 可见行动表达的示例补丁。
- `repair-S02-v2/`：真实执行 repair-plan 的新状态与连戏提示；S02 从 v1→v2，其余镜逐字段保留，媒体未生成，原状态未覆盖。

完整剧本示例的“用户确认”是输入约定演示，由示例作者预先制作锁清单，不是工具自动读懂全文或向真人获取确认。全部事实来源为创作者虚构声明，不冒充历史/县城实地调查。

## 从技能根目录复跑（换新输出路径）

```bash
python3 workflows/storyboard.py validate --state examples/last-bus.state.json
python3 workflows/storyboard.py validate --state examples/complete-script-preserve.state.json
python3 workflows/storyboard.py export --state examples/last-bus.state.json --out local-output/last-bus-v1
python3 workflows/storyboard.py qc --state examples/last-bus.state.json --out local-output/not-run.json
python3 workflows/storyboard.py repair-plan --state examples/last-bus.state.json --shots S02 --changes examples/repair-S02.changes.json --qc local-output/not-run.json --out local-output/S02-v2
```

输出已存在时拒绝，不覆盖原状态/媒体。拿到实际媒体后才人工填 QC 副本；本例不放虚假 pass 结果或假媒体。

结构和全 CLI 参数见 `../references/storyboard-schema.md`。
