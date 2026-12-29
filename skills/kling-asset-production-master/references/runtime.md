# 运行、预览、续查与交接 · 2.0.1

在用户真实项目目录执行，以下STUDIO、TTS、ASSETS分别指向安装包`scripts/studio.py`、`scripts/tts.py`、`scripts/assets.py`的绝对路径。Python 3.9+；本地完整图片解码需要Pillow，视频／音频实测需要FFmpeg，首次浏览器绑定需要Node.js 18+。缺少依赖先说明，不伪称已完成。

## 配套选角的使用边界

配套“可灵AI选角”（kling-film-casting-director）用于候选探索、同条件比较与用户选优，详见 [配套选角与定稿交接](casting-handoff.md)。本包没有跨Skill自动执行命令，也没有两套台账自动转换器；不凭介绍擅自安装或代用户选择候选。只接收已定稿真实媒体、身份保持项、人工QC和原任务来源，按本包reuse规则登记，原选角文件／台账／任务不改写。

资产工作室可独立从单一人物卡制作；已有定稿不强制再选角。动态验证不是候选试镜比较，不把不同模型或不同条件的自由样片直接排名。两款生成与付费授权分别遵守各自当前契约。

## 账号与模型

只要清单／提示词／建议时不运行auth或bind。用户明确要制作且缺失有效凭据时，才通过可灵官方浏览器授权绑定；不索要聊天中的明文Key。

```bash
python3 "$STUDIO" auth
python3 "$STUDIO" bind
```

凭据由宿主KLING_API_KEY或用户本地官方绑定配置提供；区域KLING_REGION为cn或sg，须与账号一致。业务使用对应官方域名，不跨区发送凭据。

**本技能文生／首尾帧样片默认明确Kling4.5Preview，不使用权限未知即改4.0的自动策略。** 默认5秒、1080p、director；无权限／区域不符暂停。已知权限不足不提交；未知权限在预览中明示，只有用户仍批准该请求才允许一次提交，被拒绝后不追加重提。若用户另选4.0，重新展示该模型的参数、任务与费用，再独立确认，不能沿用4.5授权。

图片固定Image4.0；原片参考改编使用实际4.0接口，只有用户明确选择该路线才执行。API参数与功能子集见[接口契约](api-contract.md)，归因身份与来源开关见[归因说明](tracking.md)。

## 一项预览对应一次提交

每个资产／版本／视角一份state。普通生成命令只保存本地预览：完整提示词、参考文件和职责、实际模型／区域／规格、任务数、费用类型与review_id；`--dry-run`只做本地校验，不保存预览。二者generation_tasks均为0。

1. 先确认分类清单，再为已选项组装、自检完整提示词。
2. 运行普通命令，将完整预览展示给用户，等下一条明确批准。
3. 原命令原输入追加`--submit-approved <review_id>`，仅批准该项一次。
4. 输入、模型、参数、参考文件、凭据或区域变动使原确认失效；先重新预览再确认。
5. 撤销预览用cancel-review；已提交不删state重建，不用新版本掩盖原任务。

## 图片示例

以下路径与提示词须为项目中已经存在的真实文件；示例不授权生成。

```bash
# 一张角色板或道具板；人物四列21:9，道具三视图16:9
python3 "$STUDIO" image --prompt-file CHAR-001-V01.txt --aspect-ratio 21:9 --state jobs/CHAR-001-V01.json

# 一张真实商品视角；有合格源图就参考，其他合格视角直接复用
python3 "$STUDIO" image --reference product-front.png --prompt-file PROD-001-side.txt --aspect-ratio 3:4 --state jobs/PROD-001-side-V01.json

# 单张场景基准；机位图再参考该已定基准，不能把4张当一次生成
python3 "$STUDIO" image --prompt-file SCENE-001-base.txt --aspect-ratio 16:9 --state jobs/SCENE-001-base-V01.json
```

角色板、道具板与产品真实视角分别用对应模板，不用通用turnaround替代原人物四列板。提示词里有序引用@ref1、@ref2并说明每张参考保持什么；不夹带第三方命令参数。

## 原任务查询与下载

```bash
python3 "$STUDIO" collect --state jobs/CHAR-001-V01.json --output media/CHAR-001-V01.png
python3 "$STUDIO" collect --state jobs/SHOT-001-V01.json --output media/SHOT-001-V01.mp4
python3 "$STUDIO" cancel-review --state jobs/PROD-001-side-V01.json
```

