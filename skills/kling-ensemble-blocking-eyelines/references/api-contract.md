# B端API契约 · 2026-12-29

`kling-ensemble-blocking-eyelines` 2.0.1明确请求Kling4.5 Preview视频、Kling4.0图片。当前flat路由与settings/contents结构不是旧模型字符串替换；不发送旧视频/v1、model_name、mode、sound、audio。无旧remix/omni-video、视频/音频reference、自动延长或自动升级草稿入口。

## 1. 证据边界

本版依据同日项目接口核对记录与 B 端实现。公开契约来源：
- [4.5文生视频](https://klingai.com/document-api/api/video/4-5-preview/text-to-video)
- [4.5图生视频](https://klingai.com/document-api/api/video/4-5-preview/image-to-video)
- [统一任务查询](https://klingai.com/document-api/api/video/4-5-preview/image-to-video/query-image-to-video-single)
- [Image4.0图片生成](https://klingai.com/document-api/api/image/4-0/image-generation)
- [官方Skill说明](https://klingai.com/document-api/api/get-started/kling-skills)

TTS、绑定和错误码沿用项目现有实现。本版开发验收为离线模拟，不代表线上实测。权限、价格、用量、服务端归因以原账号和实际回执为准。

## 2. 三类视频请求

| 入口 | POST路由 | 正文与限制 |
|---|---|---|
| text-video | `/text-to-video/kling-4.5-preview` | prompt非空+settings；3–45整数秒、480p/1080p、director/precision、官方视频画幅。 |
| animate | `/image-to-video/kling-4.5-preview` | contents先prompt，再first_frame，可再last_frame；首帧必需、首→尾顺序；不送aspect_ratio，跟随首帧；不得混refer_image。 |
| reference-video | `/image-to-video/kling-4.5-preview` | prompt+1–9个refer_image，不能混首尾帧。id唯一，每图独立职责，提示词按传图顺序@id引用，引用所在行写明对应职责；CLI role不能替代提示词职责。 |

本包显式默认5秒、1080p、director、16:9，首尾帧入口除画幅；不依赖官网省略duration时的推断/30秒默认。视频画幅21:9/16:9/4:3/1:1/3:4/9:16/adaptive。字符预算：英文字符数/52000+非英文字符数/22000≤1；本地将ASCII计入英文、其他Unicode计入非英文预算。

precision不自动探测。有效企业白名单声明须enabled=true、model=kling-4.5-preview、region、account_sha256、source、expires_at，绑定当前账号/区域/模型。声明不等于平台已核实，仍须下一条用户单独批准完整预览及费用。权限拒绝后停止，不自动降级director、换模型或跨区。

图片输入PNG/JPEG≤30MB、宽高各≥300px、宽高比0.4–2.5；本地额外安全上限5000万像素。接受本地非链接文件、base64:或公网HTTPS。本地/内嵌图片完整解码并绑定字节SHA256；HTTPS纯预览只做地址语法与URL字符串哈希，远端内容/尺寸/可读性未核实。同URL内容变化无法由URL哈希发现，严格素材绑定须独立取得本地文件后重新预览。

多参考首秒可能闪现参考板，必须人工逐帧检查；人物身份、轴线、视线、服化道、道具与场景接续由人工连戏QC核实。不擅自合图、裁切或以解码通过代替视觉验收。俯视站位示意图是规划图，默认不作为视频参考图上传；多人站位需要锁定时，先用 Image 4.0 出关键帧并经用户确认，再以 animate 首帧起拍。

## 3. 图片4.0独立预算

POST `/image-generation/kling-4.0`，contents非空prompt+可选refer_image。本包仅单图single/n=1/2k，默认1:1；画幅21:9/16:9/4:3/1:1/3:4/9:16/3:2/2:3。参考最多10图，id在本包自动唯一。≤7图（含无参考）英文/50000+非英文/21000≤1；8–10图英文/10000+非英文/4200≤1。不能套视频4.5的52000/22000或duration。

官方还支持element、series、single多张n、4k/8k、auto等；本包暂不接主体element管理、series、多张结果、4k/8k或auto。这些是包实现边界，不是API上限或官网缺失。不虚构已有主体ID。

## 4. 原单查询与回执

GET `/tasks`必须且只能选task_ids或external_task_ids，支持逗号分隔批量；拒绝混用、缺失或空编号。创建正文options.external_task_id由本次review生成并展示，提交前先持久化，unknown按原external_task_ids查单，不同时发送task_ids，不再POST。

data array的id/status/message/create_time/update_time/external_id/outputs/usage/billing等完整原封装保存为original_response/response_history。原响应和终态先落盘，不能因技术字段解析失败丢失。

usage.input_duration是归一化输入计费用量，output_duration是输出计费时长；credits和未来字段原样保留。outputs.duration是实际文件时长，保存actual_duration，与FFmpeg实测另列，不能替代账单。缺usage为null/unknown，不造0、不重用当前回执缺失的旧值。

billing为array，每个消耗账户分别一条，Decimal字符串原样，不求和：
- charge_type=cash：amount为现金额度扣减金额，currency为CNY人民币/USD美元；cash_type balance/test_balance/reward_balance区分正式/测试/奖励余额。list_price为现金折后刊例值，list_price_original为原价。
- charge_type=unit：amount为积分、package_type为video/image/audio，无currency，不当人民币/美元金额；list_price_original保留原值。
- 不跨账户、跨现金币种或混现金/积分相加。缺billing为null/unknown，不造空账单，不从usage/文件时长推价。

outputs还可能含audio/element/voice及draft_id/expires_at/watermark_url等；原回执保留，不自动升级480p草稿。媒体可能到期清理，不宣称URL永久有效。可选用户有效报价只纳入授权指纹和估算，不是实时单价或实际账单。

## 5. 声音与独立TTS

4.5没有可靠sound静音开关；无配乐/对白为设计意图，实际声轨与逐字内容须人工听检。严格静音显式运行本地mute，创建新副本去所有音轨、完整解码验证、不覆盖原片。

可选TTS沿用独立POST `/v1/audio/tts`，不是旧视频路线。每次1–1000字符、zh/en、voice_speed 0.8–2.0，voice_id由用户指定；中文和英文独立预览确认，不带外部声音、不克隆、不口型。

同步data.audios即可以成功，无task_id不构造假ID。原同步回执先保存，collect可在本地从已保存raw data恢复音频；没有可核对成功音频的unknown只能原账号/区域控制台核对，不猜TTS GET路由、不重提。费用独立，金额与实际计费单位本轮未核查。
