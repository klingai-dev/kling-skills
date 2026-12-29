# 任务台账、账号归因与验收边界（2.0.0）

## 1. 固定业务身份，真实发布渠道

本包身份固定为`kling-industrial-product-commercial`，版本`2.0.0`，展示名“可灵AI工业产品宣传片｜产品展示、功能演示与制造业营销视频”，发布channel为`github`。

- Python/Node共用固定业务skillId/skillVersion，不继承通用供应商占位名或资产/口型Skill身份。
- User-Agent基础串`kling-industrial-product-commercial/2.0.0`；可选扩展仅来自真实已知宿主枚举与本包data.json发布渠道。宿主未知则省略host，不能凭用户路径或产品内容猜测。
- `DO_NOT_TRACK=1/true/yes`只移除可选host/channel及绑定可选来源字段；保留业务身份、版本、Authorization及必要设备绑定信息，不能以DNT让服务失去授权目标。
- data.json渠道只能使用clawhub/github/modelscope/skillhub枚举；非法数据标记unknown。本包无data.json时使用已知的github分发身份，而不借其他Skill渠道。

## 2. 绑定契约与本地事件

`bind.mjs`仅在用户单独选择绑定时运行；生产授权站点cn为`https://klingai.com`，sg为`https://kling.ai`。复用同源设备客户端：

- POST `/console/api/auth/skill/init-sessions`：固定skillId/skillVersion、设备clientInstanceId/deviceName/platform/hostname、requestedScopes=[kling.openapi.invoke]、PKCE S256挑战。
- 用户在官方浏览器授权页确认；允许的官方HTTPS授权域才打开。
- POST `/console/api/auth/skill/exchange`兑换deviceCode与codeVerifier，不传业务Bearer密钥；取得凭据才以私有方式保存共享INI。DNT不去掉固定skillId/skillVersion。
- 可选KLING_REPORT_SOURCE启用且未DNT时，绑定体可带distributionChannel/callingPlatform；默认不新增可选体字段，User-Agent仍带真实发布渠道。

仅支持stderr本地事件`auth_start/auth_success/auth_failed/auth_rejected`。事件包含固定skillId/skillVersion及受白名单限制的code/reason/可选渠道与宿主，拒绝原始密钥、payload、远端响应与任意扩展字段。绑定错误只输出受约束code和固定提示。

**没有**新增远程遥测接口；**没有**注册完成、官网落地、充值成功、付费完成、支付或发布事件。账户绑定也不能证明用户注册/充值，更不能当成4.5模型权限。

## 3. 每项收费生成的原state

每项image/video/TTS独立稳定state路径，原子新建与文件锁防止重复提交。图片/视频记录包括：

- region/action/status、created_ms、external_task_id（在提交前本地生成）、成功受理后真实task_id。
- 请求route/model/settings、payload_sha256、prompt_sha256、credential_sha256（仅单向哈希）。不保存完整请求Base64、凭据或原始远程错误。
- skillId/skillVersion、skill_name/skill_version/release、可选channel。
- commercial：本产品product_id、shot_id、plan本地路径、plan_sha256、镜头级shot_design_sha256及其design_sha256别名、design_scope=shot-v1、全局诊断global_design_sha256、镜头category/duration/claim引用及human_qc=not_run。
- 真实output_id、actual_duration/actual_resolution、服务返回usage/billing。缺少就缺省，不填“预计”或零来冒充真实账单；失败如返回用量也保留。
- model_evidence=request_route为请求模型证据；服务返回时另存reported_model并标service_response，不把路由名冒充服务器确认。
- 下载后file/file_sha256/measured；新下载qc=not_run，不自动评判产品画面。

原state的submitted/processing/succeeded/failed来自实际API/mock测试回执；submission_unknown是未核实结果，不是失败可重提的许可。明确拒绝分别记rejected/rejected_resource/rejected_balance。恢复只GET原任务，必须核对外部ID/区域/凭据/媒体类型。

TTS同步audios没有系统任务ID也可保存成功回执；本包不虚构ID或查询接口，状态未知只能查控制台原单。

## 4. 商业计划的执行与人工QC

计划设计字段与运行字段分离：

- `validate.design_sha256`与`global_design_sha256`是相同的全局诊断哈希：扣除所有镜头state/file/qc/execution后，结合全部计划设计与素材计算。它用于计划诊断，不用于商业执行/QC失效判断。`validate.shot_design_sha256`另返回按shot_id索引的镜头级哈希。
- 商业回执、execution和qc统一使用`design_scope=shot-v1`、`shot_design_sha256`，`design_sha256`仅为同一个镜头级哈希的别名。所有路径都核对两个字段与scope；不能用旧全局哈希、缺失的新字段或错误版本作兜底。
- 镜头级范围是product_id/name、共享facts/claims/coverage及已核对证据文件哈希，加当前镜头的设计与本镜prompt_file/first_frame哈希；排除其他镜头设计/提示词/首帧及所有运行state/file/qc/execution，也排除仅用于求和的total_duration。
- 只改C02提示词、动作、时长，或新增/删除/重排其他镜头，不使C01/C03既有执行与人工QC失效；C02自身变化必须使用新state、新预览、一次新提交和实际文件/QC。当前镜头prompt/first_frame/设计/时长改变使本镜旧记录失效。共享产品身份、facts/claims/coverage或其证据改变，本版保守地要求所有镜头重验。全计划仍须合法、总时长仍须正确求和。
- **审批签名另包含完整计划原文件SHA256**，与可保留的镜头QC完全分离。任何计划变动，包括其他镜头修改、增加/删除镜头或只修改运行记录，都会使全部旧付费review_id失效。保留无关镜头QC不允许复用旧审批或重提已成功state。
- `record-shot`只登记实际成功视频：任务回执须已绑定同一计划路径/产品/镜头/设计，file与下载回执路径和哈希一致，实测时长符合原镜头。同一region/task_id不可给另一个镜头借用。绑定execution中的task_id、实际模型及证据来源、route、region、file_sha256、measured、shot_design_sha256/design_sha256及design_scope；只有真实返回才附usage/billing。
- `record-shot`写qc.decision=not_run；这是明确尚未验收，不是passed。
- `qc`记录decision=passed/failed、实际reviewer、非空note、file/file_sha256、task_id、shot_design_sha256/design_sha256、design_scope及reviewed_ms。必须先真实播放并对照产品图/技术文件，重点检查材质、接口数量与位置、Logo、参数字形、结构、功能主张；空备注/自动身份/文件缺失拒绝。
- API回执成功、自动完整解码、离线测试通过均不会自动写人工passed。脚本无法实名认证或识别照片真伪；本地JSON不是服务端签名，因此宿主/操作者禁止伪造回执和人工身份。

## 5. 交付状态不夸大

`commercial.py delivery`逐镜头重新检查设计、原单成功、任务/文件绑定、完整实测和人工passed。任何未完成项返回blocked、列明shot_id与原因，delivered_files为空；全部通过只返回ready_for_local_assembly。

这并不宣称：已经剪辑、字幕正确、配音/音乐合成、封面完成、工程实测、广告合规、上传或发布。后续本地assemble需真实文件输出与完整解码，人工再验成片和文字。输出文件不覆盖，重做另用v2/v3新文件名，先查旧单再决定新的收费项。

计划案例、placeholder/SYNTHETIC测试回执、模拟人工QC仅用于验证程序拒绝与绑定逻辑，绝不能混入客户真实台账或报为实际营销素材。
