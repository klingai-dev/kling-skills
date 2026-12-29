# 运行与续查

生成和查询需要 Python 3.9+ 标准库；本地图片完整解码、标题卡生成与画面验收需要 Pillow，媒体验收、抽帧与装配需要 FFmpeg（或宿主预置 imageio-ffmpeg），见包根 `requirements.txt`。首次浏览器绑定需要 Node.js 18+。在用户项目目录执行，以安装包里 `scripts/studio.py` 的绝对路径调用脚本；下面用 STUDIO、ASSEMBLE、TTS、LEDGER、TITLE、CHECK 分别指代 `scripts/studio.py`、`scripts/assemble.py`、`scripts/tts.py`、`scripts/ledger.py`、`scripts/titlecard.py`、`scripts/shotcheck.py`。提示词放 UTF-8 文本文件，输入和输出留在本次项目目录。

## 账号与上报

```bash
python3 "$STUDIO" auth
python3 "$STUDIO" bind
```

auth 返回凭证来源、区域、服务端检查结果及 4.5 Preview 权限依据（`access_45`）。已有有效凭证可直接跨图像、视频和 TTS 复用。缺失或失效且用户要生成时才执行 bind，用户在可灵官方页面授权，完成后用 auth 核对。unknown 表示当前探测不能判断，先查网络与区域。也支持宿主注入 `KLING_API_KEY`；共享凭证位置为 `~/.config/kling/.credentials` 或 `KLING_STORAGE_ROOT`。只在本地配置密钥，勿向用户索要聊天明文。区域 `KLING_REGION` 为 `cn` 或 `sg`，须与账号一致。策划和 `--dry-run` 不需要登录。

**绑定上报的真实字段**：`bind` 调用的 init-sessions 请求体里，`skillId` 取包根 `data.json` 的 `user_agent_name`（缺失时取 SKILL.md 的 `name`），`skillVersion` 取 SKILL.md 的 `version`；本包分别为 `kling-wes-anderson-film` 与 `2.0.0`。渠道 `channel=github` 来自 `data.json.channel`，体现在 User-Agent（如 `kling-wes-anderson-film/2.0.0 (host=claude; channel=github)`）与本地事件日志中。`DO_NOT_TRACK=1`（或 true/yes）只关闭可选的宿主/渠道字段，User-Agent 变回 `kling-wes-anderson-film/2.0.0`，**绑定请求的 skillId 与版本仍照常上报**。`KLING_REPORT_SOURCE=1` 时绑定请求体额外带 `distributionChannel`、`callingPlatform`，默认不发送。本地事件 `auth_start`、`auth_rejected` 只写 stderr，不发起网络请求。

## 模型选型（文生视频与首尾帧）

- `--model auto`（默认）：`access_45` 为 `granted` 时用 4.5 Preview；`denied`、`unknown`（含未登录/无依据）、国际区，均在该次预览中直接使用 4.0。依据来源写在预览的 `model_selection` 字段。
- 权限依据只来自：① 当前凭据近 15 分钟内、同一操作（文生视频或首尾帧）已获受理的真实 4.5 请求响应（缓存于 `~/.config/kling/access45/`，仅本机当前用户可读，仅凭据哈希分桶）；② 宿主注入的 `KLING_45_ACCESS` 环境变量（含 `region: "cn"`、`checked_at`、`text-video`/`animate` 布尔值、`key_sha256`，15 分钟内有效）。dry-run、预览文件、任务记录都不算依据。
- `--model 4.5`：用户明确要求时使用。已知无权限会直接拒绝预览；未知时预览注明"提交可能被拒，不会自动换模型"。国际区不跨区提交。
- `--model 4.0`：明确指定 4.0。
- **提交被拒不改道**：4.5 请求返回 1103 时，记录 `rejected_resource` 并在 15 分钟内把该操作标为 `denied`，提示核对权限或重新预览改用 4.0，不自动重发、不换模型重试。
- 选中的模型在预览时即写进 `route` 与 `model`，并与确认指纹绑定；确认时若 `auto` 的默认模型与预览时不一致（例如预览后新绑定账号且权限为 granted），必须重新预览。

## 模型参数

