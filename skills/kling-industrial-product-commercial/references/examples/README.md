# 商业计划schema与待填示例

这些JSON是离线计划模板，不是用户素材、真实产品事实、任务返回或已完成视频。所有“待用户填入”路径均是占位；不要创建同名假图片/视频来通过校验，不要把未核对事实改成 `confirmed`。未生成模板不包含 `state`、`file` 或 `qc`。

## 文件用途

| 文件 | 用途 | 初始状态 |
|---|---|---|
| `commercial-plan.schema.json` | 版本1的字段结构和局部条件约束 | 不证明真实性、跨表关系或实际媒体QC |
| `A-single-image-15s.plan.json` | 单图无线模块，3×5秒，无旁白、先方案 | 结构示例；素材与事实待填，不可提交 |
| `B-engineering-30s.plan.json` | 工程多视角及拆解资料，6×5秒；先B01代表镜头预览 | 工程事实为unknown，默认必须阻止拆解/PCB就绪 |
| `C-targeted-repair-15s.plan.json` | 只返修C02接口变形，保留实际通过的C01/C03 | 须复制真实原计划，不预填虚假任务/QC |

## 共同字段约定

- 根：`schema_version=1`、`product_id`、`product_name`、`facts`、`claims`、`coverage`、`shots`、`total_duration`。`product_id/fact_id/claim_id/shot_id` 为稳定ASCII：1–80字符，字母数字开头，其余仅字母数字、点、下划线、连字符，且全局不重复。示例的 `CASE_A_PENDING/CASE_B_PENDING/CASE_C_PENDING` 是合法待配置ID，不代表真实产品型号；中文名称放 `product_name`。
- `facts[]`：`fact_id/label/value/status/source`，状态为 `confirmed/inferred/unknown`；`value` 支持非空文字或有限int/float，不支持bool；`source` 必含文本 `kind/path/note`。数组可空，适用于不描绘实物、不声明性能的纯文生/抽象概念；不能删除真实产品镜头的所需事实以绕过门禁。
- `claims[]`：`claim_id/text/fact_ids[]`。每个主张引用至少一条支持其内容的确认事实；不得由推断或概念动画推出性能主张。
- `coverage[]`：`view=front/side/rear/detail` 与真实文件 `path`，每个视角至多一条。数组可空，但真实产品视角或大环绕仍须满足材料门禁。模板中的视角标签应按用户实际图片修正，不代表已有覆盖。
- `shots[]`：`shot_id/category/duration/claim_ids[]/required_fact_ids[]`；类别为 `appearance/detail/function/exploded/pcb/operation`，时长为3–45整数秒。
- 可选：`prompt_file/first_frame` 非null时是实际输入文件路径；`state` 是原任务state文件路径；`file` 是取回的实际媒体文件路径；未使用宜省略。`record-shot` 写入实际 `execution` 并先设置 `qc={decision:not_run}`，此时不要求reviewer/note。人工 `qc` 才写 `passed/failed` 及非空reviewer/note，并绑定 `file/file_sha256/task_id/design_sha256/reviewed_ms`。不得手填假passed满足schema；真实绑定由脚本检查。详见 [台账与归因](../tracking.md)。
- 额外风险字段：`orbit_degrees`、`concept_only`、`concept_label`。大环绕与概念示意不能只写在自然语言备注里；脚本和提示词审查应共同覆盖这些边界。
- `total_duration` 为整数、至少3秒，精确等于全部镜头时长之和；15/30/60/120/180秒是常用建议，不是接口枚举限制。镜头计划求和不替代后期实测。

## 必须做的语义校验

JSON Schema不能完成以下检查；不得把“结构通过”写成“可以生成”：

1. 各类ID唯一，主张/镜头的事实引用与主张引用全部存在。
2. 事实来源文件实际可查，型号与证据范围正确；占位路径、空文件和生成猜测图不能当真实资料。
3. 主张引用的事实全部 `confirmed`，证据内容支持表述和适用条件；所有文案载体一致执行。
4. 所有镜头的 `required_fact_ids` 均须引用confirmed事实；`exploded/pcb` 还须所需事实非空，来源为 `technical_document` 或 `user_confirmed_structure`。
5. `orbit_degrees >= 180` 具有正/侧/背三份不同图片内容的实际覆盖；schema仅检查标签，脚本还检查真实文件和不同哈希，人工确认同型号/正确视角；360°仍需检查过渡区域和最终形状。
6. `concept_only=true` 时采用抽象 `function` 镜头，`claim_ids=[]`，显著标注含“非实测”；不描绘未知的产品真实内部。
7. 镜头计划时长精确求和；生成路径真实存在，任务state与产物对应，人工QC不可由API成功自动填入。
8. 代表镜头通过后才扩展，指定返修只涉及失败镜头，已通过素材不能自动重生成。

## 从模板到用户项目

1. 复制模板到用户项目，替换真实产品名称/编号，删除不需要的镜头；不要修改本示例以存用户私有资料。
2. 替换全部待填路径，核对实际图片/工程文件；逐条记录事实与来源，只有核对后才改为confirmed。
3. 仅新增有证据的主张，并将相应 `claim_id` 绑定到镜头；未知性能不写成“待确认卖点”后直接上屏。
4. 填写实际提示词文件。先方案请求到此为止，不触发账号或生成。
5. 用 `commercial.py validate --plan PATH` 做离线门禁；实际命令前缀和脚本入口以运行手册为准。
6. 用户明确需要媒体时，先对一条代表镜头作服务付费预览，得到下一条明确授权后提交。每个本Skill生成调用带 `--commercial-plan PATH --shot-id ID`。
7. 实际任务与媒体取回后用 `record-shot` 记录（QC初始not_run），真实播放和资料对照后用 `qc` 记录人工通过/失败；全部拟选镜头通过后才做 `delivery` 检查和实际剪辑。

### 案例C的特别处理

真正返修须从真实原计划出发，而不是用这个空模板覆盖原计划。保留原 `product_id`、事实/主张及原 `shot_id`；实际镜头ID若不同，用真实ID替换案例ID。对确实通过的镜头原样保留 `state/file/qc`，先查指定失败镜头原state；新版本另留提示词与任务记录，不能继承旧QC。没有原任务和已通过媒体时，应报告“返修依赖未提供”，不可凭示例补出它们。

## 本地装配能力边界

本包 `assemble.py` 只做连续硬切拼接、显式silent/clip/external音轨、独立SRT或烧录字幕、全片淡入淡出、抽帧封面和可选封面标题。任意Logo/图形叠加、标题/卖点卡、叠化、J/L cut、自动ducking及音轨对齐需要额外实际工具；不能凭计划或提示词宣称已经实现。

## 验收证据等级

本目录只提供模板与校验规则。JSON可解析、schema结构通过、商业拒绝用例通过、请求拼装通过、真实API返回成功、人工产品QC通过、最终成片导出通过是不同证据等级，必须分别记录。未经真实操作不得报告后四项已通过。
