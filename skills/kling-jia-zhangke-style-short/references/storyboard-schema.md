# 现实主义分镜状态与离线 CLI（2.1.0）

适用技能：`kling-jia-zhangke-style-short`，版本 `2.1.0`。
实现：`workflows/storyboard.py`，Python 3.9+，仅标准库。无联网、计费、视频生成、自动看片、历史核实或版权认证。

## 1. 先分输入，再锁内容

`brief.input_mode` 四选一：

| 值 | 输入 | 工作约束 |
|---|---|---|
| `complete_script` | 完整剧本 | `creative_mode=preserve`；用户确认人物、关系、事件、对白、结局锁清单。不得为了风格强加拆迁/迁离或改结局；无观察镜可校验通过并提示风格。 |
| `synopsis` | 梗概 | 保留梗概核心；若扩展，须 `creative_mode=expand, expansion_confirmed=true`。 |
| `one_line` | 一句话 | 通常 `creative_mode=original`；新增情节是原创声明，不冒充用户既有完整剧本。 |
| `reference_material` | 参考素材 | 登记素材来源、职责及授权；材料本身不等于已锁定完整故事。扩展同样需确认。 |

`creative_mode` 为 `original / expand / preserve`。`original/expand` 默认至少一镜剪辑 8–30 秒固定观察：人物具体任务、周围生活痕迹、时代信息、两类不同生活系统同时可读，不用解释旁白替代。`pace=fast` 与此要求冲突时必须先取得确认，写 `pace_observation_confirmed=true`；确认只允许混合节奏，不能免掉观察镜。

该工作流从**已由创作者填写的结构化 JSON**开始；不会自动理解原文、自动事实核查或凭一句话伪称已锁定全文。完整剧本锁清单须人工核对，动作/提示词的语义守约还须人工审读。

## 2. JSON 根对象

以 `examples/last-bus.state.json` 为完整可运行范例。UTF-8，拒绝重复键和 NaN/Infinity。ID：字母起始、1–64 位 ASCII 字母/数字/下划线/连字符；同集合唯一。可带业务扩展字段，但核心字段按下列规范校验。

| 字段 | 类型及约束 |
|---|---|
| `schema_version` | 新建用 `2.1.0`，兼容 `2.0.0` |
| `project_id`, `title` | ID、非空标题 |
| `brief` | 见下 |
| `fact_card` | 地点/年代标签、带来源断言、局限 |
| `roles`, `spaces`, `props`, `sounds`, `references`, `shots` | 对象数组。人物、空间、镜头至少一项；其余可空。 |
| `audio_policy` | 可省略或对象；`voiceover/music/subtitles` 布尔，全部默认 `false` |
| `story` | 声明的关系/事件/对白数组与结局 |
| `script_locks` | 原创可 `null`；完整剧本必填用户确认锁定对象 |

### brief

```json
{
  "input_mode": "one_line",
  "creative_mode": "original",
  "source_text": "用户输入/已确认创作依据，非空",
  "target_duration": 30,
  "pace": "balanced",
  "pace_observation_confirmed": false,
  "boundaries": ["不强加拆迁或迁离"]
}
```

`target_duration` 省略默认 30 秒，范围 10–180 秒。`pace` 默认 `balanced`，还可 `observational/fast`。`expand` 另须 `expansion_confirmed=true`。`boundaries` 为字符串数组，可空但需明确写出。

### fact_card 地点与年代

新项目写 `location` 和 `era`，未知也保留对象并把 `setting_type`、`source_kind` 设为 `pending`，标签填“待确认”，来源说明缺失原因。旧项目沿用 `county` 可直接校验、导出、登记 QC 和返修，无需改旧文件。新旧地点同时出现且对象不一致会报 `LOCATION_CONFLICT`。手动改项目会改变状态指纹，不能沿用旧 QC。

