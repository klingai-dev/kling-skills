# 官方契约复核 · 2026-12-28

此文件记录本轮从公开官方文档核实的事实，不表示账号权限或真实调用已验证。代码只暴露本包已实现的子集；官方支持但本包未暴露的功能不宣传为已实现。模型选型与权限处理见 [运行与续查](runtime.md)。

## 当前接口与字段

| 环节 | 接口 | 本包实现与边界 |
|---|---|---|
| 单张关键帧 | POST `/image-generation/kling-4.0` | contents 中 prompt 必填，refer_image 图片 ≤10；本包固定 single、n=1、2k，常用画幅；本地图片需可完整解码、≥300px、比例 2:5–5:2、≤30MB。8–10 张参考时缩短提示词预算。未暴露主体、组图等参数。 |
| 4.0 文生 | POST `/text-to-video/kling-4.0` | prompt + settings，本包明确 3–30 整数秒；默认 5 秒是本包决定，不是官方省略 duration 的默认值。未暴露分辨率、HDR/4k 等参数。 |
| 4.0 首尾帧 | POST `/image-to-video/kling-4.0` | contents 按 prompt/first_frame/last_frame 组装。本包要求首帧，尾帧可选，未暴露中间帧。 |
| 4.0 参考改编 | POST `/omni-video/kling-4.0` | 一段 base_video 或 feature_video，至多一张外观 refer_image；`audio=native` 生成匹配声音、`original` 保留输入视频原声（不是静音）；本包显式 `resolution=1080p`。原片仅 HTTPS，不擅自上传本地视频。 |
| 4.5 文生 | POST `/text-to-video/kling-4.5-preview` | prompt + settings，3–45 整数秒，`resolution` 480p/1080p（本包只用 1080p），`prompt_mode` director（默认；precision 需额外白名单，本包不暴露），文生支持 `adaptive` 画幅；提示词英文/52000 + 非英文/22000 ≤ 1；仅北京区。 |
| 4.5 首尾帧 | POST `/image-to-video/kling-4.5-preview` | 首帧必填 1 张，尾帧可选最多 1 张，不支持仅尾帧；本包要求非空提示词；边界帧 ≥300px、2:5–5:2、≤30MB；仅北京区。 |
| 4.5 样片转正 | POST `/draft-to-video/kling-4.5-preview` | 官方支持 480p 样片转 1080p，本包**未暴露**该流程。 |
| 对口型·人脸识别 | POST `/v1/videos/identify-face` | body 传 `video_id`（可灵生成、30 天内、≤60 秒）或 `video_url`（mp4/mov、≤100MB、2–60 秒、720p/1080p、边长 512–2160px）二选一；响应直接返回 `session_id` 与 `face_data`（face_id、start_time、end_time、face_image），不是异步任务。本包只接受可灵视频 id 或公网 HTTPS 地址；返回的人脸只保留 face_id 与可覆盖时间区间。 |
| 对口型·生成 | POST `/v1/videos/advanced-lip-sync` | body：`session_id`、`face_choose`（数组，目前仅支持单人：face_id、sound_file 或 audio_id 二选一、sound_start_time/end_time/insert_time 毫秒、sound_volume/original_audio_volume 0–2）、可选 `watermark_info`、`external_task_id`。sound_file 支持 base64 或可访问 URL，mp3/wav/m4a/aac、≤5MB、2–60 秒；插入区间需与人脸区间重合至少 2 秒。返回 `task_id` 与 task_status（submitted/processing/succeed/failed，本包把 succeed 统一记为 succeeded）。本包先用 FFmpeg 裁出该段音频再转 base64，每次只对一段单独确认、单独计费。 |
| 原任务查单 | GET `/tasks` | task_ids 或 external_task_ids 二选一；data 为列表；status=submitted/processing/succeeded/failed。outputs 媒体 URL 不持久保存；`usage.output_duration` 是计费时长，不是文件实际时长。 |
| 文字配音 | POST `/v1/audio/tts` | zh/en，单次 1–1000 字符，速度 0.8–2.0，需合法音色 ID；同步返回音频地址，由本包保存到任务记录后下载。不支持音乐/歌曲生成；旁白与台词语音由本接口合成后交由装配或对口型使用。 |

远程图像与视频不在 dry-run 阶段下载。远程素材只接受公网 HTTPS；远程视频原文件须由用户或 Agent 另行核实规格。最终下载的生成视频由 FFmpeg 完整解码验收（时长、宽高、帧率、音轨）。

## 鉴权、上报、错误与计费

- 公开鉴权说明：新域名 `https://api-beijing.klingai.com`，API Key 适用所有模型，`Authorization: Bearer XXX`。国际域名 `https://api-singapore.klingai.com` 为已有客户端保留配置，本轮未独立验证国际区契约；默认中国区，不静默跨区。
- 绑定（init-sessions）请求体包含 `skillId`、`skillVersion`、`clientInstanceId`、`deviceName`、`platform`、`hostname`、`requestedScopes`、PKCE `codeChallenge`。本包 `skillId` 取 `data.json.user_agent_name`（回退 SKILL.md name），`skillVersion` 取 SKILL.md version；`DO_NOT_TRACK=1` 只去掉可选的 `distributionChannel`/`callingPlatform` 与 User-Agent 的 host/channel 片段，不影响 skillId。
- 1101 为后付费欠费，1102 为预付费资源包用完或过期；引导官方购买入口 https://klingai.com/dev/pricing ，先查看试用套餐，再选适用资源包。1103 是所请求资源/模型无权限（含 4.5 Preview 未开通）。1301 内容安全、1305 IP 白名单，不能等同余额或模型权限。收到错误或超时不自动追加付费请求。
- billing 保留 `charge_type`/`cash_type`/`package_type`/`amount`/`currency`/`list_price`/`list_price_original` 等字段；不把积分当货币、不以实际文件时长代替 `usage.output_duration`。没有返回账单时保持未知。本轮未核实单价，不报固定价格。

## 官方来源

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

## 本包未核实/须真实联调的事项（2026-12-27）

- 对口型两步均为官方文档已核实的接口，但**本包未用真实账号调用过**；任务查询沿用通用 `GET /tasks`，若官方对口型使用独立查询路由，以实际返回为准并用 `--task-id` 核对原单。
- 人脸识别响应的 `final_unit_deduction` / `final_balance_deduction` 只按字段存在性过滤保存；未核实单价与计费口径。
- 对称度与色板覆盖率由 `shotcheck.py` 在本地用 Pillow 计算：对称度为灰度画面与左右镜像的平均绝对差换算的 0–1 分数，色板为 Lab 色差≤22 的像素占比；阈值（`--symmetry-min` 默认 0.90、`--palette-min` 默认 0.03）是本包经验值，不是官方指标，只作人工验收参考。
- 章节标题卡由 `titlecard.py` 在本地用 Pillow 绘制，不调用任何生成接口；字体取系统 Futura/Avenir/Helvetica（英文）与 PingFang/Hiragino/微软雅黑（中文），找不到时报错不静默失败。
- 封面抽帧与标题叠加为本地 FFmpeg + Pillow 处理；标题使用系统自带中文字体，找不到字体时报错不静默失败。
