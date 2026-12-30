# 计划、工单、原单桥接与QC契约

2.2.0 是发布版本；沿用 2.0.0 项目格式。老计划不用改版本，原包同标识 2.0.0 和 2.1.0 已完成原单可按完整证据规则挂接，未完成任务只用原入口续查；不迁移授权。新增 [动作专项字段与单拍改稿](direction.md) 按需启用。

业务入口：`python3 workflows/cinema.py <command>`。全部子命令零网络、零生成、零绑定、零发布，不读取真实密钥。计划JSON Schema在`workflows/cinema.schema.json`，runtime证据Schema在`workflows/cinema-runtime.schema.json`；跨镜、角色引用、真实文件和原单约束由标准库CLI追加校验。完整可运行策划示例：`examples/rain-plan.json`；另见 [动作分拍与试拍](delivery-pattern.md)，nine.beats 必填。

新稿可选 director 和 sheet，分别按[写作与锁句](compose.md)及[设定板](sheet.md)校验。prepare 另出 handoff.md 交接单。设定板通过验收需附 opening。

## CLI

| 命令 | 参数 | 实际作用 |
|---|---|---|
| validate | --plan | 校验计划、九维、素材职责、空间和相邻状态 |
| prepare | --plan --out [--runtime] [--shot 可重复] | 新目录导出*.prompt.txt、*.workorder.json及manifest；不调用执行层 |
| attach-state | --plan --runtime --shot --state --media --evidence | 验证成功原单及实际媒体，写独立runtime；不改原state |
| qc | --plan --runtime --shot --review | 记录署名人工看听与接点证据，检查当前SHA |
| revise | --plan --runtime --shot --patch --reason | 仅升目标revision，归档旧媒体/QC，失效下游接点 |
| assemble | --plan --runtime --out --audio-policy mute/keep [--subtitles] [--cover] [--width --height --fps] | 当前实际媒体与QC匹配后，本地FFmpeg装配新交付目录 |

成功输出`generation_tasks:0/network_requests:0`。失败退出码2、`status:blocked`；成功退出码0。`prepare`目标和`assemble`目标不可覆盖。runtime是明确可变的项目证据文件，其他输入保持只读。

## Plan → workorder

- `schema_version`固定2.0.0；`project_id`是项目稳定短ID；`language`是zh/en；`facts`保留故事、来源、原文台词和偏好。
- `assets[].id/kind/status/identity_lock/source`：kind区分character、scene、prop、first_frame、last_frame、review_board（审阅用）、reference_sheet（[一图多参](sheet.md)专用）；status区分planned、identity_confirmed、ready。`source.kind`为planned/local/https。local path相对plan目录；本地内容SHA可锁定，HTTPS仅URL字符串SHA。
- `shots[]`按成片顺序，不按执行完成时间；id、revision、duration、generation、nine、prompt、continuity为必需。duration是3–45整数秒。`generation.action/model/resolution/prompt_mode/references`控制生产入口；`references[].asset_id/id/role/type`管理素材职责和顺序。
- `continuity.start/end`：location、layout、light_direction、characters；每个人物含visible、position_m、body_facing、gaze、screen_side、appearance_state、action_state、prop_state、emotion。画外角色仍留状态。
- `intentional_changes`键如`Lin.emotion`或`Lin.prop_state`，值是导演解释；`transition_in`连续/时间省略/换场；越轴有策略与证据，不能仅写允许。
- `requires_accepted_shots`只能指向成片顺序在前、确实依赖的镜头。
- 工单含prompt SHA、route/model/action/settings、真实素材指纹、revision、九维和连续性，整体`spec_sha256`绑定所有这些信息。`ready_for_generation`只表示可进入执行层预览，不表示授权或已生成。未就绪素材和未验收依赖明确写`blocked_reasons`。

## attach-state证据

`--state`必须是执行层原记录，字段包含status=succeeded、route/model/action/settings、prompt_sha256/payload_sha256、credential_sha256/region、task_id/external_task_id、materials、original_response、output_id、file/file_sha256、media_check/measured。原回执必须成功且任务/外部编号/输出ID对应，不能只复制一个status。

证据文件是原账号人工核对记录，不是授权文件，不放密钥。模板见`examples/attach-evidence.template.json`，必须用真实值替换空值后才能使用：

```json
{
  "kind": "manual_account_record",
  "reviewer": "实际审核人姓名",
  "reviewed_at": "2026-12-29T10:00:00+08:00",
  "evidence": ["原账号任务页/原请求导出及下载来源的可追溯位置，说明检查了哪些证据"],
  "state_sha256": "原state文件的真实SHA256",
  "credential_sha256": "原state账号指纹，不是密钥",
  "region": "cn",
  "task_id": "真实任务编号",
  "external_task_id": "真实原请求外部编号",
  "actual_body": {
    "prompt": "与当前镜头逐字一致的原请求提示词",
    "settings": {"duration": 5, "resolution": "1080p", "prompt_mode": "director", "aspect_ratio": "16:9"},
    "options": {"external_task_id": "真实原请求外部编号"}
  },
  "media_sha256": "原state实际下载文件的真实SHA256",
  "output_id": "真实输出编号",
  "output_url": "原回执中的真实输出URL"
}
```

上面是字段说明，不是可提交原单。带图body要保留原`contents`及真实内嵌字节/URL，匹配原payload；不得用当前计划重建一个“看起来相同”的body冒充历史请求。原state若含`request_body`或`actual_body`，CLI直接用其实际body；缺失时从署名证据补body，记`manual_body_evidence`并披露不能自动认证原账号/服务端/远端图像内容的缺口。两者都需要人工下载来源确认。原state或媒体之后变化，挂接与QC失效，需重新核对。

## 人工QC

`--review`必须包含reviewer、reviewed_at、method=`human_view_and_listen`、当前revision/media_sha256/spec_sha256。`checks`恰好包括九维context/format/staging/optics/camera/action/physics/lighting/sound以及额外source_identity、tempo、readability、outcome。source_identity对照用户已确认源图/角色事实，不能把保持身份当自动功能。每项result为passed/failed，至少一个`evidence`条目，含实际`time_seconds`和可判断的note。任何failed使本镜failed。

相邻镜的`junction_before`含from_shot/to_shot、双方revision/media SHA、out_time_seconds/in_time_seconds，以及identity/screen_direction/eyeline/light_direction/action_prop/emotion/space七项证据。CLI自动加入双方spec SHA。审完新接点时后镜可以继续复用原媒体，不要求付费重生成。

`examples/qc-review.template.json`故意为空哈希、默认failed，不能直接当验收。程序不进行自动视觉/听觉识别，不从state的passed直接抄成QC。

## Runtime与修订

runtime根为schema_version/plan_sha256/project_id/shots/edges/history。`shots[id]`含当前revision、累积patch、attachment、qc和可选dependency_review_needed；attachment保存原state SHA、实际媒体SHA、技术测量、任务/输出/账号指纹、署名桥接证据及模式。`edges[前镜->后镜]`绑定双镜媒体和spec。history保存指定返修/旧挂接/接点失效证据。

只改计划文件会使旧runtime整体不匹配；有局部返修时使用`revise`。patch只接受prompt、nine、continuity、generation、duration、dialogue、requires_accepted_shots，不能塞任意命令或路径。返修验证新计划合法再写，目标attachment/QC清空，同场下游接点失效；其他媒体和独立QC保留。重新挂接原单成功片段后再验收接点，assemble才会通过。
