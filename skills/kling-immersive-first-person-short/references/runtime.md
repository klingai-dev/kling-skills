# B端执行运行说明 · 2.0.0

**本轮只做离线改造与回归，未查真实账号、未真实绑定/上报/生成/发布，未付费联调。** 原1212版不改；本包只包含POV通用B端执行能力，未复制assets.py、preview45.py或旧作品例，C端MCP无关。

## 1. 本地依赖与入口

Python3标准库、预置Node.js18+（明确bind时才需要）、预置FFmpeg；Pillow可选。没有Pillow时本地PNG/JPEG先读取尺寸/格式并限制5000万像素，再用预置FFmpeg完整解码，不在线下载依赖。本机本轮Python3/Node/FFmpeg可用、Pillow未安装、ffprobe未找到，真实技术测试使用 **FFmpeg完整解码** 退路，不冒称ffprobe通过。没有可用解码器时本地素材预检暂停，HTTPS预览仅语法校验、不声称远端通过。

| 文件 | 职责 |
|---|---|
| `scripts/studio.py` | image、text-video、animate、独立reference-video；auth/bind仅明确要求时；collect/cancel-review/accept；本地mute。没有remix入口。 |
| `scripts/contract.py` | 4.5 flat端点/3–45整数秒/480p和1080p/两种图生方式/按@id引用与职责/precision声明；Image4.0≤7图50000/21000、8–10图10000/4200加权预算。 |
| `scripts/review.py`、`pricing.py` | 零远程预览、下一条用户确认、15分钟请求级授权；本地可追溯报价，金额未知不造价。 |
| `scripts/jobs.py`、`preflight.py` | 先落盘再一次POST；唯一外部编号；GET/tasks两个选择器二选一；原单恢复；原始回执、终态、usage含credits与billing array原样持久化。 |
| `scripts/download.py`、`media.py` | GET有限重试/原子新建不覆盖/2GB上限；完整解码、SHA256、显式静音新副本。 |
| `scripts/ledger.py` | 独立本地任务索引与实际人工QC记录，不依赖资产业务模块。 |
| `scripts/tts.py` | 可选官方独立zh/en朗读；不克隆不口型，同步audios原回执恢复，无任务ID也可成功，unknown不重提。 |
| `scripts/account.py`、`bind.mjs`、`shared/*.mjs` | 已核查B端共享凭据/官方PKCE绑定/固定本地事件/渠道与DNT。 |

创作业务层为本包`workflows/pov.py`，由独立worker写入。本执行worker已读取[POV输出schema](pov-schema.md)并核对人工桥接关系，但未审查该业务脚本实现，不宣称运行state和POV计划自动互通。

## 2. 使用命令（示意，不是已执行付费任务）

以下均在本Skill目录运行；prompt须是实际UTF-8文件，state每项任务用新路径。不要把命令示例的路径或review编号当实际回执。

```bash
# 离线纯预览：零账号/零网络/不保存review
python3 scripts/studio.py text-video --prompt-file project/prompt.txt --state project/shot01.json --dry-run
python3 scripts/studio.py image --prompt-file project/frame.txt --state project/frame01.json --dry-run
python3 scripts/studio.py animate --prompt-file project/prompt.txt --first project/first.png --last project/last.png --state project/shot02.json --dry-run
# 多参考独立入口：prompt逐行写 @room 场景 与 @hand 手部 的对应职责
python3 scripts/studio.py reference-video --prompt-file project/ref_prompt.txt --reference project/room.png --reference-id room --reference-role 场景 --reference project/hand.png --reference-id hand --reference-role 手部 --state project/shot03.json --dry-run
# 本地待确认预览；只读取本地凭据快照，不查询远端账号
python3 scripts/studio.py text-video --prompt-file project/prompt.txt --state project/shot01.json
# 下一条用户明确批准本次完整预览后，宿主才可增加 --submit-approved 实际review_id
# 成功、失败或unknown都继续使用原state查询，不删记录重提
python3 scripts/studio.py collect --state project/shot01.json
# 下载新文件并技术检查；已存在则拒绝覆盖
python3 scripts/studio.py collect --state project/shot01.json --output project/shot01_take01.mp4
# 实际看过、听过且技术通过后才记录人工QC
python3 scripts/studio.py accept --state project/shot01.json --result pass --reviewer 实际验收人 --note 实际检查结论
# 严格静音是本地去除音轨动作，不是4.5接口开关
python3 scripts/studio.py mute --input project/shot01_take01.mp4 --output project/shot01_silent.mp4
# 独立朗读也须自己的预览和下一条用户确认
python3 scripts/tts.py tts --text-file project/narration.txt --voice-id 用户指定的官方ID --language zh --state project/tts01.json --dry-run
```

