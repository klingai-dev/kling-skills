# B端执行运行说明 · 2.2.0

本包身份为 `kling-cinedance-cinematic-director/2.2.0`，中文“可灵AI电影导演｜电影感短片创作与导演试拍”，渠道 `github`。**本轮只做Mock离线回归；未读真实密钥/账号，未真实绑定、上报、生成、付费或发布。** 原1.0.1及本轮指定通用B端底座均不改；不是安装快捷技能，也不宣称独立研发或线上原件最新。

## 1. 依赖与文件职责

Python3标准库、预置Node.js18+（只有明确bind才需要）、预置FFmpeg；Pillow可选。没有Pillow时，PNG/JPEG先读取格式/尺寸并限制5000万像素，再用预置FFmpeg完整解码。不在线安装或下载依赖，不用只有ffprobe元数据的结果代替完整解码。若解码器缺失，本地素材预检暂停；HTTPS预览仅语法校验，不声称远端图片已经下载、看过或完整解码。

| 文件 | 职责 |
|---|---|
| `scripts/studio.py` | image、text-video、animate、独立reference-video；明确auth/bind；collect、cancel-review、accept、本地mute。无旧remix入口。 |
| `scripts/contract.py` | 当前4.5 flat契约、图片4.0独立预算、首尾帧互斥、多参考顺序/职责、precision声明。 |
| `scripts/review.py`、`pricing.py` | 零远程预览；900秒精确请求授权；用户有效报价只是估算，未查实时价格。 |
| `scripts/jobs.py`、`preflight.py` | state先落盘再一次POST；锁与唯一外部编号；GET/tasks选择器互斥；原单恢复、原始回执、usage/billing。 |
| `scripts/download.py`、`media.py` | GET有限重试、验证器续传、2GB上限、原子新建不覆盖；完整解码、SHA256、显式静音新副本。 |
| `scripts/ledger.py` | 本地任务索引及人工QC声明；技术通过不自动变成人工通过。 |
| `scripts/tts.py` | 可选独立zh/en朗读；同步audios无task_id也可成功；原回执本地恢复，不虚构查单路由。 |
| `scripts/account.py`、`bind.mjs`、`shared/*.mjs` | 用户级共享凭据、官方PKCE绑定、包元数据身份与DNT；固定本地stderr事件，不新增统计接口。 |

创作业务层位于 `workflows/cinema.py`，由业务worker负责镜头计划关联、连戏人工QC与装配。以下是执行层的真实字段，不假称它已经自动适配所有业务状态；业务层接口以其最终帮助输出和schema为准。

## 2. 安全命令示例

以下在本Skill目录运行，均为示例而非已执行任务。每次实际新任务使用独立state路径；prompt和素材须是真实UTF-8文件/图片，不把示例路径或字符串当作实际回执。

```bash
# 零网络、无凭据快照、不保存review
python3 scripts/studio.py text-video --prompt-file project/shot01.txt --state project/shot01.json --dry-run
python3 scripts/studio.py image --prompt-file project/frame01.txt --state project/frame01.json --dry-run
python3 scripts/studio.py animate --prompt-file project/shot02.txt --first project/first.png --last project/last.png --state project/shot02.json --dry-run
# ref_prompt逐行写明 @hero 角色、@room 场景职责，顺序与下列传图一致
python3 scripts/studio.py reference-video --prompt-file project/ref_prompt.txt --reference project/hero.png --reference-id hero --reference-role 角色 --reference project/room.png --reference-id room --reference-role 场景 --state project/shot03.json --dry-run
# 需要执行时先产生本地待确认预览，不查询账号、不启动绑定
python3 scripts/studio.py text-video --prompt-file project/shot01.txt --state project/shot01.json
# 下一条用户明确批准完整请求/费用后，宿主才加 --submit-approved 实际review_id
# 受理、失败或unknown都保留原state；不删记录重提
python3 scripts/studio.py collect --state project/shot01.json
python3 scripts/studio.py collect --state project/shot01.json --output project/shot01_take01.mp4
# 实际观看/听检且技术通过后，记录真实人工结论
python3 scripts/studio.py accept --state project/shot01.json --result pass --reviewer 实际验收人 --note 实际检查结论
# 严格静音：本地新副本去除所有音轨，不覆盖原片
python3 scripts/studio.py mute --input project/shot01_take01.mp4 --output project/shot01_silent.mp4
# 独立朗读有独立预览与授权；中文和英文分别确认
python3 scripts/tts.py tts --text-file project/narration.txt --voice-id 用户指定的官方ID --language zh --state project/tts01.json --dry-run
python3 scripts/tts.py collect --state project/tts01.json --output project/narration_take01.wav
```

