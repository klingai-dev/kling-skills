# 工业产品宣传片运行说明（2.0.0）

身份 `kling-industrial-product-commercial`，渠道 `github`。执行核心是当前可灵 B 端账号上的**单项预览→用户批准→一次提交→查询原单**，不是自动批量生成器。本轮仅离线核验，未真实绑定、未生成收费媒体、未发布。

## 1. 运行环境与能力范围

- 推荐 Python 3.10+；本地图片完整解码须预置 Pillow；视频/音频完整解码与可选装配须预置 FFmpeg，或使用 imageio-ffmpeg。依赖声明见 `../scripts/requirements.txt`。中文烧录字幕还需 FFmpeg 的 libass 与中文字体；带中文标题封面需 Pillow 和可用中文字体。无依赖时暂停，不把未运行写成通过。
- 账号绑定需要 Node.js 18+，只在用户明确选择绑定时调用。`studio.py auth` 是只读联网凭证检查，并不创建生成任务，也不证明 4.5 权限。
- `commercial.py` 全部命令无网络；`studio.py` 默认未带 `--submit-approved` 时只做本地预检与预览。`--dry-run` 不落审批编号。脚本帮助是实际参数依据。
- 图片和边界帧包装器仅接入**本地 PNG/JPEG**，完整解码、非链接、非空、最多30MB，宽高均至少300像素、宽高比2:5至5:2、最多5000万像素。远程图片须先合法取得本地副本。图像生成参考最多10张。Image4.0参考0–7张时，英文字符数/50000 + 非英文字符数/21000 ≤ 1；8–10张时收紧为英文/10000 + 非英文/4200 ≤ 1。图像预算与视频预算独立，不套用视频4.0的26000/11000限制。
- 文生/首尾帧视频默认明确5秒，3–45整数秒、1080p、director；文生默认明确16:9。工业计划里的镜头时长必须与请求一致。4.5 生产接入目前只用 `cn`，权限或区域不符就暂停，不跨区或自动降级。
- `animate` 只接首帧与可选尾帧，画幅跟随首帧；首尾帧比例须相符（相对差不超过1%），不自动裁切，不混入 refer_image。本包未接4.5多图参考入口，不否认官方另有该能力。
- `remix` 仍使用4.0 Omni，必须显式 `--model 4.0`；不能称为4.5。音色克隆、独立音乐与口型均未接入。

## 2. 商业计划是唯一事实入口

```bash
python3 scripts/commercial.py init --output 项目/commercial-plan.json
python3 scripts/commercial.py validate --plan 项目/commercial-plan.json
```

`init` 只写不覆盖的空模板，状态为 `initialized_not_validated`，不是成功媒体。填写真实资料后才校验；[案例模板](examples/README.md) 的待填路径和 unknown 事实不能直接生成。

固定根字段：`schema_version=1, product_id, product_name, facts, claims, coverage, shots, total_duration`。

- `product_id/fact_id/claim_id/shot_id` 使用1–80位字母数字开头、字母数字/点/下划线/连字符的稳定ID；全局不重复。中文产品名放 `product_name`。
- `facts[]`：`fact_id/label/value/status/source`；status为confirmed/inferred/unknown；source包含kind/path/note。confirmed必须有真实、非空、非链接的本地证据文件，note写明页码/章节/确认范围。图片来源也完整解码。支持 technical_document、user_confirmed_structure、product_document、test_report、user_confirmation、reference_image、product_image、user_parameter、brand_asset。
- `claims[]`：`claim_id/text/fact_ids[]`。保守地对**所有声明**作事实门禁，而不只识别数值性能：必须至少引用一条confirmed、有可核对来源的事实，引用有效且不重复。脚本不理解自由提示词语义，人工还须核对每个声明是否真的被证据支持，禁止在提示词/旁白中绕过计划暗加性能主张。
- `coverage[]`：view仅front/side/rear/detail，每种至多一条，path为真实图片。`orbit_degrees>=180` 要有正/侧/背三份不同图片内容；单图不得自动360。脚本只检查文件与哈希，不证明图片真的拍摄了同一型号或对应视角，仍须人工确认。
- `shots[]`：shot_id/category/duration/claim_ids/required_fact_ids。类别appearance/detail/function/exploded/pcb/operation按需求选，不强制五类。duration为3–45整数秒；total_duration严格等于求和，不自动缩短。可选prompt_file/first_frame在计划文件所在目录解析相对路径，填写后必须存在。
- exploded/pcb 的required_fact_ids必须非空、全部confirmed，来源只能technical_document/user_confirmed_structure。概念标注不能豁免工程门禁。可选concept_only=true只允许function、空claim_ids，并须concept_label包含“非实测”。
- 材质、接口数量、位置、Logo、参数文字及技术结构的准确性由人工QC负责。生成示意永远不是工程验证。