5秒/1080p/director/16:9为本包显式默认；可明确3–45整数秒、480p/1080p及官方画幅。首尾帧不送aspect_ratio；reference-video允许画幅。precision需白名单声明文件和单独确认，不自动探测。音频没有sound开关；无配乐只能提示意图+人工听检，不承诺生成声轨或逐字对白。多参考片头须人工逐帧检查残板，不自动乱裁。

## 3. 授权与价格输入

预览展示route/model/区域/API base、prompt及SHA256、每个material/source/职责/哈希种类/技术状态、实际settings/options、预计任务1/已生成0、费用类型、金额未知或用户报价估算、账号凭据指纹（无明文凭据）、有效期、白名单声明和QC未运行。纯dry-run不保存编号；普通预览返回review_id并绑定本地当前账号。未绑定预览在绑定后失效，必须重新预览。

`--quote-file`的有效JSON需要route、model、region、resolution、视频prompt_mode、currency（CNY/USD）、unit（image/output_second）、unit_price（非负有限数）、source、quoted_at、expires_at。source须可追溯，时间为Unix秒；报价须与当前参数匹配。脚本中文输出分别写明人民币或美元、每张图片或每秒输出视频的单价，以及请求数量下的预计金额；**这是用户报价估算，不是实时单价或账单**。未提供时amount=null/unknown，必须向用户直说。TTS费用独立且本包没有经本轮核实的报价解析，显示金额未知。

precision声明JSON需要enabled=true、model、region、account_sha256、source、expires_at。它只是明确企业白名单声明，不是本包已查询平台证明；实际提交仍只有一次，权限拒绝后暂停，不能自动换director/4.0或区域。

## 4. 恢复、下载、技术与人工QC

- review有效期900秒；请求/材料/账号/来源/区域/模型/参数/报价/白名单变化均失效，state已有就不能再POST；宿主负责**下一条用户授权**的对话证明，CLI参数本身不是授权证据。
- 唯一external_task_id由review生成并在预览显示；提交前原子保存state，真正payload哈希包含该编号；网络未知保留submission_unknown，collect按原外部编号恢复原任务。
- 查询保存完整original_response/response_history、task_id、status、usage（input_duration/output_duration为计费用量，credits等原始字段保留）、billing array。actual_duration来自outputs.duration，与FFmpeg测量另列，不推算计费。
- billing各账户逐条原样保存：cash的amount是CNY人民币或USD美元现金金额，cash_type区分正式/测试/奖励余额；unit的amount是积分、package_type区分video/image/audio，没有currency。list_price保留现金折后刊例、list_price_original保留原价。禁止混合积分和现金或跨币种求总金额；缺usage/billing分别null/unknown，不造0、不重用当前响应缺失的旧值。
- 下载无账号Authorization到媒体地址，拒绝内网/私有地址与重定向，有验证器才能续传，最多2GB，原子新建不覆盖。后续文件解码失败或工具缺失会持久化not_run_or_failed，不隐藏已下载文件、不伪造成功。完整视频/音频解码只用本地file/pipe协议。
- 人工QC初始not_run；本地技术通过不代表AI看过画面。pass须成功原单、未变化的下载文件、完整技术检查、实际验收人和备注。多参考片头残板、严格POV、手部/身份漂移、配乐/声音须人工实际检查。
- state、凭据、设备ID、真实用户媒体和测试临时媒体都不打包进Skill。不存在自动发布或支付转换上报。

## 5. state与POV output的人工桥接（没有自动适配器）

