# POV 本地结构与人工证据门禁（2.0.0）

对应执行器：[workflows/pov.py](../workflows/pov.py)。只使用 Python 标准库；不查账号、不上传、不提交生成、不查询远程任务、不上报事件。`RUN` 只表示**计划层离线预检可继续**，不是付费授权、生成成功或视觉通过。

## 1. 最小可用计划

顶层 `schema_version` 固定 `2.0.0`，包括 `project`、`scenes`、`shots`；`assets` 可为空。并非每镜必须有手、人物参考或新图片。没有实质视线、空间、状态、事件证据的计划必须停在 `NO-RUN`，不能用占位字段凑数。

| 位置 | 字段与要求 |
|---|---|
| `project` | `id`、`title` 非空；`plan_version` 正整数，缺省 1；`original_input` 可保存原用户输入；init 带原输入时标记 `needs_user_adaptation=true` 并 NO-RUN，须人工把事实/分镜调整好后改 false，不能把示例冒充原输入方案 |
| `project.locked_facts` | `protagonist_pov: "protagonist_eyes"`、原 `language`、`aspect_ratio`、整数 `target_duration`、非空 `sound_intention` 必需 |
| 事实扩展 | `story_facts: [原事实]`、`dialogue: [逐字原台词]` 可为空；`music` 缺省 `none`，非 none 须 `music_authorized: true`；`post_text_authorized` 只记当前意图，不自动授权返修后期 |
| 规格 | `resolution` 缺省 `1080p`，仅 `480p/1080p`；比例仅 `21:9/16:9/4:3/1:1/3:4/9:16/adaptive`；每镜 `duration` 是 **3–45 的整数秒**，缺省方案为 5 秒；每镜时长之和等于目标时长 |
| `scenes[]` | 唯一 `id`；非空 `axes`（方向轴）、`entrances`（入口/开门方向）、`light`（光源）；`landmarks` 为非空文字列表 |
| `shots[]` | 稳定唯一 `id`；`revision` 正整数缺省 1；`segment` 可选；一个主要 `story_job`；`duration`；有效 `scene_id` |
| 眼睛机位 | `camera_pov` 缺省继承 protagonist_eyes；不可用 third_person 或在正向动作描述中展示主角正脸、全身、背影。其他人物正常露脸**允许** |
| `gaze` | `start` → `trigger` → `path`（转头/视线移动）→ `end` 全部有实质描述 |
| `body_anchor` | `kind` 只可为 `none/hands/shoes/sleeves/chest_edge/blurred_partial_reflection`；none 必须 `reason`，不得因此强加手部动作 |
| `contact` | 可以 null；指定时必需 `actor/object/action/feedback`，反馈必须在方案中明确接触、受力、物件变化等可见现象 |
| `visible_event_evidence` | 非空文字列表，重大事件有物理可见证据，不可仅有音效、台词、惊呼 |
| `start_state/end_state` | 非空对象，值为实质标量（字符串/数字/布尔）；同场景后镜 start 必须完整继承前镜 end。建议逐项写位置、朝向、门/道具、手、光源 |
| `transition` | 仅有明确时间/场所跳转时使用：`kind=time_jump/location_jump`、`reason`、非空 `visible_bridge`；`from_state` 等于前尾，`to_state` 等于本首。换场不允许静默发生 |
| `refs/negative_locks` | refs 缺省 []；每项 `{asset_id, duty}`；negative_locks 为文字列表，不把否定禁项误读为正向 POV 泄漏 |
| `output` | 缺省 planned；`status` 仅 `planned/queued/running/succeeded/failed/cancelled`；`task_id/file/qc` 可以 null。成功状态不等于视觉通过；`file/qc` 为本地路径 |

**事实预检的边界**：字段、引用、文件散列、明确第三人称指令和连续状态能硬阻断；自由文本语义、真实画面是否遵守事实、镜头是否真的只做一个主要任务仍必须人工观看。一个 `camera_pov` 字段、一份成功回执或一个散列都不能证明画面合格。

## 2. 素材单一用途与输入互斥

`assets[]` 每项：唯一 `id`、`type`、`source_path`、`sha256`、非空 `fixed_traits`、`allowed_variation`（可 []）、**恰好一个** `reference_duties`、`layout`。

| 类型 | 唯一 `reference_duties` 值 | 职责 |
|---|---|---|
| R | `pov_anchor` | 主角眼睛视点与允许的身体边缘锚点 |
| E | `space_layout` | 方向、入口、光源与地标 |
| C | `character_identity` | 可见其他角色身份与固定特征 |
| H | `hand_contact` | 手部结构、接触点、受力 |
| P | `prop_state` | 道具形态、位置及状态 |
| Q | `quality_style` | 质感与画面质量，不承担剧情或空间重构 |