```json
{
  "location": {"label":"河桥县（虚构）", "setting_type":"fictional", "source_kind":"user", "source_locator":"创作者虚构设定"},
  "era": {"label":"2020年代（叙事设定）", "setting_type":"fictional", "source_kind":"user", "source_locator":"用户年代设定，未核历史"},
  "assertions": [{"id":"F01", "claim":"手工维修与电子公交在同一街区共存", "kind":"life_system", "source_kind":"user", "source_locator":"用户创作设定", "verification":"user_declared"}],
  "limitations": ["未核实历史或实地设施"]
}
```

- 标签 `setting_type`：`fictional/user_declared/visible_material/pending`；标签与每条断言均须 `source_kind` 和非空 `source_locator`。
- 断言 `kind` 可写 `location/era/life_system/space/other`，旧值 `county` 仍有效。
- 来源只允许 `user / visible_material / pending`，对应 `verification` 必须分别为 `user_declared / visually_observed / unverified`。
- `visually_observed` 是**用户对可见资料的登记**，不是本工具看过资料。写清资料页码/帧位/用户描述。`pending` 产生待核警告，不伪称已核实。
- 禁止 `historically_verified` 等伪认证值。校验总报告固定 `history_verified=false`。

## 3. 保持项与参考职责

`roles/spaces/props/sounds` 每项共有：`id/name/description/keep/reference_ids`。`keep` 为至少一条非空字符串；`reference_ids` 为已登记参考 ID 数组，可空。

### roles、props

人物描述包含日常可见身份与行动，不要求悲苦表情。道具描述与保持项写材质、使用状态、持有/转交约束。不得凭风格自动新增角色。

### spaces 额外字段

- 可选 `location`、`era`，分别使用与事实卡同样的完整标签对象。每一项独立按“场景优先、项目补缺”读取。场景明确待确认时保持未知。来源或设定任一为 pending，导出就隐藏该标签的猜测。人工复查自由文本，程序不会清理写在动作、场名或道具里的猜测。
- 跨城、跨年代用不同空间 ID。重复机位可共用构图描述，分别写各自物件、光线及声音，用 `bridge_from_previous` 说明时间跳切和保留项。见 [两次推门](../examples/factory-gate.state.json)。

- `layout`：可读布局与地标，非空。
- `public_activity`：周围生活的可见活动或痕迹，非空。独处时可写窗外活动、交班留下的物件，不为填字段加人。
- `lighting`：有具体来源的光线字符串数组，如窗外残余天光、铺内工作灯、站台顶灯；不是强制灰滤镜或破败清单。
- `life_systems`：`{id,label,era_signal,visible_detail,fact_ids}` 数组。标签/时代信号/具体可见细节非空，`fact_ids` 指事实断言。观察镜必须引用本空间至少两项不同标签；生活系统是否真为两类仍需人工审读。

### sounds 额外字段

```json
{
  "kind":"ambience",
  "source":{"status":"user_declared", "location":"虚构场景站台里的公交与乘客，拟生成而非已录音", "reference_id":null},
  "rights":{"status":"not_applicable", "proof":"不引用外部录音或音乐；后续试听"}
}
```

- `kind`：`ambience/scene_music/dialogue/voiceover`。可不计划任何音轨（`sounds=[]`）。
- `source.status`：`user_declared/visible/pending`；`location` 必须明确；`pending` 或空声源阻断，不强造不存在声源。
- `reference_id`：`null` 或已登记 `responsibility=sound` 的参考；不必为拟生成现场环境声造出音频文件。
- `rights.status`：`user_owned/licensed/pending/not_applicable`；`proof` 是声明凭据字符串，可空但音乐不得空。外部音频待核阻断；场景音乐须 `audio_policy.music=true`、`user_owned/licensed` 和非空凭据。
- `voiceover` 须明确开启；默认不加旁白。是否真实授权须人工核凭据，本工具不认证许可。

### references

```json
{"id":"REF01", "kind":"image", "responsibility":"identity", "status":"existing", "path":"用户实际素材路径", "description":"人物身份参考", "owner_ids":["roles:LIN"], "rights":"user_owned", "new_task_confirmed":false}
```