| 环节 | 路由 | 本包参数 |
|---|---|---|
| 图像 | `/image-generation/kling-4.0` | 单张、2k、常用画幅（16:9、9:16、1:1、3:4、4:3、21:9、3:2、2:3）；参考图至多 10 张；8–10 张参考时提示词按 英文/10000 + 非英文/4200 ≤ 1；`--setting`（兼容旧别名 `--turnaround`）在提示词后追加韦斯风角色设定图后缀（正面平视、居中轴对称、浅米白背景）并把默认画幅设为 9:16 |
| 4.0 文生 | `/text-to-video/kling-4.0` | prompt + settings；时长 3–30 整数秒（默认 5）；画幅默认 16:9；提示词按 英文/26000 + 非英文/11000 ≤ 1 |
| 4.0 首尾帧 | `/image-to-video/kling-4.0` | `first_frame` 必填、`last_frame` 可选；时长 3–30 秒（默认 5）；提示词同 4.0 预算 |
| 4.5 文生 | `/text-to-video/kling-4.5-preview` | prompt + settings；时长 3–45 整数秒（默认 5）；`resolution=1080p`、`prompt_mode=director`；画幅 6 种或 `adaptive`（未指定时默认 adaptive）；提示词按 英文/52000 + 非英文/22000 ≤ 1 |
| 4.5 首尾帧 | `/image-to-video/kling-4.5-preview` | `first_frame` 必填、`last_frame` 可选（不支持仅尾帧）；时长 3–45 秒；`resolution=1080p`、`prompt_mode=director`；首尾帧须 ≥300px、宽高比 2:5–5:2、≤30MB |
| 参考视频改编 | `/omni-video/kling-4.0` | 一段 `base_video` 或 `feature_video`（仅 HTTPS），至多一张外观参考图；`audio=native|original`；`resolution=1080p`；时长 3–30 秒可选 |

本地图片（图像参考、4.0/4.5 首尾帧）须为可完整解码的 PNG/JPEG：宽高均 ≥300px、宽高比 2:5–5:2、≤30MB、≤5000 万像素。远程素材只接受无内嵌凭据的公网 HTTPS 地址，拒绝本机、内网和非公网 IP。

## 从本地预览到一次提交

每条生成命令默认只做预览，返回完整提示词、素材、路由与 `model`、`model_selection`（适用时）、参数、预计任务数、计费类型和本地 `review_id`。此时 `generation_tasks` 为 0。加 `--dry-run` 只做本地检查，不写预览记录。

1. 先运行普通命令生成预览，把它完整展示在对话中，等用户下一条回复。一次可展示多项，须逐项列出全部提示词与参数，汇总本轮有几笔图片、视频任务。
2. 用户明确同意某项后，按**相同命令和输入**追加 `--submit-approved <review_id>`。脚本校验请求、素材、区域、账号、模型选择与任务记录，每个编号最多提交一次；预览 15 分钟后失效。账号已更换时重新预览。
3. 用户修改任何内容后，沿用该项 state 重新预览并等待确认。撤销时运行 `python3 "$STUDIO" cancel-review --state 对应记录.json`。新增任务另建 state。已生成的项目只用 collect 续查。

## 预览示例

以下为分开示例；使用前把提示词、路径和远程素材替换为项目中的真实输入。提示词引用图片时按传入顺序写 @ref1、@ref2；首尾帧是 @start、@end；原片是 @source。

```bash
# 角色形象图：浅米白纯色背景、单人正面；传了照片就加 --reference photo.png
python3 "$STUDIO" image --prompt-file char1.txt --aspect-ratio 9:16 --state jobs/char1.json

# 韦斯风角色设定图：追加正面平视、居中轴对称、浅米白背景后缀，默认 9:16
python3 "$STUDIO" image --prompt-file char1-setting.txt --setting --reference photo.png --state jobs/char1-setting.json

# 场景背景图：无人物粉彩对称布景
python3 "$STUDIO" image --prompt-file bg-ch1.txt --aspect-ratio 16:9 --state jobs/bg-ch1.json

# 视频段：文生视频，默认 auto 选型；本例指定 10 秒、9:16
python3 "$STUDIO" text-video --prompt-file seg01.txt --duration 10 --aspect-ratio 9:16 --state jobs/seg01.json

# 首尾帧图生视频：--first 必填，--last 可选；负向约束写进提示词，不传负面词字段
python3 "$STUDIO" animate --first frames/seg01-start.png --last frames/seg01-end.png --prompt-file seg01-motion.txt --duration 10 --state jobs/seg01-anim.json

# 参考视频改编：保留原片、替换主体；只借运镜或动作时把 base_video 改为 feature_video
python3 "$STUDIO" remix --role base_video --source-url "$SOURCE_VIDEO_URL" --reference char1.png --audio original --prompt-file edit.txt --state jobs/edit-v1.json
```