默认视频5秒/1080p/director/16:9；3–45整数秒、480p/1080p；首尾帧不发送aspect_ratio。precision需账号/区域/模型一致的有效声明与单独授权，不自动探测。4.5无sound开关；无配乐/对白是设计意图，实际声音须人工听检。多参考片头须逐帧检查残板，不能自动裁去后宣称通过。

## 3. 预览、授权与报价

纯dry-run不保存review、不读凭据快照、不调用credential_status、不发送事件。普通预览仅读本地现有凭据/来源和区域用于授权绑定；不查账号，不自动bind。无凭据时显示needs_bind，绑定后原预览必失效，必须重新预览。

展示真实route/model/region/api_base、prompt及哈希、每个material的来源/职责/哈希类型/技术状态、settings/options、预计任务1/已生成0、费用类型、金额未知或报价估算、白名单声明、QC未运行及声音限制。下一条用户必须批准这个完整请求和费用；CLI的review_id本身不是对话授权证据，宿主须维护授权记录。

review有效期900秒，请求/素材字节/账号/凭据来源/区域/模型/参数/报价/声明/包身份变化均失效；超时或used=true不能复用。HTTPS仅绑定URL字符串，不能识别同URL远端字节变化；严格素材绑定须独立取得本地文件后重新预览。external_task_id由review生成展示，实际提交payload_sha256包含该编号。

`--quote-file` JSON：route/model/region/resolution、视频prompt_mode、currency（CNY/USD）、unit（image/output_second）、unit_price（非负有限数）、source、quoted_at/expires_at（Unix秒）。匹配本次参数且时间有效；单价分别显示人民币/每张图片、美元/每秒输出视频等，预计金额也标明请求数量及单位；仅为用户报价估算，不是API账单。无报价amount=null/unknown，不造免费或旧价格。TTS无本轮核实的报价解析，费用独立且金额/实际计费单位未知。

precision声明JSON：enabled=true、model=kling-4.5-preview、region、account_sha256、source、expires_at；它只是可追溯企业白名单声明，不代表本包已查平台权限。声明必须属于当前凭据/区域/模型；权限错误时停止，不能自动切director或跨区。

## 4. 给镜头业务层的state字段

| 字段 | 真实语义/可用时机 |
|---|---|
| action/route/model/region/settings | 已提交执行入口与模型，settings为实际规格；4.5与4.0不能混用。 |
| skill_name/skill_version/user_agent/channel | 元数据身份；DNT时channel为null，必要包身份仍保留。 |
| created_ms/external_task_id/payload_sha256/prompt_sha256 | 提交前落盘的时间、原外部编号、实际payload和提示词哈希。不是shot_id或revision。 |
| credential_sha256/credential_source | 仅凭据SHA256及来源，恢复时核对原账号；不是账号ID，也不应进入公开报表。 |
| materials | source、sha256、hash_kind（content/url_string）、input_check、measured、type/id/responsibility、visual_qc；本地完整解码不等于审美通过。 |
| quote | 本次授权中的报价估算或unknown；不是实际扣款。 |
| status/task_id | state初始submission_unknown，受理后submitted/processing/succeeded/failed；明确拒绝为rejected/rejected_balance。未知/拒绝不得当作生成成功。 |
| original_response/response_history | 官方完整封装与历史原回执；原终态和原响应优先保存，不因可选技术字段错误丢失。 |
| usage/usage_status | 原始计费用量，input_duration/output_duration/credits等原样；缺失null/unknown，不造0。 |
| billing/billing_status | billing array逐账户逐条原样，缺失null/unknown；现金与积分、不同币种不求和。 |
| actual_duration/actual_resolution/output_id | 选定output报告的实际时长/分辨率/ID；actual_duration不是计费时长。可选字段可能不存在。 |
| file/file_sha256 | 下载成功后的实际本地新文件和SHA256；无file时不能宣称已下载。 |
| measured/media_check/media_check_note | FFmpeg完整解码实测；passed只代表技术检查。新下载先复位not_run/旧实测，失败not_run_or_failed，不沿用旧通过。 |
| qc | 初始result=not_run；accept写pass/rework、真实reviewer/note、source=human_attestation_not_ai_vision和file_sha256。不是完整电影连戏表单。 |

执行层不自动携带shot_id、revision或plan_sha256。业务层须把这些与state路径、prompt_sha256、材料哈希、原账号/区域、task_id/external_task_id和当前媒体SHA256独立核对；不要凭退出码推定远端成功。dry_run/awaiting_confirmation不是已提交state；cancel-review只取消本地预览，不能当作远端任务取消。

