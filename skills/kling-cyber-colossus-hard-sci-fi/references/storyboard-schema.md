# 本地分镜项目schema与CLI 2.1.0

当前默认使用[双图制作流程](dual-reference.md)。先交付两图设计稿和分镜，制作时先取得并审核两张图，再逐镜使用同一对图。缺图暂停。《阴影共同体》采用 9 + 6 + 12 + 13 + 10 秒，其他等长方案仅作举例。


实现：`workflows/storyboard.py`（Python 3标准库，无网络/第三方依赖）；模板：`workflows/directions.py`；精确结构：`workflows/storyboard.schema.json`。JSON schema只定义结构，语义检查由`validate`补充。该工作流不调用B端API，不读取账号/密钥，不上传、不生成、不自动判断画面通过。

## 1. CLI完整命令

以下命令从技能目录执行。所有输出必须是新路径；不覆盖、不自动加后缀、不自动继续生成。初始化和导出仅产生本地文本/JSON。

```bash
python3 workflows/storyboard.py --version
python3 workflows/storyboard.py --help

# 三类方向，均为待确认方案
python3 workflows/storyboard.py init --direction peng_city_shadow --output project/project.v1.json
python3 workflows/storyboard.py init --direction orbital_megastructure --output orbital/project.v1.json
python3 workflows/storyboard.py init --direction user_colossus --output user-reference/project.v1.json

# 精确schema；已有输出会拒绝
python3 workflows/storyboard.py schema --output project/storyboard.schema.json

# validate在标准输出返回JSON；--report可选
python3 workflows/storyboard.py validate project/project.v1.json
python3 workflows/storyboard.py validate project/project.v1.json --report project/validation.v1.json

# export需要一个不存在的新目录
python3 workflows/storyboard.py export project/project.v1.json --output project/review.v1

# patch为要替换的完整镜头顶层字段对象，不是JSON Patch操作数组
python3 workflows/storyboard.py impact project/project.v1.json --shot S03 --patch examples/single-shot-revision.patch.json --output project/impact.v1.json
python3 workflows/storyboard.py revision project/project.v1.json --shot S03 --patch examples/single-shot-revision.patch.json --reason '精炼主动作，保留结构与已通过项' --output project/project.v2.json

# 仅记录人对真实媒体的审阅；无媒体/证据不能通过
python3 workflows/storyboard.py qc-record project/project.v2.json --shot S03 --form project/qc/S03.review.json --output project/project.v3.json
```

返回码：成功`0`；schema/语义/路径/文件/QC错误`2`。`validate`在错误时仍输出`valid:false`与完整问题。`impact`成功写出影响报告时返回`0`，候选可以是`candidate_validation.valid:false`，它不修改原项目，也不授权后续执行。`revision`和`export`要求最终项目通过计划语义检查。

## 2. 顶层字段（均必填）

字段不能省略或随意加未知属性；可空字段按schema写`null`。ID格式为字母开头，后续仅字母、数字、下划线、连字符，长度1–64；每个目录内ID唯一。

|字段|类型与含义|
|---|---|
|`schema_version`|新项目为 `2.1.0`，可读取 `2.0.0`，双图入口仅接受新版|
|`project_id/title/direction/version`|稳定ID、标题、三类方向枚举、正整数版本|
|`spec`|`target_duration_s`、`aspect_ratio=16:9`、`delivery_resolution=1080p`、`delivery_fps=24`、`language`、`post_4k_requested`|
|`sources`|非空来源目录：`id/kind/label/locator/confirmed`；kind为user_brief/reference/science_reference/creative_design/unknown|
|`world`|`timeline/summary/facts`；事实含`id/claim/classification/source_ids/confirmed/limitation`|
|`colossi`|非空巨物目录：ID/标签、米制维度字典、至少两项结构锚点字典、尺度锚点、source_ids|
|`city_layers`|非空层级目录：ID/标签/min_z_m/max_z_m/source_ids，max须大于min|
|`groups`|非空当前叙事群体：ID/标签/identity_anchors/source_ids，不要求原示例四群体全齐|
|`lights`|物理光源：ID/type/origin/direction/parent_light_id/source_ids，type限sun/practical/emitter/reflection|
|`references`|图像目录：ID/本地路径/职责/availability，placeholder或provided|
|`audio_assets`|同结构音频目录；没有声音素材写空数组，不虚构音轨|
|`shots`|按时间顺序排列的非空镜头数组|
|`recommendation`|pilot_shot_id/status/verification_points/next_action；记录一次建议或停推荐状态|
|`revision_history`|版本历史数组，记录修改镜头、字段、理由与依赖镜头；初始为空|