- `kind=image/video/audio/text`；`responsibility=identity/space/prop/sound/visible_fact/motion`。
- `owner_ids` 用命名空间：`roles:ID/spaces:ID/props:ID/sounds:ID`；不混用相同裸 ID。身份/空间/道具/声音参考须登记相应所有者，并适用于所引用镜头。
- 身份参考须图像/视频；声音参考须音频/带声视频。
- `status=existing/planned`。`planned` 的 `path` **只占位**，不能当已有文件或已提交任务。`existing` 也只是用户声明，工具不打开媒体或查存在性。
- `rights=user_owned/licensed/pending/not_applicable`；待核产生警告，不是生成/发布许可。
- 先复用已有参考，不强制每角色两张身份板。缺失且角色真跨镜才由用户确认新增任务；`new_task_confirmed` 默认 `false`，本 CLI 不提交任何任务。

## 4. story 与完整剧本锁项

```json
{
  "relationships": [{"id":"R01", "role_ids":["LIN","CHEN"], "text":"修理铺主人与熟客"}],
  "events": [{"id":"E01", "text":"交付修好的收音机"}],
  "dialogue": [{"id":"D01", "role_id":"LIN", "text":"修好了。"}],
  "ending": {"id":"END01", "text":"日常任务继续"}
}
```

原创 `ending` 可为 `null`，无对白用空数组。完整剧本必须显式写这四个键，结局为对象（开放结局也需描述）。

`script_locks` 包含 `status:"user_confirmed"`、`characters:[{role_id,name}]`，并复制用户锁定的 `relationships/events/dialogue/ending`。完整剧本要求四类锁项与 `story` **逐字、逐结构相等**，人物集合/名称一致，镜头引用完整覆盖，末镜引用结局。导出对白从 `story` 原句读取，不自动改写。

锁清单是用户给定的基线，不是签名认证；用户同时改基线与计划、或动作文字暗改语义，工具无法证明仍忠实原剧本。需要保存原剧本、人工复核。返修不准改完整剧本的人物/关系/事件/对白/结局镜头引用。

## 5. shots：双时长、观察与声明连戏

每项必需：

```json
{
  "id":"S01", "number":1, "version":1,
  "space_id":"STREET", "role_ids":["LIN"], "prop_ids":["RADIO"],
  "sound_ids":["STREET"], "reference_ids":[], "fact_ids":["F01"],
  "relationship_ids":[], "event_ids":["E01"], "dialogue_ids":[], "ending_id":null,
  "action":"人物完成具体可见任务，同时保留周围生活痕迹背景",
  "camera":{"framing":"WS", "movement":"locked", "position":"铺门左、站台右的同侧视角", "axis_side":"A"},
  "generation_duration":10, "edit_duration":10, "trim":{"start":0,"end":10},
  "observation":{"enabled":true,"character_task":"拧螺丝并拿起收音机","public_activity":"乘客看站牌并集合","era_information":"旧维修系统与数字公交并置","life_system_ids":["REPAIR","DIGITAL_BUS"]},
  "continuity":{"in":{},"out":{}}, "bridge_from_previous":null,
  "media":{"status":"planned","path":"planned/S01_v1.mp4"}
}
```

此片段的 `continuity` 为字段示意，**不是可直接通过的空状态**；完整状态见示例。

- 镜头数组顺序就是剪辑顺序；`number` 从 1 连续，`version` 正整数。
- `framing`：`EWS/WS/MWS/MS/MCU/CU/ECU`；`movement`：`locked/handheld/slow_pan/slow_tilt/slow_push/slow_pull/tracking`；轴侧 `A/B/on_axis/unknown`。
- **生成请求** `generation_duration` 为每任务 3–45 秒；**剪辑长度** `edit_duration` 为正数，全部合计等于目标。
- `0 <= trim.start < trim.end <= generation_duration`，差值等于剪辑时长（容差 0.001 秒）。2 秒剪辑合法例：生成 3 秒、剪辑 2 秒、`trim={start:1,end:3}`；绝不能发 2 秒生成请求。
- 费用取决于实际生成请求，不能按剪辑秒数冒充生成费用。本工具不估价、不计费、不调用收费接口。
- 无观察镜可 `observation={enabled:false}`。观察镜机位固定、剪辑 8–30 秒、有人物且任务/周围生活痕迹/时代信息非空，引用两类本空间系统；只是声明校验，画面是否实现要人工看。
- `media.status=planned/generated/user_supplied`。默认 planned；path 可 null。generated/user_supplied 须路径但不自动读取/观看。planned 路径永远不是实际素材证明。

