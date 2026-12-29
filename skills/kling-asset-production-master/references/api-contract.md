# 可灵B端官方接口契约 · 2026-12-29

本文件区分“官方支持”“本包接入”“离线通过”与“真实账号已验证”。本次直接阅读官方4.5文生／图生文档，并复用项目2026-12-28客户端的其他接口核查；未发起真实绑定、生成或账号查询。

## 逐环节接入核对

| 环节 | 本包接口／方式 | 真实实现与限制 |
|---|---|---|
| 资产盘点、分层、清单、提示词 | 本地／对话 | 不调用可灵生成；清单先确认，事实不凭生成补全 |
| 角色板、道具板、产品图、场景图 | POST `/image-generation/kling-4.0` | `contents`包含prompt与有序refer_image；single、n=1、2k；每张独立任务，参考图≤10 |
| 文生动态样片 | POST `/text-to-video/kling-4.5-preview` | prompt＋settings；默认明确5秒、1080p、director；3–45整数秒；支持明确画幅或adaptive |
| 单主体首尾帧样片 | POST `/image-to-video/kling-4.5-preview` | `contents`按prompt／first_frame／可选last_frame；首帧必需，不支持仅尾帧；画幅跟首帧，不能用参数拉伸 |
| 参考片改编 | POST `/omni-video/kling-4.0` | 原片base_video或feature_video＋本包至多一张外观参考；实际4.0，不伪称4.5多图参考；需明确选择该路线 |
| 可选角色文字配音 | POST `/v1/audio/tts` | zh/en、合法音色、1–1000字符、0.8–2.0速度，同步返回音频；不接入克隆／独立作曲／口型 |
| 原任务查询 | GET `/tasks` | 按task_ids或external_task_ids恢复；保存实际status/usage/billing；结果不明不重提 |
| 成品下载／校验 | 本地下载与Pillow／FFmpeg | 文件存在与实际解码、规格核对；人工QC不由API成功自动替代 |
| 资产交接 | 本地执行索引／快照 | 源事实仍在00_资产台账.md；真实文件／SHA256／任务／人工结论可核验，不创建在线画布 |

## 本次直接核实的4.5更新

官方2026-12-29页面明确：图生4.5 Preview除了首尾帧，还支持**1–9张refer_image多图参考**。两种场景不可混用：refer_image不能与first_frame/last_frame同时传入；多图场景允许settings.aspect_ratio，首尾帧场景忽略该参数。多图模式提示词必填并引用图片id，片头可能出现短暂多宫格残留，需要单独检查。

**本版客户端先接入首尾帧路线；不把官方已有多图支持写成“官方不支持”，也不把尚未暴露的多图功能宣传为本包已实现。** 若后续接入多图，必须另做素材职责、混用禁止、数量、片头残留和审批防重的专项测试。资产套图可以先静态交接，不因此自动提交多图视频。

文生4.5：英文字符数÷52000＋非英文字符数÷22000≤1；resolution枚举480p／1080p，本包只用1080p；prompt_mode默认director，precision需另有白名单，本包不暴露。时长优先级为显式duration＞提示词明确时长＞30秒，最终计费用量以`usage.output_duration`为准。本包默认传5秒避免无意扩大费用。

图生4.5：PNG/JPEG或可读公网HTTPS图片；边界帧≥300px，比例2:5–5:2，≤30MB；本地需完整解码，不以文件头替代图片验证。具体请求参数以当前官方文档和客户端暴露子集为准。

4.5当前生产接入仅北京区。权限未知不等于已开通；无权限或区域不适用暂停，不静默改模型。1101／1102对应后付费欠费／预付费资源用完或过期；1103资源／模型无权限；内容安全、白名单错误不误报余额。每个已获授权请求最多提交一次。

## 鉴权、归因与数据

- 业务域名：中国区`https://api-beijing.klingai.com`，国际区保留`https://api-singapore.klingai.com`配置；不跨区发送凭据。
- API Key使用`Authorization: Bearer`；不在聊天接收或打包密钥。
- 绑定`skillId=kling-asset-production-master`、`skillVersion=2.0.1`；User-Agent名称／版本／渠道一致；DO_NOT_TRACK只移除可选宿主／渠道来源，必要身份保留。
- 本地auth事件不是注册、充值或支付的远程上报实现；详见[归因说明](tracking.md)。
- 保存usage与billing实际返回字段。未返回金额／币种保持未知，不报固定单价，不把积分当人民币，不用文件时长替代计费用量。

## 官方来源

本次直接阅读：
- https://klingai.com/document-api/api/video/4-5-preview/text-to-video
- https://klingai.com/document-api/api/video/4-5-preview/image-to-video

沿用项目2026-12-28同源客户端核查，须真实联调：
- https://klingai.com/document-api/api/get-started/authentication
- https://klingai.com/document-api/api/get-started/error-codes
- https://klingai.com/document-api/api/image/4-0/image-generation
- https://klingai.com/document-api/api/video/4-0/text-to-video
- https://klingai.com/document-api/api/video/4-0/image-to-video
- https://klingai.com/document-api/api/video/4-0/video-omni
- https://klingai.com/dev/pricing

## 尚未验证

真实账号权限、绑定归因能否在后台检索、生成效果、实际账单与线上下载链；原片改编和TTS的真实业务响应。离线请求构造、模拟状态恢复与本地文件检查不能替代这些验收。
