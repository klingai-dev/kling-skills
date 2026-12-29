# 社会现实主义短片：Kling B 端执行契约

适用 `kling-jia-zhangke-style-short` **2.1.0**；渠道 `github`。面向普通人日常、现实主义长镜头与时代观察，脚本不做导演风格评分，也不保证人脸、方言或逐字对白准确。

## 核验来源与证据边界

2026-12-29 复用**今日同项目李安短片执行基线已经完成的官方核验**，本包没有再次逐页联网核验。该基线当日核对官方4.5文生视频、图生视频完整渲染页面及错误码：两条路由、北京区、1080p、director、3–45整数秒、字符预算、首尾帧规格与 external_task_id；其他图像4.0、视频4.0、TTS和口型细节沿用2026-12-28基线。本包另行运行自身代码的离线验收，不能把来源核验或模拟响应称作真实账号联调。

## 已实现的入口

| 环节 | 路由 | 本包暴露字段与边界 |
|---|---|---|
| 单张图像 | POST `/image-generation/kling-4.0` | `contents` 中 prompt 必填，`refer_image` ≤10；固定 single、n=1、2k。8–10张参考时提示词预算为英文字符数/10000 + 非英文字符数/4200 ≤1。角色/故事空间设定图不是组图、三视图或视频多图身份库。 |
| 默认文生视频 | POST `/text-to-video/kling-4.5-preview` | 非空 prompt + settings；3–45**整数秒**，本包默认5秒；固定1080p、director；画幅16:9/9:16/1:1/3:4/4:3/21:9/adaptive，默认adaptive；预算英文字符数/52000 + 非英文字符数/22000 ≤1。仅北京区。 |
| 默认首尾帧视频 | POST `/image-to-video/kling-4.5-preview` | prompt与1张first_frame必填，last_frame可选至多1张；不支持仅尾帧、中间帧；3–45整数秒、1080p、director，跟随首帧构图。仅北京区。 |
| 用户显式选择视频4.0 | POST `/text-to-video/kling-4.0`、`/image-to-video/kling-4.0` | 只有用户明确选择`--model 4.0`时使用；3–30整数秒、默认5秒；文生默认16:9；预算英文字符数/26000 + 非英文字符数/11000 ≤1。不是4.5失败后的自动降级。 |
| 参考视频改编 | POST `/omni-video/kling-4.0` | 1段公网HTTPS的base_video或feature_video，至多1张外观参考图；audio=native生成匹配自然声音、original保留原声；显式1080p、时长可选3–30整数秒。是独立4.0入口，不是4.5。 |
| 原任务续查 | GET `/tasks` | task_ids/external_task_ids二选一；验证原账号、区域、外部编号，只查原单。通用状态submitted/processing/succeeded/failed。 |
| 文字配音 | POST `/v1/audio/tts` | zh/en、1–1000字符、速度0.8–2.0、合法可灵音色ID；保存同步响应task_result.audios后下载。不是方言克隆、音乐、独立歌曲或原生视频对白；没有已核实的异步TTS查单端点，不能猜路由。 |
| 可选人脸识别 | POST `/v1/videos/identify-face` | video_id/video_url二选一，同步返回session_id、face_data；只保留face_id和毫秒区间，不保存人脸图。此主题默认不使用。 |
| 可选单人对口型 | POST `/v1/videos/advanced-lip-sync` | 原账号原区域face_ready会话，face_choose仅选1人；上传裁剪本地音频base64、毫秒区间、音量0–2、可选watermark_info、external_task_id。音频2–60秒、≤5MB，与该人脸区间重合≥2秒；独立预览、确认、计费。本包已接入代码，未真实联调。 |

官方4.5图生还支持1–9张多图参考（与首尾帧不可混用），本包**只暴露首帧/可选尾帧**；角色及空间参考登记不等于直接传入4.5多图视频。官方480p样片、precision白名单、样片转正均未暴露。不要宣称所有接口都是4.5。

默认5秒是本包制作选择；官方4.5省略duration时优先识别提示词，否则默认30秒。长镜头可明确选择3–45秒，但不能为了“长镜头”自动提高时长或多次生成。

## 素材与下载

本地图片须可完整解码的PNG/JPEG，宽高均≥300px、比例2:5–5:2、≤30MB、≤5000万像素；优先预置Pillow，无Pillow时可用预置FFmpeg完整解码，运行时不在线安装。远程素材仅无内嵌凭据的公网HTTPS；预览只检查URL、不联网解析下载，因此不能声称远程规格已验证。提交前宿主应核实可读性、真实规格与素材授权。

