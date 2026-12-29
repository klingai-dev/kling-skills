# 执行API契约与接入边界（2.0.0）

这是本包**实际已接入子集**，不是完整官方能力表。主会话已于2026-12-29直接阅读以下官方渲染页面，核对4.5文生、4.5图生与Image4.0契约；本包按已核对文档实现。文档核对不等于真实账号、生产API请求、权限或费用已经验证。

官方文档来源：

- [Kling4.5 Preview 文生视频](https://klingai.com/document-api/api/video/4-5-preview/text-to-video)
- [Kling4.5 Preview 图生视频](https://klingai.com/document-api/api/video/4-5-preview/image-to-video)
- [Kling Image4.0 图像生成](https://klingai.com/document-api/api/image/4-0/image-generation)

本轮没有真实绑定、收费生成或发布；线上账号/API受理、实际用量与账单仍待用户授权后验证。

## 1. 生产区域与身份

- cn：`https://api-beijing.klingai.com`；sg：`https://api-singapore.klingai.com`。
- KLING_REGION仅cn/sg；KLING_API_BASE必须为上述生产域且与region一致，业务和授权区域不得冲突。4.5 Preview目前只接cn，不跨区域携带凭据，也不静默选择4.0。
- Authorization为`Bearer 当前账号凭据`。User-Agent固定业务身份`kling-industrial-product-commercial/2.0.0`，附加实际可识别宿主与发布渠道；DNT只去掉可选host/channel。
- 凭据由宿主KLING_API_KEY或共享私有INI取得；不接其他供应商密钥。不写入计划/回执/日志/错误文本。请求不自动跟随重定向。

## 2. 已接路由与请求体

| CLI | POST路由 | 实际请求子集与限制 |
|---|---|---|
| image | `/image-generation/kling-4.0` | contents含prompt及可选refer_image；settings固定result_type=single、n=1、resolution=2k；aspect_ratio显式；同一成图最多10张参考 |
| text-video | `/text-to-video/kling-4.5-preview` | 顶层prompt+settings；duration默认明确5、3–45整数；resolution=1080p、prompt_mode=director；aspect_ratio默认明确16:9，可显式选其他CLI画幅/adaptive |
| animate | `/image-to-video/kling-4.5-preview` | contents为prompt、必需first_frame、可选last_frame；同样明确duration/1080p/director；不传aspect_ratio，跟随首帧 |
| remix | `/omni-video/kling-4.0` | contents为prompt、显式base_video或feature_video源、可选至多1张refer_image；明确`--model 4.0`，duration 3–30整数、1080p，audio为native/original |
| 可选TTS | `/v1/audio/tts` | text、voice_language=zh/en、voice_id、voice_speed=0.8–2.0；正文1–1000字符，单独预览与批准 |

`text-video`/`animate`另有用户明确选择4.0的独立路线，分别为`/text-to-video/kling-4.0`及`/image-to-video/kling-4.0`，时长3–30整数；director/adaptive不兼容4.0参数时拒绝并要求新预览。默认不会走这些路线。

**多图边界：**官方另有4.5参考图能力，本包暂未接入。animate只实现首尾帧子集，禁止refer_image与边界帧混传，不接受仅尾帧。不以错误的Omni路由冒充4.5多图生成。

本包图片输入先使用真实本地PNG/JPEG完整解码，再以Base64置于contents[].url；不调用未接入的上传服务，不将下载链接猜成上传端点。首尾帧至少300×300像素、宽高比2:5至5:2，最多30MB及5000万像素；首尾帧画幅相对差不超过1%，无自动裁切。参考视频源仅提供合法、可公开读取HTTPS地址，包装器只做地址安全检查，不声称已解码远端视频。

## 3. 文本预算与本地商业门禁

按混合语言字符预算检查：

- 视频4.5：英文字符数/52000 + 非英文字符数/22000 ≤ 1。
- 视频4.0：英文字符数/26000 + 非英文字符数/11000 ≤ 1；本轮修正图像预算不改变该视频限制。
- Image4.0参考0–7张：英文字符数/50000 + 非英文字符数/21000 ≤ 1。
- Image4.0参考8–10张：英文字符数/10000 + 非英文字符数/4200 ≤ 1。
- 图像与视频按action分别校验；图像不叠加视频4.0预算。混合语言使用整数交叉乘积，准确处理边界，不因浮点舍入误拒绝。
- 非空正文，拒绝NUL及异常控制字符；不以自动截断篡改用户内容。

每次生成须绑定商业计划与镜头ID。预览、最终批准提交都执行本地事实校验，包含来源文件/图片完整检查、声明confirmed引用、工程镜头来源、视角覆盖及总时长；审批assets包含完整计划原文件SHA256，签名包含实际请求体、素材与商业计划。任何计划变动都使所有旧付费review_id失效，即使变动属于其他镜头或仅运行记录；输入变动也须重新预览。详细事实字段见[运行说明](runtime.md)。

商业执行与QC另用镜头级`shot_design_sha256`（`design_sha256`为同值别名、`design_scope=shot-v1`）：product_id/name、共享facts/claims/coverage及证据哈希、当前shot设计/本镜prompt_file/first_frame哈希；排除其他shot、运行字段和total_duration。`validate.design_sha256/global_design_sha256`仅为全局诊断，另提供shot_id到镜头哈希的映射，不能混用。

因此只改C02或增删其他镜头时，C01/C03既有文件/任务/QC仍可有效，不重提；本镜输入/设计/时长变化使本镜失效，共享事实/声明/coverage/产品身份及其证据变化保守地使全体重验。回执、登记、QC、delivery均核对镜头hash、scope、任务与实际文件；旧格式/全局hash不能作为有效镜头绑定兜底。保留QC绝不豁免全计划合法性、总时长求和、付费审批或防重复提交。

## 4. 一次POST、原任务GET与真实回执

- 未携带submit-approved：本地预览（或dry-run），不发POST。
- 用户明确批准实际review_id后，在15分钟有效期内消耗该审批。先原子写入submission_unknown回执和随机external_task_id，再仅一次POST，options.external_task_id用于原单恢复。
- 每个state独立稳定文件锁，原子新建；state已有内容不覆盖、不二次POST。POST超时/连接中断不判断未生成，保留原单等待核对。
- `GET /tasks?external_task_ids=原外部任务号` 恢复未拿到系统ID的原任务；结果必须回显并匹配外部ID。
- `GET /tasks?task_ids=原系统任务号` 查询实际原任务。人工指定系统ID也须核对原外部ID与媒体类型；区域/凭据变化暂停。未知任务状态保留原记录，不伪装submitted或成功。
- 成功必须真实输出媒体类型与安全HTTPS地址；下载不覆盖现存文件、授权文件或原state。下载GET允许有界续传，使用ETag/Last-Modified及Content-Range核验文件版本/长度；**只有下载GET会重试，生成POST不会重试**。
- 只保存服务真实返回的output_id、实际duration/resolution、usage与billing，失败返回的实际用量也记录；没有数据则缺省，不自行算钱、不补零。
- 模型记录包含请求route/model；如服务返回model/model_name则另存reported_model与model_evidence=service_response。未返回时明确model_evidence=request_route，不把请求选择说成服务端独立证据。
- API成功不等于人工QC通过；新下载qc=not_run。实际视频完整解码并记录file_sha256/measured。商业record-shot和QC另外校验文件、任务、产品、镜头与原镜头级设计绑定；delivery不重复计入相同task_id或同一文件，也不把删除或改名镜头的旧运行记录继承给新镜头。

## 5. 错误与权限

- 1101/1102：余额或资源包不足，rejected_balance，记录真实code；不自动充值、支付或重提。用户先核对原任务及账单，再独立选择新方案并预览批准。
- 1103：资源/模型权限问题，rejected_resource，不冒充余额不足、不自动改用4.0、不重提。4.5权限证据按凭据、地区、操作缓存，登录或预览不构成权限证明。
- 其他明确4xx/非零业务code：明确未受理或拒绝，保留rejected原记录。网络/服务不明结果保留submission_unknown，只查原单。
- 远程message/HTML/完整异常响应不输出；只给固定诊断、结构化code与本地原记录路径，避免密钥泄露。

## 6. TTS与未承诺能力

TTS采用独立一次批准POST。实际同步data.audios可能没有task_id或task_status；只有合法成功音频回执才能取回，不能强迫其伪造任务ID。原回执status失败/未知则停止，去原区域控制台核对；本包不编造TTS查单或恢复端点。下载后完整解码音频。TTS不承诺独立音乐生成、歌曲、声线克隆、口型或自动混音。

本地FFmpeg装配不属于API调用；字幕独立于旁白，参数准确文字以人工确认的后期字幕/实际编辑为准。技术示意、离线mock测试、API生成成功均不等于工程验证、实测性能、品牌合规或发布完成。