## 3. 一镜一审批，所有生成绑定计划

以下路径都是用户项目占位；先创建真实文件，再运行。**工业工作流所有image/text-video/animate/remix调用均须成对提供 `--commercial-plan` 和 `--shot-id`**。可选参数仅表示CLI语法，本Skill没有豁免。

```bash
# 图生：第一次仅本地预览，计划中S01须为5秒，并指向该提示词与首帧
python3 scripts/studio.py animate --commercial-plan 项目/commercial-plan.json --shot-id S01 \
  --prompt-file 项目/S01.txt --first 项目/S01-first.png --duration 5 --state 项目/S01.state.json
# 可加 --last 项目/S01-last.png；首尾帧比例必须相符

# 文生：显式横版；计划中S02须为5秒
python3 scripts/studio.py text-video --commercial-plan 项目/commercial-plan.json --shot-id S02 \
  --prompt-file 项目/S02.txt --duration 5 --aspect-ratio 16:9 --state 项目/S02.state.json

# 图片：每次只生成一张首帧/展示图，使用独立state，不算最终视频镜头完成
python3 scripts/studio.py image --commercial-plan 项目/commercial-plan.json --shot-id S01 \
  --prompt-file 项目/S01-image.txt --reference 项目/产品图.png --aspect-ratio 16:9 --state 项目/S01-image.state.json

# 旧模型参考视频改编，用户必须单独选择并批准4.0
python3 scripts/studio.py remix --model 4.0 --commercial-plan 项目/commercial-plan.json --shot-id S03 \
  --prompt-file 项目/S03.txt --duration 5 --role base_video --source-url https://example.com/用户合法视频.mp4 \
  --state 项目/S03.state.json
```

取得预览后，向用户展示实际模型/路由/地区、内容、素材、时长、画幅、预计一项收费生成，以及仍待人工核实的产品事实。待用户明确批准该次预览，**原命令原参数**增加 `--submit-approved 实际review_id`，只提交一次；不得自己把返回的review_id视为批准。

审批15分钟有效；状态路径、账号凭据、区域、模型、提示词/媒体内容、计划原文件SHA256、设计与证据哈希均纳入签名。预览与实际批准提交都重跑事实门禁。改动计划、来源、提示词、边界帧或模型必须重新预览。先生成首帧时，不要预填不存在的first_frame；取回并人工核对图片后，更新计划的首帧路径，再另行视频预览。图像提示词和视频提示词变更也须分别更新计划并重新审批。

## 4. 原单恢复、下载、人工QC与交付门禁

```bash
python3 scripts/studio.py collect --state 项目/S01.state.json --output 项目/S01-v1.mp4
python3 scripts/commercial.py record-shot --plan 项目/commercial-plan.json --shot-id S01 \
  --state 项目/S01.state.json --file 项目/S01-v1.mp4
python3 scripts/commercial.py qc --plan 项目/commercial-plan.json --shot-id S01 \
  --decision passed --reviewer 实际复核者姓名 --note '已播放并对照资料；材质、接口、标识、参数及结构核对结论'
python3 scripts/commercial.py delivery --plan 项目/commercial-plan.json
```

