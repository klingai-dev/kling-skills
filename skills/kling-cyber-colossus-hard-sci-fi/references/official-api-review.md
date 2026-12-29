# 官方接口独立复核

以下接口证据沿用 2.0.0 发布包的历史记录。2.1.0 未重新执行线上接口复核。


日期：2026-12-29。主会话本次直接读取官方渲染页面正文，未登录、查询个人账号、提交生成或支付。公开文档证明接口契约，不证明账号实际权限或成片质量。

## 4.5文生视频

来源：[文生视频](https://klingai.com/document-api/api/video/4-5-preview/text-to-video)。

- POST `/text-to-video/kling-4.5-preview`；prompt非空，纯英文52000／纯非英文22000，加权预算≤1。
- settings：resolution 480p／1080p；aspect_ratio 21:9、16:9、4:3、1:1、3:4、9:16、adaptive；duration整数3–45秒；prompt_mode director／precision。
- duration参数优先于提示词；未传时按提示词，否则官方默认30秒。本包显式5秒，不依赖官方默认。
- precision为企业白名单；公开页面不证明任何用户已开通。
- options.external_task_id用户下唯一；创建返回data.id/status/create_time/update_time/external_id。

## 4.5图生视频

来源：[图生视频](https://klingai.com/document-api/api/video/4-5-preview/image-to-video)。

- POST `/image-to-video/kling-4.5-preview`，contents prompt＋图片。
- 首尾帧：首帧1张，尾帧可选1张，首→尾；不支持仅尾帧；画幅跟随首帧，不使用settings.aspect_ratio。
- 多参考：1–9张refer_image，按引用顺序传图，提示词用@图片id并说明用途；不能混首尾帧。
- 图片PNG/JPEG≤30MB，宽高均≥300px，比例0.4–2.5。
- 视频设置与文生相同，首尾画幅例外；多参考片头可能短暂闪现拼图参考板，须人工检查，不默认无残帧。
- 未列可靠sound静音参数；静音提示不是无音轨保证。

## 统一任务查询和计费记录

来源：[统一任务查询](https://klingai.com/document-api/api/video/4-5-preview/image-to-video/query-image-to-video-single)。

- GET `/tasks`；task_ids与external_task_ids至少且只能选一种，可逗号分隔批量。
- data为array。outputs.duration为实际视频文件时长；usage.output_duration是计费时长，不能互换。
- usage仅任务结束且存在用量时返回；缺失不能造0。
- billing为array，多账户分别记录；cash为现金额度、currency为人民币CNY／美元USD，unit为积分资源包，不混加。
- billing.amount/list_price/list_price_original按原十进制字符串保留；cash_type区分正式／测试／奖励余额。
- 结果URL为防盗链且媒体30天后清理，不承诺永久可下载。

## Image4.0独立图片接口

来源：[图片生成](https://klingai.com/document-api/api/image/4-0/image-generation)。

- POST `/image-generation/kling-4.0`；contents必须包含prompt，参考图片与主体合计≤10；本包仅实现refer_image，不虚构主体ID。
- ≤7参考：英文50000／非英文21000；8–10参考：英文10000／非英文4200；均按混合字符加权≤1，不能套视频字符预算。
- 官网支持single／series、single n1–9、series_amount2–10或auto、2k／4k／8k、aspect_ratio含auto；本包收敛single/n1/2k和明确画幅。这是实现边界，不是官方上限。
- PNG/JPEG图片限制同上，同一任务的参考id不重复。

## 本次仍未验证

个人账号4.5或precision权限、真实设备绑定回执、服务端埋点入库、实时价格、付费生成回执、真实成片结构与光影、真实TTS和账单。公开API读取与离线Mock检查不得充当上述实测。