未使用素材可以只做规划；**被用于生成路线的素材**必须有真实非空本地文件及相符的 64 位小写 SHA256。执行器不上传、不自动下载，也不自动判断其像素内容是否符合声明。

`layout` 为 `single_view` 或 `planning_board`。拼板只供规划；任何普通可动画首尾帧或多图参考都不得把拼板当单视图图像，不能靠裁第三人称素材得到 POV。

`shot.input` 是规划层路线（不是 HTTP payload）：

- `{ "mode": "text" }`：无 refs、无首尾帧。
- `{ "mode": "first_frame", "first_frame": "R1" }`：无 refs/last_frame。
- `{ "mode": "first_last_frame", "first_frame": "R1", "last_frame": "R2" }`：无 refs。
- `{ "mode": "multi_reference" }`：refs 为 1–9 张；无 first_frame/last_frame。

多图提示词明确 `@id = source_path`、类型、唯一职责、固定特征与允许变化。4.5 flat 请求没有旧 `mode/sound` 字段；**规划层的 input.mode 不应直接塞入 flat payload**。官方请求由另一个执行模块负责，本文不提供提交动作。

## 3. 人工 QC 表单与记录

空表：[examples/human-qc-template.json](../examples/human-qc-template.json)。空表不是合格记录；`pending` 必须由实际审阅者改为结论，不能自动补 pass。

必需字段：

```json
{
  "shot_id": "S02",
  "revision": 1,
  "human_reviewed": true,
  "reviewer": {"name": "实际审阅者"},
  "reviewed_at": "2026-12-29T14:30:00+08:00",
  "media": {"file": "media/S02.mp4", "sha256": "实际64位小写SHA256", "state": "succeeded", "task_id": "与output一致或双方null"},
  "overall": "passed或failed",
  "dimensions": {
    "pov": {"result": "pass或fail", "evidence": [{"time": "00:01.200", "observation": "实际观看后的具体可见现象"}]}
  }
}
```

上段只示意一个维度，提交时**九个维度全部必填**：

| key | 必看内容 |
|---|---|
| `pov` | 真正主角眼睛机位；无主角外部正脸/全身/背影；不是第三人称裁切 |
| `space` | 方向轴、入口、光源、地标稳定，不镜像翻转 |
| `contact` | 指定接触点、受力、反馈；无指定接触可 n/a 并说明 |
| `identity` | 可见其他人物身份稳定；无人物可 n/a 并说明 |
| `props` | 道具形态、数量、位置与状态；无相关道具可 n/a 并说明 |
| `sound` | 原语言、逐字台词、环境音与意图；无配乐≠静音，无音轨可 n/a 并说明 |
| `continuity` | 首尾状态与相邻镜头接缝，包括动作阶段、视线落点、光源 |
| `event` | 重大事件在画面内有物理证据，声不能替代 |
| `facts` | 用户事实、剧情、台词语言未被擅改 |

可选 `text` 检查可见文字与后期授权。pass/fail 每项至少一条 `evidence`：`time`（非负秒或 mm:ss.mmm/hh:mm:ss.mmm）或 `start_sec/end_sec`，以及具体 `observation`。时间不得超过实际媒体；n/a 必须有实质 `reason`，pov/space/continuity/event/facts 不可 n/a，有指定 contact 时 contact 也不可 n/a。

`overall` 必须与逐维度结论一致，任一 fail 就是 failed。QC 核对：真实非空文件、ffmpeg 解码成功、原 output.file、revision、succeeded 状态、task_id、实际 SHA256、审阅者、带时区的实际审阅时间、时间点及证据。无 task 的合法本地文件可双方 task_id=null；这不伪造远程任务成功。

输出是 `pov-human-qc`：包含表单快照、表单摘要散列、媒体散列/实际规格、人工声称结论和失败维度。**没有机器视觉判断**。完整但说谎的人工作证无法靠 JSON 或散列识别；执行器拒绝的是不存在文件、过期散列、无审阅/无证据、状态不对应与自相矛盾的假通过。快照散列用于一致性检查，不是防伪签名。

## 4. 指定返修与复用

`repair --qc` 只读指定真实当前 QC；不指定则读取各镜 output.qc。校验 QC 快照与当前文件后，只有 failed 镜头增加 revision、重置 output 为 planned，写 `repair_from.actions`；未失败镜头原样保留。不会覆盖原计划。

- POV：重建眼睛机位，**禁止裁切修泄漏**。
- 空间/连戏：修 E；接触：修 H/P；角色：修 C；道具：修 P；事件：补 E/P 可见证据。
- 声音：保留原语言与声音意图。事实：恢复原事实，不擅写新剧情。
- 文字：Q/后期必须取得**本次新授权**，旧 post_text_authorized 不能自动沿用。
- `repair_scope` 写限定受影响镜号、保留镜号、前后接缝验证；`authorized=false`、`requires_new_generation_authorization=true`。
- 返修版必须保存在原计划同目录，避免改变未动邻镜的相对路径。默认 prompt 只导出 affected_shots；明确导出范围超出返修镜会停止。提示词带上实际失败时间点、证据、对应修法。