用户指定 4.5 时加 `--model 4.5`；用户明确只要 4.0 时加 `--model 4.0`。`--duration` 超过 30 秒而默认 model 为 auto、当前又只能选 4.0 时，预览会提示 4.0 单段最长 30 秒并要求重新确认方案，不会擅自截短。

## 对口型（lip-face / lip-sync，单独计费）

只对用户指定的单人正脸片段使用可灵官方对口型接口，与视频生成分开预览、分开确认、分开计费。两步都沿用“先预览、用户确认后原命令追加 `--submit-approved <review_id>` 提交一次”的规则；`--dry-run` 为纯本地预检。

```bash
# 第一步：人脸识别（同步返回，不是异步任务）
python3 "$STUDIO" lip-face --state jobs/face01.json --video-id <可灵生成的视频id>
# 或使用公网 HTTPS 的 mp4/mov：--video-url https://...
# 确认后追加 --submit-approved <review_id>，记录里保存 session_id 与 faces（face_id、start_time、end_time，毫秒）

# 第二步：把该段授权音频同步到指定人脸
python3 "$STUDIO" lip-sync --state jobs/lip01.json --face-state jobs/face01.json --audio song.m4a \
  --audio-start 12 --audio-duration 6 --insert-at 0 [--face-id 0] [--volume 1] [--original-volume 1] [--watermark]
```

校验与边界：

- 人脸识别：`video_id` 与 `video_url` 二选一；远程地址仅公网 HTTPS。返回的 `session_id`、人脸（只保留编号与时间区间）与过滤后的用量/账单写回记录，状态为 `face_ready`；未识别人脸时状态为 `face_none` 并报错，不自动重试。`lip-face` 记录不查单、不验收。
- 对口型：必须使用当前账号、当前区域完成的 `face_ready` 记录；视频里有多张人脸时必须用 `--face-id` 指定一张。音频须为真实本地文件，裁剪范围 2–60 秒且不超过原音频时长；`insert-at` 与时长之和不超过 60 秒；插入区间与人脸可对口型区间重合至少 2 秒；音量取 0–2。提交前先用 FFmpeg 裁出该段音频（m4a 128k/44.1k 立体声），实测裁剪时长偏差超过 0.2 秒或超过 5MB 时记为 `not_submitted` 并中止，不发请求。
- 提交：先把状态 `submission_unknown` 的记录落盘再 POST `/v1/videos/advanced-lip-sync`；受理后记为 `submitted`/`processing`/`succeeded`（接口的 succeed 统一记为 succeeded）并保存 `task_id` 与 `external_task_id`。欠费记为 `rejected_balance`，明确拒绝记为 `rejected`，结果不明保持 `submission_unknown`；都不自动重试、不换参数重发。
- 之后用 `collect --state jobs/lip01.json --wait 60 --output media/lip01.mp4` 查原单并下载，与视频段一样记录用量、账单和实测规格，并用 `accept` 验收；`not_submitted` 的记录不可查单，需重新预览。

## 查单、取文件和恢复

```bash
python3 "$STUDIO" collect --state jobs/char1.json --wait 60 --output media/char1.png
python3 "$STUDIO" collect --state jobs/seg01.json --wait 120 --output media/seg01.mp4
```

先保存任务记录，再提交一次。submitted、processing、not_yet_visible 或 submission_unknown 表示还需查原单。中断后用同一 state 继续 collect；如服务端无法回显外部编号，人工核对控制台中的任务号后才使用 `collect --state 原记录 --task-id 已核实任务号`。查询须与原任务的账号、区域一致，不能跨区发送凭证。下载目标不得是已有文件（不覆盖原片）；下载失败继续原任务下载，不要重新提交。视频下载后自动用 FFmpeg 实测时长、宽高、帧率、音轨并写回记录 `measured`。成功或失败时会把状态、产物 ID、实际时长/分辨率、`usage`（如 `output_duration` 是计费时长，不是文件时长）与过滤后的 `billing` 写回任务记录；服务端未返回账单时保持未知，不推断金额。只要链接时可省略 `--output`。