提交结果不明、未可见、submitted／processing继续查同state。服务端外部编号未回显时，人工核对控制台真实任务号，才用`collect --state 原记录 --task-id 已核实任务号`恢复。输出新文件名不覆盖；下载失败只重新取原任务，不能重新生成。已有成品同路径不覆盖，另选新路径或复用原文件。

state保存实际模型／route、原task_id、状态、usage与billing，输出URL不当永久文件交付。下载后核实完整解码、实际规格与播放，再做人工身份、产品与空间验收。账单未返回保持未知。

## 可选TTS

```bash
python3 "$TTS" tts --text-file CHAR-001-line.txt --voice-id 合法官方音色ID --language zh --speed 1 --state jobs/CHAR-001-voice-V01.json
python3 "$TTS" collect --state jobs/CHAR-001-voice-V01.json --output media/CHAR-001-voice-V01.mp3
```

TTS同样预览→确认→一次提交；长文按句界分段且分别确认，不删字或静默翻译。保留同步响应中的原音频地址与任务凭据；响应不明先核对原记录，不猜测新异步接口，不自动重提。核查台词逐字、时长、音色和接缝；精确同步／剪辑依宿主真实能力。本包不提供音乐、克隆或口型命令。

## 动态样片与资产交接

具体单主体首帧声明参数、资产快照结构与交接校验命令见下方本版专项说明。共同规则：四列／三视／群像拼板不能直接作单主体首帧；首帧补制与动态样片分别预览确认；事实主台账与执行索引分开，只有真实文件与人工通过结论才称可复用。

## 单主体动态样片：真实参数

```bash
# 有合格单主体首帧，只做本地预检
python3 "$STUDIO" animate --prompt-file 动态提示词.txt --first inputs/单主体首帧.png --layout single_subject --duration 5 --state tasks/SHOT-001-v1.json --dry-run

# 纯文字动态预检
python3 "$STUDIO" text-video --prompt-file 动态提示词.txt --duration 5 --aspect-ratio 16:9 --state tasks/SHOT-002-v1.json --dry-run
```

移除dry-run只保存完整预览；下一条用户批准后，原命令追加`--submit-approved REVIEW_ID`。`--layout single_subject`是必须显式声明的布局，不是脚本自动看图的结论；Agent须实际查看确认，已登记拼板／多人布局不能靠改声明绕过。

若首帧来自登记资产，再追加下列四项，缺一不可：
`--asset-snapshot exports/资产快照-v1.json --asset-ledger 00_资产台账.md --asset-id CHAR-001 --asset-version 1`。
脚本校验主台账、快照、实际路径／SHA256、人工QC与single_subject布局。新制单主体首帧和动态样片是两项任务，不能一次批准静态板就自动连跑。

## 资产主台账与执行快照

### 单一事实源

启用本版资产脚本时，`00_资产台账.md`必须包含且只包含一个带`assets`的JSON事实块：根对象为`schema_version: "1.0"`和`assets`数组。同文件可有便于阅读的表格，但表格从该事实块整理，不独立维护冲突数据。小活只对话交付时不用强制JSON；历史台账需要启用脚本时先保留原内容，再按实际来源迁移，不宣称旧快照可直接通过。

`assets.py schema`输出**可用样例**，不是JSON Schema文件，也不自动生成真实文件散列或人工QC。

### 每个视觉版本的字段

| 字段 | 实际含义 |
|---|---|
| asset_id / category | 稳定CHAR/ENS/PROP/PROD/SCENE/SHOT前缀与同名类别 |
| version / parent_version | 正整数；V1父为null，之后引用同ID前一版本；这只是历史链，实际身份参考仍直接用常态母资产 |
| name / status | 名称；draft/in_progress/ready/blocked/retired |
| view / layout | 展示视角不等于新外观版本；layout为single_subject/character_grid/prop_turnaround/multi_subject/scene/shot/unknown |
| source | kind为user_input/kling_generation/reuse/mixed，附description与paths；不虚构来源 |
| keep / unknown / scene_refs | 保持项、未知项、场次关联，字符串数组 |
| task_state | 单文件兼容记录的原任务路径；用户上传可为null；多生成文件逐项关联真实任务 |
| artifacts | 实际文件列表，每项path和64位小写sha256；多视角还记录每文件视角、来源与独立任务／人工QC |
| qc | 整个视觉版本的result/reviewer/note/at_ms；approved须真实人工验收人与时间，不能填测试pass |