### continuity.in / continuity.out 完整结构

每侧含四个对象：

```json
{
  "roles":{"LIN":{"wardrobe":"浅蓝衬衫","screen_position":"left","direction":"still","task_state":"准备送出"}},
  "props":{"RADIO":{"holder":"LIN","location":"左手","state":"关机，后盖已合"}},
  "space":{"landmark":"门左站台右","light":"铺内暖灯和站台冷灯"},
  "sounds":{"STREET":"连续街边底声"}
}
```

人物/道具/声音状态 ID 必须完整等于本镜相应引用集合。`holder` 为已登记角色 ID 或 null。人物 `screen_position=left/right/center/offscreen/unknown`，`direction=left_to_right/right_to_left/still/front/back/unknown`。空间键自由定义，值非空字符串。

比较上一镜 out 与本镜 in 的共同人物/道具/声音；同空间比较共同空间键及 A↔B 越轴。不相等且无桥接文本则错误；有 `bridge_from_previous` 解释中间行动/转场则警告，仍须人工核对，不表示自动看过媒体。不同空间可声明转场；不依据未看素材推测几何。

## 6. 精确 CLI：从技能根目录运行

```bash
python3 workflows/storyboard.py --version
python3 workflows/storyboard.py validate --state examples/last-bus.state.json
python3 workflows/storyboard.py validate --state examples/last-bus.state.json --out local-output/validation.json
python3 workflows/storyboard.py export --state examples/last-bus.state.json --out local-output/export-v1
python3 workflows/storyboard.py qc --state examples/last-bus.state.json --out local-output/qc-not-run.json
python3 workflows/storyboard.py qc --state examples/last-bus.state.json --results local-output/human-results.json --out local-output/qc-human.json
python3 workflows/storyboard.py repair-plan --state examples/last-bus.state.json --shots S02 --changes examples/repair-S02.changes.json --qc local-output/qc-not-run.json --out local-output/repair-S02-v2
```

每次使用**新**输出路径；没有覆盖开关。已有文件/目录拒绝。可不传 `validate --out` 直接看 stdout。可不传 `repair-plan --changes`，只创建指定镜新版本待填写。路径含空格请加引号。测试或外部导入时可将 `PYTHONPYCACHEPREFIX` 指向专属缓存，防止交付目录产生 `__pycache__`。

退出码：`0` 静态校验成功/操作成功；`2` 校验失败、参数/文件/结构问题。`repair-plan` 候选仍有错误时，**仍在新目录**写计划与新状态，并返回 `2`、`status=needs_plan_correction`，不可当生成就绪。

### validate

输出 `valid/issues/total_edit_duration/observation_shots`，每条 issue 为 `severity/code/path/message`。错误阻断 export；警告不冒充已验证的画面事实。固定 `media_inspected=false, history_verified=false`。关键错误覆盖时长/trim、固定观察、两类系统、声源/授权、完整剧本锁项、镜号/版本/引用职责、声明连戏。

### export

新目录包含：

- `prompts/S01_v1.txt` 等逐镜提示词：人物/空间/道具保持项、光源、任务、观察、声音声明、参考职责；同时写生成秒数、剪辑秒数与裁切范围。
- `storyboard.csv`（UTF-8 BOM，公式首字符转义）、`storyboard.md`。末尾新增 `location` 和 `era` 两列，与提示词使用同一套取值规则。
- `qc_checklist.md`、`qc_template.json`（全部 `not_run`）。
- `validation.json`、`manifest.json`（状态 SHA-256 指纹、总生成/剪辑秒数、无计费声明）。

导出不创建视频、图片、音频，不打开或认证参考路径。

### qc：登记人工结果，不是自动质检