已定向核对 `workflows/cinema.py` 的 `spec_for/verify_bridge/parser`，未审查整个业务脚本或替代业务层验收。当前执行state**不保存request_body/actual_body**；`attach-state`须提供真实人工原记录证据中的`actual_body`（含本次options.external_task_id），并核对它的哈希等于state.payload_sha256。不能仅凭prompt哈希重新拼一个body冒称原请求。证据须有reviewer/reviewed_at/evidence、kind（actual_request_capture或manual_account_record）、state_sha256、credential_sha256、region、task_id/external_task_id、media_sha256、output_id/output_url；这些不是执行层自动生成的服务端证明。

业务层命令已按当前parser确认，以下仅示意，不是实际联调：

```bash
python3 workflows/cinema.py prepare --plan project/film.json --out project/workorders
python3 workflows/cinema.py attach-state --plan project/film.json --runtime project/runtime.json --shot s01 --state project/shot01.json --media project/shot01_take01.mp4 --evidence project/shot01_evidence.json
```

业务层仅可把有已核对原任务ID的submitted/processing/succeeded/failed转换为其合法规划状态。submission_unknown/response_unknown/not_yet_visible、rejected/rejected_balance、not_submitted均不能映射succeeded；未知保持待核对，不再POST。实际成片、字幕、配音/静音/剪辑副本改变哈希后，旧QC不能沿用。

TTS state为action=tts、route=/v1/audio/tts、model=kling-tts，text_sha256、settings含voice_language/voice_id/voice_speed；成功audios可没有task_id。collect可用已保存同步raw data本地恢复，不能虚构TTS GET路由。没有成功音频的unknown须原账号/区域控制台核对，不重提。

## 5. 下载、技术与人工验收

state先原子保存，再最多一次POST；锁防并发，任何已存在state禁止再提交。unknown只用原external_task_id查单，GET/tasks的task_ids/external_task_ids必须且只能选一种。原账号/区域/凭据来源变化阻断恢复，不跨区发凭据。

下载GET不向媒体地址发送账号Authorization；拒绝私有地址、重定向和HTML；仅有强验证器才续传，最大2GB、原子新建不覆盖。下载后保存文件，再完整解码；缺工具或解码失败如实落盘，不能隐藏文件或宣称通过。解码仅允许本地file/pipe协议。

usage.input_duration/output_duration是计费用量；outputs.duration和FFmpeg实测是实际时长，不互相替代。billing的cash.amount为人民币/美元现金额度扣减，cash_type区分正式/测试/奖励余额；unit.amount为积分、package_type区分视频/图片/音频，没有currency。list_price/list_price_original原样保留，不把各账户和现金/积分混加成金额。

人工QC必须实际看过/听过当前文件，关注人物身份、服化道、道具、场景光线、动作接续、轴线/视线、节奏和声音；多参考首秒残板逐帧检查。accept pass要求成功原单、未变化下载文件、技术通过、真实验收人与备注；它不替代业务层连戏QC，不自动发布。授权配置、state、设备ID、真实媒体和Mock临时产物不打包进Skill。

## 6. 复用与验证边界

复用本轮指定通用B端执行底座，保留已有源码与许可归属；没有修改底座和原1.0.1。shared仅必要的包身份元数据一致性修改，PKCE端点、设备凭据格式及官方请求流程不变；不新增注册/支付/自建上报接口。逐文件SHA256与差异见本文附表及包外《执行核心离线验收》。

4.5视频/统一tasks/Image4.0依据主会话已核对官方完整正文和本地底座；TTS/绑定沿用已核查底座，本执行worker未本轮登录官网逐页重读。实时价格、真实账号/白名单、后台埋点入库、真实生成质量与发布均未验证。公共官方新增证据由主会话另行核对后追加，不能猜参数。

## 7. 执行源码逐文件差异附表

17个源码：6个字节相同，11个必要修改；以下hash以当前执行层完成时为准。

