# B端 API 契约 · 2.1.0 · 2026-12-30

本包唯一身份为 `kling-storyboard-grid-to-video`；视频使用 **Kling 4.5 Preview 当前 flat 端点**，图片独立使用 **Image4.0**。不是替换旧模型名后继续发送旧结构。执行层没有视频remix、omni、自动切模型或跨区重提入口。

## 核对依据

按 2026-12-29 项目内官方接口核对记录适配。线上权限、价格与实际生成效果需另测。[文生](https://klingai.com/document-api/api/video/4-5-preview/text-to-video) · [图生](https://klingai.com/document-api/api/video/4-5-preview/image-to-video) · [查单](https://klingai.com/document-api/api/video/4-5-preview/image-to-video/query-image-to-video-single) · [图片](https://klingai.com/document-api/api/image/4-0/image-generation) · [官方说明](https://klingai.com/document-api/api/get-started/kling-skills)。

## 1. 三种视频入口独立分流

| CLI action | POST路由 | 请求正文 |
|---|---|---|
| `text-video` | `/text-to-video/kling-4.5-preview` | `prompt` + `settings`；无图片contents。 |
| `animate` | `/image-to-video/kling-4.5-preview` | `contents`：prompt → first_frame → 可选last_frame；首帧必需，单首帧合法；不混refer_image，**不发送aspect_ratio**。 |
| `reference-video` | `/image-to-video/kling-4.5-preview` | `contents`：prompt + **1–9张refer_image**；不混首尾帧；每图唯一id、独立职责；提示词按传图顺序逐行以`@id`开头，每行一个id并写明职责。 |

本包视频路线：多宫格单元默认 `route=first_frame`（不写即默认），整板只作 `first_frame` 走 `animate`，不传 `aspect_ratio`、不传其他参考图；`route=references`（备选，须用户确认）才把整板作为 `@board` 的 `refer_image` 走 `reference-video`。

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

HTTPS纯预览只做地址语法检查，哈希是URL字符串，不是远端文件字节；未联网验证内容、尺寸和授权。严格素材绑定须先在独立步骤取得合法本地图片再重新预览。整板当首帧时，整板本身就是首帧素材：画布比例须等于成片画幅（误差 ≤0.01），宽高各 300–4096 像素，单格短边 ≥256 像素，≤30 MB；比例不符只用 `sheet.py fit` 在整板外圈补黑边居中，不拉伸、不裁剪；板上不加数字、字母、角标、时间码或装饰边框。视频提示词以固定 `REFERENCE SHEET` 段开头（首帧是参考板、不属于成片、下一帧硬切第一镜、计时从切点起算），随后按行、列位置写 Panel Map 与逐拍 Shot，不出现 @id、图号或文件名，总长不超过 16000 字符。

参考板或多图参考的片头可能闪现参考板：下载后须逐帧检查开头（`opening.py inspect` 默认抽 12 帧），由用户确认切点后再用 `opening.py trim` 按帧重编码裁剪（同步音轨，非流拷贝），并以普通抽帧和 `-ignore_editlist 1` 两种方式复验；首帧已干净则直接交原片，不按固定帧数猜。工具只做像素近似、黑帧、时长和音轨检查，`visual_qc` 仍为 `not_run`，不能替代人工播放确认。人物身份、动作情绪、道具归属、纹样及色板连续性不能由技术解码替代。

## 4. 原单查询与真实用量

GET `/tasks`：`task_ids`或`external_task_ids` **必须且只能选一种**，可逗号分隔多个非空标识。CLI collect只查原区域、原账号、原记录：有task_id查task_ids；提交未知时按本次review唯一external_task_id恢复，不另发POST。

请求`options.external_task_id`由review生成并展示；POST前state原子落盘。data为array；原始封装存`original_response/response_history`，原终态和usage/billing先持久化，不因后续媒体技术字段异常丢失。unknown/未可见/失败/余额不足均保留原记录，不自动跨区、换模型或重提。

`usage`原样保留，包括input_duration、output_duration、credits及未来字段；input_duration/output_duration是计费用量。`outputs.duration`另存`actual_duration`，下载文件的FFmpeg实测另列`measured.duration`，均不能代替计费用量。异常duration保留原值和技术备注，不伪造正常时长。当前回执未返回usage/billing时置null/unknown，不造0、不沿用旧响应数值。

`billing`为**array**，各消耗账户逐条原样保存，Decimal字符串不转浮点、不求和：cash的amount为现金扣减金额，currency=CNY人民币或USD美元；cash_type区分正式/测试/奖励余额。unit的amount为积分，package_type区分video/image/audio，没有currency。list_price/list_price_original保留原值。不得混加积分、现金和不同币种为总金额。没有账单不从时长推价；可选用户有效报价只是请求估算。

媒体URL可能过期，原回执保留expires_at等字段，不承诺永久有效。下载GET不向媒体地址发送账号Authorization，拒绝内网和重定向、最多2GB、有限GET重试、仅有验证器才续传、原子新建不覆盖。

## 5. 声音、TTS与真实本地成片

4.5没有本包可用的可靠静音开关。“无配乐”只能作为提示意图并人工听检。严格静音需显式`studio.py mute`或`assemble.py`的silent路线去除音轨并完整解码检查。不会伪造sound=false。

独立可选TTS沿用 POST `/v1/audio/tts`（**音频专用，不是视频回退**）；1–1000字符、zh/en、语速0.8–2.0、用户指定官方voice_id。同步data.audios可成功，无须伪造task_id；unknown仅保存原回执、控制台核对，不虚构查单路由或重POST。不接入音乐创作、克隆、口型或自动毫秒对齐。

`assemble.py build`实际拼接合法本地视频镜头，支持silent/clip/external、SRT或烧录字幕和PNG抽帧封面；不生成标题卡/音乐，不拉伸镜头补时长，不做自动对齐或混音。技术实测规格与人工观感分开。
