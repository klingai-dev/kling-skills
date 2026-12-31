# 静态审阅图｜仅 Image 4.0

[图片接口](https://klingai.com/document-api/api/image/4-0/image-generation) · [官方授权](https://klingai.com/document-api/api/get-started/kling-skills)

## 2. 图片独立入口与预算

POST `/image-generation/kling-4.0`；`contents`为prompt + 可选refer_image，`settings`固定`result_type=single,n=1,resolution=2k`，默认1:1，支持21:9/16:9/4:3/1:1/3:4/9:16/3:2/2:3。本包不接入series、多张输出、4k/8k、auto或主体element管理；这是**本包收敛边界，不是官方能力上限**。

参考图≤10；每图须通过CLI提供唯一reference-id和独立reference-role，提示词按传图顺序逐行以@id开头标注该图职责，与视频多参考相同；无参考图片不要求这些字段。图片提示词按参考总数独立加权：

- 0–7张：ASCII字符数/50000 + 其他Unicode字符数/21000 ≤1。
- 8–10张：ASCII字符数/10000 + 其他Unicode字符数/4200 ≤1。

不能套用视频52000/22000预算，也不把3–45秒参数套给图片。

## 3. 图片素材与审阅

PNG/JPEG≤30MB，宽高各≥300像素，宽高比0.4–2.5；本地另加5000万像素安全上限。接受非符号链接本地文件、`base64:...`或公网HTTPS。本地与base64须完整解码，并绑定实际字节SHA256；没有Pillow时可用预置FFmpeg完整解码，不在线安装依赖。

HTTPS纯预览只做地址语法检查，哈希是URL字符串，不是远端文件字节；未联网验证内容、尺寸和授权。严格素材绑定须先在独立步骤取得合法本地图片再重新预览。人物身份、动作情绪、道具归属、纹样及色板连续性不能由技术解码替代。拼版仅在本地明确执行。

## 4. 原单查询与真实用量

GET `/tasks`：`task_ids`或`external_task_ids` **必须且只能选一种**，可逗号分隔多个非空标识。CLI collect只查原区域、原账号、原记录：有task_id查task_ids；提交未知时按本次review唯一external_task_id恢复，不另发POST。

请求`options.external_task_id`由review生成并展示；POST前state原子落盘。data为array；原始封装存`original_response/response_history`，原终态和usage/billing先持久化，不因后续媒体技术字段异常丢失。unknown/未可见/失败/余额不足均保留原记录，不自动跨区、换模型或重提。

`usage`原样保留，包括input_duration、output_duration、credits及未来字段；input_duration/output_duration是计费用量。`outputs.duration`另存`actual_duration`，下载文件的FFmpeg实测另列`measured.duration`，均不能代替计费用量。异常duration保留原值和技术备注，不伪造正常时长。当前回执未返回usage/billing时置null/unknown，不造0、不沿用旧响应数值。

`billing`为**array**，各消耗账户逐条原样保存，Decimal字符串不转浮点、不求和：cash的amount为现金扣减金额，currency=CNY人民币或USD美元；cash_type区分正式/测试/奖励余额。unit的amount为积分，package_type区分video/image/audio，没有currency。list_price/list_price_original保留原值。不得混加积分、现金和不同币种为总金额。没有账单不从时长推价；可选用户有效报价只是请求估算。

媒体URL可能过期，原回执保留expires_at等字段，不承诺永久有效。下载GET不向媒体地址发送账号Authorization，拒绝内网和重定向、最多2GB、有限GET重试、仅有验证器才续传、原子新建不覆盖。