米制维度可以是翼展/长度/高度，也可为独立轨道巨构的外径/轴深等，不硬编码鲲鹏维度。尺度锚点包含`id/kind/known_size_m/source_ids`，kind为human/vehicle/building/platform。

事实分类为known/speculative/fictional/unknown；known必须有可定位science_reference，资料只支持其实际论断。source_ids必须存在；未知来源不能建立已确认事实，未知事实不能confirmed。已确认事实不能用未确认来源。虚构/推测/待确认均输出警告，不伪称科学证实。

## 3. 每镜字段（均必填）

|字段组|内容|
|---|---|
|身份/时间|`id/title/version/start_s/duration_s/end_s`|
|叙事|`scene/story_beat/start_state/end_state/main_action/continuity_note`；一个主动作是人工创作规则，脚本不靠词法数动作|
|世界引用|`world_fact_ids/group_ids/city_layer_ids/colossus_ids`|
|显式状态|`city_state`按可见层级ID存标签/上下高度；`colossus_state`按巨物ID存全部结构锚点值|
|声明变化|`declared_changes`数组：entity_type(colossus/city_layer)、entity_id、field、from、to、reason|
|摄影|`photography.shot_size/angle/movement/optical_intent`；景别枚举extreme_closeup/closeup/mid/wide/macro_wide|
|情绪|`emotion.from/to/mapping`|
|光影|`lighting.light_ids/shadow_direction/edge/scatter/scatter_cause`；scatter为none/thin|
|尺度|`vertical_span`与`scale_references`；每条含colossus_id/anchor_id/target_area_pct/in_same_frame/intermediate_anchor_id/vertical_gap_m|
|机位|`cameras`非空数组，含id/shot_size/angle/movement/switch_trigger；`multi_camera_note`可null|
|输入路线|`route`为text_video/first_last_frame/multi_reference/reuse_existing；`frame_inputs.first_id/last_id`；`reference_bindings`含id/role/use|
|提示词/声音|`prompt`；`sound_intent.ambience/music/narration_text/tts_voice_id/provided_audio_ids/handling`|
|验收/媒体|`human_qc_items`；`media.path/sha256/task_id`；`qc.status/evidence_path/evidence_sha256`|

`media`和`qc`可空值但必须显式存在。初始media三个null，QC为not_run、两个证据字段null。不得用假任务ID代表已执行。

### 计划语义检查

- `start_s + duration_s = end_s`；从0开始相邻连续，时长和等于target；单镜任务3–45秒。默认执行任务5秒，但分镜可明确覆盖为10秒等。
- 相邻起止状态相接，否则须明确`continuity_note`。
- 世界、群体、城市、巨物、光源、参考和音频ID存在且目录无重复。
- 显式结构/城市状态匹配可见ID；每镜继承上次状态或全局初值；不一致需完整前后值与原因的`declared_changes`。后镜必须继承新状态。
- 光源类型/来源有效；反射有不同父光源，链不得循环；薄散射须有介质/原因，未知/无源光不能假设有效。脚本不计算光传播或理解真实像素。
- 最大米制尺寸≥100米的每个可见巨物，必须有同画幅human/vehicle参照，目标面积0.5%–2%；vertical_span须有building/platform中间参照和正的计划高度差。比例是计划检查，不是像素量测。
- 宏观镜至少两个城市层级；closeup/extreme_closeup下一镜必须wide/macro_wide；前面缺宏观上下文会警告。
- 多机位须有事件切换依据与“不保证模型切点”说明；只检查填写，不证明模型执行。
- multi_reference为1–9参考，`@id`集合与绑定完全一致，无首尾帧；first_last_frame必须首帧且无参考列表/`@id`；text/reuse无参考输入。
- provided文件必须真实存在且为合适扩展名，placeholder可用于方案但警告缺文件。只校验路径/存在，不证明图像可解码、视频可播放或授权合法。
- audio_assets缺失引用报错；声音意图不变成视频声音开关。

### 路径安全

素材/媒体/证据路径必须相对project文件所在目录，拒绝绝对路径、URL、`..`及指向项目外的符号链接。输出拒绝已有文件/目录、已有符号链接和含`..`路径。revision/qc-record的新project必须与原project同目录，避免改变相对素材解释。不存在的provided文件/复用媒体会报错；不自动下载外部媒体。