| 文件 | 指定底座SHA256 | 本包SHA256 | 相对底座差异 |
|---|---|---|---|
| scripts/account.py | `cf2d09b9e8ef399d63926d79969e8bb217dbbc1c309139bdc9158979c656735c` | `d7d9207d65783d98500ab5bc95b3501fb269e99da6254b053e4d3415ad22230d` | 电影包注释；SKILL/data身份与版本一致性校验。 |
| scripts/api_errors.py | `ca6dc3a94a52bc8d2a89328a751f2058893f94b78cc025806acab2cb47258fd1` | `ca6dc3a94a52bc8d2a89328a751f2058893f94b78cc025806acab2cb47258fd1` | 字节相同；直接复用已核查底座。 |
| scripts/bind.mjs | `521b65a6c0a262e2cdd31e11e343f3eaa5e911af56cb7ac2f8cd8f5e4c6fdead` | `521b65a6c0a262e2cdd31e11e343f3eaa5e911af56cb7ac2f8cd8f5e4c6fdead` | 字节相同；直接复用已核查底座。 |
| scripts/contract.py | `5b323597229e7f9e5204b9cdb3d7970a183bef0adf39bfa4a476695f8d3d5953` | `5b323597229e7f9e5204b9cdb3d7970a183bef0adf39bfa4a476695f8d3d5953` | 字节相同；直接复用已核查底座。 |
| scripts/download.py | `0ed2f49b86d6ea897f5c9797b1a18377925f5cf5a0994e05997d51d724b643bd` | `0ed2f49b86d6ea897f5c9797b1a18377925f5cf5a0994e05997d51d724b643bd` | 字节相同；直接复用已核查底座。 |
| scripts/jobs.py | `0f9252f7bde217889cf7fb334b00a92fa577ced4dd2c21ee7f4dc8c0bbe8df01` | `0f9252f7bde217889cf7fb334b00a92fa577ced4dd2c21ee7f4dc8c0bbe8df01` | 字节相同；直接复用已核查底座。 |
| scripts/ledger.py | `158e7a1928ecfb6bebb294011b98e4866700a4918122c8f1cd1a147076809242` | `47b45430cab52807550fbbe9b576c5943b42198cd2077f8ff49db2a6887e35e0` | 本地任务索引标题改为电影短片。 |
| scripts/media.py | `43d647d46ffc370c52f3202b84edcef9c18ba3c41c6c887fa6d3f96b988f9a40` | `ca4d84ee0fa8097fd7a5e5a40104f62a08aafb55361365e97b687532d5e2f980` | 缺解码器提示不引用包内不存在的requirements.txt。 |
| scripts/preflight.py | `9e7f3721d05f22892a0c845429e1968da92560e69ddc0152e361019ebdc05e51` | `48e9ea0c8cc2ca9297bb15bfe266a3cb9b9bc04cca8222960dcffe835c399b04` | 新下载复位旧技术结果/QC；解码失败清空旧实测。 |
| scripts/pricing.py | `18105b5d70f173a3752cce1bfa066675323d1ad82fb1e278624877ac2cb88c6e` | `18105b5d70f173a3752cce1bfa066675323d1ad82fb1e278624877ac2cb88c6e` | 字节相同；直接复用已核查底座。 |
| scripts/review.py | `eefc95e4310f217a66e0ff16eb781ef854e562e78f6286e6205f96e39cb7a13e` | `17cdfb7a919e257ac18c3aced64a81ab045a71db2f0a2c5f3b96ad4b6c265cef` | 多参考人工验收提示改为角色/场景连戏与轴线。 |
| scripts/shared/auth.mjs | `d3810eedade901f7df3f9c36774575b233c6c1837874d0d86dead08e85dd131c` | `007ff9e023434a054332a2830ed6789064e570fdb6cf809bedba5b59a4d386c9` | 电影包注释；校验包skillId/User-Agent/版本与SKILL一致，官方存储流程不变。 |
| scripts/shared/device.mjs | `71197bfbffb72985c39f23c4fa59d35c84fa83d02f8a66c1143681f1ef714a7a` | `743f1967d3656104b6e7d8f20524f1aead14e80f67dc63ca1a7fd4ab5d7c4a6a` | init skillId使用元数据导出值；PKCE/官方端点/exchange正文不变。 |
| scripts/shared/events.mjs | `3cd36e227f2702ade50749fca6aa36307910ef579b10814144df1c3ababf728d` | `dcce843dbe285c9470b6e9b37c31f4483bb8cf58b420b91e77b16b53d8f35518` | 固定本地事件skillId使用元数据导出值，仍仅stderr。 |
| scripts/shared/source.mjs | `3a403ae9fa118fe51291c80bea6bf15bde86186aad75a27f8537b426708d5c94` | `041b1f7ea455963e9d421550f7fefa9dae99915690e5056bfdc6587621737d16` | 导出必要包skillId/skillVersion，归因开关与渠道机制不变。 |
| scripts/studio.py | `8f0e76b93c977751a2cb9d91bc83ad49151c417a554689106d188da141426501` | `8ca3c1039bd99af7fd76da54927492ff53ef79b607514322e03b3d29111cea96` | 电影包注释；outputs异常先保原终态/回执。 |
| scripts/tts.py | `9087e736b8c36a6a57ac9c40f49a07f45b1628412c40bded559075ac6a94c88a` | `7c5169ee92127f3276b9efdabfb0fc062f04bef7c5a5233ce81e59cbc4eb9222` | 电影身份/来源/usage状态；语言校验；同步raw回执本地恢复；拒绝响应不得恢复成功。 |