- `collect` 只GET查询原任务；提交结果不明保留external_task_id，用原state恢复，不重提。人工补 `--task-id` 也要服务回显原外部任务号，不能借另一成功任务。
- 文件一律新名称，不覆盖。下载后记录文件SHA256并完整实测视频。成功/失败只存服务真实返回的usage/billing；未返回就不补零。1101/1102余额问题与1103权限问题分开，均不自动重提。
- `record-shot` 仅接受本产品、本镜头、原镜头级设计的succeeded+task_id视频回执，并须文件路径/哈希与下载记录一致、完整可播放、实测时长与本镜计划差不超过0.5秒。回执、execution、qc统一绑定shot_design_sha256及其design_sha256别名、design_scope=shot-v1；字段缺失、版本不符或用全局哈希替代均拒绝。绑定实际模型证据与任务；同一任务不得算两个镜头。图片不通过该命令冒充视频完成。
- 登记不会自动QC通过。`qc` 必须实际人工姓名、非空核对备注，绑定当前文件哈希/原任务/原镜头级设计。本镜文件、prompt、first_frame、动作或时长变化使本镜旧QC失效；共享产品身份、事实/声明/coverage及证据变化，本版保守地使所有镜头重验。只改另一镜头不废除本镜有效QC。JSON是本地证据记录，不是服务器签名或实名认证系统；不得人工伪造回执或验收。
- `delivery` 缺任何实际文件、成功原任务、有效绑定或人工passed即返回blocked（CLI退出码2）及未完成项。全通过只返回ready_for_local_assembly，不宣称已合成、已发布或通过工程认证。

### 指定返修：保留无关镜头，不保留旧付费审批

`validate`保留全局`design_sha256/global_design_sha256`用于计划诊断，另返回按shot_id索引的`shot_design_sha256`；商业执行不使用全局诊断哈希。镜头级哈希包含product_id/name、共享facts/claims/coverage及其证据哈希、当前shot设计和本镜prompt_file/first_frame文件哈希，排除其他shot、运行state/file/qc/execution和仅用于求和的total_duration。

例如C01/C03已通过：只改C02提示词、动作或时长，C01/C03原任务与QC保留，不再生成、不再模拟人工验收；C02旧记录失效，delivery只列C02未完成。C02须使用新state重新预览，经用户明确批准后一次提交、下载实际文件、record-shot及人工QC。新增/删除其他镜头亦不使已有镜头失效，但delivery按当前实际镜头集合检查，新增镜头未完成就blocked；删除后总时长必须重新正确求和。

**任何计划原文件变动仍使全部旧付费review_id失效**，包括其他镜头变动或record-shot写运行字段。镜头级QC保留不削弱完整计划审批、防重或原任务绑定；已成功的state绝不重提。本轮不将旧全局哈希格式静默迁移为有效镜头级记录。

## 5. 可选旁白与本地装配

TTS为独立可选收费项，先预览、单独批准；正文1–1000字符，zh/en，speed 0.8–2.0。每个音色ID须由用户/官方实际可用音色确认，示例占位ID不可提交。

```bash
python3 scripts/tts.py tts --text-file 项目/旁白.txt --voice-id 实际可灵音色ID --language zh --speed 1 --state 项目/旁白.state.json
python3 scripts/tts.py collect --state 项目/旁白.state.json --output 项目/旁白-v1.wav
```

同步audios回执可能没有任务ID；只从原回执下载，结果不明去原区域控制台核对，不虚构TTS查单路由。TTS不含音乐、克隆、口型。字幕完全独立于旁白，不必开启配音。

`assemble.py build` 本地拼接真实视频、明确silent/clip/external音轨、SRT或中文烧录字幕、全片首尾淡入淡出、抽帧封面及可选中文封面标题；**未实现**标题卡、任意产品图形文字叠加、J/L cut、自动ducking、自动对齐或音轨拉伸。

```bash
python3 scripts/assemble.py build --plan 项目/timeline.json --output 项目/成片-v1.mp4 \
  --cover-at 1 --cover-title '用户确认产品名称'
# 另可 --burn-subtitles；横竖使用scale+pad保全画面，不裁切
```

时间线JSON独立于商业计划：width/height偶数240–3840，fps为24/25/30/50/60；segments为`[{clip,at,duration,source_start?}]`，从0连续、不重叠，真实视频长度足够。audio_mode显式silent/clip/external；external提供audio:{file,start?}且音轨可用长度与时间线相差不超过0.25秒；subtitles为`[{start,end,text}]`，无重叠、不超出总长；fade_in/fade_out可选。预设commercial-landscape为1920×1080/30fps，commercial-vertical为1080×1920/30fps。

成品完整解码、实际尺寸/帧率/音轨/时长核验后才写新文件。产品参数准确文字用用户确认的独立字幕或其他真实本地编辑工具后期叠加，勿依赖模型生成字形；封面标题过宽时拒绝，不裁切/省略。人工仍须检查安全区、字形、合法Logo与产品真实性。