运行state不是[pov-schema.md](pov-schema.md)的`shot.output`。state没有保证对应shot_id/revision的自动桥接字段，POV output.status仅允许planned/queued/running/succeeded/failed/cancelled；**不能把state.status原样复制**，也不能以脚本退出码或人工QC动作推断远端成功。

由用户/宿主在独立人工步骤核对当前镜头ID、revision、prompt/素材指纹、route/model、原账号/区域、task_id/external_task_id和原任务回执后，才可更新计划副本：

| 原运行记录 | POV output.status的人工对应 | 不能做什么 |
|---|---|---|
| dry_run/awaiting_confirmation、无state、not_submitted | planned；保持未执行，记录阻断原因 | 不填生成成功、不伪造task_id/file |
| submitted（有可核对原任务ID） | queued | 不当成完成或视觉通过 |
| processing（原单已核对） | running | 不用预计秒数当实际文件时长 |
| succeeded（真实原终态与ID已核对） | succeeded；下载后再填真实file | 不自动填人工passed/QC，成功无文件还不能视觉验收 |
| failed（真实失败终态） | failed，保留原记录 | 不自动重试或沿用失败片QC |
| rejected/rejected_resource/rejected_balance | 保持planned并记录“未受理”；如明确记录本次失败，可人工failed | **绝不能succeeded**；本地拒绝不等于服务端已建任务 |
| submission_unknown/response_unknown、任意未知状态、not_yet_visible | 无自动映射；保留上次已核对的合法规划状态，并独立记待核对 | **绝不能succeeded**；不得向output.status塞unknown或自动重提 |
| cancel-review | 只取消本地预览，不改变远端任务状态 | 不映射cancelled；只有真实已确认任务取消才可人工cancelled |

`output.task_id`只能取已核对原任务ID；`output.file`写实际非空本地文件路径（相对于计划目录或明确绝对路径），与state.file/file_sha256核对。无远程task_id的合法用户提供本地文件可按schema双方null，但不能借此把not_submitted/rejected/unknown运行state伪装成远程成功。

`state.qc`是简要本地人工声明，`accept --result pass`不会把state.status改成passed，也**不是**POV九维人工QC。`output.qc`应指向业务层按真实人工表单生成的`pov-human-qc`文件；须实际审阅者、当前镜头revision、当前媒体SHA256/真实时长、与output一致的task_id，以及九维时间点证据。不得把state.qc对象/技术decoded=true/task succeeded当成该记录。严格静音/剪辑产生新文件后哈希变化，旧QC不能直接沿用。

本轮已复核统一查询和Image4.0官方追加证据；TTS/设备绑定仍是已核查底座基线、未在本轮官网逐页重读；实时价格/后台回执/真实联调仍未验证。

## 6. 来源与差异

唯一复用底座：工作区 `1229skills/可灵资产制作大师改造/kling-asset-production-master` 的已核查B端生成模块。未改原底座，也未写原1212版。许可完整保留Apache2.0及相关上游NOTICE。`contract.py`与`pricing.py`为本轮新写，不复制旧preview45/model_access自动路由逻辑。

必要差异：account/auth只改业务身份所依赖元数据和unknown宿主；device将deviceName配置为本包名称、PKCE端点和存储不变；events/bind复用固定stderr事件补齐skillId/version与成功/错误，**没有新上报端点**；download仅加2GB上限；media加本地协议/严格完整解码与静音副本；studio/review/jobs/preflight改当前4.5契约、Image4.0官方参考数预算、GET/tasks选择器二选一、原账号/来源恢复门禁和强绑定/完整回执；billing array原样、缺usage/billing明确unknown；ledger剥离资产业务；TTS保持独立朗读/恢复保护，补身份、未知费用、原响应/usage与解码。

下表为本轮执行层完成时逐文件SHA256。业务层pov文件不在此复用表；未来若修改执行层，须重新计算该表。

