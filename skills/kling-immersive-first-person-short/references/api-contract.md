# B 端 API 契约 · 2026-12-29

本包 `kling-immersive-first-person-short` 2.0.0；视频明确请求 **Kling 4.5 Preview**，图片仍为 **Kling 4.0**。这不是把旧模型名换掉：两类视频使用当前官方 **flat endpoint** 与新的 `settings/contents`，不发送旧视频 `/v1`、`model_name`、`mode`、`sound`、`audio`。旧 `remix/omni-video` 不在本包入口，参考片只能分析后重新拍摄。

## 1. 已读取证据与核验边界

主会话 2026-12-29 直接读取以下官方渲染正文，已追加统一查询和Image4.0全页，本执行层据其最新缓存正文核对实现，不是搜索摘要：

- [4.5 文生视频](https://klingai.com/document-api/api/video/4-5-preview/text-to-video)
- [4.5 图生视频](https://klingai.com/document-api/api/video/4-5-preview/image-to-video)
- [官方 Skill 说明](https://klingai.com/document-api/api/get-started/kling-skills)（页内更新日期 2026-12-24）
- [统一任务查询](https://klingai.com/document-api/api/video/4-5-preview/image-to-video/query-image-to-video-single)
- [Image4.0图片生成](https://klingai.com/document-api/api/image/4-0/image-generation)

4.5视频、统一查询和Image4.0已按主会话本轮官方完整正文核对；TTS、设备绑定及错误码基础机制沿用已核查本地B端底座，未在本轮逐页重读。实时价格正文未核查，无新增价格API。本执行worker未登录官网、未真实绑定或付费联调。公开API契约、实际账号权限、实时价格、埋点入库和画面质量是不同验证层级。

## 2. 视频请求

| 入口 | 请求路由 | 正文与限制 |
|---|---|---|
| `text-video` | POST `/text-to-video/kling-4.5-preview` | `prompt` 非空；`settings.duration` 3–45 整数，`resolution` 480p/1080p，`aspect_ratio` 21:9/16:9/4:3/1:1/3:4/9:16/adaptive，`prompt_mode` director/precision。 |
| `animate` | POST `/image-to-video/kling-4.5-preview` | `contents` 先 prompt，再 1 个 first_frame，可再 1 个 last_frame；首帧必需、首→尾顺序；**不发送 aspect_ratio**，画幅跟随首帧。不得混入 refer_image。 |
| `reference-video` | POST `/image-to-video/kling-4.5-preview` | `contents` prompt + **1–9 个 refer_image**；不能混首尾帧；支持 aspect_ratio。每图 id 必填且唯一；提示词按传图顺序 `@id` 引用，每条引用所在行写明该图职责，CLI 的 role 不能替代提示词职责。 |

本包明确默认 **5 秒、1080p、director、16:9**（首尾帧除画幅）。官网省略时长时可按提示词、否则默认 30 秒；本包不依赖这个默认。视频字符预算按英文字符数/52000 + 非英文字符数/22000 ≤ 1，本地实现将 ASCII 字符计入英文预算，其他 Unicode 字符计入非英文预算。

`precision` 不自动探测、不自动尝试。须提供当前账号/区域/模型的企业白名单声明文件：`enabled=true`、`model=kling-4.5-preview`、`region`、`account_sha256`、`source`、`expires_at`。声明不等于平台已核实，仍须完整预览及**下一条用户单独确认**，未开通报错后停止，不降级 director、不切换模型或区域。

图片输入为 PNG/JPEG ≤30MB，宽高各≥300px，宽高比0.4–2.5；本地额外安全上限5000万像素。接受本地路径、`base64:...` 或公网 HTTPS。本地/内嵌图片完整解码并绑定字节哈希；HTTPS 纯预览只做地址语法校验、标注 URL 字符串哈希，不假称看过图片或已验证远端内容。对严格素材字节绑定，须先由用户/宿主在独立步骤取得本地文件，再重新预览；同一 HTTPS 的远端内容变化不能仅靠 URL 哈希发现。

多参考生成可能在片头短暂闪现参考板：必须人工逐帧 QC；严格第一人称机位、参考职责、身份漂移、身体边缘与异常残帧都应检查。本包不自动拼三格/九宫格，不自动乱裁，不把三格板当普通首帧。

## 3. 图片请求（独立 4.0 预算）

POST `/image-generation/kling-4.0`，`contents` 为非空prompt + 可选refer_image，官方refer_image/element合计≤10且refer_image.id唯一。本包只接入refer_image，不接入主体element管理，不虚构已存在主体ID。

按参考总数区分提示词：**≤7图（含无参考）英文字符数/50000 + 非英文字符数/21000 ≤1；8–10图英文/10000 + 非英文/4200 ≤1**。本地PNG/JPEG仍须≤30MB、宽高≥300px、比例0.4–2.5并完整解码；本地额外安全像素上限5000万。**不把视频4.5的52000/22000或3–45秒套给图片。**

官网支持result_type single/series、独立图片n=1–9、series_amount=2–10或auto、resolution **2k/4k/8k**、aspect_ratio含auto。本包明确收敛为`single/n=1/2k`、默认1:1，画幅21:9/16:9/4:3/1:1/3:4/9:16/3:2/2:3；暂不接series、多张输出、4k/8k或auto。**这些是本包实现边界，不是API上限或官网缺失。**

[Image4.0官方完整正文](https://klingai.com/document-api/api/image/4-0/image-generation)已由主会话本轮追加读取，并以50000/21000、7→8参考分界及加权边界回归核对。

## 4. 查单与真实用量

[统一查询官方页](https://klingai.com/document-api/api/video/4-5-preview/image-to-video/query-image-to-video-single)：GET `/tasks`，`task_ids`或`external_task_ids` **必须且只能选一种**，可逗号分隔批量。本包`jobs.task_query`及API GET门禁都拒绝混用、缺失或空编号；恢复按原external_task_ids查单，不同时发送task_ids。创建正文`options.external_task_id`单用户唯一，由本次review生成并在预览展示。

返回data array含id/status/message/create_time/update_time/external_id/outputs/usage/billing；完整封装保存为original_response/response_history，终态和原响应先持久化，不因后续技术字段解析失败丢失。usage在结束且有用量时才返回，**input_duration是归一化输入计费用量，output_duration是输出计费时长**；outputs.duration为实际文件时长（字符串），保存为actual_duration，与FFmpeg实测另列，绝不能替代计费时长。credits及未来原始用量字段原样保留；缺usage时usage=null/usage_status=unknown，不造0、不沿用当前响应未返回的旧值。

**billing为array，每个消耗账户分别一条，不求和、不改写Decimal字符串**：
- charge_type=cash：amount是现金额度扣减的折扣金额，currency为CNY（人民币）或USD（美元）；cash_type balance/test_balance/reward_balance分别为正式余额/测试余额/奖励余额；list_price为现金折后刊例价，list_price_original为原价。
- charge_type=unit：amount是积分，package_type为video/image/audio；没有currency，不把积分当人民币或美元金额；list_price_original保留原始刊例值。
- 多账户、现金与积分、不同现金币种均逐项原样保存，不能混加为一个不明币种总金额。缺billing时billing=null/billing_status=unknown，不造空账单或从usage/文件时长推价。

输出类型还可能含audio/element/voice，480p的id为draft_id，可能返回expires_at/watermark_url；媒体官方30天后清理，原始回执字段保留但不宣称URL永久有效。实时金额仍未知；可选有效、可追溯用户报价纳入完整review指纹，只是估算，不是实时单价或API账单。

## 5. 声音与 TTS

4.5 视频没有可靠 `sound` 静音开关。无配乐是提示意图+人工听检，不能保证生成声轨；严格静音必须显式本地后期去除音轨。`studio.py mute` 生成新副本、实际完整解码检查无音轨、不覆盖原片。

独立可选 TTS 沿用 POST `/v1/audio/tts`，它是音频专用底座接口，**不是本包旧视频路线**；每次1–1000字符，zh/en，语速0.8–2.0，官方 voice_id 由用户指定；不带旧外部声音，不克隆、不口型。同步 `data.audios` 即可成功，无须伪造任务ID；unknown 只能在原账号/区域核对，不能虚构查单接口或自动再 POST。
