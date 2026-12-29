# 已有动作片怎么改｜先看片，再改稿，最后才考虑拍

## 对外只说用户需要的结论

第一句指出最值得改的一个地方；再给时间点和能看见的证据、可能原因、原句与改句、保持项和复验方法。没有原片时只写“根据你的描述，先验证……”，可以直接给改写建议，不要求用户先补剧本。拿不到原提示词就写“建议替换句”，不杜撰原句。不对用户承诺自动识别穿模、自动修复、重新生成必然保留人脸或精确画面。

## 1. 外来视频或已有本地片段

只读取明确提供、有使用权的本地视频，不上传。链接需要授权且可用的本地副本；不能读取时请用户提供片段或说明，先给假设。用户指定区间就只报告该区间。先正常速度看一遍，再静音复核动作，最后查原声；如果只能看抽帧，只写静态观察，不声称完成声音或连续时序检查。

```bash
python3 workflows/motion_scan.py --media project/scene.mp4 --out project/scan01 --start 0 --duration 10 --focus 6.8
python3 workflows/frames.py --media project/scene.mp4 --out project/detail01 --start 6.4 --step 0.08 --count 12
```

上例仅适用对应时长且焦点在区间里的片段。输入起点、时长、关注点都按秒。先读 `report.md` 和 `scan.json`，结合索引查看 `focus.png` 的时间码拼图，再回到原片。每次最多扫描45秒，按每秒10次采样，聚焦拼图最多12格；`--focus` 为源片绝对秒，包含扫描起点、不含终点。支持不超过2 GiB、方形像素的本地 MP4、MOV、M4V、MKV、WebM，取决于本机解码能力。低变化可能是刻意停顿、远景微动作；突变也可能是闪光、硬切或曝光，不能据此判定穿模、跳轴、角色身份、打击感或速度。快门、压缩和变帧率也影响采样，时间只用来定位。缺少解码工具就交人工检查方法。长视频按用户关心的窗口分段，不把局部扫描说成全片审完。

## 2. 从症状选一个改动

| 编号 | 反馈 | 首先改哪里 |
|---|---|---|
| impact / effect | 太轻、特效挡人 | 只改一处可见反馈，不加第二层干扰 |
| dance / stiff | 像跳舞、像静态图片平移 | 只改表演回应，区分刻意齐拍和无意义复位 |
| slow / uniform | 拖沓、快慢没有区别 | 只改节奏语言，不动原时间分配 |
| shift | 明确希望重新分配时长 | 移动第N拍与下一拍的分界，两个时间标签同步更新；保留总秒数 |
| blur / axis | 追不清、突然换边 | 先查曝光和真实换位，只改目标机位句 |
| overlap / crowd | 轮廓粘连、多人没有主次 | 先剔除遮挡干扰或调整构图，不同时改其他因素 |

填一条诊断记录，助手负责写进项目文件。`complaint` 必填用户反馈，`issue` 选上表之一。外部片可选 `replacement`（供用户使用的一句新提示词），禁止虚构项目、授权或任务。没有原片可直接用：

```bash
python3 workflows/rework.py --note examples/outside.json --out project/hypothesis
```

确实看过视频时给记录加 `basis`（assistant 或 human，人工须加 reviewer）、`at`（源片绝对秒）、`observation`（画面事实，不能只写快慢好坏）。并同时给 `--media` 和 `--scan`。原片与索引哈希不一致、时间越界或无观察时停止，绝不自动签发QC。署名代表记录来源，不代表程序能判断是否真的看片。

```bash
python3 workflows/rework.py --note project/observation.json --media project/scene.mp4 --scan project/scan01/scan.json --out project/notes01
```

只需诊断外片时到此为止。能通过移动剪辑点、保留原片前后余量解决的问题先交剪辑建议。不声称已经在外来视频中替换目标帧。要拍新片先独立规划。

## 3. 项目内只改一个变量

用户明确镜号且已有项目时，记录增加 shot、revision、beat（从1开始）和 replacement。文字改法给一句目标句；shift 给新的镜内秒数，不是相对位移。对应源片已有实测证据时仍按上节加片段和索引。若切自长片且能核准镜头在源片的起点，未挂接时可用 offset（源片绝对秒），`at-offset` 必须落在对应节拍；已挂接的镜头只接受原镜头文件且 offset=0。切勿用整片第7秒替代第二镜第7秒。若实际节奏和计划不同，先按外片独立诊断，人工确认映射。

```bash
python3 workflows/rework.py --plan examples/action-plan.json --runtime project/runtime.json --note examples/fix-impact.json --out project/change01
```

输出 `review.md` 和 `proposal.json`。此例仅为改稿；可换 `fix-shift.json` 或 `fix-blur.json`，使用不同目录，三个方案为同一原始版本的独立候选，不能串用。只选中一种再做下一步。没有待改的一行或无法唯一匹配，保留原稿手工确认。原文逐字锁定时不改，给旁注即可。

用户明确采用后再运行，写项目记录，不覆盖母计划，不自动拍摄：

```bash
python3 workflows/cinema.py revise --plan examples/action-plan.json --runtime project/runtime.json --shot S02 --patch project/change01/proposal.json --reason '用户只要求改衣料反馈'
python3 workflows/cinema.py prepare --plan examples/action-plan.json --runtime project/runtime.json --shot S02 --out project/S02-r2
```

对照现版、原单和相邻接点，复核改稿没有偏离身份、风格、结局与禁项。方案过期、媒体挂接变化、跨镜误用或多改了字段时重新做对照。这里只能校验结构变化，不会判断新句语义；变更机位类别、演员身份或剧情结局应走完整分镜修订，不塞进单句建议。再次制作必须经全新预览与明确授权。每次验收记录结果：改善／无变化／引入新问题／未验证，不用模拟结果冒充真实成片。
