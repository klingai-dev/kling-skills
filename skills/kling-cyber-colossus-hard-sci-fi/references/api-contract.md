# B端 API 契约 · 2.1.0 · 2026-12-29

以下接口证据沿用 2.0.0 发布包的历史记录。2.1.0 未重新执行线上接口复核。


本包唯一身份为 `kling-cyber-colossus-hard-sci-fi`；视频使用 **Kling 4.5 Preview 当前 flat 端点**，图片独立使用 **Image4.0**。不是替换旧模型名后继续发送旧结构。执行层没有视频remix、omni、自动切模型或跨区重提入口。

## 证据边界

本执行worker本轮GET了[4.5文生视频](https://klingai.com/document-api/api/video/4-5-preview/text-to-video)、[4.5图生视频](https://klingai.com/document-api/api/video/4-5-preview/image-to-video)、[Image4.0图片生成](https://klingai.com/document-api/api/image/4-0/image-generation)：均HTTP200，但只返回“KlingAI Open Platform”SPA壳，本worker没有独立读到完整正文。**本次主会话随后已通过浏览器独立读取4.5文生/图生、GET/tasks、Image4.0和Kling Skills共5页完整官方正文**，见[本次官方接口独立复核](official-api-review.md)及主会话确认；接口字段与本实现一致。本包最新契约以本次完整官方证据交叉复核，不是仅依赖旧基线。代码复用仍来自今日最新POV flat底座，复用来源与当前契约证据应分开说明。

[统一任务查询](https://klingai.com/document-api/api/video/4-5-preview/image-to-video/query-image-to-video-single)、[官方Skill说明](https://klingai.com/document-api/api/get-started/kling-skills)供正式联调复核。本轮没有真实账号、权限、价格、绑定、生成、服务端埋点或付费效果联调。Kling Skills完整页已由本次主会话读取；TTS专用页与设备绑定真实交换仍沿用已核查B端底座机制，不声称本worker本轮独立逐页或线上验证。

## 1. 三种视频入口独立分流

| CLI action | POST路由 | 请求正文 |
|---|---|---|
| `text-video` | `/text-to-video/kling-4.5-preview` | `prompt` + `settings`；无图片contents。 |
| `animate` | `/image-to-video/kling-4.5-preview` | `contents`：prompt → first_frame → 可选last_frame；首帧必需，单首帧合法；不混refer_image，**不发送aspect_ratio**。 |
| `reference-video` | `/image-to-video/kling-4.5-preview` | `contents`：prompt + **1–9张refer_image**；不混首尾帧；每图唯一id、独立职责；提示词按传图顺序逐行以`@id`开头，每行一个id并写明职责。 |

本包显式默认 **5秒、1080p、director、16:9**（animate除画幅）。视频duration为3–45整数秒，resolution为480p/1080p；画幅21:9/16:9/4:3/1:1/3:4/9:16/adaptive；prompt_mode为director/precision。不依赖平台省略时长的默认值，不发送旧model_name/mode/sound/audio字段，不声称原生4K。

视频提示词字符预算：ASCII字符数/52000 + 其他Unicode字符数/22000 ≤1。混合字符按加权预算，不分别放宽至两个最大值。

precision必须提供企业白名单声明文件，含`enabled=true`、`model=kling-4.5-preview`、`region=cn/sg`、`account_sha256`（64位小写十六进制）、可追溯`source`、未来Unix秒`expires_at`。普通预览与本次提交须对应同一账号、区域、模型和声明哈希。声明不等于平台权限已实测；仍须下一条用户对precision请求和费用单独确认。未开通或拒绝后停止，不自动降级director或换模型。

## 2. 图片独立入口与预算

POST `/image-generation/kling-4.0`；`contents`为prompt + 可选refer_image，`settings`固定`result_type=single,n=1,resolution=2k`，默认1:1，支持21:9/16:9/4:3/1:1/3:4/9:16/3:2/2:3。本包不接入series、多张输出、4k/8k、auto或主体element管理；这是**本包收敛边界，不是官方能力上限**。

参考图≤10；每图须通过CLI提供唯一reference-id和独立reference-role，提示词按传图顺序逐行以@id开头标注该图职责，与视频多参考相同；无参考图片不要求这些字段。图片提示词按参考总数独立加权：

- 0–7张：ASCII字符数/50000 + 其他Unicode字符数/21000 ≤1。
- 8–10张：ASCII字符数/10000 + 其他Unicode字符数/4200 ≤1。

不能套用视频52000/22000预算，也不把3–45秒参数套给图片。

## 3. 图片素材与审阅

PNG/JPEG≤30MB，宽高各≥300像素，宽高比0.4–2.5；本地另加5000万像素安全上限。接受非符号链接本地文件、`base64:...`或公网HTTPS。本地与base64须完整解码，并绑定实际字节SHA256；没有Pillow时可用预置FFmpeg完整解码，不在线安装依赖。

HTTPS纯预览只做地址语法检查，哈希是URL字符串，不是远端文件字节；未联网验证内容、尺寸和授权。严格素材绑定须先在独立步骤取得合法本地图片再重新预览。多参考片头可能闪现参考板，须人工逐帧检查；巨物比例、结构、光向和材质连续性不能由技术解码替代。不自动拼板、不擅自裁掉片头。

## 4. 原单查询与真实用量

GET `/tasks`：`task_ids`或`external_task_ids` **必须且只能选一种**，可逗号分隔多个非空标识。CLI collect只查原区域、原账号、原记录：有task_id查task_ids；提交未知时按本次review唯一external_task_id恢复，不另发POST。

请求`options.external_task_id`由review生成并展示；POST前state原子落盘。data为array；原始封装存`original_response/response_history`，原终态和usage/billing先持久化，不因后续媒体技术字段异常丢失。unknown/未可见/失败/余额不足均保留原记录，不自动跨区、换模型或重提。

`usage`原样保留，包括input_duration、output_duration、credits及未来字段；input_duration/output_duration是计费用量。`outputs.duration`另存`actual_duration`，下载文件的FFmpeg实测另列`measured.duration`，均不能代替计费用量。异常duration保留原值和技术备注，不伪造正常时长。当前回执未返回usage/billing时置null/unknown，不造0、不沿用旧响应数值。

`billing`为**array**，各消耗账户逐条原样保存，Decimal字符串不转浮点、不求和：cash的amount为现金扣减金额，currency=CNY人民币或USD美元；cash_type区分正式/测试/奖励余额。unit的amount为积分，package_type区分video/image/audio，没有currency。list_price/list_price_original保留原值。不得混加积分、现金和不同币种为总金额。没有账单不从时长推价；可选用户有效报价只是请求估算。

媒体URL可能过期，原回执保留expires_at等字段，不承诺永久有效。下载GET不向媒体地址发送账号Authorization，拒绝内网和重定向、最多2GB、有限GET重试、仅有验证器才续传、原子新建不覆盖。

## 5. 声音、TTS与真实本地成片

4.5没有本包可用的可靠静音开关。“无配乐”只能作为提示意图并人工听检。严格静音需显式`studio.py mute`或`assemble.py`的silent路线去除音轨并完整解码检查。不会伪造sound=false。

独立可选TTS沿用 POST `/v1/audio/tts`（**音频专用，不是视频回退**）；1–1000字符、zh/en、语速0.8–2.0、用户指定官方voice_id。同步data.audios可成功，无须伪造task_id；unknown仅保存原回执、控制台核对，不虚构查单路由或重POST。不接入音乐创作、克隆、口型或自动毫秒对齐。

`assemble.py build`实际拼接合法本地视频镜头，支持silent/clip/external、SRT或烧录字幕和PNG抽帧封面；不生成标题卡/音乐，不拉伸镜头补时长，不做自动对齐或混音。技术实测规格与人工观感分开。`bridge.py`只通过显式新sidecar绑定当前project/shot交接与成功原state，不改业务计划，不把成功任务等同人工QC。bind和verify均要求完整code=0原响应中唯一id对应state.task_id，external_id及succeeded终态对应当前state，若有output_id还须在原视频输出中匹配；拒绝占位/错误/拼接其他任务/重复候选。该检查只是持久化本地JSON一致性，返回backend_authenticity=not_verified，不能认证后台真实性，也不自动联网查账号或原单。