错误码处理：1101 后付费欠费、1102 预付费资源包用完或过期，会输出结构化引导（优先查看可灵开放平台试用套餐，其次购买适用资源包，入口 https://klingai.com/dev/pricing），不自动重提；1103 表示请求的模型/资源无权限；1301 内容安全、1305 IP 白名单。其他 4xx 或非 0 业务码记 `rejected`，提示调整后重新预览。

## 人工验收与交付清单（accept / ledger.py）

不提供自动画面评分。逐段（或成片）由人查看后在对话中确认，Agent 把结论写回原任务记录：

```bash
python3 "$STUDIO" accept --state jobs/seg01-anim.json --result pass --note "角色一致，文字清晰"
python3 "$STUDIO" accept --state jobs/seg02-anim.json --result rework --note "第 4 秒手部穿模"
python3 "$LEDGER" build --dir jobs --output final/交付清单-v1.md
```

- `accept` 只接受 `pass` 或 `rework`，备注不超过 500 字；仅对 `status=succeeded` 的记录有效；`pass` 要求记录里的下载文件仍存在（先 `collect --output`）；`lip-face` 记录不接受验收。每次结论追加到 `acceptance_history`，最新一条为 `acceptance`。返修时沿用该段 state 重新预览并另建新任务记录。
- `ledger.py build` 扫描目录下非 `.review.json` 的任务记录，按创建时间列出文件、类型、模型、状态、实测规格、用量、账单与验收结论，汇总通过/返修数；输出文件不得已存在；`lip-face` 记录不列入。用量与账单未返回时写“未返回”，不推断金额。

## 本地装配（assemble.py）

`assemble.py build` 只处理本地文件，不联网、不收费。它按时间线计划把已下载的视频镜头与本地生成的章节标题卡统一画幅与帧率后拼接，叠加已确认的音轨（旁白混音或用户合法音频），输出新 MP4，并生成字幕 SRT 或用 `--burn-subtitles` 烧录（烧录需要带 libass 的 FFmpeg）。镜头自带声音一律丢弃，成片只有计划里指定的音频。

时间线计划 JSON（路径相对计划文件所在目录）：

```json
{
  "width": 1080,
  "height": 1920,
  "fps": 30,
  "segments": [
    {"clip": "media/cards/ch01.png", "role": "title", "at": 0.0, "duration": 3.0},
    {"clip": "media/seg01.mp4", "role": "shot", "at": 3.0, "duration": 6.0},
    {"clip": "media/seg02.mp4", "role": "shot", "at": 9.0, "duration": 6.0}
  ],
  "audio": {"file": "audio/narration-mix.m4a", "start": 0.0},
  "subtitles": [
    {"start": 3.2, "end": 6.0, "text": "旁白原文第一句"},
    {"start": 6.4, "end": 9.0, "text": "旁白原文第二句"}
  ]
}
```

校验规则：`role` 只能是 `shot`（视频 mp4/mov/m4v）或 `title`（标题卡 png），省略时为 `shot`；段落按 `at` 排序后必须从 0 开始、首尾相接、不重叠；视频段实测时长不得短于计划时长（不慢放、不补帧）；标题卡按计划时长定帧并自动淡入淡出 0.3 秒（短于 1.2 秒的卡自动减半）；有 `audio` 时时间线总长须与音轨可用时长（音频时长减去 `start`）相差不超过 0.25 秒（不拉伸、不补静音、不截断音轨）；字幕须在时间线范围内、彼此不重叠、单条 ≤200 字符。输出文件与字幕文件都不得已存在。装配后实测时长、宽高、帧率、音轨与计划不符时不交付。输出里 `title_cards` 是标题卡段数。

本地处理选项（不联网、不收费）：

- `--preset douyin|kuaishou|shipinhao|xiaohongshu|bilibili`：平台规格覆盖计划里的宽高与帧率（抖音/快手/视频号 1080×1920、小红书 1080×1440、B站 1920×1080，均 30fps）。
- `--cover-at 3.5`：从成片指定秒数抽一帧存为封面 PNG（默认与 MP4 同名的 `-cover.png`，可用 `--cover` 另指路径）；`--cover-title 片名` 在封面下部叠加白字深色描边标题（1–40 字，需 Pillow 与系统中文字体，找不到时报错）。封面不得已存在。

