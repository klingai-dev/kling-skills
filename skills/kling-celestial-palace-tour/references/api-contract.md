# B 端 API 契约 · 2.1.0 · 2026-12-29

唯一身份：`kling-celestial-palace-tour/2.1.0`，channel=`github`。执行核心逐读后复用同日已验收的通用 B 端模块，并定向适配本包身份；不继承上游题材文案、workflow或案例。来源登记见NOTICE和改造目录验收报告。

## 证据与边界

本执行模块按同日已验收底座的公开文档复核笔记与代码核对字段，并离线模拟请求；未另行联网读取官网全文。公开全文、执行Mock和真实联调是不同证据；本轮没有真实账号、权限、价格、绑定、素材上传、生成或后台埋点联调。

正式核对入口：[4.5文生视频](https://klingai.com/document-api/api/video/4-5-preview/text-to-video)、[4.5图生视频](https://klingai.com/document-api/api/video/4-5-preview/image-to-video)、[统一任务查询](https://klingai.com/document-api/api/video/4-5-preview/image-to-video/query-image-to-video-single)、[Image4.0](https://klingai.com/document-api/api/image/4-0/image-generation)、[Kling Skills](https://klingai.com/document-api/api/get-started/kling-skills)。公开契约可核对实现，但不能认证账号开通、原单真实性或后台归因。

## 1. 三个独立视频入口

以下是通用执行器能力，不改变创作路线。经典五镜逐张纯文生图，画幅须显式指定16:9；五张通过人工检查后，每次只传本镜一张首帧给 animate。单独使用其他入口须另立方案、明示差异并重新获批。

| action | POST路由 | flat正文 |
|---|---|---|
| text-video | `/text-to-video/kling-4.5-preview` | prompt + settings，不带图片contents |
| animate | `/image-to-video/kling-4.5-preview` | contents为prompt、first_frame、可选last_frame；首帧必须，单首帧合法；不发送aspect_ratio |
| reference-video | `/image-to-video/kling-4.5-preview` | contents为prompt与1–9张refer_image，不混首尾帧 |

默认5秒、1080p、director、16:9（animate不发送画幅）。duration是3–45整数秒；resolution=480p/1080p；prompt_mode=director/precision；非animate画幅为21:9/16:9/4:3/1:1/3:4/9:16/adaptive。不发送旧model_name/mode/sound/audio字段。没有旧remix、omni、换模型或跨区兜底。官方有480p样片转1080p正片能力，但本包尚未接入该端点；480p生成不等于可在本包无损升级或只付差价。

多参考每图须唯一字母开头id、独立role；提示词按传图顺序逐行以`@id`开头，每行只标一个id且写该图role。CLI职责不能替代正文职责；不自动拼成参考板。

视频提示词加权预算：ASCII字符数/52000 + 非ASCII字符数/22000 ≤1，不分别放宽两个上限。

precision不是默认：必须有明确企业白名单声明文件，enabled=true、model=kling-4.5-preview、region=cn/sg、64位小写十六进制account_sha256、可追溯source、未来Unix秒expires_at；文件不可为链接。预览绑定声明哈希和当前本地账号。声明不等于平台权限实测；用户下一条对precision与费用单独确认才提交，拒绝后不自动降级或重提。

## 2. 图片独立入口

POST `/image-generation/kling-4.0`；contents为prompt与可选refer_image；settings固定result_type=single、n=1、resolution=2k，默认1:1。画幅支持21:9/16:9/4:3/1:1/3:4/9:16/3:2/2:3。series、多张输出、4k/8k、auto和element管理未接入；这是本包边界，不是官方能力上限。

参考≤10张，参考id/role/逐行@id职责与视频多参考同规则。无参考不要求id。预算独立：0–7张为ASCII/50000 + 非ASCII/21000 ≤1；8–10张为ASCII/10000 + 非ASCII/4200 ≤1。图片不套用视频duration或52000/22000预算。

## 3. 素材预检与哈希

PNG/JPEG≤30 MiB，宽高各≥300像素、比例0.4–2.5；本地额外安全像素上限5000万。本地非链接文件和base64须完整解码，绑定实际字节SHA256。Pillow可选，缺失可走预置FFmpeg完整解码；缺解码器停止，不在线安装、不假通过。

公网HTTPS在离线预览只做语法检查，哈希为URL字符串，不代表远端字节、尺寸、可读性或授权。严格项目绑定必须先取得合法本地图片再预览。画面QC独立检查暗宫与明境层次、檐柱与栏杆稳定、云瀑方向、人物尺度、光向/反射和片头残板；解码不能替代人工观察，不自动裁片头。

## 4. 原单、请求和账单

GET `/tasks`只选择task_ids或external_task_ids一种，可逗号分隔非空合法标识。collect只用原区域、原账号和原记录；未知提交以review唯一external_task_id恢复，已有task_id则查原ID，不能POST重提。

POST前原子保存submission_unknown state和完整request_payload（含options.external_task_id）、payload/prompt/材料哈希、真实身份/UA/channel、区域、凭据哈希及来源。同一state的一次锁、已用review和已有state防止重复；外部编号纳入预览指纹。不跨目录全局去重，不得另起state规避原单核验。原始封装保存original_response/response_history。匹配原单的失败、异常输出字段、无媒体仍先保存原终态、usage与billing，不删state、不换模型、不跨区。

usage object与billing array原样保存，不过滤未来字段、不转Decimal字符串为浮点。usage.input_duration/output_duration是计费用量；outputs.duration存actual_duration，本地FFmpeg measured.duration另列，三者不互替。未返回usage/billing置null/unknown，不造0、不沿用旧响应。

billing各账户逐条保存：cash.amount为现金金额，currency=CNY人民币或USD美元、cash_type区分正式/测试/奖励；unit.amount为积分，package_type区分video/image/audio，没有currency。保留list_price/list_price_original；不混加积分、现金或不同币种。有效用户报价只是估算，不能据文件时长制造账单。

下载不向媒体域发送Authorization，拒绝内网与重定向、2 GiB上限、有限GET重试、仅有验证器续传、原子新建不覆盖。URL及expires_at来自原回执，不承诺永久有效。

## 5. 声音、本地成片与显式关联

没有本包可用的可靠视频静音开关。无配乐只为提示意图和人工听检；严格静音是显式本地mute或assemble的silent路线去掉全部音轨并解码。不伪造sound=false。

独立可选TTS为POST `/v1/audio/tts`：正文1–1000字符、zh/en、speed=0.8–2.0、用户指定官方voice_id；一次单独review/POST，完整请求与同步原响应落盘。data.audios可直接成功，无task_id也不造ID；unknown仅保留原回执/控制台核对，不虚构查单路由或重POST。不宣称原生对白、克隆、口型、独立音乐、自动分轨或毫秒对齐已接入。

assemble真实拼接合法本地MP4/MOV/M4V段，支持silent/clip/external、SRT/烧录字幕、从成片抽PNG封面，不自动补帧、拉伸、对齐、混音、转场或生成标题卡。

bridge显式绑定当前project/shot/handoff与原成功state，校验版本、prompt/settings、本地参考字节/id/role、task/external编号、完整code=0原响应中唯一成功video行、下载文件哈希与解码；有output_id时必须对应原视频输出。新sidecar不改项目/交接/state，不自动业务QC。receipt_consistency只说明本地记录一致，backend_authenticity=not_verified；本地JSON可伪造，不是官方后台认证。