所有相对产物／state路径以主台账目录为基准。同一产品正侧背、同一场景基准＋三机位是一个视觉版本内的不同文件，不为换视角强造V2。每张独立生成的图分别关联实际任务和人工QC；缺一面、缺任务、QC未过或散列不符阻止整套ready，但保留已通过面。用户上传视角可直接验收复用，不强制生成。

## 快照、校验、返修与交接命令

```bash
# 查看结构样例；根据实际文件和事实填写主台账，不把样例当真实资产
python3 "$ASSETS" schema

# 从唯一主台账导出一次性快照
python3 "$ASSETS" snapshot --ledger 00_资产台账.md --output exports/资产快照-v1.json

# 检查源台账、散列、版本、文件与人工验收对应
python3 "$ASSETS" validate --snapshot exports/资产快照-v1.json --ledger 00_资产台账.md
python3 "$ASSETS" ready --snapshot exports/资产快照-v1.json --ledger 00_资产台账.md --asset-id CHAR-001 --version 1

# 视觉状态真的改变才提出新版本；换角度不运行此命令
python3 "$ASSETS" next-version --snapshot exports/资产快照-v1.json --ledger 00_资产台账.md --asset-id CHAR-001

# 实际看图验收后，把对应结论写入真实原任务；不代表自动审片
python3 "$ASSETS" qc --state tasks/CHAR-001-v1.json --result approved --reviewer 实际验收人 --note 人工验收备注

# 导出manifest.json与资产交接.md，不覆盖已有产物
python3 "$ASSETS" export --snapshot exports/资产快照-v1.json --ledger 00_资产台账.md --output-dir handoff/v1

# 仅任务执行索引，不是另一套资产事实台账
python3 "$SCRIPT_DIR/ledger.py" build --dir tasks --output exports/任务执行索引-v1.md
```

最后一例SCRIPT_DIR指安装包scripts绝对路径，不能使用猜测路径。

**正确顺序**：取得真实媒体→人工检查→逐任务qc写原state→将真实QC及文件散列核对回主台账唯一事实块→导出新快照→validate／ready→export。多文件资产逐一处理，最后做整体人工结论。快照包含源台账路径、SHA256和facts；主台账改变或快照被改会拒绝，需重导。

ready只检验资格不改主台账；next-version只返回追加建议，不改旧版文件；qc只写原任务state，不能自动替人看图。blocked／retired不能复用。文件存在＋散列一致＋实际任务匹配＋人工通过才可能ready，离线测试本身不满足这些条件。

## 多文件资产的逐项来源与QC补充

`artifacts`允许每文件字段`path, sha256, view, origin, task_state, qc`；origin为user_input/kling_generation/reuse。多文件或mixed来源须明确每项origin/view，不能继承一个row.task_state或row.qc作为整套逐文件证明。每个生成文件需自己的成功state、实际file／SHA256、与该artifact.qc一致的state.qc；上传／复用文件无需虚构生成任务，但同样要独立人工QC。

row.qc是整套视觉版本的独立人工验收，**不要求与每个任务QC相同**。整套ready必须整体批准且所选文件均通过逐项来源、文件、散列、任务和人工QC。只有部分通过时保持draft／blocked，交接可以导出部分成果但不能冒充整套完成。

可查看三类完整待验收样例，不把样例值当实际结果：

```bash
python3 "$ASSETS" schema --example product-views
python3 "$ASSETS" schema --example scene-views
python3 "$ASSETS" schema --example mixed-views
```

每个需生成视角独立预览、批准、提交和collect；实物通过后将该原单qc的完整返回值写入对应artifact。所有所选视角通过再记录整体row.qc，snapshot→validate→ready资格检查；人工标记ready后再次导出新快照并export。任何主台账变更都令旧快照过期。

交接manifest逐文件保留view、origin、task_state／task_id／task_status、QC、资格与失败原因。换视角、增加视角、同外观单面纠错只调整当前版本内受影响artifact引用，旧任务和旧文件保留；不调用next-version为换角度硬造新外观状态。