`--results` 不传时全镜 `not_run`。传入 JSON 格式：

```json
{
  "project_id":"LAST_BUS", "reviewer":"人工审阅者",
  "results":[{
    "shot_id":"S01", "version":1,
    "status":"not_run", "basis":"not_run",
    "checks":{"identity":"not_run","space_props":"not_run","time_trim":"not_run","sound_rights":"not_run","script_locks":"not_run","observation":"not_run"},
    "evidence":"", "notes":[], "measurements":{}, "media_path":null
  }]
}
```

- 六项检查必须完整，值 `pass/fail/not_run`。缺失镜号自动补 not_run；未知/重复镜号、版本不匹配拒绝。
- 登记任何已做判断须 `basis=human`、非空 reviewer/evidence，以及**用户实际审阅的** media_path；本工具不确认路径存在或看过它。没有审阅就 not_run，不能用计划路径伪造人工通过。
- 全镜 `pass` 要六项全 pass；`fail` 至少一项 fail。部分检查可先登记，整镜仍 not_run，不能有 fail 却整镜 not_run。
- `measurements` 仅接收人工非负秒数字段：`measured_generation_duration / measured_edit_duration / measured_trim_start / measured_trim_end`。须人工依据；不会自动测量。与计划差异另记 `measurement_deviations`，不改写人工结论，也不代表已测媒体。
- 报告绑定原状态指纹，固定 `media_inspected_by_tool=false`。记录人对字面与语义、光线、声音、版权、观察可见性负责。

### repair-plan：单镜/指定镜新版本与连戏影响

```json
{
  "S02": {
    "action":"保留送出收音机事件与熟客关系；林师傅走近陈姐时慢半步，保持候车周围生活痕迹可读。"
  }
}
```

补丁按镜号组织，可递归局部修改：`action/space_id/camera/observation/continuity/bridge_from_previous/generation_duration/edit_duration/trim/reference_ids/fact_ids/role_ids/prop_ids/sound_ids/event_ids/relationship_ids/dialogue_ids/ending_id`。禁止 ID、镜号、版本、媒体、全局故事/锁清单等字段；完整剧本还禁止改人物/关系/事件/对白/结局引用。

- 只指定 `--shots` 的镜头版本 `+1`，其媒体改为新 planned 占位；不创建该媒体、不覆盖旧媒体、不修改源 state。未选镜逐字段保留。
- 新目录写 `state.repaired.json`、`repair-plan.json`。记录原/新指纹、版本、旧/新媒体声明、补丁字段、源/候选静态校验。
- 上下游依赖包括相邻镜的出入场/剪辑，以及共享人物、道具、声音、空间的镜头；**仅提示人工连戏复核，不自动扩大返修列表或重生成通过镜**。
- `--qc` 可传本状态登记报告。指纹不符拒绝；未选通过镜保留。选中通过镜默认拒绝，确需重开须显式 `--allow-passed`。
- 源状态可带可定位的镜头时长/trim/观察/声明连戏错误，以便修正；非法 ID/镜号/版本、全局锁项等不安全错误须先修正结构。源状态静态无效时不沿用旧 QC。
- 仍需人工确认动作/提示词没有暗改锁项，特别是完整剧本；没有自动“看过新版本”的结论。

## 7. 给本地入口脚本的稳定 Python API

可按文件路径使用 `importlib.util.spec_from_file_location` 加载，无包安装或第三方依赖。

```python
project = module.load_json(state_path)
report = module.validate_project(project)      # validate 别名同样可用
module.export_project(project, new_directory)  # 返回输出清单；失败抛 ValueError
report = module.qc_project(project, human_results_or_none)
candidate, plan = module.repair_plan(project, ["S02"], changes_or_none,
                                     qc_report_or_none, allow_passed=False)
```

`repair_plan` 不变异传入对象；API 只返回计划对象，CLI 才写新目录。`prompt_for_shot`、`qc_template`、`fingerprint`、`dumps` 可复用。所有媒体检查、付费生成、上传、转码、真实剪辑、身份板增任务都在本模块能力范围之外。