```bash
python3 "$ASSEMBLE" build --plan timeline.json --output final/short-v1.mp4
python3 "$ASSEMBLE" build --plan timeline.json --output final/short-sub-v1.mp4 --burn-subtitles
python3 "$ASSEMBLE" build --plan timeline.json --output final/short-douyin-v1.mp4 --preset douyin --cover-at 3.5 --cover-title "第一封信"
```

## 章节标题卡（titlecard.py，本地）

```bash
python3 "$TITLE" render --title "第一封信" --kicker "第一章" --subtitle "1932 · 布达佩斯" --palette rose --size 16:9 --output cards/ch01.png
python3 "$TITLE" palettes
```

`titlecard.py render` 纯本地生成一张 PNG：粉彩底、居中纸卡、顶部色带与章节小字、居中标题与左右等长细线、可选副标题。内置 6 套色板：`cream`（奶油底·砖红点缀）、`rose`（布达佩斯玫红·湖绿点缀）、`mustard`（芥末黄·橄榄点缀）、`mint`（苔藓绿·砖红点缀）、`sky`（粉蓝·珊瑚点缀）、`lavender`（薰衣草紫·芥末点缀）；可用 `--field/--ink/--accent/--paper` 覆盖为品牌色。`--size` 支持 16:9、9:16、4:3、1:1、3:4、21:9，或用 `--width/--height` 自定偶数宽高（240–3840）。`--no-band` 去掉色带，`--panel` 调纸卡宽度（0.3–0.95），`--margin` 调留白（0.02–0.25），`--title-scale` 调标题字号比例。标题、章节、副标题各 1–60 字符；中文自动使用系统中文字体，找不到字体时报错。输出文件已存在时拒绝覆盖；需要 Pillow。

## 画面验收（shotcheck.py，本地）

```bash
python3 "$CHECK" check --image frames/seg01.png --palette "#E7A6AB,#F9E9DA,#3F6B71" --symmetry-min 0.90
python3 "$CHECK" check --video media/seg01.mp4 --frames 3 --mode top --json-out qc/seg01.json
```

- `symmetry`：画面与其左右镜像的灰度一致度，0–1，默认通过线 0.90（`--symmetry-min` 可调）；`--mode top` 只比上半幅。
- `palette`：每个目标色（`--palette` 逗号分隔的 #RRGGBB）在 Lab 色差 22 以内的像素占比；低于 `--palette-min`（默认 0.03）记为缺失，`palette_ok` 为假。`dominant` 列出前 5 个主色。
- 视频按 `--frames`（1–12，默认 3）均匀抽帧逐帧检测，输出 `average_symmetry`、`average_coverage` 与整体 `pass`。
- `--json-out` 另存新 JSON（不得已存在）。结果只是客观参考，不替代人工验收；需要 Pillow 与 FFmpeg。

## 可灵 TTS 配音补充入口

配音通过 `scripts/tts.py`，与 studio.py 共享同一可灵账号和区域，沿用预览编号→用户确认→一次提交的流程。仅合成文字配音（旁白或台词语音），不克隆声音、不做对口型（对口型走 `studio.py lip-face` / `lip-sync`）、不作曲，不生成或替代用户音乐。

```bash
python3 "$TTS" tts --text-file copy.txt --voice-id 合法可灵音色ID --language zh --speed 1 --state jobs/voice-01.json
# 用户确认这次预览后，原命令追加 --submit-approved 返回的 review_id
python3 "$TTS" collect --state jobs/voice-01.json --output media/voice-01.mp3
python3 "$TTS" cancel-review --state jobs/voice-01.json
python3 "$TTS" music   # 必定拒绝，不产生网络请求
```

zh/en 音色须与用户实际可用的官方 TTS 音色对应；其他语种等待用户供音或仅交方案。原响应的 `task_result.audios` 保存至任务记录，collect 只下载原记录；响应不明则在原区域核对，不猜测异步查询端点、不自动重提。逐角色/逐段 TTS 在用户同意后可用宿主本地工具拼接，先核对实际音长、台词完整性与角色区别。