返修只是待执行的新版本提案，不是生成或修好。已有真实通过镜直接复用；接缝必须再核，不因为邻镜通过而跳过边界验证。可选代表镜只给一个建议；项目写 `representative_shot_recommended=true` 或 `representative_shot` 后不再建议。不强制新图或试拍。

## 5. 本地装配门禁

`assemble` 已实际实现，不是占位符。只有各选中镜头都有对应真实 **人工 passed QC** 才能装配。默认 hard cut、视频/音轨 stream copy、不放大缩放裁切、不变速、不加配乐；`--mute` 才明确去音轨。无配乐不会自动去掉对白、环境音或音效。

- 必须存在 ffmpeg；无 ffprobe 时使用 ffmpeg 的输入 stderr 读取规格并实际解码。无法证明尺寸/帧率/codec/像素格式/时长/音轨就如实暂停，不猜测。
- 同尺寸、同帧率、同 codec、同像素格式；保留音轨时音频 codec/采样率/声道/布局一致。多音轨暂停，需另行明确音频方案。
- 本地保守装配门禁要求实际短边对应声明的 480p/1080p（容差 2 像素；这是本地验规策略，不声明官方所有比例的像素定义）；实际比例对应声明（adaptive 除外）；实际时长不得偏离每镜计划超过 0.15 秒。无法满足应明确暂停，不能静默上采样或修规格。
- 选中范围须在原计划中连续；不能静默省略中间镜。可明确 `--shot S02` 装单镜。
- 输出旁写 `<output>.assembly.json`，记录真实源文件/散列/实际规格和音轨处理。装配后再解码核对规格、总时长及源文件未变。
- 输出与记录都不覆盖。中间文件只写显式输出目录下的临时子目录；无封面提取、无转码降级、无远程操作。

工具只做技术装配和人工记录一致性核对；最终整片的叙事、视觉及声音还需人工复审，不能把技术合成测试当作品验收。

## 6. CLI 命令

从本包目录运行；`OUT` 是**用户明确选择的现有本地目录**。路径有空格时加 ASCII 引号。任何创建命令遇到已有同名文件都停止，不覆盖。

```bash
python3 workflows/pov.py --version
python3 workflows/pov.py init --output "$OUT/plan-v1.json"
python3 workflows/pov.py lint "$OUT/plan-v1.json" --output "$OUT/preflight-v1.json"
python3 workflows/pov.py prompt "$OUT/plan-v1.json" --shot S02 --output "$OUT/S02-prompt.txt"
python3 workflows/pov.py prompt "$OUT/plan-v1.json" --output "$OUT/all-prompts.txt"
# 已有真实生成文件/状态记录，并由人逐项填写表单后：
python3 workflows/pov.py qc "$OUT/plan-v1.json" --shot S02 --form "$OUT/S02-human-review.json" --output "$OUT/S02-qc-r1.json"
python3 workflows/pov.py repair "$OUT/plan-v1.json" --qc "$OUT/S02-qc-r1.json" --output "$OUT/plan-v2.json"
# 把每个真实通过记录的路径显式写进对应 output.qc 后才可装配：
python3 workflows/pov.py assemble "$OUT/plan-v1.json" --output "$OUT/final-r1.mp4"
python3 workflows/pov.py assemble "$OUT/plan-v1.json" --mute --output "$OUT/final-r1-muted.mp4"
```

`prompt/assemble` 也接受 `--shots S01,S02`，与 `--shot` 互斥；非法/重复 ID 停止。`repair --qc` 可重复但每镜只接受一个当前 QC。所有输入媒体/素材/QC 相对路径都相对于**计划文件目录**；表单文件可在其他位置，但其中 media.file 仍按计划目录解析。

成功退出码 0；硬门禁/暂停/不覆盖为 2。`qc` 命令成功仅表示人工记录已合规保存，即使 outcome=failed 也返回 0，便于后续指定返修；不能据退出码把失败镜当 passed。

## 7. 离线验证

[tests/pov/test_pov.py](../tests/pov/test_pov.py) 和 [测试说明](../tests/pov/README.md) 包含事实/结构硬失败、允许无手/他人露脸/模糊反射、提示词映射、人工 QC 拒绝、第二镜最小返修和真实本地技术媒体装配。测试产物必须通过 `POV_TEST_CACHE` 指向专用已有缓存，不能污染包或工作区其他目录。

测试中的纯色视频与正弦音只证明文件、散列、规格、拼接与音轨流程，不代表模型生成、真实人工 POV 通过或线上 API 验收。老屋开门三镜十五秒只是一份未运行方案示例。