| 文件 | 复用来源 SHA256 | 本包 SHA256 | 字节比较 |
|---|---|---|---|
| scripts/account.py | `c12b4411e515238d913a5feee08dabef9b99158e0e221b16079ac9b7627d5393` | `cf2d09b9e8ef399d63926d79969e8bb217dbbc1c309139bdc9158979c656735c` | 必要改动 |
| scripts/api_errors.py | `ca6dc3a94a52bc8d2a89328a751f2058893f94b78cc025806acab2cb47258fd1` | `ca6dc3a94a52bc8d2a89328a751f2058893f94b78cc025806acab2cb47258fd1` | 完全相同 |
| scripts/bind.mjs | `4ee2bdf06c501f7433d39970f295e34eb2d27c38be4d34078a3061d2d1ff7e1e` | `521b65a6c0a262e2cdd31e11e343f3eaa5e911af56cb7ac2f8cd8f5e4c6fdead` | 必要改动 |
| scripts/download.py | `59d6390fcbc8e0101f89ce3c0c5d65d230fca3649455c357127e43952e8b103c` | `0ed2f49b86d6ea897f5c9797b1a18377925f5cf5a0994e05997d51d724b643bd` | 必要改动 |
| scripts/jobs.py | `e0fd81432fc4cac0b3d1455e41974c73c762b667d172fe777370b73e5206c6d2` | `0f9252f7bde217889cf7fb334b00a92fa577ced4dd2c21ee7f4dc8c0bbe8df01` | 必要改动 |
| scripts/ledger.py | `f22345b2dce6739fadac7d9ac75e489d59a680a516e8cdd0094a96c538f87444` | `158e7a1928ecfb6bebb294011b98e4866700a4918122c8f1cd1a147076809242` | 必要改动 |
| scripts/media.py | `0eae2e672ec1a8781d3fd1f40c24c66ae903764c26b95ef709e058ad94caebbd` | `43d647d46ffc370c52f3202b84edcef9c18ba3c41c6c887fa6d3f96b988f9a40` | 必要改动 |
| scripts/preflight.py | `e3249cc406928e73adbfde82703bcb2c82ff3fc263214beab9c10f62f45bdc7a` | `9e7f3721d05f22892a0c845429e1968da92560e69ddc0152e361019ebdc05e51` | 必要改动 |
| scripts/review.py | `2a762a6e6975555a30d9201f5631c1ff819f91b46dcd2cd8fbc93e7861b9cb4a` | `eefc95e4310f217a66e0ff16eb781ef854e562e78f6286e6205f96e39cb7a13e` | 必要改动 |
| scripts/studio.py | `834ba50fb05d05c57dc642dbf2cda6b52561c3aa7c01c53311261a3ba2942fe2` | `8f0e76b93c977751a2cb9d91bc83ad49151c417a554689106d188da141426501` | 必要改动 |
| scripts/tts.py | `9b027fb6cc604c3eccbbfd69e0c5019cb939be35d659ef7d3c25258ee933ef88` | `9087e736b8c36a6a57ac9c40f49a07f45b1628412c40bded559075ac6a94c88a` | 必要改动 |
| scripts/shared/auth.mjs | `7026723bdee8064268fe1ebda5c13c8ecd0d0c76a39b22c112a644a7eb25c01c` | `d3810eedade901f7df3f9c36774575b233c6c1837874d0d86dead08e85dd131c` | 必要改动 |
| scripts/shared/device.mjs | `43cbe1c1021c099a6c62e4e65d9d684481ceb029a8628ceecfa7f5e8b967f220` | `71197bfbffb72985c39f23c4fa59d35c84fa83d02f8a66c1143681f1ef714a7a` | 必要改动 |
| scripts/shared/events.mjs | `d45da22186539be0ac8392325d664711ab78dcf78eb6dbf1ad21992ad9a0f3cc` | `3cd36e227f2702ade50749fca6aa36307910ef579b10814144df1c3ababf728d` | 必要改动 |
| scripts/shared/source.mjs | `3a403ae9fa118fe51291c80bea6bf15bde86186aad75a27f8537b426708d5c94` | `3a403ae9fa118fe51291c80bea6bf15bde86186aad75a27f8537b426708d5c94` | 完全相同 |
| LICENSE.txt | `b1d2870f1a00e4d7f56576e5f0870cba109e041f8af66866cf5b499478e654e7` | `b1d2870f1a00e4d7f56576e5f0870cba109e041f8af66866cf5b499478e654e7` | 完全相同 |