## 4. `impact`与不覆盖返修

patch是完整镜头顶层字段替换。例如仅修改`main_action`和`story_beat`；改photography时必须提供它的完整对象。禁止改id/version/qc/media、未知字段、空patch和无实际变化patch。

影响报告记录：changed_fields、impact_shot_ids、逐镜reasons、候选validation及保持其他QC的说明。时间/状态/摄影变动影响邻镜；结构/层级/光影/尺度变动提示共享对象镜头，不自动整片重做。

revision写新project，project.version和目标shot.version各加1，记录理由/字段/影响ID；只把目标镜媒体清空、QC重置not_run，原文件/原媒体保留，其他镜头对象原值保持。依赖风险需人工审阅，保持旧passed记录不代表改后自动新通过。复用路线要重生成时必须显式改为合法生成路线，否则无媒体的reuse会被拒绝。

## 5. 人工QC证据

`qc-record`只记录人的审阅，不做视频理解/播放或图像测量。form文件必须在项目内，完整结构如下，实际路径/哈希/时间/人员替换为真实值后才可运行；本示例不是已完成审阅：

```json
{
  "shot_id": "S03",
  "reviewer": "真实审阅人员姓名",
  "reviewed_at": "2026-12-29T10:00:00+08:00",
  "human_confirmed": true,
  "media_path": "media/S03.v2.mp4",
  "media_sha256": "实际文件的SHA-256",
  "checks": {
    "scale": "passed",
    "structure": "passed",
    "city_continuity": "passed",
    "light": "passed",
    "emotion_camera": "passed",
    "sound": "passed"
  },
  "notes": "实际检查与保留问题，不能虚构播放/视觉结果"
}
```

form必须绑定当前镜头同一路径/哈希，有具名人员、含时区且非未来的时间、明确human_confirmed=true，六项均已运行。任何not_run不能记完成；六项全passed记passed，有failed记failed。当前media必须存在且哈希匹配。证据文件路径/哈希写进新project，后续修改媒体或证据会被validate识别。

这是可审计的人工声明完整性，不是识别虚假视觉陈述的算法；mock测试的假媒体也只能证明记录机制，不证明真实视频通过。无媒体/无证据直接写qc.passed会报错。

## 6. `export`的9份交付

1. `storyboard.md`：按时间写六字段、主动作与起止。
2. `world-facts.md`：分类、确认状态、来源注册与局限。
3. `structure-scale.md`：巨物结构、尺度参照与城市层级。
4. `prompts.md`：逐镜视觉提示词与逐行参考职责。
5. `human-qc.md`：人工检查清单与当前真实状态，不自动填通过。
6. `execution-handoff.md`：分阶段制作、声音/后期/审批边界。
7. `execution-handoff.json`：路线、显式任务时长、1080p/director/16:9、参考文件、缺参考ID、声音意图、媒体/QC及not_run/not_requested状态。
8. `validation.json`：计划问题、警告、镜数/片长/QC计数与自动检查范围。

9. `reference-images.md`：独立图片提示词及准备状态。交接 JSON 新增 reference_images 和逐镜 reference_gate。图片目录可选 visual_brief 与 lock，后者记录审阅人、意见、来源、任务号、设计和文件摘要。

handoff是本地业务清单，不是可直接发送的API请求或成功任务记录。执行层仍须核对真实文件、API字段、账号/费用和每项授权。生成模型为Video4.5；Image4.0单图2k仅在必要时补图；GET /tasks恢复原任务；没有可靠声音开关，去声仅本地处理；独立官方TTS可选，不承诺音乐/克隆/口型/自动同步。50秒多任务后本地装配，实际1080p/24fps检查；4K仅显式后期请求。

## 7. 已验证与缺口

旧版历史记录：94项通过，81次真实CLI调用，涵盖三方向、validate/export/impact/revision/qc-record、非法schema/片长/比例/光源/结构/层级/来源、QC伪通过与证据篡改、路径逃逸和不覆盖。结果见`examples/offline-test-results.json`。

未验证：真实API、账号额度、上传、模型效果、真实媒体播放/视觉QC、TTS音色和音质、FFmpeg剪辑与实际1080p/24fps成片。图片/视频字节fixture故意不可播放，仅用于本地字段/路径/哈希/人工证据记录测试。所有发布创作示例仍为not_run。