结果GET下载校验公网DNS和每次重定向，不带账号Authorization；≤2GB，有限GET重试，原子发布、不覆盖既有文件/并发创建目标。FFmpeg仅file/pipe协议，解码与装配不向第三方上传素材。签名媒体URL可能敏感，分享receipt前须脱敏。

## 绑定、权限与归因

- 中国区生产域名`https://api-beijing.klingai.com`；国际区`https://api-singapore.klingai.com`仅保留已有4.0等配置，本轮未独立核验国际契约。默认4.5在sg明确暂停，不跨区、不静默改4.0。
- 4.5权限unknown仅允许风险预览，须展示“可能被拒绝、不会自动换模型”，获得用户下一条明确确认才提交一次；known denied暂停。权限证据限当前凭据、当前操作、北京区、15分钟内真实受理响应或宿主的时效/凭据哈希绑定声明。登录、预览、receipt本身不是权限证据。
- init-sessions的skillId来自`data.json.user_agent_name`，缺失/不合法时取SKILL.md name，再缺失的脚本fallback为`kling-jia-zhangke-style-short`。skillVersion只读SKILL.md version，本包2.1.0，不信任调用方覆盖版本。
- User-Agent为真实name/version，加固定枚举host与channel，例如`kling-jia-zhangke-style-short/2.1.0 (host=claude; channel=github)`。`DO_NOT_TRACK=1|true|yes`关闭可选来源字段及UA尾部，保留必要技能身份/版本。
- `KLING_REPORT_SOURCE=1|true|on|yes`才额外启用绑定体distributionChannel/callingPlatform，默认不发送，DO_NOT_TRACK优先。必要skillId/skillVersion、可选绑定来源字段、UA、本地日志与receipt是不同层次，不能混作遥测。
- 保留PKCE S256、官方授权页HTTPS/域名/无凭据校验、拒绝HTTP重定向、私密凭证原子落盘；不在聊天索取/显示密钥。auth_start/auth_rejected/auth_success/auth_failed只写本地stderr；任务状态、模型/路由、身份、过滤用量/账单写本地receipt。**没有发明独立远程埋点URL；服务端字段接收和埋点入库未验证。**

## 一次确认、状态机与错误

每项预览显示完整输入、实际模型/路由、区域、参数、planned_tasks=1、generation_tasks=0与review_id。15分钟有效；提示词、素材内容、模型、账户、凭据来源、区域、参数改变使确认失效；未绑定预览后首次绑定也必须重做。同state与同review锁定，只提交一次；POST前落盘submission_unknown及external_task_id，连接不明、中断或异常回执只能续查原单，不重发。

1101（后付费欠费）、1102（预付费资源包耗尽/过期）保存rejected_balance，指向[官方套餐入口](https://klingai.com/dev/pricing)先看试用套餐再选适用资源包，不自动购买或重提；1103（资源/模型权限不足）4.5保存rejected_resource并暂停；1301是内容安全、1305是IP白名单，不当作余额/权限问题。其他明确拒绝rejected，连接或响应不明submission_unknown。

usage与billing仅允许已实现字段；`usage.output_duration`是服务端计费时长，不等于媒体实测时长。保留输出ID/服务端规格、FFmpeg measured、过滤账单amount/currency/unit/charge_type等；未返回就未知，不推断金额，不把积分称作货币，本轮未核实单价。

## 未测的真实边界

没有读取真实凭证、绑定/探测账号、调用生成或人脸接口、付费。真实4.5权限、画面与声音效果、音色合法性、TTS实际响应、口型两步及通用查单兼容性、真实usage/billing/单价、服务端归因字段接收与埋点入库均待单独授权真实联调。

## 官方参考（来源为上述同项目已核验基线）

- https://klingai.com/document-api/api/get-started/authentication
- https://klingai.com/document-api/api/get-started/error-codes
- https://klingai.com/document-api/api/image/4-0/image-generation
- https://klingai.com/document-api/api/video/4-0/text-to-video
- https://klingai.com/document-api/api/video/4-0/image-to-video
- https://klingai.com/document-api/api/video/4-0/video-omni
- https://klingai.com/document-api/api/video/4-5-preview/text-to-video
- https://klingai.com/document-api/api/video/4-5-preview/image-to-video
- https://klingai.com/document-api/api/video/4-5-preview/draft-to-video
- https://klingai.com/document-api/api/video/lip-sync
- https://klingai.com/document-api/api/video/lip-sync/face-detection
